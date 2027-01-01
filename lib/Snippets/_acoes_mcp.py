# -*- coding: utf-8 -*-
"""Acoes de escrita seguras do AutoBIM + IA (MCP): previa -> confirmacao -> execucao.

Padrao generico: a previa planeja sem tocar no modelo e devolve um token de
uso unico com TTL curto; a execucao revalida token, documento e o hash do
estado relevante (replanejamento fresco) antes de aplicar na transacao do
motor de cada acao. Registro das previas somente em memoria, no processo do
Revit. Compativel com IronPython 2.7 e CPython 3 (testes com fakes).
"""

import hashlib
import json
import time
import uuid

try:
    unicode
except NameError:
    unicode = str

TTL_PADRAO_SEGUNDOS = 300

ACAO_LIMPEZA = "limpeza_diagnostico"
ACAO_CORTES = "cortes_revestimento"
ACAO_VINCULO = "vinculo_sinapi"
ACAO_RESETAR = "resetar_graficos"
ACAO_CRIAR_MATERIAL = "criar_material"

_CATALOGO = (
    {
        "id": ACAO_LIMPEZA,
        "descricao": u"Remove itens do diagnostico (CADs, ambientes sem area, vistas fora de prancha, grupos vazios).",
        "parametros": ["categorias", "incluir_vinculos"],
    },
    {
        "id": ACAO_CORTES,
        "descricao": u"Une e corta revestimento/gesso nas aberturas das paredes hospedeiras.",
        "parametros": ["max_esp_cm", "tol_dist_cm", "somente_com_aberturas", "unir_novos", "corrigir_ordem", "cortar_vazios"],
    },
    {
        "id": ACAO_VINCULO,
        "descricao": u"Vincula (ou remove, com codigo vazio) uma composicao SINAPI a um tipo do projeto.",
        "parametros": ["tipo_id", "categoria", "codigo", "unidade"],
    },
    {
        "id": ACAO_RESETAR,
        "descricao": u"Limpa todos os overrides graficos por elemento na vista ativa.",
        "parametros": [],
    },
    {
        "id": ACAO_CRIAR_MATERIAL,
        "descricao": u"Cria ou atualiza um material PBR + hachura .pat (mesmos parametros da rota /materiais/criar).",
        "parametros": ["nome_material", "padrao", "largura_mm", "altura_mm", "junta_h_mm", "cor_hex"],
    },
)

_PREVIAS = {}


def catalogo_acoes():
    return [dict(item) for item in _CATALOGO]


def limpar_previas():
    _PREVIAS.clear()


def _texto(valor):
    if valor is None:
        return u""
    if isinstance(valor, unicode):
        return valor
    try:
        return unicode(valor)
    except Exception:
        return u""


def _eid_int(elem_or_id):
    if elem_or_id is None:
        return None
    eid = getattr(elem_or_id, "Id", elem_or_id)
    for attr in ("Value", "IntegerValue"):
        if hasattr(eid, attr):
            try:
                return int(getattr(eid, attr))
            except Exception:
                pass
    try:
        return int(eid)
    except Exception:
        return None


def _chave_documento(doc):
    if doc is None:
        return None
    return (_texto(getattr(doc, "Title", u"")), _texto(getattr(doc, "PathName", u"")))


def _hash_estado(estado):
    bruto = json.dumps(estado, sort_keys=True, default=_texto)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


def _importar(nome_modulo):
    try:
        return __import__("Snippets." + nome_modulo, fromlist=[nome_modulo])
    except Exception:
        try:
            return __import__(nome_modulo)
        except Exception:
            return None


def _motor(motores, nome, modulo_padrao=None):
    if isinstance(motores, dict) and motores.get(nome) is not None:
        return motores[nome]
    if modulo_padrao:
        return _importar(modulo_padrao)
    return None


def _erro(mensagem, codigo=None):
    res = {"ok": False, "error": _texto(mensagem)}
    if codigo:
        res["codigo"] = codigo
    return res


# =============================================================================
# PLANEJADORES (somente leitura) + EXECUTORES POR ACAO
# Cada planejador devolve dict com: resumo, itens, estado (p/ hash) e
# executar(doc) -> relatorio dict. Nada e alterado no planejamento.
# =============================================================================

def _planejar_limpeza(doc, parametros, motores):
    diag = _motor(motores, "diagnostico", "_diagnostico_modelo")
    if diag is None:
        raise ValueError(u"Modulo _diagnostico_modelo indisponivel.")
    categorias = parametros.get("categorias") or list(getattr(diag, "CATEGORIAS", ()) or ())
    categorias = [_texto(c) for c in categorias]
    incluir_vinculos = bool(parametros.get("incluir_vinculos", False))
    achados = diag.inspecionar_modelo_revit(doc, getattr(doc, "ActiveView", None)) or []
    plano = diag.planejar_limpeza(achados, categorias, incluir_vinculos=incluir_vinculos)
    ids = [int(i) for i in (plano.get("ids") or [])]
    # Conjunto completo aprovado: alvos primarios + dependentes previstos
    # (excluir uma vista apaga os dependentes dela junto).
    ids_aprovados = [int(i) for i in (plano.get("ids_aprovados") or ids)]
    itens = []
    for item in (plano.get("itens") or []):
        pai_id = int(item.get("id"))
        dependentes = []
        for dep in (item.get("dependentes") or []):
            if not isinstance(dep, dict) or dep.get("id") is None:
                continue
            dependentes.append({
                "id": int(dep.get("id")),
                "descricao": _texto(dep.get("nome")),
                "categoria": _texto(dep.get("categoria")),
                "pai_id": pai_id,
                "papel": "dependente",
            })
        itens.append({
            "id": pai_id,
            "descricao": _texto(item.get("nome")),
            "antes": {
                "categoria": _texto(item.get("categoria")),
                "detalhe": _texto(item.get("detalhe")),
                "qtd_dependentes": len(dependentes),
            },
            "depois": u"removido",
            "dependentes": dependentes,
        })
    total_dependentes = plano.get("total_dependentes")
    if total_dependentes is None:
        total_dependentes = len([i for i in ids_aprovados if i not in ids])
    bloqueados = []
    if plano.get("bloqueados_itens") is not None:
        for item in (plano.get("bloqueados_itens") or []):
            bloqueados.append({
                "id": _eid_int(item.get("id")),
                "descricao": _texto(item.get("nome")),
                "motivo": _texto(item.get("motivo")),
            })
    else:
        for item in achados:
            if item.get("categoria") not in categorias:
                continue
            if int(item.get("id") or 0) in ids:
                continue
            bloqueados.append({
                "id": _eid_int(item.get("id")),
                "descricao": _texto(item.get("nome")),
                "motivo": u"vista ativa" if item.get("eh_vista_ativa") else u"vinculo nao incluido ou item inelegivel",
            })
    estado = {
        "categorias": sorted(categorias),
        "incluir_vinculos": incluir_vinculos,
        "ids": sorted(ids),
        "ids_aprovados": sorted(ids_aprovados),
        "dependentes": sorted(
            [item["id"], dep["id"]] for item in itens for dep in item["dependentes"]
        ),
        "achados": sorted(
            [int(a.get("id")), _texto(a.get("categoria"))] for a in achados if a.get("id") is not None
        ),
    }

    def executar(doc_exec):
        res = diag.executar_limpeza_lote(
            doc_exec, list(ids), ids_aprovados=list(ids_aprovados)) or {}
        erros = [_texto(e) for e in (res.get("erros") or [])]
        ids_removidos = res.get("ids_removidos")
        if ids_removidos is None:
            ids_removidos = list(ids) if not erros else []
        return {
            "aplicados": int(res.get("removidos") or 0),
            "erros": erros,
            "ids_solicitados": list(ids),
            "ids_aprovados": list(ids_aprovados),
            "ids_removidos": [int(i) for i in ids_removidos],
        }

    return {
        "resumo": {
            "total": len(itens),
            "total_dependentes": int(total_dependentes),
            "bloqueados": len(bloqueados),
            "categorias": categorias,
        },
        "itens": itens,
        "bloqueados": bloqueados,
        "estado": estado,
        "executar": executar,
    }


def _paredes_vista_ativa(doc, motores):
    db = _motor(motores, "db")
    if db is None:
        try:
            from Autodesk.Revit import DB as db
        except Exception:
            db = None
    if db is None:
        raise ValueError(u"Revit DB indisponivel fora do Revit.")
    view = getattr(doc, "ActiveView", None)
    if view is None:
        raise ValueError(u"Nenhuma vista ativa no documento.")
    walls = list(
        db.FilteredElementCollector(doc, view.Id)
        .OfCategory(db.BuiltInCategory.OST_Walls)
        .WhereElementIsNotElementType()
    )
    return walls, view


def _planejar_cortes(doc, parametros, motores):
    corte = _motor(motores, "cortes", "_cortar_revestimento")
    if corte is None:
        raise ValueError(u"Modulo _cortar_revestimento indisponivel.")
    if isinstance(motores, dict) and motores.get("paredes") is not None:
        walls = motores["paredes"]
        view = getattr(doc, "ActiveView", None)
    else:
        walls, view = _paredes_vista_ativa(doc, motores)
    max_esp = float(parametros.get("max_esp_cm", 6.0))
    tol_dist = float(parametros.get("tol_dist_cm", 3.0))
    opcoes = {
        "somente_com_aberturas": bool(parametros.get("somente_com_aberturas", False)),
        "unir_novos": bool(parametros.get("unir_novos", True)),
        "corrigir_ordem": bool(parametros.get("corrigir_ordem", True)),
        "cortar_vazios": bool(parametros.get("cortar_vazios", True)),
    }
    pares, elems_por_id = corte.inspecionar_pares_revit(
        doc, walls, max_esp_cm=max_esp, tol_dist_cm=tol_dist
    )
    plano = corte.planejar_cortes_revestimento(pares, opcoes)
    itens = []
    for item in (plano.get("itens") or []):
        itens.append({
            "id": item.get("finish_id"),
            "descricao": u"{0} x {1}".format(_texto(item.get("host_nome")), _texto(item.get("finish_nome"))),
            "antes": {
                "host_id": item.get("host_id"),
                "qtd_aberturas": int(item.get("qtd_aberturas") or 0),
                "vazios_pendentes": list(item.get("vazios_pendentes") or []),
            },
            "depois": {"acoes": list(item.get("acoes") or [])},
        })
    estado = {
        "view_id": _eid_int(getattr(view, "Id", None)),
        "max_esp_cm": max_esp,
        "tol_dist_cm": tol_dist,
        "opcoes": opcoes,
        "pares": sorted(
            [
                [p.get("host_id"), p.get("finish_id"), bool(p.get("ja_unido")),
                 bool(p.get("ordem_invertida")), list(p.get("vazios_pendentes") or [])]
                for p in (pares or [])
            ]
        ),
    }

    def executar(doc_exec):
        res = corte.aplicar_plano_cortes(doc_exec, plano, elems_por_id) or {}
        erros = [_texto(e) for e in (res.get("erros") or [])]
        return {
            "aplicados": int(res.get("unidos") or 0) + int(res.get("invertidos") or 0) + int(res.get("vazios_cortados") or 0),
            "unidos": int(res.get("unidos") or 0),
            "invertidos": int(res.get("invertidos") or 0),
            "vazios_cortados": int(res.get("vazios_cortados") or 0),
            "erros": erros,
        }

    return {
        "resumo": dict(plano.get("resumo") or {}, total_pares=len(pares or [])),
        "itens": itens,
        "estado": estado,
        "executar": executar,
    }


def _obter_elemento(doc, tipo_id, motores):
    obter = motores.get("obter_elemento") if isinstance(motores, dict) else None
    if obter is not None:
        return obter(doc, tipo_id)
    db = _motor(motores, "db")
    if db is None:
        try:
            from Autodesk.Revit import DB as db
        except Exception:
            db = None
    if db is not None and hasattr(db, "ElementId"):
        try:
            from System import Int64
            return doc.GetElement(db.ElementId(Int64(int(tipo_id))))
        except Exception:
            try:
                from System import Int32
                return doc.GetElement(db.ElementId(Int32(int(tipo_id))))
            except Exception:
                pass
    return doc.GetElement(int(tipo_id))


def _preco_base_local(sinapi, codigo, unidade):
    """Preco na base SINAPI local ativa (preferencias), se houver. Somente leitura."""
    try:
        import os
        prefs = sinapi.preferencias() or {}
        nome_base = prefs.get("base")
        if not nome_base:
            return None
        caminho = os.path.join(sinapi.pasta_local(), nome_base)
        base = sinapi.ler_base(caminho)
        preco = sinapi.preco_vinculado(base, codigo, unidade or u"m2")
        if not preco:
            return None
        valor = preco.get("preco_unitario")
        return {
            "preco_unitario": _texto(valor) if valor is not None else None,
            "uf": _texto(preco.get("uf")),
            "competencia": _texto(preco.get("competencia")),
            "regime": _texto(preco.get("regime")),
        }
    except Exception:
        return None


def _planejar_vinculo(doc, parametros, motores):
    sinapi = _motor(motores, "sinapi", "_sinapi")
    if sinapi is None:
        raise ValueError(u"Modulo _sinapi indisponivel.")
    tipo_id = parametros.get("tipo_id")
    if tipo_id is None:
        raise ValueError(u"Campo 'tipo_id' obrigatorio.")
    categoria = _texto(parametros.get("categoria")).strip()
    if not categoria:
        raise ValueError(u"Campo 'categoria' obrigatorio.")
    codigo = _texto(parametros.get("codigo")).strip()
    unidade = _texto(parametros.get("unidade") or u"m2")
    tipo = _obter_elemento(doc, tipo_id, motores)
    if tipo is None:
        raise ValueError(u"Tipo {0} nao encontrado no documento.".format(tipo_id))
    codigos_antes = sinapi.codigos(tipo) or {}
    antes = codigos_antes.get(categoria)
    preco = _preco_base_local(sinapi, codigo, unidade) if codigo else None
    nome_tipo = _texto(getattr(tipo, "Name", u"") or u"")
    estado = {
        "tipo_id": int(tipo_id),
        "categoria": categoria,
        "antes": antes,
        "depois": codigo or None,
        "codigos": dict((k, codigos_antes[k]) for k in sorted(codigos_antes.keys())),
    }

    def executar(doc_exec):
        tipo_exec = _obter_elemento(doc_exec, tipo_id, motores)
        sinapi.vincular(doc_exec, tipo_exec, categoria, codigo)
        depois = (sinapi.codigos(tipo_exec) or {}).get(categoria)
        return {
            "aplicados": 1,
            "erros": [],
            "tipo_id": int(tipo_id),
            "categoria": categoria,
            "codigo_antes": antes,
            "codigo_depois": depois,
        }

    return {
        "resumo": {"total": 1, "tipo": nome_tipo, "preco": preco},
        "itens": [{
            "id": int(tipo_id),
            "descricao": nome_tipo,
            "antes": {"categoria": categoria, "codigo": antes},
            "depois": {"categoria": categoria, "codigo": codigo or None, "preco": preco},
        }],
        "estado": estado,
        "executar": executar,
    }


def _planejar_resetar(doc, parametros, motores):
    audit = _motor(motores, "auditoria", "_audit_viz")
    if audit is None:
        raise ValueError(u"Modulo _audit_viz indisponivel.")
    view = getattr(doc, "ActiveView", None)
    if view is None:
        raise ValueError(u"Nenhuma vista ativa no documento.")
    listar = getattr(audit, "elementos_com_override_vista", None)
    if listar is not None:
        ids = [int(i) for i in (listar(doc, view) or [])]
    else:
        ids = []
    itens = [{
        "id": eid,
        "descricao": u"Elemento com override grafico na vista {0}".format(_texto(getattr(view, "Name", u""))),
        "antes": u"override ativo",
        "depois": u"override limpo",
    } for eid in ids]
    estado = {"view_id": _eid_int(getattr(view, "Id", None)), "ids_com_override": sorted(ids)}

    def executar(doc_exec):
        view_exec = getattr(doc_exec, "ActiveView", None)
        qtd = audit._resetar_overrides_vista(doc_exec, view_exec)
        return {
            "aplicados": len(ids),
            "elementos_processados": int(qtd or 0),
            "erros": [],
            "view": _texto(getattr(view_exec, "Name", u"")),
        }

    return {
        "resumo": {"total": len(ids), "view": _texto(getattr(view, "Name", u""))},
        "itens": itens,
        "estado": estado,
        "executar": executar,
    }


def _planejar_criar_material(doc, parametros, motores):
    mat = _motor(motores, "materiais", "_materiais_gen")
    if mat is None:
        raise ValueError(u"Modulo _materiais_gen indisponivel.")
    nome = _texto(parametros.get("nome_material")).strip()
    if not nome:
        raise ValueError(u"Campo 'nome_material' obrigatorio.")
    existente = None
    procurar = getattr(mat, "_procurar_material_por_nome", None)
    if procurar is not None:
        try:
            existente = procurar(doc, nome)
        except Exception:
            existente = None
    if existente is None:
        for item in (mat.listar_materiais_com_receita(doc) or []):
            nome_item = item[0] if isinstance(item, (list, tuple)) else (item or {}).get("nome")
            if _texto(nome_item) == nome:
                existente = item[1] if isinstance(item, (list, tuple)) and len(item) > 1 else item
                break
    existente_id = _eid_int(existente)
    executor = motores.get("executar_criar_material") if isinstance(motores, dict) else None
    if executor is None:
        raise ValueError(u"Executor de criar_material indisponivel.")
    estado = {
        "nome_material": nome,
        "existente_id": existente_id,
        "parametros": dict((k, parametros[k]) for k in sorted(parametros.keys())),
    }

    def executar(doc_exec):
        res = executor(doc_exec, dict(parametros)) or {}
        if not res.get("ok"):
            return {"aplicados": 0, "erros": [_texto(res.get("error") or u"Falha ao criar material.")]}
        return {
            "aplicados": 1,
            "erros": [],
            "material": res.get("material"),
            "arquivos": res.get("arquivos"),
            "atualizou_existente": existente_id is not None,
        }

    return {
        "resumo": {
            "total": 1,
            "nome_material": nome,
            "atualiza_existente": existente_id is not None,
        },
        "itens": [{
            "id": existente_id,
            "descricao": nome,
            "antes": u"material existente (sera atualizado)" if existente_id is not None else u"material inexistente",
            "depois": u"material PBR + hachura .pat criado/atualizado",
        }],
        "estado": estado,
        "executar": executar,
    }


_PLANEJADORES = {
    ACAO_LIMPEZA: _planejar_limpeza,
    ACAO_CORTES: _planejar_cortes,
    ACAO_VINCULO: _planejar_vinculo,
    ACAO_RESETAR: _planejar_resetar,
    ACAO_CRIAR_MATERIAL: _planejar_criar_material,
}


def _planejar(doc, acao, parametros, motores):
    planejador = _PLANEJADORES.get(acao)
    if planejador is None:
        raise ValueError(u"Acao desconhecida: {0}. Consulte o catalogo de acoes.".format(_texto(acao)))
    return planejador(doc, parametros, motores)


# =============================================================================
# API PUBLICA: PREVIA / EXECUTAR
# =============================================================================

def criar_previa(doc, acao, parametros=None, motores=None, agora=None, ttl_segundos=TTL_PADRAO_SEGUNDOS):
    """Planeja a acao sem alterar o modelo e registra o token de confirmacao."""
    if doc is None:
        return _erro(u"Nenhum documento ativo no Revit.", "sem_documento")
    parametros = parametros if isinstance(parametros, dict) else {}
    try:
        plano = _planejar(doc, _texto(acao), parametros, motores)
    except Exception as exc:
        return _erro(exc, "previa_recusada")
    instante = float(agora if agora is not None else time.time())
    previa_id = uuid.uuid4().hex
    hash_estado = _hash_estado(plano["estado"])
    _PREVIAS[previa_id] = {
        "acao": _texto(acao),
        "parametros": dict(parametros),
        "documento": _chave_documento(doc),
        "hash_estado": hash_estado,
        "expira_em_epoch": instante + float(ttl_segundos),
        "usada": False,
    }
    # Limpeza oportunista de previas expiradas.
    for chave in list(_PREVIAS.keys()):
        if _PREVIAS[chave]["expira_em_epoch"] < instante and chave != previa_id:
            del _PREVIAS[chave]
    return {
        "ok": True,
        "previa_id": previa_id,
        "acao": _texto(acao),
        "documento": _chave_documento(doc)[0],
        "expira_em_segundos": int(ttl_segundos),
        "resumo": plano["resumo"],
        "itens": plano["itens"],
        "bloqueados": plano.get("bloqueados") or [],
        "hash_estado": hash_estado,
        "instrucao": u"Mostre a previa ao usuario e, com a aprovacao dele, execute com autobim_acao_executar(previa_id).",
    }


def executar_previa(doc, previa_id, confirmar=False, motores=None, agora=None):
    """Executa uma previa aprovada, revalidando token, documento e estado."""
    if doc is None:
        return _erro(u"Nenhum documento ativo no Revit.", "sem_documento")
    if not confirmar:
        return _erro(u"Confirmacao explicita obrigatoria (confirmar=true).", "confirmacao_ausente")
    registro = _PREVIAS.get(_texto(previa_id))
    if registro is None:
        return _erro(u"Previa nao encontrada. Gere uma nova previa e peca aprovacao.", "previa_inexistente")
    if registro["usada"]:
        return _erro(u"Previa ja executada (uso unico). Gere uma nova previa.", "previa_reusada")
    instante = float(agora if agora is not None else time.time())
    if instante > registro["expira_em_epoch"]:
        del _PREVIAS[_texto(previa_id)]
        return _erro(u"Previa expirada. Gere uma nova previa e peca aprovacao.", "previa_expirada")
    if _chave_documento(doc) != registro["documento"]:
        return _erro(u"Documento ativo difere do documento da previa.", "documento_divergente")
    try:
        plano = _planejar(doc, registro["acao"], dict(registro["parametros"]), motores)
    except Exception as exc:
        return _erro(exc, "replanejamento_falhou")
    if _hash_estado(plano["estado"]) != registro["hash_estado"]:
        return _erro(
            u"O modelo mudou desde a previa. Gere uma nova previa e peca aprovacao.",
            "estado_divergente",
        )
    registro["usada"] = True
    try:
        relatorio = plano["executar"](doc) or {}
    except Exception as exc:
        return _erro(exc, "execucao_falhou")
    relatorio = dict(relatorio)
    relatorio["ok"] = not relatorio.get("erros")
    relatorio["acao"] = registro["acao"]
    relatorio["previa_id"] = _texto(previa_id)
    relatorio["documento"] = _chave_documento(doc)[0]
    return relatorio

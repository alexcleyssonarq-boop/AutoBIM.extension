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
import os
import time
import uuid

try:
    unicode
except NameError:
    unicode = str

try:
    from Autodesk.Revit.DB import BuiltInParameter, Element
except Exception:
    BuiltInParameter = None
    Element = None

TTL_PADRAO_SEGUNDOS = 300

ACAO_LIMPEZA = "limpeza_diagnostico"
ACAO_CORTES = "cortes_revestimento"
ACAO_VINCULO = "vinculo_sinapi"
ACAO_RESETAR = "resetar_graficos"
ACAO_CRIAR_MATERIAL = "criar_material"
ACAO_BIBLIOTECA_CARREGAR = "biblioteca_carregar"
ACAO_AFASTAR_BOLHAS = "afastar_bolhas"
ACAO_CLONAR = "clonar_acabamentos"
ACAO_CORRECAO = "correcao_memorial"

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
    {
        "id": ACAO_BIBLIOTECA_CARREGAR,
        "descricao": u"Carrega uma familia .rfa no documento, sobrescrevendo valores da homonima (declarado na previa) e ativando os simbolos.",
        "parametros": ["caminho_rfa"],
    },
    {
        "id": ACAO_AFASTAR_BOLHAS,
        "descricao": u"Aplica ou realinha desvios (elbows) nas bolhas de nivel de um corte/elevacao (view_id opcional; sem ele, a vista ativa).",
        "parametros": ["view_id", "dist_min_mm", "recuo_mm", "lado_bolha", "modo_reset"],
    },
    {
        "id": ACAO_CLONAR,
        "descricao": u"Clona acabamentos (piso, forro, revestimento, rodape) de um ambiente, preset ou receita para ambientes de destino.",
        "parametros": ["origem_room_id", "preset_nome", "receita", "destinos_room_ids", "categorias", "politica", "modo_portas"],
    },
    {
        "id": ACAO_CORRECAO,
        "descricao": u"Correcao guiada da conferencia de memorial: cria acabamento ausente ou troca o tipo de piso/forro divergente em um ambiente.",
        "parametros": ["room_id", "categoria", "tipo_nome", "medida", "previsto", "divergente"],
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


def _nome_elemento(el):
    """Nome do elemento sem depender de el.Name.

    Em alguns tipos (ex.: WallType) o acesso a .Name levanta
    AttributeError no IronPython, e getattr(el, "Name", u"") mascara a
    falha devolvendo "". Tenta, nesta ordem: Element.Name.__get__,
    el.Name e os parametros ALL_MODEL_TYPE_NAME/SYMBOL_NAME_PARAM.
    """
    if el is None:
        return u""
    if Element is not None:
        try:
            val = Element.Name.__get__(el)
            if val:
                return unicode(val)
        except Exception:
            pass
    try:
        val = getattr(el, "Name", None)
        if val:
            return unicode(val)
    except Exception:
        pass
    if BuiltInParameter is not None:
        for bip in (BuiltInParameter.ALL_MODEL_TYPE_NAME,
                    BuiltInParameter.SYMBOL_NAME_PARAM):
            try:
                p = el.get_Parameter(bip)
                if p and p.HasValue and p.AsString():
                    return unicode(p.AsString())
            except Exception:
                pass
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
    diagnostico = getattr(mensagem, "diagnostico", None)
    if isinstance(diagnostico, dict) and diagnostico:
        res["diagnostico"] = diagnostico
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
    nome_tipo = _nome_elemento(tipo)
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
        "descricao": u"Elemento com override grafico na vista {0}".format(_nome_elemento(view)),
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
            "view": _nome_elemento(view_exec),
        }

    return {
        "resumo": {"total": len(ids), "view": _nome_elemento(view)},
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


def _sha256_arquivo(caminho):
    digest = hashlib.sha256()
    with open(caminho, "rb") as fh:
        while True:
            bloco = fh.read(65536)
            if not bloco:
                break
            digest.update(bloco)
    return digest.hexdigest()


def _planejar_biblioteca_carregar(doc, parametros, motores):
    bib = _motor(motores, "biblioteca", "_biblioteca_autobim")
    if bib is None:
        raise ValueError(u"Modulo _biblioteca_autobim indisponivel.")
    caminho = _texto(parametros.get("caminho_rfa")).strip()
    if not caminho or not caminho.lower().endswith(".rfa"):
        raise ValueError(u"Informe um 'caminho_rfa' valido terminando em .rfa.")
    if not os.path.isfile(caminho):
        raise ValueError(u"Arquivo .rfa nao encontrado: " + caminho)
    caminho_abs = os.path.abspath(caminho)
    nome_presumido = os.path.splitext(os.path.basename(caminho_abs))[0]
    stat = os.stat(caminho_abs)
    sha256 = _sha256_arquivo(caminho_abs)

    metadados = dict(bib.inferir_metadados_rfa(caminho_abs) or {})
    item_catalogo = None
    procurar_item = getattr(bib, "item_catalogo_por_caminho", None)
    if procurar_item is not None:
        item_catalogo = procurar_item(caminho_abs)
    if isinstance(item_catalogo, dict):
        for chave in ("titulo", "origem", "categoria", "tipo_produto"):
            if item_catalogo.get(chave):
                metadados[chave] = _texto(item_catalogo.get(chave))
    no_catalogo = isinstance(item_catalogo, dict)

    homonima = bib.familia_por_nome(doc, nome_presumido)
    sobrescreve = homonima is not None
    tipos_existentes = list((homonima or {}).get("tipos") or [])
    estado = {
        "caminho_rfa": os.path.normcase(caminho_abs),
        "sha256": sha256,
        "tamanho_bytes": int(stat.st_size),
        "homonima": None if homonima is None else {
            "id": homonima.get("id"),
            "nome": _texto(homonima.get("nome")),
            "tipos": sorted(
                [[t.get("id"), _texto(t.get("nome")), bool(t.get("ativo"))]
                 for t in tipos_existentes],
                key=lambda t: t[1].lower(),
            ),
        },
        "no_catalogo": no_catalogo,
    }

    def executar(doc_exec):
        res = bib.carregar_familia_no_documento(doc_exec, caminho_abs) or {}
        carregada = bool(res.get("carregada"))
        return {
            "aplicados": 1 if carregada else 0,
            "erros": [] if carregada else [u"Familia nao carregada."],
            "caminho_rfa": caminho_abs,
            "familia": res.get("familia"),
            "tipos_ativados": int(res.get("tipos_ativados") or 0),
            "sobrescreveu_valores": bool(res.get("sobrescreveu_valores")),
            "recarregada": bool(res.get("recarregada")),
            "ja_presente": bool(res.get("ja_presente", sobrescreve)),
            "sem_alteracao": bool(res.get("sem_alteracao")),
            "on_family_found": bool(res.get("on_family_found")),
            "diagnostico": res.get("diagnostico"),
            "no_catalogo": bool(res.get("no_catalogo", no_catalogo)),
            "marcou_uso_catalogo": bool(res.get("marcou_uso_catalogo")),
        }

    return {
        "resumo": {
            "total": 1,
            "familia": nome_presumido,
            "caminho_rfa": caminho_abs,
            "tamanho_bytes": int(stat.st_size),
            "homonima_existente": sobrescreve,
            "sobrescreve_valores": sobrescreve,
            "no_catalogo": no_catalogo,
            "metadados": dict(
                (k, _texto(metadados.get(k)))
                for k in ("titulo", "origem", "categoria", "tipo_produto")
            ),
            "avisos": (
                [u"Ja existe familia homonima no documento: se o .rfa "
                 u"estiver alterado, os valores dos parametros serao "
                 u"sobrescritos pelos do .rfa; se estiver inalterado, "
                 u"o Revit mantem a familia como esta."]
                if sobrescreve else []
            ) + [u"Os tipos que entram so sao conhecidos apos carregar o .rfa."],
        },
        "itens": [{
            "id": (homonima or {}).get("id"),
            "descricao": nome_presumido,
            "antes": {
                "homonima": homonima,
                "tipos_existentes": tipos_existentes,
            },
            "depois": {
                "familia_carregada": nome_presumido,
                "tipos_que_entram": u"desconhecidos ate carregar o .rfa",
                "sobrescreve_valores": sobrescreve,
                "ativa_simbolos": True,
                "marca_uso_catalogo": no_catalogo,
            },
        }],
        "estado": estado,
        "executar": executar,
    }


def _transacao(doc, motores, nome):
    db = _motor(motores, "db")
    if db is None:
        try:
            from Autodesk.Revit import DB as db
        except Exception:
            db = None
    if db is not None and hasattr(db, "Transaction"):
        return db.Transaction(doc, nome)
    return None


def _resolver_vista_bolhas(doc, parametros, motores):
    """Vista alvo das bolhas: view_id explicito ou a vista ativa.

    Com view_id, nao depende da vista que o usuario esta vendo:
    valida existencia e que e corte/elevacao (ViewSection), com
    erro legivel. Sem view_id, comportamento anterior (vista ativa;
    a validacao de ViewSection fica no planejador do motor).
    """
    view_id = parametros.get("view_id")
    if view_id is None:
        view = getattr(doc, "ActiveView", None)
        if view is None:
            raise ValueError(u"Nenhuma vista ativa no documento.")
        return view
    try:
        view_id_int = int(view_id)
    except Exception:
        raise ValueError(
            u"Parametro 'view_id' invalido: {0!r}. Informe o ID "
            u"numerico de um corte/elevacao.".format(view_id))
    view = _obter_elemento(doc, view_id_int, motores)
    if view is None:
        raise ValueError(
            u"Vista {0} nao encontrada no documento.".format(view_id_int))
    db = _motor(motores, "db")
    view_section = getattr(db, "ViewSection", None) if db is not None else None
    if view_section is None:
        try:
            from Autodesk.Revit.DB import ViewSection as view_section
        except Exception:
            view_section = None
    if view_section is not None and not isinstance(view, view_section):
        raise ValueError(
            u"Vista {0} ({1}) nao e corte/elevacao; informe o "
            u"view_id de um corte ou elevacao.".format(
                view_id_int, _nome_elemento(view) or u"sem nome"))
    return view


def _planejar_afastar_bolhas(doc, parametros, motores):
    prod = _motor(motores, "produtividade", "_produtividade_v110")
    if prod is None:
        raise ValueError(u"Modulo _produtividade_v110 indisponivel.")
    view = _resolver_vista_bolhas(doc, parametros, motores)
    view_id = _eid_int(getattr(view, "Id", None))
    plano = prod.planejar_afastador_bolhas(
        doc,
        view,
        dist_min_mm=float(parametros.get("dist_min_mm", 7.5)),
        recuo_mm=float(parametros.get("recuo_mm", 10.0)),
        lado_bolha=int(parametros.get("lado_bolha", 0)),
        modo_reset=bool(parametros.get("modo_reset", False)),
    ) or {}
    itens = []
    for item in (plano.get("itens") or []):
        itens.append({
            "id": item.get("nivel_id"),
            "descricao": _texto(item.get("nivel")),
            "antes": {
                "elevacao_m": item.get("elevacao_m"),
                "lado": _texto(item.get("lado")),
                "leader_existe": bool(item.get("leader_existe")),
            },
            "depois": {
                "acao": _texto(item.get("acao")),
                "deslocamento_mm_papel": item.get("deslocamento_mm_papel"),
            },
        })

    def executar(doc_exec):
        # Mesma vista da previa (view_id explicito ou a ativa de
        # entao), mesmo se o usuario trocou de vista no meio tempo.
        view_exec = view
        tx = _transacao(doc_exec, motores, u"AutoBIM MCP - Afastar Bolhas de Nivel")
        try:
            if tx is not None:
                tx.Start()
            res = prod.aplicar_plano_bolhas(doc_exec, view_exec, plano) or {}
            if tx is not None:
                tx.Commit()
        except Exception:
            if tx is not None:
                try:
                    tx.RollBack()
                except Exception:
                    pass
            raise
        return {
            "aplicados": int(res.get("aplicados") or 0),
            "erros": [_texto(e) for e in (res.get("erros") or [])],
            "view": _nome_elemento(view_exec),
            "view_id": view_id,
            "modo_reset": bool((plano.get("resumo") or {}).get("modo_reset")),
            "itens": list(res.get("itens") or []),
        }

    resumo = dict(plano.get("resumo") or {})
    resumo.setdefault("view", _nome_elemento(view))
    resumo["view_id"] = view_id
    estado = dict(plano.get("estado") or {})
    estado.setdefault("view_id", view_id)
    return {
        "resumo": resumo,
        "itens": itens,
        "estado": estado,
        "executar": executar,
    }


def _planejar_clonar(doc, parametros, motores):
    clonar = _motor(motores, "clonar", "_clonar_acabamentos")
    receita_mod = _motor(motores, "receita", "_receita_ambiente")
    presets = _motor(motores, "presets", "_presets_acabamentos")
    if clonar is None or receita_mod is None:
        raise ValueError(u"Modulos de Clonar Acabamentos indisponiveis.")

    origem_id = parametros.get("origem_room_id")
    preset_nome = _texto(parametros.get("preset_nome")).strip()
    receita_inline = parametros.get("receita")
    fontes = [bool(origem_id is not None), bool(preset_nome),
              isinstance(receita_inline, dict)]
    if sum(fontes) != 1:
        raise ValueError(
            u"Informe exatamente uma fonte: 'origem_room_id', 'preset_nome' ou 'receita'.")

    destinos_ids = parametros.get("destinos_room_ids")
    if not isinstance(destinos_ids, (list, tuple)) or not destinos_ids:
        raise ValueError(u"Campo 'destinos_room_ids' obrigatorio (lista de IDs).")
    destinos_unicos = []
    for destino in destinos_ids:
        destino_int = int(destino)
        if destino_int not in destinos_unicos:
            destinos_unicos.append(destino_int)
    destinos_ids = destinos_unicos
    if origem_id is not None and int(origem_id) in destinos_ids:
        raise ValueError(u"O ambiente de origem nao pode ser tambem destino.")

    categorias_todas = list(getattr(receita_mod, "CATEGORIAS",
                                   ("piso", "forro", "revestimento", "rodape")))
    categorias = parametros.get("categorias")
    if categorias is None:
        categorias = list(categorias_todas)
    categorias = [_texto(c).strip() for c in categorias]
    invalidas = [c for c in categorias if c not in categorias_todas]
    if invalidas or not categorias:
        raise ValueError(u"Categorias invalidas: {0}. Use {1}.".format(
            u", ".join(invalidas), u", ".join(categorias_todas)))
    politica = _texto(parametros.get("politica") or u"preservar").strip().lower()
    if politica not in (u"preservar", u"substituir"):
        raise ValueError(u"Politica invalida: use 'preservar' ou 'substituir'.")

    cache = clonar.construir_cache_documento(doc)
    fonte = {}
    if origem_id is not None:
        room_origem = _obter_elemento(doc, int(origem_id), motores)
        if room_origem is None:
            raise ValueError(u"Ambiente de origem {0} nao encontrado.".format(origem_id))
        insp_origem = clonar.inspecionar_ambiente_revit(doc, room_origem, cache=cache)
        receita = clonar.receita_de_inspecao(insp_origem)
        fonte = {"tipo": "origem_room_id", "origem_room_id": int(origem_id),
                 "nome": _texto(insp_origem.get("nome"))}
    elif preset_nome:
        if presets is None:
            raise ValueError(u"Modulo _presets_acabamentos indisponivel.")
        receita = presets.carregar_preset(preset_nome)
        fonte = {"tipo": "preset_nome", "preset_nome": preset_nome}
    else:
        receita = receita_inline
        fonte = {"tipo": "receita_inline"}
    receita = receita_mod.normalizar_receita(receita)

    modo_portas = _texto(
        parametros.get("modo_portas") or receita["piso"].get("modo_portas") or u"sem"
    ).strip().lower()
    modos_validos = list(getattr(receita_mod, "MODOS_PORTAS",
                                 ("sem", "soleira", "continuo")))
    if modo_portas not in modos_validos:
        raise ValueError(u"Modo de portas invalido: use {0}.".format(
            u", ".join(modos_validos)))
    receita["piso"]["modo_portas"] = modo_portas
    if not any(receita[cat].get("ativo") for cat in categorias):
        raise ValueError(u"A receita nao tem acabamento ativo nas categorias escolhidas.")

    rooms_por_id = {}
    inspecoes = []
    for destino_id in destinos_ids:
        room = _obter_elemento(doc, destino_id, motores)
        if room is None:
            raise ValueError(u"Ambiente de destino {0} nao encontrado.".format(destino_id))
        rooms_por_id[destino_id] = room
        inspecoes.append(clonar.inspecionar_ambiente_revit(doc, room, cache=cache))

    tipos_disp = clonar.tipos_disponiveis_para_planejador(doc, receita) or {}
    plano = receita_mod.planejar_aplicacao_receita(
        receita, categorias, inspecoes,
        politica=politica, tipos_disponiveis=tipos_disp,
    ) or {}

    avisos = [_texto(a) for a in (plano.get("avisos") or [])]
    resumo_plano = dict(plano.get("resumo") or {})
    if int(resumo_plano.get("substituir") or 0) > 0:
        avisos.append(
            u"Substituir deleta o acabamento existente (Delete simples, sem a "
            u"protecao anti-cascata da limpeza do diagnostico).")
    for cat in ("piso", "forro"):
        if cat in categorias and receita[cat].get("ativo") and not tipos_disp.get(cat):
            avisos.append(
                u"Criacao de {0} bloqueada nesta versao do Revit ou tipo "
                u"ausente no projeto (no Revit 2021 piso/forro nao sao "
                u"criaveis pela API usada).".format(cat))

    insp_por_id = dict((i.get("room_id"), i) for i in inspecoes)
    itens = []
    for item in (plano.get("itens") or []):
        insp = insp_por_id.get(item.get("room_id")) or {}
        existentes = insp.get("existentes") or {}
        for cat in categorias_todas:
            ac = (item.get("acoes") or {}).get(cat) or {}
            ex = existentes.get(cat) or {}
            itens.append({
                "id": item.get("room_id"),
                "descricao": _texto(item.get("nome")),
                "categoria": cat,
                "acao": _texto(ac.get("acao")),
                "motivo": _texto(ac.get("motivo")),
                "antes": {
                    "tipo_nome": _texto(ex.get("tipo_nome")),
                    "existentes_ids": list(ex.get("element_ids") or []),
                    "compartilhado": bool(ex.get("compartilhado")),
                },
                "depois": {
                    "tipo_nome": _texto(receita[cat].get("tipo_nome")),
                    "resumo": _texto(receita_mod.resumir_receita_categoria(receita, cat)),
                },
            })

    estado = {
        "fonte": fonte,
        "receita": receita,
        "categorias": sorted(categorias),
        "politica": politica,
        "modo_portas": modo_portas,
        "destinos": [
            {
                "room_id": insp.get("room_id"),
                "nome": _texto(insp.get("nome")),
                "area_m2": round(float(insp.get("area_m2") or 0.0), 6),
                "valido": bool(insp.get("valido")),
                "existentes": dict(
                    (cat, {
                        "existe": bool(((insp.get("existentes") or {}).get(cat) or {}).get("existe")),
                        "element_ids": sorted(
                            int(i) for i in
                            (((insp.get("existentes") or {}).get(cat) or {}).get("element_ids") or [])),
                        "tipo_nome": _texto(
                            ((insp.get("existentes") or {}).get(cat) or {}).get("tipo_nome")),
                        "compartilhado": bool(
                            ((insp.get("existentes") or {}).get(cat) or {}).get("compartilhado")),
                    })
                    for cat in categorias_todas
                ),
            }
            for insp in inspecoes
        ],
        "tipos_disponiveis": dict(
            (cat, sorted(_texto(t) for t in (tipos_disp.get(cat) or [])))
            for cat in categorias_todas
        ),
    }

    def executar(doc_exec):
        res = clonar.aplicar_plano_clonagem(
            doc_exec, receita, plano, rooms_por_id,
            opcoes={"modo_portas": modo_portas},
        ) or {}
        criados = dict(res.get("criados") or {})
        substituidos = dict(res.get("substituidos") or {})
        return {
            "aplicados": sum(int(v or 0) for v in criados.values())
                         + sum(int(v or 0) for v in substituidos.values()),
            "erros": [_texto(e) for e in (res.get("erros") or [])],
            "ambientes_ok": int(res.get("ambientes_ok") or 0),
            "ambientes_erro": int(res.get("ambientes_erro") or 0),
            "criados": criados,
            "substituidos": substituidos,
        }

    resumo = dict(resumo_plano)
    resumo.update({
        "total": len(itens),
        "destinos": len(destinos_ids),
        "categorias": categorias,
        "politica": politica,
        "modo_portas": modo_portas,
        "fonte": fonte,
        "avisos": avisos,
    })
    return {
        "resumo": resumo,
        "itens": itens,
        "estado": estado,
        "executar": executar,
    }


def _planejar_correcao_memorial(doc, parametros, motores):
    correcao = _motor(motores, "correcao", "_correcao_memorial")
    conferencia = _motor(motores, "conferencia", "_conferencia_memorial")
    clonar = _motor(motores, "clonar", "_clonar_acabamentos")
    receita_mod = _motor(motores, "receita", "_receita_ambiente")
    if correcao is None or clonar is None or receita_mod is None:
        raise ValueError(u"Modulos de correcao do memorial indisponiveis.")

    room_id = parametros.get("room_id")
    if room_id is None:
        raise ValueError(u"Campo 'room_id' obrigatorio (ID do ambiente).")
    try:
        room_id = int(room_id)
    except (TypeError, ValueError):
        raise ValueError(u"Campo 'room_id' deve ser um ID numerico.")
    categorias = list(getattr(receita_mod, "CATEGORIAS",
                              ("piso", "forro", "revestimento", "rodape")))
    categoria = _texto(parametros.get("categoria")).strip().lower()
    if categoria not in categorias:
        raise ValueError(u"Categoria invalida: use {0}.".format(u", ".join(categorias)))
    tipo_nome = _texto(parametros.get("tipo_nome")).strip()
    if not tipo_nome:
        raise ValueError(u"Campo 'tipo_nome' obrigatorio (tipo escolhido para a correcao).")
    medida = parametros.get("medida")
    previsto_param = parametros.get("previsto")
    if previsto_param is not None and not isinstance(previsto_param, dict):
        raise ValueError(u"Campo 'previsto' deve ser um objeto com a especificacao da categoria.")
    if isinstance(previsto_param, dict) and isinstance(previsto_param.get(categoria), dict):
        previsto = dict(previsto_param[categoria])
    elif isinstance(previsto_param, dict):
        previsto = dict(previsto_param)
    else:
        previsto = {"tipo_nome": tipo_nome}
    divergente_param = parametros.get("divergente")
    if divergente_param is not None and not isinstance(divergente_param, bool):
        raise ValueError(u"Campo 'divergente' deve ser true ou false.")

    room = _obter_elemento(doc, room_id, motores)
    if room is None:
        raise ValueError(u"Ambiente {0} nao encontrado.".format(room_id))
    cache = clonar.construir_cache_documento(doc)
    if conferencia is not None:
        inspecao = conferencia.inspecionar(doc, room, cache)
    else:
        inspecao = clonar.inspecionar_ambiente_revit(doc, room, cache=cache)

    receita_previsto = receita_mod.normalizar_receita({categoria: previsto})
    receita_previsto[categoria]["ativo"] = True
    divergencia = u""
    if divergente_param is not None:
        divergente = divergente_param
        divergencia = (u"Divergência de identificação (informada)"
                       if divergente else u"Sem divergência (informado)")
    elif previsto_param is not None and conferencia is not None:
        resultados = conferencia.comparar(receita_previsto, inspecao)
        divergencia = _texto(resultados[0].get("estado")) if resultados else u""
        divergente = divergencia == u"Divergência de identificação"
    else:
        divergente = False
        divergencia = u"Não informada (informe 'previsto' ou 'divergente' para troca de tipo)"

    plano = correcao.planejar_correcao(
        doc, room, categoria, inspecao, previsto, divergente,
        tipo_nome=tipo_nome, medida=medida, exigir_fase_vista=False,
        clonar=clonar)
    bloqueado = plano.get("acao") == "bloqueado"
    avisos = [_texto(a) for a in (plano.get("avisos") or [])]
    if medida is not None and plano.get("acao") == "substituir":
        avisos.append(u"Medida ignorada na troca de tipo.")
    if categoria in ("piso", "forro") and plano.get("acao") == "criar" and not plano.get("opcoes_tipos"):
        avisos.append(u"Criacao de {0} bloqueada nesta versao do Revit ou tipo ausente no projeto.".format(categoria))

    existentes_estado = []
    for eid in (plano.get("existentes_ids") or []):
        elemento = _obter_elemento(doc, int(eid), motores)
        grupo = getattr(elemento, "GroupId", None) if elemento is not None else None
        existentes_estado.append({
            "id": int(eid),
            "fixado": bool(getattr(elemento, "Pinned", False)) if elemento is not None else False,
            "agrupado": bool(grupo is not None and _eid_int(grupo) not in (None, -1)),
        })
    estado = {
        "room_id": room_id,
        "categoria": categoria,
        "tipo_nome": tipo_nome,
        "medida": plano.get("medida"),
        "previsto": receita_previsto[categoria],
        "divergente": bool(divergente),
        "acao": _texto(plano.get("acao")),
        "existentes": {
            "ids": sorted(int(i) for i in (plano.get("existentes_ids") or [])),
            "tipo_nome": _texto(plano.get("tipo_atual")),
            "compartilhado": bool(plano.get("compartilhado")),
            "elementos": existentes_estado,
        },
        "tipos_disponiveis": sorted(_texto(t) for t in (plano.get("opcoes_tipos") or [])),
    }
    item = {
        "id": room_id,
        "descricao": _texto(plano.get("nome")),
        "categoria": categoria,
        "acao": _texto(plano.get("acao")),
        "motivo": _texto(plano.get("motivo")),
        "divergencia": divergencia,
        "antes": {
            "tipo_nome": _texto(plano.get("tipo_atual")),
            "existentes_ids": list(plano.get("existentes_ids") or []),
            "compartilhado": bool(plano.get("compartilhado")),
            "fixado": bool(plano.get("fixado")),
            "agrupado": bool(plano.get("agrupado")),
        },
        "depois": {
            "tipo_nome": tipo_nome,
            "medida": plano.get("medida"),
            "medida_rotulo": _texto(plano.get("medida_rotulo")),
        },
    }

    def executar(doc_exec):
        if bloqueado:
            return {"aplicados": 0, "erros": [_texto(plano.get("motivo"))],
                    "categoria": categoria, "ids": []}
        res = correcao.executar_correcao(doc_exec, room, plano, clonar=clonar) or {}
        return {
            "aplicados": int(res.get("aplicados") or 0),
            "erros": [_texto(e) for e in (res.get("erros") or [])],
            "categoria": categoria,
            "acao_correcao": _texto(res.get("acao")),
            "elemento_id": res.get("elemento_id"),
            "ids": list(res.get("ids") or []),
            "criados": dict(res.get("criados") or {}),
            "tipo_nome": tipo_nome,
        }

    resumo = {
        "total": 1,
        "room_id": room_id,
        "ambiente": _texto(plano.get("nome")),
        "categoria": categoria,
        "acao": _texto(plano.get("acao")),
        "divergencia": divergencia,
        "tipo_nome": tipo_nome,
        "medida": plano.get("medida"),
        "avisos": avisos,
    }
    return {
        "resumo": resumo,
        "itens": [item],
        "bloqueados": [item] if bloqueado else [],
        "estado": estado,
        "executar": executar,
    }


_PLANEJADORES = {
    ACAO_LIMPEZA: _planejar_limpeza,
    ACAO_CORTES: _planejar_cortes,
    ACAO_VINCULO: _planejar_vinculo,
    ACAO_RESETAR: _planejar_resetar,
    ACAO_CRIAR_MATERIAL: _planejar_criar_material,
    ACAO_BIBLIOTECA_CARREGAR: _planejar_biblioteca_carregar,
    ACAO_AFASTAR_BOLHAS: _planejar_afastar_bolhas,
    ACAO_CLONAR: _planejar_clonar,
    ACAO_CORRECAO: _planejar_correcao_memorial,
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

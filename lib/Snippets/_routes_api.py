# -*- coding: utf-8 -*-
"""Rotas experimentais pyRevit Routes para expor diagnostico e motores do AutoBIM via HTTP/MCP.

Compativel com IronPython 2.7 (pyRevit/Revit 2021-2027) e CPython 3 (testes automatizados).
"""

import json
import os

try:
    unicode
except NameError:
    unicode = str

try:
    from Snippets import _biblioteca_autobim as _bib
except Exception:
    try:
        import _biblioteca_autobim as _bib
    except Exception:
        _bib = None

try:
    from Autodesk.Revit import DB as _REVIT_DB
except Exception:
    _REVIT_DB = None

API_NAME = "autobim"


def _ext_root_padrao():
    # lib/Snippets/_routes_api.py -> raiz da extensao
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _texto(valor):
    if valor is None:
        return u""
    try:
        if isinstance(valor, unicode):
            return valor
        if isinstance(valor, bytes):
            return valor.decode("utf-8", "replace")
        return unicode(valor)
    except Exception:
        try:
            return unicode(str(valor))
        except Exception:
            return u""


def _normalizar_busca(valor):
    return _texto(valor).strip().lower()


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


def _importar_snippet(nome_modulo):
    try:
        mod = __import__("Snippets." + nome_modulo, fromlist=[nome_modulo])
        return mod
    except Exception:
        try:
            return __import__(nome_modulo)
        except Exception:
            return None


def ler_versao_extensao(ext_root=None):
    """Le a versao declarada em version.json na raiz da extensao."""
    raiz = ext_root or _ext_root_padrao()
    caminho = os.path.join(raiz, "version.json")
    if not os.path.isfile(caminho):
        return u"0.0.0"
    try:
        with open(caminho, "r") as fh:
            dados = json.load(fh)
        versao = dados.get("version")
        if versao:
            return _texto(versao)
    except Exception:
        pass
    return u"0.0.0"


def _titulo_documento(doc):
    if doc is None:
        return None
    titulo = getattr(doc, "Title", None)
    if titulo is None:
        return None
    return _texto(titulo)


def _nome_vista(view):
    if view is None:
        return None
    # .Name pode levantar AttributeError em alguns tipos no IronPython;
    # getattr mascararia a falha. Tenta Element.Name.__get__ antes.
    if _REVIT_DB is not None:
        try:
            nome = _REVIT_DB.Element.Name.__get__(view)
            if nome:
                return _texto(nome)
        except Exception:
            pass
    try:
        nome = getattr(view, "Name", None)
    except Exception:
        nome = None
    if nome is None:
        return None
    return _texto(nome)


def obter_health(doc=None):
    """Retorna status do servidor Routes e do documento ativo no Revit."""
    return {
        "status": "ok",
        "plugin": "AutoBIM",
        "version": ler_versao_extensao(),
        "routes_namespace": API_NAME,
        "revit_connected": bool(doc is not None),
        "active_document": _titulo_documento(doc),
    }


def obter_catalogo_ferramentas():
    """Descreve os endpoints HTTP ativos e as capacidades dos motores AutoBIM."""
    return {
        "namespace": API_NAME,
        "version": ler_versao_extensao(),
        "endpoints": [
            {
                "method": "GET",
                "path": "/autobim/health",
                "description": u"Status da extensao AutoBIM e do documento ativo no Revit.",
            },
            {
                "method": "GET",
                "path": "/autobim/catalog",
                "description": u"Catalogo de rotas e motores expostos pelo AutoBIM.",
            },
            {
                "method": "GET",
                "path": "/autobim/biblioteca",
                "query_params": ["filtro", "origem"],
                "description": u"Lista familias cadastradas na Biblioteca AutoBIM com filtros opcionais.",
            },
            {
                "method": "GET",
                "path": "/autobim/model/summary",
                "description": u"Contagem resumida de elementos do modelo ativo (niveis, ambientes, paredes, esquadrias e vistas).",
            },
            {
                "method": "GET",
                "path": "/autobim/esquadrias/modelos",
                "description": u"Lista modelos parametricos de portas e janelas do Gerador de Esquadrias.",
            },
            {
                "method": "GET",
                "path": "/autobim/materiais/receitas",
                "description": u"Lista materiais AutoBIM com receita JSON salvos no documento ativo.",
            },
            {
                "method": "POST",
                "path": "/autobim/materiais/criar",
                "description": u"Recusa sem previa: use POST /autobim/acoes/previa com acao criar_material e execute com o token aprovado.",
            },
            {
                "method": "POST",
                "path": "/autobim/biblioteca/escanear",
                "description": u"Consulta somente leitura: reescaneia generated_families em memoria e retorna o resumo, sem gravar o catalogo nem alterar o modelo.",
            },
            {
                "method": "POST",
                "path": "/autobim/biblioteca/carregar",
                "description": u"Recusa sem previa: use POST /autobim/acoes/previa com acao biblioteca_carregar e execute com o token aprovado.",
            },
            {
                "method": "POST",
                "path": "/autobim/produtividade/afastar-bolhas",
                "description": u"Recusa sem previa: use POST /autobim/acoes/previa com acao afastar_bolhas e execute com o token aprovado.",
            },
            {
                "method": "POST",
                "path": "/autobim/auditoria/resetar-graficos",
                "description": u"Recusa sem previa: use POST /autobim/acoes/previa com acao resetar_graficos e execute com o token aprovado.",
            },
            {
                "method": "GET",
                "path": "/autobim/diagnostico",
                "description": u"Diagnostico somente leitura do modelo (CADs, ambientes vazios, vistas soltas, grupos vazios, familias pesadas e avisos repetidos).",
            },
            {
                "method": "GET",
                "path": "/autobim/acabamentos/ambientes",
                "query_params": ["limite"],
                "description": u"Inspeciona os acabamentos detectados (piso, forro, revestimento e rodape) dos ambientes.",
            },
            {
                "method": "GET",
                "path": "/autobim/rampas/calcular",
                "query_params": ["desnivel_cm", "inclinacao_pct", "largura_cm", "patamar_cm", "tracado", "giro", "regra", "reforma_excepcional"],
                "description": u"Verifica as dimensoes da rampa segundo a NBR 9050:2020 (Tabelas 4 e 5).",
            },
            {
                "method": "GET",
                "path": "/autobim/revestimentos/cortes-previa",
                "query_params": ["max_esp_cm", "tol_dist_cm"],
                "description": u"Previa de pares parede hospedeira x revestimento/gesso pendentes de uniao ou corte.",
            },
            {
                "method": "GET",
                "path": "/autobim/memorial/pdf",
                "query_params": ["caminho", "conferir"],
                "description": u"Consulta somente leitura: extrai receitas de memorial em PDF/TXT/MD e, com conferir=1, compara com os ambientes do modelo (divergencias para correcao_memorial).",
            },
            {
                "method": "POST",
                "path": "/autobim/acoes/previa",
                "description": u"Planeja uma acao de escrita sem alterar o modelo e devolve token de confirmacao de uso unico (TTL 5 min).",
            },
            {
                "method": "POST",
                "path": "/autobim/acoes/executar",
                "description": u"Executa uma previa aprovada pelo usuario, revalidando token, documento e estado do modelo.",
            },
        ],
        "acoes_seguras": _catalogo_acoes_seguras(),
        "capabilities": [
            {"id": "esquadrias", "status": "ativo", "description": u"Consulta de modelos de portas e janelas parametricas."},
            {"id": "materiais", "status": "ativo", "description": u"Consulta de receitas e criacao de materiais PBR e hachuras .pat."},
            {"id": "conversor_blocos", "status": "planejado", "description": u"Conversao de blocos 3D para familias .rfa."},
            {"id": "biblioteca", "status": "ativo", "description": u"Consulta e varredura (somente leitura) da Biblioteca AutoBIM; carregamento de familia via acao segura com previa."},
            {"id": "produtividade", "status": "ativo", "description": u"Automacoes de documentacao (afastador de bolhas de nivel)."},
            {"id": "auditoria", "status": "ativo", "description": u"Diagnostico do modelo e reset de overrides graficos da vista ativa."},
            {"id": "acabamentos", "status": "ativo", "description": u"Inspecao de receitas de acabamentos e previa de cortes de revestimento."},
            {"id": "rampas", "status": "ativo", "description": u"Calculadora e verificacao NBR 9050:2020 para rampas."},
            {"id": "memorial", "status": "ativo", "description": u"Extrator de memorial (texto, TXT/MD e PDF sem dependencia externa) e conferencia somente leitura com o modelo."},
            {"id": "acoes_seguras", "status": "ativo", "description": u"Acoes de escrita com previa, confirmacao explicita e revalidacao de estado (AutoBIM + IA)."},
        ],
    }


def obter_biblioteca(catalogo_path=None, filtro=None, origem=None):
    """Consulta o catalogo JSON da Biblioteca AutoBIM aplicando filtros opcionais."""
    if _bib is None:
        return {"total": 0, "itens": []}

    if catalogo_path is not None:
        dados = _bib.carregar_catalogo_json(catalogo_path)
    else:
        dados = _bib.carregar_catalogo_json()

    itens = list((dados or {}).get("itens") or [])
    origem_norm = _normalizar_busca(origem)
    filtro_norm = _normalizar_busca(filtro)

    filtrados = []
    for item in itens:
        if not isinstance(item, dict):
            continue
        item_origem = _normalizar_busca(item.get("origem"))
        if origem_norm and origem_norm not in item_origem:
            continue
        if filtro_norm:
            alvo = u" ".join([
                _normalizar_busca(item.get("titulo")),
                _normalizar_busca(item.get("categoria")),
                _normalizar_busca(item.get("tipo_produto")),
            ])
            if filtro_norm not in alvo:
                continue
        filtrados.append(item)

    return {
        "total": len(filtrados),
        "itens": filtrados,
    }


def obter_modelos_esquadrias(esq_mod=None):
    """Lista os modelos de portas e janelas do Gerador de Esquadrias."""
    mod = esq_mod if esq_mod is not None else _importar_snippet("_esquadrias_gen")
    if mod is None:
        return {
            "portas": [],
            "janelas": [],
            "total_portas": 0,
            "total_janelas": 0,
            "error": u"Modulo _esquadrias_gen indisponivel.",
        }

    mapa_portas = getattr(mod, "NOMES_FAMILIA_PORTA", {}) or {}
    portas = []
    for chave in sorted(mapa_portas.keys()):
        portas.append({
            "id": _texto(chave),
            "nome_familia": _texto(mapa_portas.get(chave)),
        })

    ordem_janelas = list(getattr(mod, "ORDEM_MODELOS_JANELA", []) or [])
    espec_janelas = getattr(mod, "ESPEC_JANELAS", {}) or {}
    chaves_janelas = ordem_janelas if ordem_janelas else sorted(espec_janelas.keys())

    janelas = []
    for chave in chaves_janelas:
        esp = espec_janelas.get(chave) or {}
        janelas.append({
            "id": _texto(chave),
            "nome_familia": _texto(esp.get("nome")),
            "rotulo": _texto(esp.get("rotulo")),
            "tipo_abertura": _texto(esp.get("tipo_abertura")),
            "n_folhas": int(esp.get("n_folhas", 0) or 0),
            "painel": _texto(esp.get("painel")),
        })

    return {
        "portas": portas,
        "janelas": janelas,
        "total_portas": len(portas),
        "total_janelas": len(janelas),
    }


def obter_materiais_receitas(doc=None, mat_mod=None):
    """Lista materiais AutoBIM com receita JSON armazenada no documento ativo."""
    if doc is None:
        return {
            "connected": False,
            "total": 0,
            "materiais": [],
            "error": u"Nenhum documento ativo no Revit.",
        }

    mod = mat_mod if mat_mod is not None else _importar_snippet("_materiais_gen")
    if mod is None:
        return {
            "connected": True,
            "total": 0,
            "materiais": [],
            "error": u"Modulo _materiais_gen indisponivel.",
        }

    achados = mod.listar_materiais_com_receita(doc) or []
    materiais = []
    for item in achados:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            nome, mat_elem, rec = item[0], item[1], item[2]
            materiais.append({
                "nome": _texto(nome),
                "material_id": _eid_int(mat_elem),
                "receita": rec if isinstance(rec, dict) else {},
            })
        elif isinstance(item, dict):
            materiais.append(item)

    return {
        "connected": True,
        "total": len(materiais),
        "materiais": materiais,
    }


def _serializar_arquivos_dict(val):
    if isinstance(val, dict):
        return dict((_texto(k), _texto(v)) for k, v in val.items() if v is not None)
    if isinstance(val, (list, tuple)):
        return [_texto(x) for x in val]
    return {}


def criar_material_via_rota(doc, payload, mat_mod=None, _confirmado=False):
    """Cria ou atualiza um material PBR + hachura .pat via motor _materiais_gen.

    Sem _confirmado (fluxo de previa aprovada), recusa: escrita direta nao e
    mais aceita nesta rota (AutoBIM + IA).
    """
    if not _confirmado:
        return _recusa_sem_previa("criar_material")
    if doc is None:
        return {"ok": False, "error": u"Nenhum documento ativo no Revit."}
    if not isinstance(payload, dict):
        return {"ok": False, "error": u"Payload JSON invalido."}

    mod = mat_mod if mat_mod is not None else _importar_snippet("_materiais_gen")
    if mod is None:
        return {"ok": False, "error": u"Modulo _materiais_gen indisponivel."}

    nome_mat = _texto(payload.get("nome_material")).strip()
    if not nome_mat:
        return {"ok": False, "error": u"Campo 'nome_material' obrigatorio."}

    cores_lista = payload.get("cores_hex_lista")
    if not isinstance(cores_lista, (list, tuple)) or not cores_lista:
        cor_unica = _texto(payload.get("cor_hex") or u"#D6D1C7").strip()
        cores_lista = [cor_unica or u"#D6D1C7"]

    cfg = dict(payload)
    cfg.update({
        "nome_material": nome_mat,
        "padrao": _texto(payload.get("padrao") or u"alinhado"),
        "largura_mm": float(payload.get("largura_mm", 600.0)),
        "altura_mm": float(payload.get("altura_mm", 600.0)),
        "junta_h_mm": float(payload.get("junta_h_mm", 2.0)),
        "junta_v_mm": float(payload.get("junta_v_mm", payload.get("junta_h_mm", 2.0))),
        "cores_hex_lista": [_texto(c) for c in cores_lista],
        "cor_rejunte_hex": _texto(payload.get("cor_rejunte_hex") or u"#8C8A86"),
        "borda": _texto(payload.get("borda") or u"reta"),
        "efeito_parede": _texto(payload.get("efeito_parede") or u"liso"),
        "acabamento": _texto(payload.get("acabamento") or u"Acetinado"),
    })

    try:
        res = mod.criar_ou_atualizar_material_completo(doc, cfg, usar_transacao=True) or {}
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}

    return {
        "ok": True,
        "material": {
            "material_id": res.get("material_id"),
            "nome_material": _texto(res.get("nome_material") or nome_mat),
            "aparencia_pbr_aplicada": bool(res.get("aparencia_pbr_aplicada", False)),
        },
        "arquivos": {
            "texturas": _serializar_arquivos_dict(res.get("texturas")),
            "pat": _serializar_arquivos_dict(res.get("arquivos_pat")),
        },
    }


def escanear_biblioteca_via_rota(bib_mod=None, pasta_raiz=None, catalogo_path=None):
    """Consulta somente leitura: reescaneia familias geradas em memoria.

    Nao grava o catalogo JSON nem altera o modelo (AutoBIM + IA, fase 2a:
    escanear e consulta, nao escrita; nao exige previa).
    """
    mod = bib_mod if bib_mod is not None else _bib
    if mod is None:
        return {"ok": False, "error": u"Modulo _biblioteca_autobim indisponivel."}

    kwargs = {}
    if pasta_raiz is not None:
        kwargs["pasta_raiz"] = pasta_raiz
    if catalogo_path is not None:
        kwargs["catalogo_path"] = catalogo_path

    try:
        itens = mod.escanear_catalogo_familias(**kwargs) or []
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}

    resumo = []
    for it in itens:
        if not isinstance(it, dict):
            continue
        resumo.append({
            "titulo": _texto(it.get("titulo")),
            "origem": _texto(it.get("origem")),
            "categoria": _texto(it.get("categoria")),
            "tipo_produto": _texto(it.get("tipo_produto")),
            "caminho_rfa": _texto(it.get("caminho_rfa")),
            "favorito": bool(it.get("favorito", False)),
        })

    return {
        "ok": True,
        "total": len(resumo),
        "itens_resumo": resumo,
    }


def carregar_familia_biblioteca(doc, payload, bib_mod=None, _confirmado=False):
    """Carrega uma familia .rfa no documento ativo (sobrescreve homonima).

    Sem _confirmado (fluxo de previa aprovada), recusa: escrita direta nao e
    mais aceita nesta rota (AutoBIM + IA, fase 2a).
    """
    if not _confirmado:
        return _recusa_sem_previa("biblioteca_carregar")
    if doc is None:
        return {"ok": False, "error": u"Nenhum documento ativo no Revit."}
    if not isinstance(payload, dict):
        return {"ok": False, "error": u"Payload JSON invalido."}
    mod = bib_mod if bib_mod is not None else _bib
    if mod is None:
        return {"ok": False, "error": u"Modulo _biblioteca_autobim indisponivel."}
    caminho = _texto(payload.get("caminho_rfa")).strip()
    try:
        res = mod.carregar_familia_no_documento(doc, caminho) or {}
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}
    return {
        "ok": bool(res.get("carregada")),
        "loaded": bool(res.get("carregada")),
        "caminho_rfa": _texto(res.get("caminho_rfa") or caminho),
        "familia": res.get("familia"),
        "tipos_ativados": int(res.get("tipos_ativados") or 0),
        "marcou_uso_catalogo": bool(res.get("marcou_uso_catalogo")),
    }


def _obter_elemento_por_id(doc, elem_id, db_mod=None):
    db = db_mod if db_mod is not None else _REVIT_DB
    if db is not None and hasattr(db, "ElementId"):
        for tipo_int in ("Int64", "Int32"):
            try:
                from System import Int64, Int32
                return doc.GetElement(db.ElementId(
                    (Int64 if tipo_int == "Int64" else Int32)(int(elem_id))))
            except Exception:
                pass
    try:
        return doc.GetElement(int(elem_id))
    except Exception:
        return None


def afastar_bolhas_via_rota(doc, payload=None, view=None, prod_mod=None, db_mod=None, _confirmado=False):
    """Aplica ou realinha desvios (elbows) em niveis proximos na vista ativa.

    Sem _confirmado (fluxo de previa aprovada), recusa: escrita direta nao e
    mais aceita nesta rota (AutoBIM + IA, fase 2a).
    """
    if not _confirmado:
        return _recusa_sem_previa("afastar_bolhas")
    if doc is None:
        return {"ok": False, "error": u"Nenhum documento ativo no Revit."}

    dados_iniciais = payload if isinstance(payload, dict) else {}
    vista_alvo = view
    if vista_alvo is None and dados_iniciais.get("view_id") is not None:
        vista_alvo = _obter_elemento_por_id(doc, dados_iniciais["view_id"], db_mod)
        if vista_alvo is None:
            return {"ok": False, "error": u"Vista {0} nao encontrada no documento.".format(
                dados_iniciais.get("view_id"))}
    if vista_alvo is None:
        vista_alvo = getattr(doc, "ActiveView", None)
    if vista_alvo is None:
        return {"ok": False, "error": u"Nenhuma vista ativa no documento."}

    mod = prod_mod if prod_mod is not None else _importar_snippet("_produtividade_v110")
    if mod is None:
        return {"ok": False, "error": u"Modulo _produtividade_v110 indisponivel."}

    dados = payload if isinstance(payload, dict) else {}
    db = db_mod if db_mod is not None else _REVIT_DB
    tx = None
    try:
        plano = mod.planejar_afastador_bolhas(
            doc,
            vista_alvo,
            dist_min_mm=float(dados.get("dist_min_mm", 7.5)),
            recuo_mm=float(dados.get("recuo_mm", 10.0)),
            lado_bolha=int(dados.get("lado_bolha", 0)),
            modo_reset=bool(dados.get("modo_reset", False)),
        )
        if db is not None and hasattr(db, "Transaction"):
            tx = db.Transaction(doc, u"AutoBIM MCP - Afastar Bolhas de Nivel")
            tx.Start()
        resultado = mod.aplicar_plano_bolhas(doc, vista_alvo, plano) or {}
        if tx is not None:
            tx.Commit()
        return {
            "ok": not resultado.get("erros"),
            "view": _nome_vista(vista_alvo),
            "view_id": _eid_int(getattr(vista_alvo, "Id", None)),
            "resultado": int(resultado.get("aplicados") or 0),
            "erros": [_texto(e) for e in (resultado.get("erros") or [])],
            "itens": list(resultado.get("itens") or []),
        }
    except Exception as exc:
        if tx is not None:
            try:
                tx.RollBack()
            except Exception:
                pass
        return {"ok": False, "error": _texto(exc)}


def resetar_graficos_via_rota(doc, view=None, audit_mod=None, db_mod=None, _confirmado=False):
    """Limpa todos os overrides graficos por elemento na vista ativa.

    Sem _confirmado (fluxo de previa aprovada), recusa: escrita direta nao e
    mais aceita nesta rota (AutoBIM + IA).
    """
    if not _confirmado:
        return _recusa_sem_previa("resetar_graficos")
    if doc is None:
        return {"ok": False, "error": u"Nenhum documento ativo no Revit."}

    vista_alvo = view if view is not None else getattr(doc, "ActiveView", None)
    if vista_alvo is None:
        return {"ok": False, "error": u"Nenhuma vista ativa no documento."}

    mod = audit_mod if audit_mod is not None else _importar_snippet("_audit_viz")
    if mod is None:
        return {"ok": False, "error": u"Modulo _audit_viz indisponivel."}

    try:
        # _resetar_overrides_vista gerencia sua propria Transaction internamente.
        qtd = mod._resetar_overrides_vista(doc, vista_alvo)
        return {
            "ok": True,
            "view": _nome_vista(vista_alvo),
            "elementos_resetados": int(qtd or 0),
        }
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}


def _contar_coletor(collector):
    if collector is None:
        return 0
    if hasattr(collector, "GetElementCount"):
        try:
            return int(collector.GetElementCount())
        except Exception:
            pass
    if hasattr(collector, "ToElements"):
        try:
            return len(list(collector.ToElements()))
        except Exception:
            pass
    try:
        return len(list(collector))
    except Exception:
        return 0


def _contar_por_categoria(db, doc, bic_name):
    bic = getattr(db.BuiltInCategory, bic_name, None)
    if bic is None:
        return 0
    col = db.FilteredElementCollector(doc).OfCategory(bic)
    if hasattr(col, "WhereElementIsNotElementType"):
        col = col.WhereElementIsNotElementType()
    return _contar_coletor(col)


def _contar_por_classe(db, doc, cls_name):
    cls = getattr(db, cls_name, None)
    if cls is None:
        return 0
    col = db.FilteredElementCollector(doc).OfClass(cls)
    return _contar_coletor(col)


def obter_resumo_modelo(doc=None, db_mod=None):
    """Retorna metadados basicos e contagem de elementos do documento ativo no Revit."""
    if doc is None:
        return {
            "connected": False,
            "error": u"Nenhum documento ativo no Revit.",
        }

    db = db_mod if db_mod is not None else _REVIT_DB
    counts = {
        "levels": 0,
        "rooms": 0,
        "walls": 0,
        "doors": 0,
        "windows": 0,
        "views": 0,
    }

    if db is not None:
        try:
            counts["levels"] = _contar_por_classe(db, doc, "Level")
            counts["views"] = _contar_por_classe(db, doc, "View")
            counts["rooms"] = _contar_por_categoria(db, doc, "OST_Rooms")
            counts["walls"] = _contar_por_categoria(db, doc, "OST_Walls")
            counts["doors"] = _contar_por_categoria(db, doc, "OST_Doors")
            counts["windows"] = _contar_por_categoria(db, doc, "OST_Windows")
        except Exception as exc:
            return {
                "connected": True,
                "title": _titulo_documento(doc),
                "path_name": _texto(getattr(doc, "PathName", u"")),
                "counts": counts,
                "warning": _texto(exc),
            }

    return {
        "connected": True,
        "title": _titulo_documento(doc),
        "path_name": _texto(getattr(doc, "PathName", u"")),
        "counts": counts,
    }


def _extrair_param(request, nome):
    if request is None:
        return None
    for attr in ("query_params", "query", "args", "params"):
        origem = getattr(request, attr, None)
        if isinstance(origem, dict) and nome in origem:
            val = origem.get(nome)
            if isinstance(val, (list, tuple)):
                return val[0] if val else None
            return val
    data = getattr(request, "data", None)
    if isinstance(data, dict) and nome in data:
        return data.get(nome)
    return None


def _extrair_payload_json(request):
    if request is None:
        return {}
    data = getattr(request, "data", None)
    if isinstance(data, dict):
        return data
    if data is None:
        return {}
    try:
        bruto = data.decode("utf-8", "replace") if isinstance(data, bytes) else _texto(data)
        parsed = json.loads(bruto) if bruto.strip() else {}
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _resolver_doc(doc_arg=None, revit_mod=None):
    if doc_arg is not None:
        return doc_arg
    if revit_mod is not None:
        return getattr(revit_mod, "doc", None)
    try:
        from pyrevit import revit as _rv
        return getattr(_rv, "doc", None)
    except Exception:
        return None


def obter_diagnostico_modelo(doc=None, diag_mod=None):
    """Retorna diagnostico somente leitura do modelo ativo."""
    if doc is None:
        return {"connected": False, "error": u"Nenhum documento ativo no Revit."}
    mod = diag_mod if diag_mod is not None else _importar_snippet("_diagnostico_modelo")
    if mod is None:
        return {"connected": True, "ok": False, "error": u"Modulo _diagnostico_modelo indisponivel."}
    achados = mod.inspecionar_modelo_revit(doc, getattr(doc, "ActiveView", None))
    resumo = mod.resumir_diagnostico(achados)
    resultado = {
        "connected": True,
        "ok": True,
        "title": _titulo_documento(doc),
        "resumo": resumo,
        "amostra": achados[:50],
    }
    # Campos novos (retrocompativel): ranking de familias pesadas e avisos
    # repetidos, somente leitura. Modulos antigos sem a funcao nao quebram.
    inspecionar = getattr(mod, "inspecionar_peso_e_avisos", None)
    if callable(inspecionar):
        try:
            peso_e_avisos = inspecionar(doc)
        except Exception:
            peso_e_avisos = None
        if isinstance(peso_e_avisos, dict):
            resultado.update(peso_e_avisos)
    return resultado


def obter_acabamentos_ambientes(doc=None, limite=25, clonar_mod=None, db_mod=None):
    """Inspeciona receitas de acabamentos dos ambientes do documento ativo."""
    if doc is None:
        return {"connected": False, "ambientes": []}
    mod = clonar_mod if clonar_mod is not None else _importar_snippet("_clonar_acabamentos")
    db = db_mod if db_mod is not None else _REVIT_DB
    if mod is None or db is None:
        return {"connected": True, "ok": False, "ambientes": []}

    try:
        lim = max(1, min(100, int(limite or 25)))
    except Exception:
        lim = 25

    cache = mod.construir_cache_documento(doc)
    rooms = [
        r for r in db.FilteredElementCollector(doc)
        .OfCategory(db.BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
        if getattr(r, "Area", 0.0) > 1e-4
    ][:lim]

    itens = []
    for r in rooms:
        insp = mod.inspecionar_ambiente_revit(doc, r, cache=cache)
        rec = mod.receita_de_inspecao(insp)
        itens.append({
            "room_id": insp.get("room_id"),
            "nome": insp.get("nome"),
            "area_m2": round(float(insp.get("area_m2", 0.0)), 2),
            "receita": rec,
        })
    return {"connected": True, "ok": True, "total": len(itens), "ambientes": itens}


def obter_calculo_rampa(
    desnivel_cm=80.0,
    inclinacao_pct=8.33,
    largura_cm=120.0,
    patamar_cm=120.0,
    tracado="reta",
    giro="esquerda",
    regra="obra_nova",
    rampas_mod=None,
    reforma_excepcional=False,
):
    """Calcula dimensionamento NBR 9050:2020 de uma rampa (sem lista pesada de vertices)."""
    mod = rampas_mod if rampas_mod is not None else _importar_snippet("_rampas")
    if mod is None:
        return {"ok": False, "error": u"Modulo _rampas indisponivel."}
    try:
        dados = mod.calcular_rampa(
            desnivel_cm=desnivel_cm,
            inclinacao_pct=inclinacao_pct,
            largura_cm=largura_cm,
            patamar_cm=patamar_cm,
            tracado=_texto(tracado or u"reta"),
            giro=_texto(giro or u"esquerda"),
            regra=_texto(regra or u"obra_nova"),
            reforma_excepcional=_texto(reforma_excepcional).lower() in (u"true", u"1"),
        )
        enxuto = dict((k, v) for k, v in dados.items() if k != "pecas")
        enxuto["ok"] = True
        enxuto["qtd_pecas"] = len(dados.get("pecas") or [])
        return enxuto
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}


def obter_previa_cortes_revestimento(doc=None, max_esp_cm=6.0, tol_dist_cm=3.0, corte_mod=None, db_mod=None):
    """Retorna previa somente leitura dos pares hospedeira x revestimento/gesso."""
    if doc is None:
        return {"connected": False, "ok": False}
    mod = corte_mod if corte_mod is not None else _importar_snippet("_cortar_revestimento")
    db = db_mod if db_mod is not None else _REVIT_DB
    if mod is None or db is None:
        return {"connected": True, "ok": False}
    view = getattr(doc, "ActiveView", None)
    if view is None:
        return {"connected": True, "ok": False, "error": u"Nenhuma vista ativa."}
    walls = list(
        db.FilteredElementCollector(doc, view.Id)
        .OfCategory(db.BuiltInCategory.OST_Walls)
        .WhereElementIsNotElementType()
    )
    pares, _ = mod.inspecionar_pares_revit(doc, walls, max_esp_cm=float(max_esp_cm), tol_dist_cm=float(tol_dist_cm))
    plano = mod.planejar_cortes_revestimento(pares, {"somente_com_aberturas": False})
    return {
        "connected": True,
        "ok": True,
        "view": _nome_vista(view),
        "total_pares": len(pares),
        "resumo": plano["resumo"],
        "itens": plano["itens"][:50],
    }



def obter_memorial_pdf(doc=None, caminho=None, conferir=False, extrator_mod=None, conferencia_mod=None):
    """Extrai receitas de memorial em PDF/TXT/MD; opcionalmente confere.

    Somente leitura: nao altera o modelo. Divergencias retornadas alimentam
    a acao segura correcao_memorial (previa + confirmacao).
    """
    if not caminho:
        return {"ok": False, "error": u"Informe o caminho do memorial (PDF, TXT ou MD)."}
    mod = extrator_mod if extrator_mod is not None else _importar_snippet("_memorial_extrator")
    if mod is None:
        return {"ok": False, "error": u"Modulo _memorial_extrator indisponivel."}
    try:
        receitas, modo, avisos = mod.extrair_de_arquivo(_texto(caminho), usar_langextract=False)
    except Exception as exc:
        return {"ok": False, "error": _texto(exc)}
    resultado = {"ok": True, "caminho": _texto(caminho), "modo": modo,
                 "avisos": avisos, "receitas": receitas, "total_receitas": len(receitas)}
    if _texto(conferir).lower() in (u"1", u"true", u"sim"):
        if doc is None:
            resultado["conferencia"] = {"ok": False, "error": u"Nenhum documento ativo para conferir."}
        else:
            conf = conferencia_mod if conferencia_mod is not None else _importar_snippet("_conferencia_memorial")
            if conf is None:
                resultado["conferencia"] = {"ok": False, "error": u"Modulo _conferencia_memorial indisponivel."}
            else:
                try:
                    resultado["conferencia"] = conf.conferir_receitas(doc, receitas)
                except Exception as exc:
                    resultado["conferencia"] = {"ok": False, "error": _texto(exc)}
    return resultado


def _catalogo_acoes_seguras():
    mod = _importar_snippet("_acoes_mcp")
    if mod is None:
        return []
    return mod.catalogo_acoes()


def _motores_acoes():
    return {
        "executar_criar_material": lambda doc, payload: criar_material_via_rota(doc, payload, _confirmado=True),
    }


def previa_acao_via_rota(doc, payload, acoes_mod=None, motores=None):
    """Gera previa de uma acao de escrita (sem alterar o modelo)."""
    if not isinstance(payload, dict):
        return {"ok": False, "error": u"Payload JSON invalido."}
    mod = acoes_mod if acoes_mod is not None else _importar_snippet("_acoes_mcp")
    if mod is None:
        return {"ok": False, "error": u"Modulo _acoes_mcp indisponivel."}
    return mod.criar_previa(
        doc,
        payload.get("acao"),
        payload.get("parametros") if isinstance(payload.get("parametros"), dict) else {},
        motores=motores if motores is not None else _motores_acoes(),
    )


def executar_acao_via_rota(doc, payload, acoes_mod=None, motores=None):
    """Executa uma previa aprovada pelo usuario (token de uso unico)."""
    if not isinstance(payload, dict):
        return {"ok": False, "error": u"Payload JSON invalido."}
    mod = acoes_mod if acoes_mod is not None else _importar_snippet("_acoes_mcp")
    if mod is None:
        return {"ok": False, "error": u"Modulo _acoes_mcp indisponivel."}
    return mod.executar_previa(
        doc,
        payload.get("previa_id"),
        confirmar=bool(payload.get("confirmar")),
        motores=motores if motores is not None else _motores_acoes(),
    )


def _recusa_sem_previa(acao):
    return {
        "ok": False,
        "codigo": "previa_obrigatoria",
        "acao": acao,
        "error": u"Escrita direta recusada. Gere a previa com autobim_acao_previa, "
                 u"mostre ao usuario e, com a aprovacao dele, execute com autobim_acao_executar.",
    }


def registrar_rotas(routes_mod=None, revit_mod=None):
    """Registra as rotas experimentais do AutoBIM no servidor pyRevit Routes.

    Retorna o objeto API registrado, ou None quando executado fora do pyRevit.
    """
    if routes_mod is None:
        try:
            from pyrevit import routes as routes_mod
        except Exception:
            return None

    api = routes_mod.API(API_NAME)

    @api.route("/health")
    def handle_health(doc=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=obter_health(active_doc))

    @api.route("/catalog")
    def handle_catalog():
        return routes_mod.make_response(data=obter_catalogo_ferramentas())

    @api.route("/biblioteca")
    def handle_biblioteca(request=None):
        filtro = _extrair_param(request, "filtro")
        origem = _extrair_param(request, "origem")
        return routes_mod.make_response(data=obter_biblioteca(filtro=filtro, origem=origem))

    @api.route("/model/summary")
    def handle_model_summary(doc=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=obter_resumo_modelo(active_doc))

    @api.route("/esquadrias/modelos")
    def handle_esquadrias_modelos():
        return routes_mod.make_response(data=obter_modelos_esquadrias())

    @api.route("/materiais/receitas")
    def handle_materiais_receitas(doc=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=obter_materiais_receitas(active_doc))

    @api.route("/materiais/criar", methods=["POST"])
    def handle_materiais_criar(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        payload = _extrair_payload_json(request)
        return routes_mod.make_response(data=criar_material_via_rota(active_doc, payload))

    @api.route("/biblioteca/escanear", methods=["POST"])
    def handle_biblioteca_escanear():
        return routes_mod.make_response(data=escanear_biblioteca_via_rota())

    @api.route("/biblioteca/carregar", methods=["POST"])
    def handle_biblioteca_carregar(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        payload = _extrair_payload_json(request)
        return routes_mod.make_response(data=carregar_familia_biblioteca(active_doc, payload))

    @api.route("/produtividade/afastar-bolhas", methods=["POST"])
    def handle_afastar_bolhas(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        payload = _extrair_payload_json(request)
        return routes_mod.make_response(data=afastar_bolhas_via_rota(active_doc, payload))

    @api.route("/auditoria/resetar-graficos", methods=["POST"])
    def handle_resetar_graficos(doc=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=resetar_graficos_via_rota(active_doc))

    @api.route("/diagnostico")
    def handle_diagnostico(doc=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=obter_diagnostico_modelo(active_doc))

    @api.route("/acabamentos/ambientes")
    def handle_acabamentos_ambientes(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        limite = _extrair_param(request, "limite") or 25
        return routes_mod.make_response(data=obter_acabamentos_ambientes(active_doc, limite=limite))

    @api.route("/rampas/calcular")
    def handle_rampas_calcular(request=None):
        return routes_mod.make_response(data=obter_calculo_rampa(
            desnivel_cm=_extrair_param(request, "desnivel_cm") or 80.0,
            inclinacao_pct=_extrair_param(request, "inclinacao_pct") or 8.33,
            largura_cm=_extrair_param(request, "largura_cm") or 120.0,
            patamar_cm=_extrair_param(request, "patamar_cm") or 120.0,
            tracado=_extrair_param(request, "tracado") or "reta",
            giro=_extrair_param(request, "giro") or "esquerda",
            regra=_extrair_param(request, "regra") or "obra_nova",
            reforma_excepcional=_extrair_param(request, "reforma_excepcional"),
        ))

    @api.route("/revestimentos/cortes-previa")
    def handle_cortes_previa(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        max_esp = _extrair_param(request, "max_esp_cm") or 6.0
        tol_dist = _extrair_param(request, "tol_dist_cm") or 3.0
        return routes_mod.make_response(data=obter_previa_cortes_revestimento(
            active_doc, max_esp_cm=max_esp, tol_dist_cm=tol_dist
        ))

    @api.route("/memorial/pdf")
    def handle_memorial_pdf(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        return routes_mod.make_response(data=obter_memorial_pdf(
            active_doc,
            caminho=_extrair_param(request, "caminho"),
            conferir=_extrair_param(request, "conferir"),
        ))

    @api.route("/acoes/previa", methods=["POST"])
    def handle_acoes_previa(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        payload = _extrair_payload_json(request)
        return routes_mod.make_response(data=previa_acao_via_rota(active_doc, payload))

    @api.route("/acoes/executar", methods=["POST"])
    def handle_acoes_executar(doc=None, request=None):
        active_doc = _resolver_doc(doc, revit_mod)
        payload = _extrair_payload_json(request)
        return routes_mod.make_response(data=executar_acao_via_rota(active_doc, payload))

    return api

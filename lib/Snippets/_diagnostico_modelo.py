# -*- coding: utf-8 -*-
"""Diagnóstico e Limpeza Rápida do Modelo — Auditoria e Visualização.

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
Inspeciona somente leitura: CADs importados, CADs vinculados, ambientes sem área,
vistas fora de prancha e grupos vazios; rankeia famílias pesadas (geometria
amostrada) e agrupa avisos repetidos do Revit. Permite selecionar no Revit e
limpar em lote com confirmação explícita e SubTransaction isolada por item.
"""

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
except Exception:
    pass

try:
    from System.Collections.Generic import List
    from System.Windows import TextWrapping, Thickness
    from System.Windows.Controls import Border, CheckBox, StackPanel, TextBlock
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import ColorConverter, SolidColorBrush
    HAS_WPF = True
except Exception:
    List = None
    TextWrapping = None
    Thickness = None
    Border = None
    CheckBox = None
    StackPanel = None
    TextBlock = None
    XamlReader = None
    ColorConverter = None
    SolidColorBrush = None
    HAS_WPF = False

try:
    from System import Int32, Int64
    from Autodesk.Revit.DB import (
        BuiltInCategory,
        BuiltInParameter,
        Element,
        ElementId,
        Family,
        FamilyInstance,
        FamilySymbol,
        FilteredElementCollector,
        GroupType,
        ImportInstance,
        Options,
        SubTransaction,
        Transaction,
        TransactionStatus,
        View,
        ViewSchedule,
        ViewSheet,
        Viewport,
    )
    from Autodesk.Revit.DB.Architecture import Room
    HAS_REVIT = True
except Exception:
    Int32 = None
    Int64 = None
    BuiltInCategory = None
    BuiltInParameter = None
    Element = None
    ElementId = None
    Family = None
    FamilyInstance = None
    FamilySymbol = None
    FilteredElementCollector = None
    GroupType = None
    ImportInstance = None
    Options = None
    SubTransaction = None
    Transaction = None
    TransactionStatus = None
    View = None
    ViewSchedule = None
    ViewSheet = None
    Viewport = None
    Room = None
    HAS_REVIT = False

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._ui_theme as uit

try:
    reload(uit)
except Exception:
    pass

CAT_CAD_IMP = "cad_importados"
CAT_CAD_LINK = "cad_vinculados"
CAT_ROOMS_VAZIOS = "ambientes_sem_area"
CAT_VISTAS_SOLTAS = "vistas_fora_prancha"
CAT_GRUPOS_VAZIOS = "grupos_vazios"

CATEGORIAS = (
    CAT_CAD_IMP,
    CAT_CAD_LINK,
    CAT_ROOMS_VAZIOS,
    CAT_VISTAS_SOLTAS,
    CAT_GRUPOS_VAZIOS,
)
ROTULOS_CATEGORIA = {
    CAT_CAD_IMP: u"CADs importados (não vinculados)",
    CAT_CAD_LINK: u"CADs vinculados (revisar)",
    CAT_ROOMS_VAZIOS: u"Ambientes sem área / não colocados",
    CAT_VISTAS_SOLTAS: u"Vistas fora de prancha",
    CAT_GRUPOS_VAZIOS: u"Grupos de modelo vazios",
}


def _eid_int(eid):
    if eid is None:
        return -1
    if isinstance(eid, int):
        return eid
    try:
        return int(eid.Value)
    except Exception:
        try:
            return int(eid.IntegerValue)
        except Exception:
            return -1


# =============================================================================
# FUNÇÕES PURAS (SEM REVIT / WPF)
# =============================================================================

def resumir_diagnostico(achados):
    """Calcula totais por categoria, índice de saúde (0–100) e recomendações."""
    por_cat = {}
    for cat in CATEGORIAS:
        por_cat[cat] = 0
    for item in (achados or []):
        c = item.get("categoria")
        if c in por_cat:
            por_cat[c] += 1

    total = 0
    for cat in CATEGORIAS:
        total += por_cat[cat]

    penal = (
        por_cat[CAT_CAD_IMP] * 12
        + por_cat[CAT_CAD_LINK] * 3
        + por_cat[CAT_ROOMS_VAZIOS] * 5
        + por_cat[CAT_VISTAS_SOLTAS] * 2
        + por_cat[CAT_GRUPOS_VAZIOS] * 4
    )
    saude = max(0, min(100, 100 - penal))

    recs = []
    if por_cat[CAT_CAD_IMP] > 0:
        recs.append(u"Substitua ou remova CADs importados diretamente no .rvt.")
    if por_cat[CAT_ROOMS_VAZIOS] > 0:
        recs.append(u"Revise ambientes não colocados ou sem área válida.")
    if por_cat[CAT_GRUPOS_VAZIOS] > 0:
        recs.append(u"Remova tipos de grupo sem instâncias colocadas.")
    if por_cat[CAT_VISTAS_SOLTAS] > 0:
        recs.append(u"Organize ou descarte vistas temporárias fora de prancha.")
    if not recs:
        recs.append(u"Modelo limpo pelos critérios verificados.")

    return {
        "total": total,
        "por_categoria": por_cat,
        "indice_saude": saude,
        "recomendacoes": recs,
    }


# --- Famílias pesadas e avisos repetidos (somente leitura) ------------------
# Métrica de peso (estimativa, declarada na UI/MCP): geometria amostrada de um
# símbolo da família (faces/sólidos, com teto de objetos) projetada pelas
# instâncias colocadas: peso = faces_amostradas * max(1, instâncias)
# + tipos * 10 + famílias aninhadas distintas * 50. Não é tamanho de arquivo:
# família sem instância entra pelo peso próprio (faces), e CAD dentro da
# família não é detectável sem abrir o .rfa (EditFamily), fora do escopo para
# manter a inspeção leve e somente leitura.
LIMITE_FAMILIAS_RANKING = 15
LIMITE_AMOSTRA_GEOMETRIA = 120
LIMITE_OBJETOS_GEOMETRIA = 2000
LIMITE_GRUPOS_AVISOS = 15
METRICA_PESO_FAMILIAS = (
    u"peso_estimado = faces amostradas de 1 símbolo x max(1, instâncias) "
    u"+ tipos x 10 + aninhadas distintas x 50; geometria amostrada em até "
    u"{0} famílias e {1} objetos por família; CAD dentro da família não "
    u"verificado (exigiria abrir o .rfa).".format(
        LIMITE_AMOSTRA_GEOMETRIA, LIMITE_OBJETOS_GEOMETRIA)
)


def _int_seguro(valor, padrao=0):
    try:
        return int(valor)
    except Exception:
        return padrao


def calcular_peso_familia(familia):
    """Peso estimado e sinalizações de uma família (dict simples)."""
    faces = max(0, _int_seguro(familia.get("faces_amostradas")))
    instancias = max(0, _int_seguro(familia.get("instancias")))
    tipos = max(0, _int_seguro(familia.get("tipos")))
    aninhadas = max(0, _int_seguro(familia.get("aninhadas")))
    peso = faces * max(1, instancias) + tipos * 10 + aninhadas * 50
    flags = []
    if instancias == 0:
        flags.append(u"sem instâncias colocadas")
    if faces >= 1000:
        flags.append(u"geometria muito detalhada")
    elif faces >= 300:
        flags.append(u"geometria detalhada")
    if instancias >= 100:
        flags.append(u"muitas instâncias")
    if tipos >= 20:
        flags.append(u"muitos tipos")
    if aninhadas:
        flags.append(u"famílias aninhadas")
    if familia.get("geometria_amostrada") and faces == 0:
        flags.append(u"sem faces amostradas (símbolo 2D/RPC ou vazio)")
    if familia.get("geometria_truncada"):
        flags.append(u"geometria truncada na amostragem")
    if not familia.get("geometria_amostrada"):
        flags.append(u"geometria não amostrada")
    return peso, flags


def rankear_familias_pesadas(familias, limite=LIMITE_FAMILIAS_RANKING):
    """Top N famílias por peso estimado, com posição e sinalizações."""
    ranking = []
    for fam in (familias or []):
        if not isinstance(fam, dict):
            continue
        item = {
            "id": _int_seguro(fam.get("id"), -1),
            "nome": unicode(fam.get("nome") or u""),
            "categoria": unicode(fam.get("categoria") or u""),
            "instancias": max(0, _int_seguro(fam.get("instancias"))),
            "tipos": max(0, _int_seguro(fam.get("tipos"))),
            "faces_amostradas": max(0, _int_seguro(fam.get("faces_amostradas"))),
            "solidos_amostrados": max(0, _int_seguro(fam.get("solidos_amostrados"))),
            "aninhadas": max(0, _int_seguro(fam.get("aninhadas"))),
            "geometria_amostrada": bool(fam.get("geometria_amostrada")),
            "geometria_truncada": bool(fam.get("geometria_truncada")),
        }
        peso, flags = calcular_peso_familia(item)
        item["peso_estimado"] = peso
        item["sinalizacoes"] = flags
        ranking.append(item)
    ranking.sort(key=lambda f: (
        -f["peso_estimado"], -f["faces_amostradas"], -f["instancias"],
        -f["tipos"], f["nome"].lower()))
    try:
        lim = max(1, int(limite))
    except Exception:
        lim = LIMITE_FAMILIAS_RANKING
    ranking = ranking[:lim]
    for i, item in enumerate(ranking):
        item["posicao"] = i + 1
    return ranking


def agrupar_avisos_repetidos(avisos, limite_grupos=LIMITE_GRUPOS_AVISOS):
    """Agrupa avisos do Revit por definição/descrição, mais repetidos primeiro.

    Entrada: dicts com ``descricao``, ``definicao_id`` (opcional),
    ``severidade`` (opcional) e ``elementos``/``elementos_adicionais`` (IDs).
    """
    grupos = {}
    total = 0
    todos_elementos = set()
    for aviso in (avisos or []):
        if not isinstance(aviso, dict):
            continue
        total += 1
        descricao = unicode(aviso.get("descricao") or u"").strip()
        definicao = unicode(aviso.get("definicao_id") or u"").strip()
        chave = definicao or descricao.lower()
        grupo = grupos.get(chave)
        if grupo is None:
            grupo = {
                "descricao": descricao,
                "definicao_id": definicao,
                "ocorrencias": 0,
                "severidades": [],
                "_elementos": set(),
            }
            grupos[chave] = grupo
        grupo["ocorrencias"] += 1
        sev = unicode(aviso.get("severidade") or u"").strip()
        if sev and sev not in grupo["severidades"]:
            grupo["severidades"].append(sev)
        for campo in ("elementos", "elementos_adicionais"):
            for eid in (aviso.get(campo) or []):
                valor = _int_seguro(eid, -1)
                if valor > 0:
                    grupo["_elementos"].add(valor)
                    todos_elementos.add(valor)

    lista = []
    for grupo in grupos.values():
        elementos = sorted(grupo.pop("_elementos"))
        grupo["total_elementos"] = len(elementos)
        grupo["elementos_exemplo"] = elementos[:10]
        grupo["repetido"] = grupo["ocorrencias"] > 1
        lista.append(grupo)
    lista.sort(key=lambda g: (
        -g["ocorrencias"], -g["total_elementos"], g["descricao"].lower()))
    try:
        lim = max(1, int(limite_grupos))
    except Exception:
        lim = LIMITE_GRUPOS_AVISOS
    return {
        "total": total,
        "total_grupos": len(lista),
        "total_elementos": len(todos_elementos),
        "grupos": lista[:lim],
        "grupos_truncados": max(0, len(lista) - lim),
    }


VIEW_TYPES_SISTEMA_IGNORADOS = set([
    u"projectbrowser",
    u"systembrowser",
    u"internal",
    u"undefined",
    u"drawingsheet",
    u"schedule",
    u"columnschedule",
    u"panelschedule",
    u"costreport",
    u"loadsreport",
    u"presurelossreport",
    u"systemsanalysisreport",
])


def _eh_vista_auditavel_fora_prancha(view_type_nome):
    """Retorna True apenas para tipos de vista auditáveis fora de prancha."""
    vt = unicode(view_type_nome or u"").strip().lower()
    return bool(vt) and (vt not in VIEW_TYPES_SISTEMA_IGNORADOS)


def _dependentes_do_item(item):
    """Dependentes previstos do item (listados na inspeção), como dicts simples."""
    deps = []
    for dep in (item.get("dependentes") or []):
        if not isinstance(dep, dict):
            continue
        dep_id = dep.get("id")
        if dep_id is None or int(dep_id) <= 0:
            continue
        deps.append({
            "id": int(dep_id),
            "nome": unicode(dep.get("nome") or u""),
            "categoria": unicode(dep.get("categoria") or u""),
        })
    return deps


def planejar_limpeza(achados, categorias_marcadas, incluir_vinculos=False):
    """Filtra de forma segura os itens elegíveis para remoção em lote.

    Excluir um elemento (ex.: uma vista) apaga também os dependentes dele.
    Por isso a prévia inclui, de forma explícita e distinguível, os
    dependentes previstos de cada item: ``ids`` são os alvos primários e
    ``ids_aprovados`` é o conjunto completo aprovado (primários +
    dependentes). O executor só aceita exclusões dentro desse conjunto.
    """
    cats = set(categorias_marcadas or [])
    candidatos = []
    bloqueados_itens = []
    ids_vista_ativa = set()

    for item in (achados or []):
        if item.get("eh_vista_ativa") and item.get("id") is not None:
            ids_vista_ativa.add(int(item.get("id")))

    for item in (achados or []):
        cat = item.get("categoria")
        if cat not in cats:
            continue
        eid = item.get("id")
        if eid is None or int(eid) <= 0:
            continue
        if item.get("eh_vista_ativa"):
            bloqueados_itens.append({
                "id": int(eid), "nome": unicode(item.get("nome") or u""),
                "categoria": cat, "motivo": u"vista ativa",
            })
            continue
        if cat == CAT_CAD_LINK and not incluir_vinculos:
            bloqueados_itens.append({
                "id": int(eid), "nome": unicode(item.get("nome") or u""),
                "categoria": cat, "motivo": u"vínculo não incluído",
            })
            continue
        candidatos.append(item)

    elegiveis = []
    ids = []
    for item in candidatos:
        deps = _dependentes_do_item(item)
        # Nunca apagar a vista ativa em cascata ao excluir outro item.
        if any(dep["id"] in ids_vista_ativa for dep in deps):
            bloqueados_itens.append({
                "id": int(item.get("id")), "nome": unicode(item.get("nome") or u""),
                "categoria": item.get("categoria"),
                "motivo": u"exclusão atingiria a vista ativa",
            })
            continue
        elegiveis.append(item)
        ids.append(int(item.get("id")))

    ids_aprovados = list(ids)
    vistos = set(ids)
    dependentes = []
    for item in elegiveis:
        pai_id = int(item.get("id"))
        for dep in _dependentes_do_item(item):
            if dep["id"] in vistos:
                continue
            vistos.add(dep["id"])
            ids_aprovados.append(dep["id"])
            dependentes.append({
                "id": dep["id"],
                "nome": dep["nome"],
                "categoria": dep["categoria"],
                "pai_id": pai_id,
                "papel": "dependente",
            })

    return {
        "itens": elegiveis,
        "ids": ids,
        "ids_aprovados": ids_aprovados,
        "dependentes": dependentes,
        "total_dependentes": len(dependentes),
        "bloqueados": len(bloqueados_itens),
        "bloqueados_itens": bloqueados_itens,
    }


# =============================================================================
# MOTOR REVIT
# =============================================================================

def _dependentes_elemento(doc, elemento):
    """Dependentes (transitivos) que o Revit apaga junto ao excluir o elemento.

    Somente leitura, via ``GetDependentElements(None)`` em largura, sem
    repetir IDs e sem incluir o próprio elemento. Cada dependente volta como
    dict simples (id/nome/categoria) para a prévia mostrar o que sai junto.
    """
    dependentes = []
    if elemento is None:
        return dependentes
    visitados = set([_eid_int(elemento.Id)])
    fila = [elemento]
    while fila:
        atual = fila.pop(0)
        try:
            dep_ids = atual.GetDependentElements(None)
        except Exception:
            continue
        for dep_id in (dep_ids or []):
            did = _eid_int(dep_id)
            if did <= 0 or did in visitados:
                continue
            visitados.add(did)
            dep_el = None
            try:
                dep_el = doc.GetElement(dep_id)
            except Exception:
                dep_el = None
            nome = u""
            categoria = u""
            if dep_el is not None:
                try:
                    nome = unicode(dep_el.Name or u"")
                except Exception:
                    nome = u""
                try:
                    cat = dep_el.Category
                    categoria = unicode(cat.Name or u"") if cat is not None else u""
                except Exception:
                    categoria = u""
                fila.append(dep_el)
            dependentes.append({"id": did, "nome": nome, "categoria": categoria})
    dependentes.sort(key=lambda dep: dep["id"])
    return dependentes


def inspecionar_modelo_revit(doc, active_view=None):
    """Coleta achados de diagnóstico em modo 100% somente leitura."""
    achados = []
    if not HAS_REVIT or doc is None:
        return achados

    active_view_id = _eid_int(getattr(active_view, "Id", None))

    # 1) CADs importados / vinculados
    try:
        for imp in FilteredElementCollector(doc).OfClass(ImportInstance).WhereElementIsNotElementType():
            try:
                is_link = bool(getattr(imp, "IsLinked", False))
                nome = unicode(getattr(imp, "Name", u"") or u"CAD")
                achados.append({
                    "id": _eid_int(imp.Id),
                    "categoria": CAT_CAD_LINK if is_link else CAT_CAD_IMP,
                    "nome": nome,
                    "detalhe": u"Vínculo externo" if is_link else u"Importado no modelo",
                    "eh_vista_ativa": False,
                    "_elemento": imp,
                })
            except Exception:
                pass
    except Exception:
        pass

    # 2) Ambientes sem área / não colocados
    try:
        for rm in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            if not isinstance(rm, Room):
                continue
            area = 0.0
            try:
                area = float(rm.Area)
            except Exception:
                continue
            if area <= 1e-4:
                nome = unicode(getattr(rm, "Number", u"") or u"") + u" - " + unicode(getattr(rm, "Name", u"") or u"Ambiente")
                achados.append({
                    "id": _eid_int(rm.Id),
                    "categoria": CAT_ROOMS_VAZIOS,
                    "nome": nome.strip(u" -"),
                    "detalhe": u"Área = 0 ou não colocado",
                    "eh_vista_ativa": False,
                    "_elemento": rm,
                })
    except Exception:
        pass

    # 3) Vistas fora de prancha
    try:
        em_prancha = set()
        for vp in FilteredElementCollector(doc).OfClass(Viewport).WhereElementIsNotElementType():
            try:
                em_prancha.add(_eid_int(vp.ViewId))
            except Exception:
                pass
        for v in FilteredElementCollector(doc).OfClass(View).WhereElementIsNotElementType():
            try:
                if v.IsTemplate or isinstance(v, (ViewSheet, ViewSchedule)):
                    continue
                vt_nome = unicode(getattr(v, "ViewType", u"") or u"")
                if not _eh_vista_auditavel_fora_prancha(vt_nome):
                    continue
                vid = _eid_int(v.Id)
                if vid in em_prancha or vid == active_view_id:
                    continue
                achados.append({
                    "id": vid,
                    "categoria": CAT_VISTAS_SOLTAS,
                    "nome": unicode(v.Name or u"Vista"),
                    "detalhe": unicode(v.ViewType),
                    "eh_vista_ativa": False,
                    "_elemento": v,
                })
            except Exception:
                pass
    except Exception:
        pass

    # 4) Tipos de grupo sem instâncias
    try:
        for gt in FilteredElementCollector(doc).OfClass(GroupType):
            try:
                if gt.Groups is not None and gt.Groups.Size == 0:
                    achados.append({
                        "id": _eid_int(gt.Id),
                        "categoria": CAT_GRUPOS_VAZIOS,
                        "nome": unicode(getattr(gt, "Name", u"") or u"Grupo"),
                        "detalhe": u"0 instâncias colocadas",
                        "eh_vista_ativa": False,
                        "_elemento": gt,
                    })
            except Exception:
                pass
    except Exception:
        pass

    # Dependentes que sairiam junto na exclusão (prévia completa da limpeza).
    for item in achados:
        elemento = item.pop("_elemento", None)
        try:
            item["dependentes"] = _dependentes_elemento(doc, elemento)
        except Exception:
            item["dependentes"] = []

    return achados


def _nome_elemento_diag(el):
    """Nome robusto (Element.Name.__get__ pode falhar via .Name no IronPython)."""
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
                par = el.get_Parameter(bip)
                val = par.AsString() if par is not None else None
                if val:
                    return unicode(val)
            except Exception:
                pass
    return u""


def _contar_geometria(elemento, limite_objetos=LIMITE_OBJETOS_GEOMETRIA):
    """Faces/sólidos da geometria de um símbolo/instância, com teto de objetos.

    Somente leitura. GeometryInstance é expandida pela geometria do símbolo;
    ao atingir o teto, marca ``truncada`` em vez de travar a inspeção.
    """
    resultado = {"faces": 0, "solidos": 0, "objetos": 0, "truncada": False}
    if elemento is None or Options is None:
        return resultado
    try:
        geometria = elemento.get_Geometry(Options())
    except Exception:
        return resultado
    pilha = list(geometria or [])
    while pilha:
        if resultado["objetos"] >= limite_objetos:
            resultado["truncada"] = True
            break
        objeto = pilha.pop()
        resultado["objetos"] += 1
        faces = getattr(objeto, "Faces", None)
        if faces is not None:
            try:
                resultado["faces"] += int(faces.Size)
                resultado["solidos"] += 1
                continue
            except Exception:
                pass
        for metodo in ("GetSymbolGeometry", "GetInstanceGeometry"):
            fn = getattr(objeto, metodo, None)
            if fn is None:
                continue
            try:
                pilha.extend(list(fn() or []))
            except Exception:
                pass
            break
    return resultado


def coletar_familias_pesadas(doc, limite=LIMITE_FAMILIAS_RANKING):
    """Ranking somente leitura das famílias carregadas por peso estimado.

    Instâncias/tipos contam todas as famílias; a geometria é amostrada em até
    ``LIMITE_AMOSTRA_GEOMETRIA`` famílias (priorizando instâncias e tipos),
    sempre de 1 símbolo (fallback: 1 instância). Devolve ranking + metadados
    de amostragem para a UI/MCP declararem o limite.
    """
    vazio = {
        "familias_pesadas": [], "total_familias": 0,
        "geometria_amostrada_em": 0, "amostragem_parcial": False,
        "metrica": METRICA_PESO_FAMILIAS,
    }
    if not HAS_REVIT or doc is None:
        return vazio

    familias = {}
    try:
        for fam in FilteredElementCollector(doc).OfClass(Family):
            fid = _eid_int(fam.Id)
            if fid <= 0:
                continue
            categoria = u""
            try:
                cat = fam.FamilyCategory
                categoria = _nome_elemento_diag(cat) if cat is not None else u""
            except Exception:
                categoria = u""
            tipos = 0
            try:
                tipos = int(fam.GetFamilySymbolIds().Count)
            except Exception:
                tipos = 0
            familias[fid] = {
                "id": fid, "nome": _nome_elemento_diag(fam),
                "categoria": categoria, "instancias": 0, "tipos": tipos,
                "faces_amostradas": 0, "solidos_amostrados": 0,
                "aninhadas": 0, "geometria_amostrada": False,
                "geometria_truncada": False,
                "_simbolo": None, "_instancia": None, "_aninhadas_ids": set(),
            }
    except Exception:
        return vazio

    # Símbolos por família (fallback da contagem de tipos + alvo da geometria).
    try:
        for simbolo in FilteredElementCollector(doc).OfClass(FamilySymbol):
            try:
                fid = _eid_int(simbolo.Family.Id)
            except Exception:
                continue
            fam = familias.get(fid)
            if fam is None:
                continue
            if fam["_simbolo"] is None:
                fam["_simbolo"] = simbolo
    except Exception:
        pass

    # Instâncias colocadas e famílias aninhadas distintas (subcomponentes).
    try:
        for inst in FilteredElementCollector(doc).OfClass(
                FamilyInstance).WhereElementIsNotElementType():
            try:
                fid = _eid_int(inst.Symbol.Family.Id)
            except Exception:
                continue
            fam = familias.get(fid)
            if fam is None:
                continue
            fam["instancias"] += 1
            if fam["_instancia"] is None:
                fam["_instancia"] = inst
            try:
                for sub_id in (inst.GetSubComponentIds() or []):
                    sub = doc.GetElement(sub_id)
                    if sub is not None:
                        fam["_aninhadas_ids"].add(
                            _eid_int(sub.Symbol.Family.Id))
            except Exception:
                pass
    except Exception:
        pass

    for fam in familias.values():
        fam["aninhadas"] = len(fam.pop("_aninhadas_ids"))

    # Amostragem de geometria com teto: prioriza uso (instâncias, tipos).
    ordenadas = sorted(
        familias.values(),
        key=lambda f: (-f["instancias"], -f["tipos"], f["nome"].lower()))
    amostradas = 0
    for fam in ordenadas[:LIMITE_AMOSTRA_GEOMETRIA]:
        alvo = fam["_simbolo"] if fam["_simbolo"] is not None else fam["_instancia"]
        contagem = _contar_geometria(alvo)
        if contagem["faces"] == 0 and fam["_instancia"] is not None \
                and alvo is not fam["_instancia"]:
            contagem = _contar_geometria(fam["_instancia"])
        fam["faces_amostradas"] = contagem["faces"]
        fam["solidos_amostrados"] = contagem["solidos"]
        fam["geometria_truncada"] = contagem["truncada"]
        fam["geometria_amostrada"] = alvo is not None
        amostradas += 1
    for fam in familias.values():
        fam.pop("_simbolo", None)
        fam.pop("_instancia", None)

    return {
        "familias_pesadas": rankear_familias_pesadas(
            list(familias.values()), limite=limite),
        "total_familias": len(familias),
        "geometria_amostrada_em": amostradas,
        "amostragem_parcial": len(familias) > amostradas,
        "metrica": METRICA_PESO_FAMILIAS,
    }


def coletar_avisos_repetidos(doc, limite_grupos=LIMITE_GRUPOS_AVISOS):
    """Avisos atuais do documento (``GetWarnings``) agrupados, somente leitura."""
    if doc is None:
        return agrupar_avisos_repetidos([], limite_grupos=limite_grupos)
    avisos = []
    try:
        mensagens = doc.GetWarnings() or []
    except Exception:
        mensagens = []
    for msg in mensagens:
        descricao = u""
        try:
            descricao = unicode(msg.GetDescriptionText() or u"")
        except Exception:
            descricao = u""
        definicao = u""
        try:
            definicao = unicode(msg.GetFailureDefinitionId().Guid)
        except Exception:
            definicao = u""
        severidade = u""
        try:
            bruto = getattr(msg, "Severity", None)
            if bruto is not None:
                try:
                    severidade = unicode(bruto)
                except Exception:
                    severidade = unicode(bruto.ToString())
        except Exception:
            severidade = u""
        elementos = []
        adicionais = []
        try:
            elementos = [_eid_int(eid) for eid in (msg.GetFailingElements() or [])]
        except Exception:
            elementos = []
        try:
            adicionais = [_eid_int(eid)
                          for eid in (msg.GetAdditionalElements() or [])]
        except Exception:
            adicionais = []
        avisos.append({
            "descricao": descricao, "definicao_id": definicao,
            "severidade": severidade, "elementos": elementos,
            "elementos_adicionais": adicionais,
        })
    return agrupar_avisos_repetidos(avisos, limite_grupos=limite_grupos)


def inspecionar_peso_e_avisos(doc):
    """Famílias pesadas + avisos repetidos em um dict serializável."""
    resultado = coletar_familias_pesadas(doc)
    resultado["avisos_repetidos"] = coletar_avisos_repetidos(doc)
    return resultado


def selecionar_achados_no_revit(uidoc, ids):
    if not HAS_REVIT or uidoc is None or not ids:
        return 0
    lst = List[ElementId]()
    for eid_val in ids:
        try:
            lst.Add(_revit_id(eid_val))
        except Exception:
            pass
    uidoc.Selection.SetElementIds(lst)
    return lst.Count


def _revit_id(valor):
    # IronPython pode resolver um int Python como enum em vez do construtor numérico.
    return ElementId(Int64(valor) if hasattr(ElementId, "Value") else Int32(valor))


def executar_limpeza_lote(doc, ids, ids_aprovados=None, executores=None):
    """Remove os IDs fornecidos em Transaction única com SubTransaction isolada.

    ``ids`` são os alvos primários; ``ids_aprovados`` é o conjunto completo
    aprovado na prévia (primários + dependentes previstos). Se a exclusão de
    um item atingir qualquer ID fora desse conjunto, o item é revertido.
    Sem ``ids_aprovados``, só os próprios ``ids`` são aceitos.
    """
    execs = executores if isinstance(executores, dict) else {}
    res = {"removidos": 0, "erros": [], "ids_removidos": []}
    if not ids:
        return res

    aprovados = set(ids_aprovados) if ids_aprovados else set()
    aprovados.update(ids)
    removidos = set()
    t = Transaction(doc, u"AutoBIM - Limpeza Rápida do Modelo")
    if t.Start() != TransactionStatus.Started:
        raise RuntimeError(u"Não foi possível iniciar a limpeza.")
    try:
        for eid_val in ids:
            if eid_val in removidos:
                continue
            sub = SubTransaction(doc)
            try:
                if sub.Start() != TransactionStatus.Started:
                    raise RuntimeError(u"Não foi possível iniciar a exclusão do item.")
                if "deletar" in execs:
                    excluidos = execs["deletar"](doc, eid_val)
                else:
                    excluidos = doc.Delete(_revit_id(eid_val))
                excluidos = set(_eid_int(eid) for eid in excluidos)
                externos = excluidos - aprovados
                if externos:
                    raise RuntimeError(u"A exclusão afetaria IDs fora da prévia: {0}.".format(
                        u", ".join(unicode(eid) for eid in sorted(externos))))
                if eid_val not in excluidos:
                    raise RuntimeError(u"O elemento não foi excluído.")
                if sub.Commit() != TransactionStatus.Committed:
                    raise RuntimeError(u"A exclusão foi revertida pelo Revit.")
                removidos.update(excluidos)
            except Exception as ex:
                if sub.GetStatus() == TransactionStatus.Started:
                    sub.RollBack()
                res["erros"].append(u"ID {0}: {1}".format(eid_val, unicode(ex)))
        if t.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"A limpeza não foi confirmada pelo Revit.")
        res["removidos"] = len(removidos)
        res["ids_removidos"] = sorted(removidos)
    except Exception:
        try:
            if t.HasStarted():
                t.RollBack()
        except Exception:
            pass
        raise
    return res


# =============================================================================
# INTERFACE WPF (2 COLUNAS — TEMA AUTOBIM)
# =============================================================================

_ESTILOS_XAML = u"""
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,6"/>
        </Style>
        <Style x:Key="HintLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
"""

XAML_DIAGNOSTICO_MODELO = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM — Diagnóstico e Limpeza do Modelo"
        Width="940" Height="620" MinWidth="820" MinHeight="520"
        WindowStartupLocation="CenterScreen"
        Background="#F8FAFC"
        FontFamily="Segoe UI">
    <Window.Resources>""" + _ESTILOS_XAML + u"""
    </Window.Resources>
    <Grid>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" Background="#0F172A" Padding="20,14">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0">
                    <TextBlock Text="Diagnóstico e Limpeza Rápida do Modelo" FontSize="17" FontWeight="Bold" Foreground="#FFFFFF"/>
                    <TextBlock Text="Localize CADs, ambientes sem área, vistas soltas, grupos vazios, famílias pesadas e avisos repetidos."
                               FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0"/>
                </StackPanel>
                <Border Grid.Column="1" Background="#0284C7" CornerRadius="10" Padding="10,4" VerticalAlignment="Center">
                    <TextBlock Text="Auditoria" FontSize="11" FontWeight="SemiBold" Foreground="#FFFFFF"/>
                </Border>
            </Grid>
        </Border>

        <Grid Grid.Row="1" Margin="14,12,14,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="380"/>
                <ColumnDefinition Width="12"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <ScrollViewer Grid.Column="0" VerticalScrollBarVisibility="Auto">
                <StackPanel>
                    <Border Background="#F0F9FF" BorderBrush="#BAE6FD" BorderThickness="1" CornerRadius="10" Padding="14,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="SAÚDE DO MODELO" Style="{StaticResource SecTitle}"/>
                            <TextBlock x:Name="tx_saude" Text="100 / 100" FontSize="26" FontWeight="Bold" Foreground="#0C4A6E"/>
                            <TextBlock x:Name="tx_recs" Style="{StaticResource HintLabel}" Margin="0,4,0,0"/>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="CATEGORIAS INSPECIONADAS" Style="{StaticResource SecTitle}"/>
                            <StackPanel x:Name="sp_cats"/>
                            <CheckBox x:Name="ck_incluir_links" IsChecked="False" Margin="0,10,0,0"
                                      Content="Permitir excluir CADs vinculados (cuidado)"/>
                        </StackPanel>
                    </Border>


                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="FAMÍLIAS PESADAS (TOP)" Style="{StaticResource SecTitle}"/>
                            <StackPanel x:Name="sp_familias"/>
                            <TextBlock x:Name="tx_metrica_familias" Style="{StaticResource HintLabel}" Margin="0,6,0,0"/>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="AVISOS REPETIDOS" Style="{StaticResource SecTitle}"/>
                            <StackPanel x:Name="sp_avisos"/>
                        </StackPanel>
                    </Border>

                    <Button x:Name="btn_check" Content="AutoBIM Check" Margin="0,0,0,8"
                            Height="28" Background="#E0F2FE" BorderBrush="#0284C7" Foreground="#0C4A6E"/>
                    <Button x:Name="btn_reanalisar" Content="Reanalisar modelo" Height="28"
                            Background="#E0F2FE" BorderBrush="#0284C7" Foreground="#0C4A6E"
                            FontWeight="SemiBold" Cursor="Hand"/>
                </StackPanel>
            </ScrollViewer>

            <Border Grid.Column="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="ITENS ENCONTRADOS" Style="{StaticResource SecTitle}"/>
                    <ScrollViewer Grid.Row="1" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="sp_itens"/>
                    </ScrollViewer>
                </Grid>
            </Border>
        </Grid>

        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock Grid.Column="0" x:Name="tx_rodape" Text="0 item(ns) marcado(s)."
                           FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                <Button Grid.Column="1" x:Name="btn_fechar" Content="Fechar" Padding="14,7" Margin="0,0,8,0"
                        Background="#FFFFFF" BorderBrush="#CBD5E1" Foreground="#334155" Cursor="Hand"/>
                <Button Grid.Column="2" x:Name="btn_selecionar" Content="Selecionar no Revit" Padding="14,7" Margin="0,0,8,0"
                        Background="#F1F5F9" BorderBrush="#CBD5E1" Foreground="#0F172A" Cursor="Hand"/>
                <Button Grid.Column="3" x:Name="btn_limpar" Content="Limpar selecionados" Padding="16,7"
                        Background="#DC2626" BorderBrush="#DC2626" Foreground="#FFFFFF" FontWeight="SemiBold" Cursor="Hand"/>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


def _brush(hex_cor):
    return SolidColorBrush(ColorConverter.ConvertFromString(hex_cor))


class DiagnosticoModeloWindow(object):
    def __init__(self, doc, uidoc, view):
        self._doc = doc
        self._uidoc = uidoc
        self._view = view
        self._achados = []
        self._checks_cat = {}
        self._plano_atual = {"itens": [], "ids": [], "ids_aprovados": [],
                             "total_dependentes": 0, "bloqueados": 0}

        xaml = XAML_DIAGNOSTICO_MODELO
        try:
            ff = uit.obter_font_family_xaml()
            if ff:
                xaml = xaml.replace(u'FontFamily="Segoe UI"', u'FontFamily="' + ff + u'"', 1)
        except Exception:
            pass

        self.win = XamlReader.Parse(xaml)
        from Snippets._ui_theme import padronizar_janela
        padronizar_janela(self.win, (
            ("tx_saude", u"Confira o diagnóstico", u"Veja a pontuação e os grupos de ocorrências."),
            ("sp_itens", u"Revise os elementos", u"Marque os elementos que deseja selecionar ou limpar."),
            ("btn_limpar", u"Revise o lote de limpeza", u"A limpeza abre uma confirmação com os elementos marcados."),
        ))
        self._tx_saude = self.win.FindName("tx_saude")
        self._tx_recs = self.win.FindName("tx_recs")
        self._sp_cats = self.win.FindName("sp_cats")
        self._ck_links = self.win.FindName("ck_incluir_links")
        self._sp_itens = self.win.FindName("sp_itens")
        self._sp_familias = self.win.FindName("sp_familias")
        self._tx_metrica_familias = self.win.FindName("tx_metrica_familias")
        self._sp_avisos = self.win.FindName("sp_avisos")
        self._tx_rodape = self.win.FindName("tx_rodape")
        self._btn_sel = self.win.FindName("btn_selecionar")
        self._btn_limpar = self.win.FindName("btn_limpar")

        self.win.FindName("btn_check").Click += self._on_check
        self.win.FindName("btn_reanalisar").Click += lambda s, e: self._reanalisar()
        self._ck_links.Click += lambda s, e: self._atualizar_lista()
        self._btn_sel.Click += self._on_selecionar
        self._btn_limpar.Click += self._on_limpar
        self.win.FindName("btn_fechar").Click += lambda s, e: self.win.Close()

        self._reanalisar()

    def _on_check(self, sender, args):
        from Snippets import _autobim_check_ui
        try:
            _autobim_check_ui.abrir(self._doc, self._uidoc, self.win)
        except Exception as erro:
            forms.alert(unicode(erro), title=u"AutoBIM Check", warn_icon=True)

    def ShowDialog(self):
        return self.win.ShowDialog()

    def _reanalisar(self):
        self._achados = inspecionar_modelo_revit(self._doc, self._view)
        res = resumir_diagnostico(self._achados)
        self._tx_saude.Text = u"{0} / 100".format(res["indice_saude"])
        self._tx_recs.Text = u"\n".join([u"• " + r for r in res["recomendacoes"]])

        self._sp_cats.Children.Clear()
        self._checks_cat = {}
        for cat in CATEGORIAS:
            ck = CheckBox()
            ck.Content = u"{0} ({1})".format(ROTULOS_CATEGORIA[cat], res["por_categoria"][cat])
            ck.IsChecked = (res["por_categoria"][cat] > 0 and cat != CAT_CAD_LINK)
            ck.Margin = Thickness(0, 3, 0, 3)
            ck.Click += lambda s, e: self._atualizar_lista()
            self._sp_cats.Children.Add(ck)
            self._checks_cat[cat] = ck

        self._atualizar_peso_e_avisos()
        self._atualizar_lista()

    def _adicionar_card(self, painel, titulo, detalhe):
        bd = Border()
        bd.Background = _brush("#F8FAFC")
        bd.BorderBrush = _brush("#E2E8F0")
        bd.BorderThickness = Thickness(1)
        bd.CornerRadius = bd.CornerRadius.__class__(6)
        bd.Padding = Thickness(8, 5, 8, 5)
        bd.Margin = Thickness(0, 0, 0, 4)
        sp = StackPanel()
        tb_n = TextBlock()
        tb_n.Text = titulo
        tb_n.FontSize = 11.5
        tb_n.Foreground = _brush("#0F172A")
        tb_n.TextWrapping = TextWrapping.Wrap
        tb_d = TextBlock()
        tb_d.Text = detalhe
        tb_d.FontSize = 10.5
        tb_d.Foreground = _brush("#64748B")
        tb_d.TextWrapping = TextWrapping.Wrap
        sp.Children.Add(tb_n)
        sp.Children.Add(tb_d)
        bd.Child = sp
        painel.Children.Add(bd)

    def _atualizar_peso_e_avisos(self):
        try:
            dados = inspecionar_peso_e_avisos(self._doc)
        except Exception:
            dados = {"familias_pesadas": [], "total_familias": 0,
                     "geometria_amostrada_em": 0, "amostragem_parcial": False,
                     "metrica": METRICA_PESO_FAMILIAS,
                     "avisos_repetidos": agrupar_avisos_repetidos([])}
        self._sp_familias.Children.Clear()
        familias = dados.get("familias_pesadas") or []
        if not familias:
            tb = TextBlock()
            tb.Text = u"Nenhuma família carregada."
            tb.Foreground = _brush("#64748B")
            tb.FontSize = 11.5
            self._sp_familias.Children.Add(tb)
        for fam in familias[:8]:
            detalhe = u"{0} · peso {1} · {2} inst. · {3} tipos · {4} faces".format(
                fam.get("categoria") or u"sem categoria",
                fam.get("peso_estimado"), fam.get("instancias"),
                fam.get("tipos"), fam.get("faces_amostradas"))
            if fam.get("sinalizacoes"):
                detalhe += u" · " + u", ".join(fam["sinalizacoes"])
            self._adicionar_card(
                self._sp_familias,
                u"{0}. {1}".format(fam.get("posicao"), fam.get("nome")),
                detalhe)
        metrica = unicode(dados.get("metrica") or u"")
        if dados.get("amostragem_parcial"):
            metrica += u" Amostragem parcial: {0} de {1} famílias.".format(
                dados.get("geometria_amostrada_em"), dados.get("total_familias"))
        self._tx_metrica_familias.Text = metrica

        avisos = dados.get("avisos_repetidos") or {}
        self._sp_avisos.Children.Clear()
        grupos = avisos.get("grupos") or []
        if not grupos:
            tb = TextBlock()
            tb.Text = u"Nenhum aviso no documento."
            tb.Foreground = _brush("#64748B")
            tb.FontSize = 11.5
            self._sp_avisos.Children.Add(tb)
        for grupo in grupos[:8]:
            detalhe = u"{0}x · {1} elemento(s)".format(
                grupo.get("ocorrencias"), grupo.get("total_elementos"))
            if grupo.get("elementos_exemplo"):
                detalhe += u" · IDs " + u", ".join(
                    unicode(eid) for eid in grupo["elementos_exemplo"][:5])
            self._adicionar_card(
                self._sp_avisos,
                grupo.get("descricao") or u"Aviso sem descrição", detalhe)

    def _atualizar_lista(self):
        cats = [c for c, ck in self._checks_cat.items() if bool(ck.IsChecked)]
        self._plano_atual = planejar_limpeza(
            self._achados, cats, incluir_vinculos=bool(self._ck_links.IsChecked)
        )
        self._sp_itens.Children.Clear()
        itens = self._plano_atual["itens"]
        if not itens:
            tb = TextBlock()
            tb.Text = u"Nenhum item elegível para as categorias selecionadas."
            tb.Foreground = _brush("#64748B")
            tb.FontSize = 11.5
            self._sp_itens.Children.Add(tb)
        else:
            for it in itens:
                bd = Border()
                bd.Background = _brush("#F8FAFC")
                bd.BorderBrush = _brush("#E2E8F0")
                bd.BorderThickness = Thickness(1)
                bd.CornerRadius = bd.CornerRadius.__class__(6)
                bd.Padding = Thickness(8, 5, 8, 5)
                bd.Margin = Thickness(0, 0, 0, 4)
                sp = StackPanel()
                tb_n = TextBlock()
                tb_n.Text = u"{0}  (ID {1})".format(it["nome"], it["id"])
                tb_n.FontSize = 11.5
                tb_n.Foreground = _brush("#0F172A")
                tb_d = TextBlock()
                qtd_dep = len(it.get("dependentes") or [])
                detalhe = u"{0} · {1}".format(ROTULOS_CATEGORIA[it["categoria"]], it["detalhe"])
                if qtd_dep:
                    detalhe += u" · +{0} dependente(s) removido(s) junto".format(qtd_dep)
                tb_d.Text = detalhe
                tb_d.FontSize = 10.5
                tb_d.Foreground = _brush("#64748B")
                sp.Children.Add(tb_n)
                sp.Children.Add(tb_d)
                bd.Child = sp
                self._sp_itens.Children.Add(bd)

        n = len(self._plano_atual["ids"])
        self._btn_sel.IsEnabled = n > 0
        self._btn_limpar.IsEnabled = n > 0 and forms is not None
        total_dep = int(self._plano_atual.get("total_dependentes") or 0)
        self._tx_rodape.Text = u"{0} item(ns) + {1} dependente(s) para revisão/limpeza.".format(n, total_dep)

    def _on_selecionar(self, sender, args):
        n = selecionar_achados_no_revit(self._uidoc, self._plano_atual["ids"])
        if forms is not None:
            forms.alert(u"{0} elemento(s) selecionado(s) no Revit.".format(n), title=u"Diagnóstico do Modelo")

    def _on_limpar(self, sender, args):
        ids = tuple(self._plano_atual["ids"])
        if not ids or forms is None:
            return
        ids_aprovados = tuple(self._plano_atual.get("ids_aprovados") or ids)
        total_dep = int(self._plano_atual.get("total_dependentes") or 0)
        ok = forms.alert(
            u"Excluir os {0} elemento(s) da prévia, mais {1} dependente(s) "
            u"que o Revit remove junto?\nVocê pode desfazer a limpeza com Ctrl+Z.".format(
                len(ids), total_dep),
            title=u"Confirmar Limpeza",
            yes=True,
            no=True,
            ok=False,
        )
        if not ok:
            return
        try:
            res = executar_limpeza_lote(self._doc, ids, ids_aprovados=ids_aprovados)
        except Exception as ex:
            forms.alert(unicode(ex), title=u"Diagnóstico do Modelo", warn_icon=True)
            return
        msg = u"Limpeza concluída!\n\n✔ Removidos: {0}".format(res["removidos"])
        if res["erros"]:
            msg += u"\n⚠ Não removidos: {0}\n".format(len(res["erros"])) + u"\n".join(res["erros"][:5])
        forms.alert(msg, title=u"Diagnóstico do Modelo", warn_icon=bool(res["erros"]))
        self._reanalisar()


def run(doc, uidoc, view):
    if not HAS_REVIT or not HAS_WPF:
        return
    win = DiagnosticoModeloWindow(doc, uidoc, view)
    win.ShowDialog()

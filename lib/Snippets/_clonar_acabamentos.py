# -*- coding: utf-8 -*-
"""Clonar Acabamentos entre Ambientes — motor Revit e UI WPF 2 colunas.

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
Reutiliza o contrato e o planejador de Snippets._receita_ambiente.
"""

import codecs
import json
import math
import os

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
    clr.AddReference("WindowsBase")
except Exception:
    pass

try:
    from System.Collections.Generic import List
    from System.Windows import Thickness, Visibility
    from System.Windows.Controls import Border, CheckBox, Grid, StackPanel, TextBlock
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import ColorConverter, SolidColorBrush
    HAS_WPF = True
except Exception:
    List = None
    Thickness = None
    Visibility = None
    Border = None
    CheckBox = None
    Grid = None
    StackPanel = None
    TextBlock = None
    XamlReader = None
    ColorConverter = None
    SolidColorBrush = None
    HAS_WPF = False

try:
    from Autodesk.Revit.DB import (
        BooleanOperationsType,
        BooleanOperationsUtils,
        BuiltInCategory,
        BuiltInParameter,
        Ceiling,
        CeilingType,
        Curve,
        CurveLoop,
        Element,
        ElementId,
        FamilyInstance,
        FamilySymbol,
        FilteredElementCollector,
        Floor,
        FloorType,
        GeometryCreationUtilities,
        IFailuresPreprocessor,
        JoinGeometryUtils,
        Level,
        Line,
        LocationCurve,
        Material,
        Opening,
        Options,
        PlanarFace,
        Solid,
        SpatialElementBoundaryLocation,
        SpatialElementBoundaryOptions,
        SubTransaction,
        Transaction,
        TransactionStatus,
        Transform,
        ViewDetailLevel,
        Wall,
        WallKind,
        WallSweep,
        WallType,
        XYZ,
    )
    from Autodesk.Revit.DB.Architecture import Room
    HAS_REVIT = True
except Exception:
    BooleanOperationsType = None
    BooleanOperationsUtils = None
    BuiltInCategory = None
    BuiltInParameter = None
    Ceiling = None
    CeilingType = None
    Curve = None
    CurveLoop = None
    Element = None
    ElementId = None
    FamilyInstance = None
    FamilySymbol = None
    FilteredElementCollector = None
    Floor = None
    FloorType = None
    GeometryCreationUtilities = None
    JoinGeometryUtils = None
    Level = None
    Line = None
    LocationCurve = None
    Material = None
    Opening = None
    Options = None
    PlanarFace = None
    Solid = None
    SpatialElementBoundaryLocation = None
    SpatialElementBoundaryOptions = None
    SubTransaction = None
    Transaction = None
    Transform = None
    ViewDetailLevel = None
    Wall = None
    WallKind = None
    WallSweep = None
    WallType = None
    XYZ = None
    Room = None
    HAS_REVIT = False

    class IFailuresPreprocessor(object):
        pass

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._receita_ambiente as ra
import Snippets._ui_search as uis
import Snippets._ui_theme as uit

try:
    import Snippets._finishes_ceilings as fc
except Exception:
    fc = None

try:
    reload(ra)
    reload(uis)
    reload(uit)
    if fc is not None:
        reload(fc)
except Exception:
    pass

FT = 1.0 / 0.3048
FT_TO_M = 0.3048
FT_TO_CM = 30.48
FT2_TO_M2 = 0.09290304
CM_TO_FT = 0.01 * FT
OVERLAP_INTERNO = 0.03 * FT
MIN_LARGURA_VAO = 0.05 * FT

SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_clonar_acabamentos_settings.json")


def carregar_preferencias():
    try:
        if os.path.exists(SETTINGS_PATH):
            with codecs.open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def salvar_preferencias(dados):
    try:
        atual = carregar_preferencias()
        if isinstance(dados, dict):
            atual.update(dados)
        with codecs.open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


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


def _ename(el):
    if el is None:
        return u""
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
    try:
        p = el.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_NAME)
        if p and p.HasValue and p.AsString():
            return unicode(p.AsString())
    except Exception:
        pass
    try:
        p = el.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        if p and p.HasValue and p.AsString():
            return unicode(p.AsString())
    except Exception:
        pass
    return u""


def _nome_ambiente(room):
    if room is None:
        return u""
    try:
        p_nome = room.get_Parameter(BuiltInParameter.ROOM_NAME)
        nome = unicode(p_nome.AsString()) if (p_nome and p_nome.AsString()) else u""
    except Exception:
        nome = _ename(room)
    try:
        num = unicode(room.Number or u"")
    except Exception:
        num = u""
    if num and nome:
        return u"{0} - {1}".format(num, nome)
    return nome or num or u"Ambiente {0}".format(_eid_int(getattr(room, "Id", None)))


def _area_elemento_ft2(el):
    try:
        p = el.get_Parameter(BuiltInParameter.HOST_AREA_COMPUTED)
        if p and p.HasValue:
            val = float(p.AsDouble())
            if val > 0.0:
                return val
    except Exception:
        pass
    try:
        bb = el.get_BoundingBox(None)
        if bb is not None:
            dx = max(0.0, float(bb.Max.X - bb.Min.X))
            dy = max(0.0, float(bb.Max.Y - bb.Min.Y))
            return dx * dy
    except Exception:
        pass
    return 0.0


def _bbox_contem_xy(bb, px, py, tol=0.05):
    if bb is None:
        return False
    return (
        bb.Min.X - tol <= px <= bb.Max.X + tol
        and bb.Min.Y - tol <= py <= bb.Max.Y + tol
    )


def _top_z_floor(fl, bb):
    if bb is None:
        return 0.0
    top_z = float(bb.Max.Z)
    try:
        opt = Options()
        opt.DetailLevel = ViewDetailLevel.Coarse
        geom = fl.get_Geometry(opt)
        if geom:
            melhor = None
            for obj in geom:
                if isinstance(obj, Solid) and obj.Volume > 1e-6:
                    for face in obj.Faces:
                        if isinstance(face, PlanarFace) and face.FaceNormal.Z > 0.9:
                            fz = float(face.Origin.Z)
                            if melhor is None or fz > melhor:
                                melhor = fz
            if melhor is not None:
                top_z = melhor
    except Exception:
        pass
    return top_z


def _tipo_info(doc, el):
    type_id = None
    tipo = None
    tipo_nome = u""
    fam_nome = u""
    try:
        type_id = el.GetTypeId()
        if type_id is not None and doc is not None:
            tipo = doc.GetElement(type_id)
    except Exception:
        pass
    if tipo is not None:
        tipo_nome = _ename(tipo)
        try:
            fam = getattr(tipo, "Family", None)
            if fam is not None:
                fam_nome = _ename(fam)
        except Exception:
            pass
        if not fam_nome:
            try:
                fam_nome = unicode(getattr(tipo, "FamilyName", u"") or u"")
            except Exception:
                fam_nome = u""
    return (type_id, tipo, fam_nome, tipo_nome)


def _e_piso_estrutural(fl):
    try:
        p = fl.get_Parameter(BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL)
        if p and p.HasValue:
            return int(p.AsInteger()) == 1
    except Exception:
        pass
    return False


def _e_room_bounding_ativo(wall):
    try:
        p = wall.get_Parameter(BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
        if p and p.HasValue:
            return int(p.AsInteger()) == 1
    except Exception:
        pass
    return True


def _altura_parede_ft(wall):
    try:
        p = wall.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM)
        if p and p.HasValue and p.AsDouble() > 0.0:
            return float(p.AsDouble())
    except Exception:
        pass
    try:
        bb = wall.get_BoundingBox(None)
        if bb is not None:
            return max(0.0, float(bb.Max.Z - bb.Min.Z))
    except Exception:
        pass
    return 0.0


def _offset_base_parede_ft(wall):
    try:
        p = wall.get_Parameter(BuiltInParameter.WALL_BASE_OFFSET)
        if p and p.HasValue:
            return float(p.AsDouble())
    except Exception:
        pass
    return 0.0


def _ler_param_double_nomes(el, nomes, default=0.0):
    if el is None:
        return default
    for nm in nomes:
        try:
            p = el.LookupParameter(nm)
            if p and p.HasValue:
                val = float(p.AsDouble())
                if val != 0.0:
                    return val
        except Exception:
            pass
    return default


def _ler_material_nome(doc, el, tipo):
    for obj in (el, tipo):
        if obj is None:
            continue
        try:
            for p in obj.Parameters:
                try:
                    nm = unicode(p.Definition.Name or u"").lower()
                    if u"material" in nm and p.HasValue:
                        mid = p.AsElementId()
                        if mid is not None and _eid_int(mid) > 0:
                            mat = doc.GetElement(mid)
                            if mat is not None:
                                return _ename(mat)
                except Exception:
                    pass
        except Exception:
            pass
    return u""


def _tem_face_pintada(doc, el):
    if doc is None or el is None:
        return False
    try:
        opt = Options()
        opt.DetailLevel = ViewDetailLevel.Coarse
        geom = el.get_Geometry(opt)
        if not geom:
            return False
        for obj in geom:
            if isinstance(obj, Solid) and obj.Volume > 1e-6:
                for face in obj.Faces:
                    try:
                        if doc.IsPainted(el.Id, face):
                            return True
                    except Exception:
                        pass
    except Exception:
        pass
    return False


# =============================================================================
# CACHE E INSPEÇÃO DO DOCUMENTO
# =============================================================================

def construir_cache_documento(doc):
    """Coleta em uma única passada os elementos candidatos a acabamento."""
    cache = {
        "floors": [],
        "ceilings": [],
        "walls": [],
        "curve_fams": [],
        "wall_sweeps": [],
    }
    if not HAS_REVIT or doc is None:
        return cache

    try:
        for fl in FilteredElementCollector(doc).OfClass(Floor).WhereElementIsNotElementType():
            try:
                bb = fl.get_BoundingBox(None)
                if bb is None:
                    continue
                cache["floors"].append({
                    "el": fl,
                    "id": _eid_int(fl.Id),
                    "bb": bb,
                    "top_z": _top_z_floor(fl, bb),
                    "area_ft2": _area_elemento_ft2(fl),
                    "is_structural": _e_piso_estrutural(fl),
                })
            except Exception:
                pass
    except Exception:
        pass

    try:
        for ceil in FilteredElementCollector(doc).OfClass(Ceiling).WhereElementIsNotElementType():
            try:
                bb = ceil.get_BoundingBox(None)
                if bb is None:
                    continue
                cache["ceilings"].append({
                    "el": ceil,
                    "id": _eid_int(ceil.Id),
                    "bb": bb,
                    "area_ft2": _area_elemento_ft2(ceil),
                })
            except Exception:
                pass
    except Exception:
        pass

    try:
        for w in FilteredElementCollector(doc).OfClass(Wall).WhereElementIsNotElementType():
            try:
                wt = w.WallType
                if wt is None or wt.Kind != WallKind.Basic:
                    continue
                loc = w.Location
                if not isinstance(loc, LocationCurve):
                    continue
                crv = loc.Curve
                if not isinstance(crv, Line):
                    continue
                bb = w.get_BoundingBox(None)
                if bb is None:
                    continue
                p0 = crv.GetEndPoint(0)
                p1 = crv.GetEndPoint(1)
                cache["walls"].append({
                    "el": w,
                    "id": _eid_int(w.Id),
                    "bb": bb,
                    "p0": (float(p0.X), float(p0.Y)),
                    "p1": (float(p1.X), float(p1.Y)),
                    "width": float(w.Width),
                    "height_ft": _altura_parede_ft(w),
                    "base_off_ft": _offset_base_parede_ft(w),
                    "room_bounding": _e_room_bounding_ativo(w),
                })
            except Exception:
                pass
    except Exception:
        pass

    try:
        for fi in FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
            try:
                loc = fi.Location
                if not isinstance(loc, LocationCurve):
                    continue
                crv = loc.Curve
                if not isinstance(crv, Line):
                    continue
                bb = fi.get_BoundingBox(None)
                if bb is None:
                    continue
                p0 = crv.GetEndPoint(0)
                p1 = crv.GetEndPoint(1)
                cache["curve_fams"].append({
                    "el": fi,
                    "id": _eid_int(fi.Id),
                    "bb": bb,
                    "p0": (float(p0.X), float(p0.Y)),
                    "p1": (float(p1.X), float(p1.Y)),
                })
            except Exception:
                pass
    except Exception:
        pass

    try:
        for ws in FilteredElementCollector(doc).OfClass(WallSweep).WhereElementIsNotElementType():
            try:
                bb = ws.get_BoundingBox(None)
                if bb is not None:
                    cache["wall_sweeps"].append({"el": ws, "id": _eid_int(ws.Id), "bb": bb})
            except Exception:
                pass
    except Exception:
        pass

    return cache


def _coletar_loops_finish(room):
    """Retorna lista de loops do ambiente (cada item: dict com p0, p1, inward, length, elem_id)."""
    if fc is not None and hasattr(fc, "_coletar_loops_ambiente"):
        try:
            loops = fc._coletar_loops_ambiente(room, incluir_ilhas=True)
            if loops:
                return loops
        except Exception:
            pass

    opts = SpatialElementBoundaryOptions()
    opts.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    seg_lists = room.GetBoundarySegments(opts)
    if not seg_lists:
        return []

    out = []
    for l_idx, sl in enumerate(seg_lists):
        pts = []
        raw = []
        for seg in sl:
            crv = seg.GetCurve()
            if crv is None:
                continue
            p0 = crv.GetEndPoint(0)
            p1 = crv.GetEndPoint(1)
            pts.append((float(p0.X), float(p0.Y)))
            raw.append((p0, p1, seg.ElementId))
        if len(raw) < 3:
            continue
        area_s = ra._area_assinada_2d(pts)
        # Loop 0 CCW, ilhas CW => normal esquerda (+90 CCW) aponta sempre para dentro
        quer_ccw = (l_idx == 0)
        precisa_inv = (area_s < 0.0) if quer_ccw else (area_s > 0.0)
        if precisa_inv:
            raw = [(p1, p0, eid) for (p0, p1, eid) in reversed(raw)]

        loop = []
        for p0, p1, eid in raw:
            dx = p1.X - p0.X
            dy = p1.Y - p0.Y
            comp = math.sqrt(dx * dx + dy * dy)
            if comp < 1e-6:
                continue
            tx = dx / comp
            ty = dy / comp
            loop.append({
                "p0": p0,
                "p1": p1,
                "t": XYZ(tx, ty, 0.0),
                "inward": XYZ(-ty, tx, 0.0),
                "length": comp,
                "elem_id": eid,
            })
        if len(loop) >= 3:
            out.append(loop)
    return out


def _base_z_room(doc, room):
    lvl_elev = 0.0
    base_off = 0.0
    try:
        lvl = doc.GetElement(room.LevelId)
        if lvl is not None:
            lvl_elev = float(lvl.Elevation)
    except Exception:
        pass
    try:
        p = room.get_Parameter(BuiltInParameter.ROOM_LOWER_OFFSET)
        if p and p.HasValue:
            base_off = float(p.AsDouble())
    except Exception:
        pass
    return (lvl_elev, lvl_elev + base_off)


def _top_z_room(room, base_z):
    try:
        p_h = room.get_Parameter(BuiltInParameter.ROOM_HEIGHT)
        if p_h and p_h.HasValue and p_h.AsDouble() > 1.0:
            return base_z + float(p_h.AsDouble())
    except Exception:
        pass
    try:
        bb = room.get_BoundingBox(None)
        if bb is not None and bb.Max.Z > base_z + 1.0:
            return float(bb.Max.Z)
    except Exception:
        pass
    return base_z + 4.50 * FT


def _estimar_tabica_cm(ceiling_bb, outer_pts):
    if ceiling_bb is None or not outer_pts:
        return 0.0
    xs = [p[0] for p in outer_pts]
    ys = [p[1] for p in outer_pts]
    dx_min = abs(float(ceiling_bb.Min.X) - min(xs))
    dx_max = abs(max(xs) - float(ceiling_bb.Max.X))
    dy_min = abs(float(ceiling_bb.Min.Y) - min(ys))
    dy_max = abs(max(ys) - float(ceiling_bb.Max.Y))
    recuos = [d for d in (dx_min, dx_max, dy_min, dy_max) if 0.0 <= d <= 0.15 * FT]
    if not recuos:
        return 0.0
    media_cm = (sum(recuos) / float(len(recuos))) * FT_TO_CM
    if media_cm < 0.5:
        return 0.0
    return round(media_cm, 1)


def inspecionar_ambiente_revit(doc, room, cache=None):
    """Detecta piso, forro, revestimento e rodapé pertencentes ao Room."""
    rid = _eid_int(getattr(room, "Id", None))
    nome = _nome_ambiente(room)
    area_ft2 = 0.0
    try:
        area_ft2 = float(room.Area)
    except Exception:
        area_ft2 = 0.0
    area_m2 = area_ft2 * FT2_TO_M2

    info = {
        "room_id": rid,
        "room": room,
        "nome": nome,
        "area_ft2": area_ft2,
        "area_m2": area_m2,
        "valido": area_ft2 > 1e-4,
        "diagnostico": [],
        "existentes": {
            "piso": {"existe": False, "element_ids": [], "compartilhado": False, "tipo_nome": u""},
            "forro": {"existe": False, "element_ids": [], "compartilhado": False, "tipo_nome": u""},
            "revestimento": {"existe": False, "element_ids": [], "compartilhado": False, "tipo_nome": u""},
            "rodape": {"existe": False, "element_ids": [], "compartilhado": False, "tipo_nome": u""},
        },
        "detectados": {},
    }
    if not info["valido"]:
        info["diagnostico"].append(u"Ambiente '{0}' sem área válida.".format(nome))
        return info

    if cache is None:
        cache = construir_cache_documento(doc)

    lvl_elev, base_z = _base_z_room(doc, room)
    top_z = _top_z_room(room, base_z)
    loops = _coletar_loops_finish(room)
    if not loops:
        info["valido"] = False
        info["diagnostico"].append(u"Ambiente '{0}' sem contorno delimitante.".format(nome))
        return info

    outer_loop = loops[0]
    outer_pts = [(float(e["p0"].X), float(e["p0"].Y)) for e in outer_loop]
    ilhas_pts = [
        [(float(e["p0"].X), float(e["p0"].Y)) for e in lp]
        for lp in loops[1:]
    ]
    sample_pts = ra.gerar_pontos_amostra_poligono(outer_pts, ilhas=ilhas_pts)
    if not sample_pts:
        loc = getattr(room, "Location", None)
        if loc is not None and hasattr(loc, "Point"):
            sample_pts = [(float(loc.Point.X), float(loc.Point.Y))]

    perim_total = 0.0
    host_wall_ids = set()
    for e in outer_loop:
        perim_total += float(e["length"])
        eid_w = _eid_int(e.get("elem_id"))
        if eid_w > 0:
            host_wall_ids.add(eid_w)

    # ------------------------------------------------------------------
    # 1) PISO
    # ------------------------------------------------------------------
    topo_piso_z = base_z
    z_piso_min = base_z - 0.15 * FT
    z_piso_max = base_z + 0.50 * FT
    melhor_piso = None
    melhor_score = None
    for cand in cache.get("floors", []):
        tz = cand["top_z"]
        if tz < z_piso_min or tz > z_piso_max:
            continue
        bb = cand["bb"]
        acertos = 0
        for px, py in sample_pts:
            if _bbox_contem_xy(bb, px, py, tol=0.05):
                acertos += 1
        if acertos == 0:
            continue
        hit_ratio = float(acertos) / float(len(sample_pts)) if sample_pts else 0.0
        score, compartilhado = ra.pontuar_candidato_piso(
            {
                "is_structural": cand["is_structural"],
                "hit_ratio": hit_ratio,
                "elem_area": cand["area_ft2"],
                "top_z": tz,
            },
            area_ft2,
            base_z,
        )
        if melhor_score is None or score > melhor_score:
            melhor_score = score
            melhor_piso = (cand, compartilhado or cand.get("is_structural", False))

    if melhor_piso is not None:
        fl_cand, fl_comp = melhor_piso
        fl_el = fl_cand["el"]
        _, _, _, fl_tipo_nome = _tipo_info(doc, fl_el)
        off_ft = 0.0
        try:
            p_off = fl_el.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
            if p_off and p_off.HasValue:
                off_ft = float(p_off.AsDouble())
        except Exception:
            pass
        topo_piso_z = fl_cand["top_z"]
        info["existentes"]["piso"] = {
            "existe": True,
            "element_ids": [fl_cand["id"]],
            "compartilhado": fl_comp,
            "tipo_nome": fl_tipo_nome,
        }
        info["detectados"]["piso"] = {
            "ativo": True,
            "tipo_nome": fl_tipo_nome,
            "offset_cm": round(off_ft * FT_TO_CM, 1),
            "modo_portas": ra.MODO_PORTAS_SEM,
            "contorno": u"finish",
            "soleira_tipo_nome": u"",
        }
        if fl_comp:
            info["diagnostico"].append(
                u"Piso '{0}' parece compartilhado com outros ambientes.".format(fl_tipo_nome)
            )

    # ------------------------------------------------------------------
    # 2) FORRO
    # ------------------------------------------------------------------
    z_ceil_min = base_z + 1.50 * FT
    z_ceil_max = max(top_z + 1.00 * FT, base_z + 4.50 * FT)
    ceils_hit = []
    for cand in cache.get("ceilings", []):
        bb = cand["bb"]
        if bb.Max.Z < z_ceil_min or bb.Min.Z > z_ceil_max:
            continue
        acertos = 0
        for px, py in sample_pts:
            if _bbox_contem_xy(bb, px, py, tol=0.05):
                acertos += 1
        if acertos == 0:
            continue
        hit_ratio = float(acertos) / float(len(sample_pts)) if sample_pts else 0.0
        comp = ra.eh_elemento_compartilhado(cand["area_ft2"], area_ft2)
        ceils_hit.append((hit_ratio, -abs(cand["area_ft2"] - area_ft2), cand, comp))

    if ceils_hit:
        ceils_hit.sort(reverse=True)
        _, _, c_cand, c_comp = ceils_hit[0]
        c_el = c_cand["el"]
        _, _, _, c_tipo_nome = _tipo_info(doc, c_el)
        h_ft = 2.60 * FT
        try:
            p_h = c_el.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM)
            if p_h and p_h.HasValue:
                h_ft = float(p_h.AsDouble())
        except Exception:
            h_ft = max(1.0, float(c_cand["bb"].Min.Z) - lvl_elev)
        tabica_cm = _estimar_tabica_cm(c_cand["bb"], outer_pts)
        info["existentes"]["forro"] = {
            "existe": True,
            "element_ids": [c_cand["id"]],
            "compartilhado": c_comp,
            "tipo_nome": c_tipo_nome,
        }
        info["detectados"]["forro"] = {
            "ativo": True,
            "tipo_nome": c_tipo_nome,
            "altura_m": round(h_ft * FT_TO_M, 2),
            "tabica_cm": tabica_cm,
        }
        if len(ceils_hit) > 1:
            info["diagnostico"].append(
                u"Múltiplos forros ({0}) sobre o ambiente — considerado o de maior cobertura.".format(len(ceils_hit))
            )
        if c_comp:
            info["diagnostico"].append(
                u"Forro '{0}' parece compartilhado com outros ambientes.".format(c_tipo_nome)
            )

    # ------------------------------------------------------------------
    # 3) REVESTIMENTO E RODAPÉ (MODO PAREDE)
    # ------------------------------------------------------------------
    rev_grupos = {}
    rod_parede_grupos = {}
    for wc in cache.get("walls", []):
        if wc["id"] in host_wall_ids:
            continue
        bb = wc["bb"]
        if bb.Max.Z < base_z - 0.15 * FT or bb.Min.Z > top_z + 0.50 * FT:
            continue
        # Ignorar paredes delimitantes muito espessas não unidas
        w_el = wc["el"]
        melhor_ov = 0.0
        for edge in outer_loop:
            res = ra.avaliar_segmento_parede_adjacente(
                edge["p0"],
                edge["p1"],
                edge["inward"],
                wc["p0"],
                wc["p1"],
                wc["width"],
            )
            if res is None:
                continue
            unida_host = False
            host_id_e = _eid_int(edge.get("elem_id"))
            if host_id_e > 0:
                try:
                    host_el = doc.GetElement(edge["elem_id"])
                    if host_el is not None and JoinGeometryUtils.AreElementsJoined(doc, host_el, w_el):
                        unida_host = True
                except Exception:
                    pass
            if wc["room_bounding"] and not unida_host:
                continue
            if res["overlap_ft"] > melhor_ov:
                melhor_ov = res["overlap_ft"]

        if melhor_ov <= 0.0:
            continue

        altura_m = wc["height_ft"] * FT_TO_M
        classe = ra.classificar_parede_acabamento(altura_m)
        _, _, _, w_tipo_nome = _tipo_info(doc, w_el)
        alvo = rod_parede_grupos if classe == "rodape" else rev_grupos
        grp = alvo.get(w_tipo_nome)
        if grp is None:
            grp = {
                "tipo_nome": w_tipo_nome,
                "ids": [],
                "ov_total": 0.0,
                "altura_m": altura_m,
                "base_off_m": wc["base_off_ft"] * FT_TO_M,
                "esp_cm": wc["width"] * FT_TO_CM,
                "room_bounding": wc["room_bounding"],
            }
            alvo[w_tipo_nome] = grp
        if wc["id"] not in grp["ids"]:
            grp["ids"].append(wc["id"])
            grp["ov_total"] += melhor_ov

    if rev_grupos:
        melhor_rev = sorted(rev_grupos.values(), key=lambda g: g["ov_total"], reverse=True)[0]
        cob = min(1.0, melhor_rev["ov_total"] / perim_total) if perim_total > 1e-6 else 0.0
        parcial = cob < 0.85
        info["existentes"]["revestimento"] = {
            "existe": True,
            "element_ids": list(melhor_rev["ids"]),
            "compartilhado": False,
            "tipo_nome": melhor_rev["tipo_nome"],
        }
        info["detectados"]["revestimento"] = {
            "ativo": True,
            "tipo_nome": melhor_rev["tipo_nome"],
            "altura_m": round(melhor_rev["altura_m"], 2),
            "offset_base_m": round(melhor_rev["base_off_m"], 2),
            "unir_hospedeira": True,
            "desativar_room_bounding": not melhor_rev["room_bounding"],
            "origem_parcial": parcial,
            "cobertura_origem": round(cob, 3),
        }
        if parcial:
            info["diagnostico"].append(
                u"Revestimento cobre cerca de {0}% do perímetro da origem.".format(int(round(cob * 100.0)))
            )

    # ------------------------------------------------------------------
    # 4) RODAPÉ (MODO FAMÍLIA BASEADA EM LINHA ou PAREDE FINA)
    # ------------------------------------------------------------------
    rod_fam_grupos = {}
    z_rod_min = topo_piso_z - 0.10 * FT
    z_rod_max = topo_piso_z + 0.35 * FT
    for fc_cand in cache.get("curve_fams", []):
        bb = fc_cand["bb"]
        if bb.Max.Z < z_rod_min or bb.Min.Z > z_rod_max:
            continue
        melhor_ov = 0.0
        for edge in outer_loop:
            res = ra.avaliar_segmento_parede_adjacente(
                edge["p0"],
                edge["p1"],
                edge["inward"],
                fc_cand["p0"],
                fc_cand["p1"],
                0.08 * FT,
                tol_dist_ft=0.14,
            )
            if res is not None and res["overlap_ft"] > melhor_ov:
                melhor_ov = res["overlap_ft"]
        if melhor_ov <= 0.0:
            continue
        fi = fc_cand["el"]
        _, tipo_fi, fam_nome, tipo_nome = _tipo_info(doc, fi)
        chave = u"{0} :: {1}".format(fam_nome, tipo_nome)
        grp = rod_fam_grupos.get(chave)
        if grp is None:
            h_ft = _ler_param_double_nomes(tipo_fi, (u"Altura", u"Height"), 0.10 * FT)
            w_ft = _ler_param_double_nomes(tipo_fi, (u"Largura", u"Espessura", u"Width"), 0.015 * FT)
            mat_nome = _ler_material_nome(doc, fi, tipo_fi)
            grp = {
                "familia_nome": fam_nome,
                "tipo_nome": tipo_nome,
                "ids": [],
                "ov_total": 0.0,
                "altura_cm": round(h_ft * FT_TO_CM, 1),
                "espessura_cm": round(w_ft * FT_TO_CM, 1),
                "offset_piso_cm": round((float(bb.Min.Z) - topo_piso_z) * FT_TO_CM, 1),
                "material_nome": mat_nome,
            }
            rod_fam_grupos[chave] = grp
        if fc_cand["id"] not in grp["ids"]:
            grp["ids"].append(fc_cand["id"])
            grp["ov_total"] += melhor_ov

    if rod_fam_grupos:
        melhor_rod = sorted(rod_fam_grupos.values(), key=lambda g: g["ov_total"], reverse=True)[0]
        info["existentes"]["rodape"] = {
            "existe": True,
            "element_ids": list(melhor_rod["ids"]),
            "compartilhado": False,
            "tipo_nome": melhor_rod["tipo_nome"],
        }
        info["detectados"]["rodape"] = {
            "ativo": True,
            "modo": u"familia",
            "familia_nome": melhor_rod["familia_nome"],
            "tipo_nome": melhor_rod["tipo_nome"],
            "altura_cm": melhor_rod["altura_cm"],
            "espessura_cm": melhor_rod["espessura_cm"],
            "offset_piso_cm": melhor_rod["offset_piso_cm"],
            "material_nome": melhor_rod["material_nome"],
            "cortar_parede": False,
            "unir_hospedeira": False,
            "desativar_room_bounding": False,
        }
    elif rod_parede_grupos:
        melhor_rp = sorted(rod_parede_grupos.values(), key=lambda g: g["ov_total"], reverse=True)[0]
        info["existentes"]["rodape"] = {
            "existe": True,
            "element_ids": list(melhor_rp["ids"]),
            "compartilhado": False,
            "tipo_nome": melhor_rp["tipo_nome"],
        }
        info["detectados"]["rodape"] = {
            "ativo": True,
            "modo": u"parede",
            "familia_nome": u"",
            "tipo_nome": melhor_rp["tipo_nome"],
            "altura_cm": round(melhor_rp["altura_m"] * 100.0, 1),
            "espessura_cm": round(melhor_rp["esp_cm"], 1),
            "offset_piso_cm": round(melhor_rp["base_off_m"] * 100.0, 1),
            "material_nome": u"",
            "cortar_parede": False,
            "unir_hospedeira": True,
            "desativar_room_bounding": not melhor_rp["room_bounding"],
        }

    # ------------------------------------------------------------------
    # 5) DIAGNÓSTICO (FORA DA FASE 1: WallSweep e Paint)
    # ------------------------------------------------------------------
    if cache.get("wall_sweeps"):
        for ws in cache["wall_sweeps"]:
            bb = ws["bb"]
            if bb.Max.Z < base_z or bb.Min.Z > top_z:
                continue
            if any(_bbox_contem_xy(bb, px, py, tol=0.5) for px, py in sample_pts):
                info["diagnostico"].append(
                    u"Moldura de parede (WallSweep) detectada — não clonada na Fase 1."
                )
                break

    for e_id_int in list(host_wall_ids)[:8]:
        try:
            el_h = doc.GetElement(ElementId(e_id_int))
            if el_h is not None and _tem_face_pintada(doc, el_h):
                info["diagnostico"].append(
                    u"Pintura de face (Paint) detectada nas paredes — não clonada na Fase 1."
                )
                break
        except Exception:
            pass

    return info


def receita_de_inspecao(inspecao, nome_receita=u""):
    """Converte o resultado de inspecionar_ambiente_revit em receita canônica."""
    room_nome = inspecao.get("nome", u"")
    rec = ra.criar_receita_vazia(
        nome=nome_receita or u"Receita - {0}".format(room_nome),
        origem=u"room",
        room_origem=room_nome,
    )
    detectados = inspecao.get("detectados") or {}
    for cat in ra.CATEGORIAS:
        if cat in detectados and isinstance(detectados[cat], dict):
            rec[cat].update(detectados[cat])
    rec["diagnostico"] = list(inspecao.get("diagnostico") or [])
    return ra.normalizar_receita(rec)


# =============================================================================
# RESOLUÇÃO DE TIPOS E APLICAÇÃO NO REVIT
# =============================================================================

def _coletar_mapas_tipos(doc):
    mapas = {
        "floor_types": {},
        "ceiling_types": {},
        "wall_types": {},
        "rodape_syms": {},
        "materials": {},
    }
    if not HAS_REVIT or doc is None:
        return mapas

    for ft in FilteredElementCollector(doc).OfClass(FloorType):
        try:
            if getattr(ft, "IsFoundationSlab", False):
                continue
        except Exception:
            pass
        mapas["floor_types"][_ename(ft)] = ft

    for ct in FilteredElementCollector(doc).OfClass(CeilingType):
        mapas["ceiling_types"][_ename(ct)] = ct

    for wt in FilteredElementCollector(doc).OfClass(WallType):
        try:
            if wt.Kind == WallKind.Basic:
                mapas["wall_types"][_ename(wt)] = wt
        except Exception:
            pass

    if fc is not None and hasattr(fc, "_coletar_curve_based_symbols"):
        try:
            for sym in fc._coletar_curve_based_symbols(doc):
                tn = _ename(sym)
                fn = _ename(getattr(sym, "Family", None))
                if fn and tn:
                    mapas["rodape_syms"][u"{0} :: {1}".format(fn, tn)] = sym
                if tn and tn not in mapas["rodape_syms"]:
                    mapas["rodape_syms"][tn] = sym
        except Exception:
            pass

    for mat in FilteredElementCollector(doc).OfClass(Material):
        mapas["materials"][_ename(mat)] = mat

    return mapas


def _tipos_disponiveis_para_planejador(mapas, receita):
    rod_set = set(mapas["rodape_syms"].keys())
    if receita.get("rodape", {}).get("modo") == "parede":
        rod_set = set(mapas["wall_types"].keys())
    return {
        "piso": set(mapas["floor_types"].keys()) if not HAS_REVIT or hasattr(Floor, "Create") else set(),
        "forro": set(mapas["ceiling_types"].keys()) if not HAS_REVIT or hasattr(Ceiling, "Create") else set(),
        "revestimento": set(mapas["wall_types"].keys()),
        "rodape": rod_set,
    }


def tipos_disponiveis_para_planejador(doc, receita):
    """Tipos existentes no documento por categoria (somente leitura).

    No Revit 2021, piso/forro devolvem conjunto vazio (sem Floor.Create /
    Ceiling.Create), o que bloqueia a criacao ja no planejador.
    """
    return _tipos_disponiveis_para_planejador(_coletar_mapas_tipos(doc), receita)


def _resolver_nivel_room(doc, room):
    try:
        lvl = doc.GetElement(room.LevelId)
        if lvl is not None:
            return lvl
    except Exception:
        pass
    niveis = list(FilteredElementCollector(doc).OfClass(Level))
    if niveis:
        niveis.sort(key=lambda nivel: nivel.Elevation)
        return niveis[0]
    return None


def _flatten_curve(crv, z):
    dz = z - crv.GetEndPoint(0).Z
    if abs(dz) < 1e-9:
        return crv
    return crv.CreateTransformed(Transform.CreateTranslation(XYZ(0.0, 0.0, dz)))


def _loops_piso_forro_room(room, z0, contorno="finish"):
    opts = SpatialElementBoundaryOptions()
    opts.SpatialElementBoundaryLocation = (
        SpatialElementBoundaryLocation.Center
        if contorno == "center"
        else SpatialElementBoundaryLocation.Finish
    )
    seg_lists = room.GetBoundarySegments(opts)
    if not seg_lists or seg_lists.Count == 0:
        return (None, [])

    lacos = []
    for sl in seg_lists:
        itens = []
        for seg in sl:
            c = _flatten_curve(seg.GetCurve(), z0)
            itens.append((c, seg.ElementId))
        if len(itens) >= 3:
            lacos.append(itens)

    if not lacos:
        return (None, [])

    lacos.sort(
        key=lambda it: abs(ra._area_assinada_2d([(c.GetEndPoint(0).X, c.GetEndPoint(0).Y) for c, _ in it])),
        reverse=True,
    )

    def _make_ccw(itens):
        pts = [(c.GetEndPoint(0).X, c.GetEndPoint(0).Y) for c, _ in itens]
        if ra._area_assinada_2d(pts) >= 0.0:
            return itens
        return [(c.CreateReversed(), eid) for c, eid in reversed(itens)]

    outer = _make_ccw(lacos[0])
    ilhas = [_make_ccw(it) for it in lacos[1:]]
    return (outer, ilhas)


def _curveloop_from_items(itens):
    lst = List[Curve]()
    for c, _ in itens:
        lst.Add(c)
    return CurveLoop.Create(lst)


def _deletar_ids(doc, ids):
    from System import Int32, Int64
    inteiro = Int64 if hasattr(ElementId, "Value") else Int32
    aprovados = set(_eid_int(valor) for valor in (ids or []))
    for eid_val in (ids or []):
        eid = eid_val if isinstance(eid_val, ElementId) else ElementId(inteiro(eid_val))
        removidos = doc.Delete(eid)
        if not removidos.Contains(eid):
            raise RuntimeError(u"O acabamento existente não pôde ser removido.")
        extras = sorted(_eid_int(item) for item in removidos if _eid_int(item) not in aprovados)
        if extras:
            raise RuntimeError(u"A substituição atingiria elementos dependentes não aprovados: {}.".format(
                u", ".join(unicode(item) for item in extras)))


def _coletar_vaos_porta_room(doc, outer_items, z0, base_z, ext_modo):
    """Retorna lista de dicts {'soleira': [p0..p3], 'uniao': [p0..p3]} para portas."""
    vaos = []
    id_portas = ElementId(BuiltInCategory.OST_Doors)
    claimed = set()
    for c, eid in outer_items:
        if not isinstance(c, Line):
            continue
        wall = doc.GetElement(eid) if eid is not None else None
        if not isinstance(wall, Wall):
            continue
        p0 = c.GetEndPoint(0)
        d = XYZ(c.Direction.X, c.Direction.Y, 0.0).Normalize()
        n = XYZ(d.Y, -d.X, 0.0)
        comp = c.Length
        esp = wall.Width
        ext = esp if ext_modo == "finish" else esp * 0.5
        try:
            ins_ids = wall.FindInserts(True, True, False, False)
        except Exception:
            continue
        for iid in ins_ids:
            chave = _eid_int(iid)
            if chave in claimed:
                continue
            ins = doc.GetElement(iid)
            if not isinstance(ins, FamilyInstance):
                continue
            if ins.Category is None or ins.Category.Id != id_portas:
                continue
            loc = ins.Location
            if loc is None or not hasattr(loc, "Point"):
                continue
            larg = 0.0
            try:
                sym = ins.Symbol
                for bip in (BuiltInParameter.DOOR_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM):
                    p = sym.get_Parameter(bip) or ins.get_Parameter(bip)
                    if p and p.HasValue and p.AsDouble() > 0.0:
                        larg = float(p.AsDouble())
                        break
            except Exception:
                pass
            if larg < MIN_LARGURA_VAO:
                continue
            centro = loc.Point
            v = XYZ(centro.X - p0.X, centro.Y - p0.Y, 0.0)
            t = v.DotProduct(d)
            perp = v.DotProduct(n)
            if t <= 0.0 or t >= comp or perp < -0.3 * FT or perp > esp + 0.3 * FT:
                continue
            claimed.add(chave)
            hw = larg * 0.5
            a = XYZ(p0.X + d.X * (t - hw), p0.Y + d.Y * (t - hw), z0)
            b = XYZ(p0.X + d.X * (t + hw), p0.Y + d.Y * (t + hw), z0)

            def _off(pt, k, n_vec=n):
                return XYZ(pt.X + n_vec.X * k, pt.Y + n_vec.Y * k, z0)

            vaos.append({
                "soleira": [a, b, _off(b, ext), _off(a, ext)],
                "uniao": [_off(a, -OVERLAP_INTERNO), _off(b, -OVERLAP_INTERNO), _off(b, ext), _off(a, ext)],
            })
    return vaos


def _criar_piso_room(doc, room, nivel, rec_piso, mapas, modo_portas):
    ft_obj = mapas["floor_types"].get(rec_piso.get("tipo_nome", u""))
    if ft_obj is None:
        raise ValueError(u"Tipo de piso não encontrado.")
    z0 = float(nivel.Elevation)
    contorno = rec_piso.get("contorno", u"finish")
    outer, ilhas = _loops_piso_forro_room(room, z0, contorno=contorno)
    if not outer:
        raise ValueError(u"Contorno do ambiente inválido para piso.")

    off_ft = float(rec_piso.get("offset_cm", 0.0)) * CM_TO_FT
    vaos = []
    if modo_portas in (ra.MODO_PORTAS_SOLEIRA, ra.MODO_PORTAS_CONTINUO):
        vaos = _coletar_vaos_porta_room(doc, outer, z0, z0, contorno)

    loops_finais = [_curveloop_from_items(outer)]
    for it in ilhas:
        loops_finais.append(_curveloop_from_items(it))

    if modo_portas == ra.MODO_PORTAS_CONTINUO and vaos:
        try:
            def _extrude(lps):
                lst = List[CurveLoop]()
                for lp in lps:
                    lst.Add(lp)
                return GeometryCreationUtilities.CreateExtrusionGeometry(lst, XYZ.BasisZ, 1.0 * FT)

            sol = _extrude([_curveloop_from_items(outer)])
            for v in vaos:
                pts = v["uniao"]
                lst_r = List[Curve]()
                for i in range(4):
                    lst_r.Add(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
                sol = BooleanOperationsUtils.ExecuteBooleanOperation(
                    sol, _extrude([CurveLoop.Create(lst_r)]), BooleanOperationsType.Union
                )
            for face in sol.Faces:
                if isinstance(face, PlanarFace) and face.FaceNormal.Z < -0.9:
                    bl = list(face.GetEdgesAsCurveLoops())
                    if bl:
                        loops_finais = bl + [_curveloop_from_items(it) for it in ilhas]
                        break
        except Exception:
            pass

    lst_fl = List[CurveLoop]()
    for lp in loops_finais:
        lst_fl.Add(lp)
    fl = Floor.Create(doc, lst_fl, ft_obj.Id, nivel.Id)
    if fl is not None:
        try:
            p_off = fl.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
            if p_off and not p_off.IsReadOnly:
                p_off.Set(off_ft)
        except Exception:
            pass

    if modo_portas == ra.MODO_PORTAS_SOLEIRA and vaos:
        sill_nome = rec_piso.get("soleira_tipo_nome") or rec_piso.get("tipo_nome")
        sill_ft = mapas["floor_types"].get(sill_nome) or ft_obj
        for v in vaos:
            try:
                pts = v["soleira"]
                lst_r = List[Curve]()
                for i in range(4):
                    lst_r.Add(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
                lst_s = List[CurveLoop]()
                lst_s.Add(CurveLoop.Create(lst_r))
                sfl = Floor.Create(doc, lst_s, sill_ft.Id, nivel.Id)
                if sfl is not None:
                    p_off = sfl.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
                    if p_off and not p_off.IsReadOnly:
                        p_off.Set(off_ft)
            except Exception:
                pass
    return 1


def _criar_forro_room(doc, room, nivel, rec_forro, mapas):
    ct_obj = mapas["ceiling_types"].get(rec_forro.get("tipo_nome", u""))
    if ct_obj is None:
        raise ValueError(u"Tipo de forro não encontrado.")
    z0 = float(nivel.Elevation)
    outer, ilhas = _loops_piso_forro_room(room, z0, contorno="finish")
    if not outer:
        raise ValueError(u"Contorno do ambiente inválido para forro.")

    outer_loop = _curveloop_from_items(outer)
    tabica_ft = float(rec_forro.get("tabica_cm", 0.0)) * CM_TO_FT
    if tabica_ft > 1e-4:
        try:
            outer_loop = CurveLoop.CreateViaOffset(outer_loop, -tabica_ft, XYZ.BasisZ)
        except Exception:
            pass

    loops = List[CurveLoop]()
    loops.Add(outer_loop)
    for it in ilhas:
        loops.Add(_curveloop_from_items(it))

    forro = Ceiling.Create(doc, loops, ct_obj.Id, nivel.Id)
    if forro is not None:
        alt_ft = float(rec_forro.get("altura_m", 2.60)) * FT
        p_h = forro.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM)
        if p_h and not p_h.IsReadOnly:
            p_h.Set(alt_ft)
    return 1


def _criar_parede_acabamento_room(doc, room, nivel, cfg, mapas, eh_rodape=False):
    wt_obj = mapas["wall_types"].get(cfg.get("tipo_nome", u""))
    if wt_obj is None:
        raise ValueError(u"Tipo de parede não encontrado.")

    loops = _coletar_loops_finish(room)
    if not loops:
        raise ValueError(u"Contorno do ambiente inválido para parede.")

    outer = loops[0]
    meia_esp = float(wt_obj.Width) * 0.5
    if eh_rodape:
        altura_ft = max(0.01 * FT, float(cfg.get("altura_cm", 10.0)) * CM_TO_FT)
        base_off_ft = float(cfg.get("offset_piso_cm", 0.0)) * CM_TO_FT
    else:
        altura_ft = max(0.05 * FT, float(cfg.get("altura_m", 2.60)) * FT)
        base_off_ft = float(cfg.get("offset_base_m", 0.0)) * FT

    do_join = bool(cfg.get("unir_hospedeira", True))
    no_rb = bool(cfg.get("desativar_room_bounding", True))

    criados = 0
    for edge in outer:
        p0 = edge["p0"]
        p1 = edge["p1"]
        inward = edge["inward"]
        a = XYZ(p0.X + inward.X * meia_esp, p0.Y + inward.Y * meia_esp, float(nivel.Elevation))
        b = XYZ(p1.X + inward.X * meia_esp, p1.Y + inward.Y * meia_esp, float(nivel.Elevation))
        if a.DistanceTo(b) < 0.05 * FT:
            continue
        crv = Line.CreateBound(a, b)
        nw = Wall.Create(doc, crv, wt_obj.Id, nivel.Id, altura_ft, base_off_ft, False, False)
        if nw is not None:
            if no_rb:
                p_rb = nw.get_Parameter(BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
                if p_rb and not p_rb.IsReadOnly:
                    p_rb.Set(0)
            if do_join:
                try:
                    host = doc.GetElement(edge["elem_id"])
                    if host is not None and not JoinGeometryUtils.AreElementsJoined(doc, host, nw):
                        JoinGeometryUtils.JoinGeometry(doc, host, nw)
                except Exception:
                    pass
            criados += 1
    return criados


def _criar_rodape_familia_room(doc, room, rec_rod, mapas):
    if fc is None or not hasattr(fc, "_rodar_molding_por_ambiente"):
        raise ValueError(u"Motor de rodapé por família indisponível.")
    fam = rec_rod.get("familia_nome", u"")
    tn = rec_rod.get("tipo_nome", u"")
    chave = u"{0} :: {1}".format(fam, tn) if fam else tn
    sym = mapas["rodape_syms"].get(chave)
    if sym is None:
        raise ValueError(u"Família de rodapé não encontrada: {0}".format(chave))
    mat_id = None
    mat_nome = rec_rod.get("material_nome", u"")
    if mat_nome and mat_nome in mapas["materials"]:
        mat_id = mapas["materials"][mat_nome].Id
    h_ft = max(2.0, float(rec_rod.get("altura_cm", 10.0))) * CM_TO_FT
    w_ft = max(0.5, float(rec_rod.get("espessura_cm", 1.5))) * CM_TO_FT
    criados, _ = fc._rodar_molding_por_ambiente(
        doc,
        [room],
        is_wall_mode=False,
        wall_type=None,
        symbol=sym,
        base_cm=float(rec_rod.get("offset_piso_cm", 0.0)),
        perfil_h_ft=h_ft,
        use_finished_floor=True,
        cut_openings=True,
        do_join=False,
        ignore_sep=True,
        invert_side=False,
        expect_on_wall_side=bool(rec_rod.get("cortar_parede", False)),
        try_void_cut=bool(rec_rod.get("cortar_parede", False)),
        apply_miters=True,
        perfil_w_ft=w_ft,
        auto_join_corners=False,
        material_id=mat_id,
        overwrite_autobim_mat=False,
    )
    return criados


class _SwallowFailures(IFailuresPreprocessor):
    def PreprocessFailures(self, failuresAccessor):
        try:
            for msg in failuresAccessor.GetFailureMessages():
                failuresAccessor.DeleteWarning(msg)
        except Exception:
            pass
        return 0


def aplicar_plano_clonagem(doc, receita, plano, rooms_por_id, opcoes=None, executores=None):
    """Executa o plano em uma Transaction com SubTransaction isolada por ambiente.

    executores (opcional, para testes sem Revit): dict opcional com callbacks
    'piso', 'forro', 'revestimento', 'rodape', 'deletar'.
    """
    rec = ra.normalizar_receita(receita)
    ops = opcoes if isinstance(opcoes, dict) else {}
    modo_portas = ops.get("modo_portas", rec["piso"].get("modo_portas", ra.MODO_PORTAS_SEM))
    execs = executores if isinstance(executores, dict) else {}
    mapas = {} if executores is not None else _coletar_mapas_tipos(doc)

    resultado = {
        "ambientes_ok": 0,
        "ambientes_erro": 0,
        "criados": {"piso": 0, "forro": 0, "revestimento": 0, "rodape": 0},
        "substituidos": {"piso": 0, "forro": 0, "revestimento": 0, "rodape": 0},
        "erros": [],
    }

    t = Transaction(doc, u"AutoBIM - Clonar Acabamentos")
    try:
        opt_f = t.GetFailureHandlingOptions()
        opt_f.SetFailuresPreprocessor(_SwallowFailures())
        t.SetFailureHandlingOptions(opt_f)
    except Exception:
        pass
    t.Start()

    try:
        for item in (plano.get("itens") or []):
            rid = item.get("room_id")
            nome = item.get("nome", unicode(rid))
            acoes = item.get("acoes") or {}
            pendentes = [
                cat for cat in ra.CATEGORIAS
                if acoes.get(cat, {}).get("acao") in (ra.ACAO_CRIAR, ra.ACAO_SUBSTITUIR)
            ]
            if not pendentes:
                continue

            room = rooms_por_id.get(rid)
            if room is None:
                resultado["ambientes_erro"] += 1
                resultado["erros"].append(u"{0}: ambiente não encontrado.".format(nome))
                continue

            sub = SubTransaction(doc)
            sub.Start()
            try:
                nivel = None if executores is not None else _resolver_nivel_room(doc, room)
                cri_amb = {"piso": 0, "forro": 0, "revestimento": 0, "rodape": 0}
                sub_amb = {"piso": 0, "forro": 0, "revestimento": 0, "rodape": 0}

                for cat in pendentes:
                    ac = acoes[cat]
                    if ac["acao"] == ra.ACAO_SUBSTITUIR:
                        fn_del = execs.get("deletar") or _deletar_ids
                        fn_del(doc, ac.get("existentes_ids") or [])

                    if cat == "piso":
                        if "piso" in execs:
                            n = execs["piso"](doc, room, rec["piso"], modo_portas)
                        else:
                            n = _criar_piso_room(doc, room, nivel, rec["piso"], mapas, modo_portas)
                    elif cat == "forro":
                        if "forro" in execs:
                            n = execs["forro"](doc, room, rec["forro"])
                        else:
                            n = _criar_forro_room(doc, room, nivel, rec["forro"], mapas)
                    elif cat == "revestimento":
                        if "revestimento" in execs:
                            n = execs["revestimento"](doc, room, rec["revestimento"])
                        else:
                            n = _criar_parede_acabamento_room(
                                doc, room, nivel, rec["revestimento"], mapas, eh_rodape=False
                            )
                    elif cat == "rodape":
                        if "rodape" in execs:
                            n = execs["rodape"](doc, room, rec["rodape"])
                        elif rec["rodape"].get("modo") == "parede":
                            n = _criar_parede_acabamento_room(
                                doc, room, nivel, rec["rodape"], mapas, eh_rodape=True
                            )
                        else:
                            n = _criar_rodape_familia_room(doc, room, rec["rodape"], mapas)
                    else:
                        n = 0

                    if not n:
                        raise RuntimeError(u"Nenhum acabamento foi criado para {}.".format(cat))
                    if ac["acao"] == ra.ACAO_SUBSTITUIR:
                        sub_amb[cat] += int(n or 0)
                    else:
                        cri_amb[cat] += int(n or 0)

                status = sub.Commit()
                if HAS_REVIT and status != TransactionStatus.Committed:
                    raise RuntimeError(u"O Revit reverteu a aplicação neste ambiente.")
                for cat in ra.CATEGORIAS:
                    resultado["criados"][cat] += cri_amb[cat]
                    resultado["substituidos"][cat] += sub_amb[cat]
                resultado["ambientes_ok"] += 1
            except Exception as ex_room:
                try:
                    sub.RollBack()
                except Exception:
                    pass
                resultado["ambientes_erro"] += 1
                resultado["erros"].append(u"{0}: {1}".format(nome, unicode(ex_room)))

        status = t.Commit()
        if HAS_REVIT and status != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não confirmou a transação de acabamentos.")
    except Exception:
        try:
            if t.HasStarted():
                t.RollBack()
        except Exception:
            pass
        raise

    return resultado


# =============================================================================
# INTERFACE WPF (2 COLUNAS — IDENTIDADE AUTOBIM)
# =============================================================================

_ESTILOS_BASE_XAML = u"""
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,6"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="Margin" Value="0,0,0,4"/>
        </Style>
        <Style x:Key="HintLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
"""

XAML_CLONAR = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM — Clonar Acabamentos"
        Width="980" Height="680" MinWidth="880" MinHeight="600"
        WindowStartupLocation="CenterScreen"
        Background="#F8FAFC"
        FontFamily="Segoe UI">
    <Window.Resources>""" + _ESTILOS_BASE_XAML + u"""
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
                    <TextBlock Text="Clonar Acabamentos entre Ambientes" FontSize="17" FontWeight="Bold" Foreground="#FFFFFF"/>
                    <TextBlock Text="Reaplica piso, forro, revestimento e rodapé conforme a geometria de cada destino com prévia segura."
                               FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0"/>
                </StackPanel>
                <Border Grid.Column="1" Background="#0284C7" CornerRadius="10" Padding="10,4" VerticalAlignment="Center">
                    <TextBlock Text="Modelagem" FontSize="11" FontWeight="SemiBold" Foreground="#FFFFFF"/>
                </Border>
            </Grid>
        </Border>

        <Grid Grid.Row="1" Margin="14,12,14,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="430"/>
                <ColumnDefinition Width="12"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <ScrollViewer Grid.Column="0" VerticalScrollBarVisibility="Auto">
                <StackPanel>
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="AMBIENTE DE ORIGEM" Style="{StaticResource SecTitle}"/>
                            <ComboBox x:Name="cb_origem" Height="26"/>
                            <TextBlock x:Name="tx_origem_info" Style="{StaticResource HintLabel}" Margin="0,6,0,0"/>
                            <WrapPanel Margin="0,8,0,0">
                                <Button x:Name="btn_salvar_preset" Content="Salvar preset" Margin="0,0,6,0" Padding="8,3" Background="#FFFFFF" BorderBrush="#E2E8F0"/>
                                <Button x:Name="btn_carregar_preset" Content="Carregar preset" Padding="8,3" Background="#FFFFFF" BorderBrush="#E2E8F0"/>
                            </WrapPanel>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="CATEGORIAS DETECTADAS NA ORIGEM" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_piso" Margin="0,0,0,2" IsChecked="True" Content="Piso"/>
                            <TextBlock x:Name="tx_res_piso" Style="{StaticResource HintLabel}" Margin="20,0,0,6"/>
                            <CheckBox x:Name="ck_forro" Margin="0,0,0,2" IsChecked="True" Content="Forro"/>
                            <TextBlock x:Name="tx_res_forro" Style="{StaticResource HintLabel}" Margin="20,0,0,6"/>
                            <CheckBox x:Name="ck_revestimento" Margin="0,0,0,2" IsChecked="True" Content="Revestimento de parede"/>
                            <TextBlock x:Name="tx_res_revestimento" Style="{StaticResource HintLabel}" Margin="20,0,0,6"/>
                            <CheckBox x:Name="ck_rodape" Margin="0,0,0,2" IsChecked="True" Content="Rodapé"/>
                            <TextBlock x:Name="tx_res_rodape" Style="{StaticResource HintLabel}" Margin="20,0,0,0"/>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="REGRAS DE APLICAÇÃO" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Portas no piso clonado" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_modo_portas" Height="26" Margin="0,0,0,8"/>
                            <CheckBox x:Name="ck_substituir" IsChecked="False"
                                      Content="Substituir acabamentos existentes nas categorias marcadas"/>
                            <TextBlock Text="Por padrão os acabamentos existentes são preservados. A prévia indica quais elementos foram detectados como compartilhados."
                                       Style="{StaticResource HintLabel}" Margin="20,4,0,0"/>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10">
                        <StackPanel>
                            <Grid Margin="0,0,0,6">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="AMBIENTES DE DESTINO" Style="{StaticResource SecTitle}" Margin="0" VerticalAlignment="Center"/>
                                <Button Grid.Column="1" x:Name="btn_dest_todos" Content="Marcar todos" Padding="8,2" Margin="0,0,4,0"
                                        Background="#F1F5F9" BorderBrush="#CBD5E1" Foreground="#0F172A" FontSize="11" Cursor="Hand"/>
                                <Button Grid.Column="2" x:Name="btn_dest_limpar" Content="Limpar" Padding="8,2"
                                        Background="#F1F5F9" BorderBrush="#CBD5E1" Foreground="#0F172A" FontSize="11" Cursor="Hand"/>
                            </Grid>
                            <TextBox x:Name="tb_dest_busca" Height="24" Padding="6,2" Margin="0,0,0,6" VerticalContentAlignment="Center"/>
                            <Border BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="6" Padding="6,4" MaxHeight="160">
                                <ScrollViewer VerticalScrollBarVisibility="Auto">
                                    <StackPanel x:Name="sp_destinos"/>
                                </ScrollViewer>
                            </Border>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>

            <Border Grid.Column="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>

                    <TextBlock Grid.Row="0" Text="PRÉVIA DA CLONAGEM" Style="{StaticResource SecTitle}"/>

                    <Grid Grid.Row="1" Margin="0,0,0,10">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                        </Grid.ColumnDefinitions>
                        <Border Grid.Column="0" Background="#DCFCE7" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_criar" Text="0" FontSize="18" FontWeight="Bold" Foreground="#166534"/>
                                <TextBlock Text="Criar" FontSize="10.5" Foreground="#166534"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="2" Background="#FEF3C7" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_subst" Text="0" FontSize="18" FontWeight="Bold" Foreground="#92400E"/>
                                <TextBlock Text="Substituir" FontSize="10.5" Foreground="#92400E"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="4" Background="#F1F5F9" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_ign" Text="0" FontSize="18" FontWeight="Bold" Foreground="#475569"/>
                                <TextBlock Text="Ignorar" FontSize="10.5" Foreground="#475569"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="6" Background="#FEE2E2" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_bloq" Text="0" FontSize="18" FontWeight="Bold" Foreground="#991B1B"/>
                                <TextBlock Text="Bloqueados" FontSize="10.5" Foreground="#991B1B"/>
                            </StackPanel>
                        </Border>
                    </Grid>

                    <ScrollViewer Grid.Row="2" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="sp_previa_itens"/>
                    </ScrollViewer>

                    <Border Grid.Row="3" x:Name="bd_avisos" Background="#FEF9C3" BorderBrush="#FDE047" BorderThickness="1"
                            CornerRadius="8" Padding="10,8" Margin="0,10,0,0" Visibility="Collapsed">
                        <TextBlock x:Name="tx_avisos" FontSize="11" Foreground="#713F12" TextWrapping="Wrap"/>
                    </Border>
                </Grid>
            </Border>
        </Grid>

        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock Grid.Column="0" x:Name="tx_rodape" Text="Selecione os ambientes de destino para ver a prévia."
                           FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                <Button Grid.Column="1" x:Name="btn_cancel" Content="Cancelar" Padding="16,7" Margin="0,0,8,0"
                        Background="#FFFFFF" BorderBrush="#CBD5E1" Foreground="#334155" Cursor="Hand"/>
                <Button Grid.Column="2" x:Name="btn_ok" Content="Aplicar Clonagem" Padding="18,7"
                        Background="#0284C7" BorderBrush="#0284C7" Foreground="#FFFFFF" FontWeight="SemiBold" Cursor="Hand"/>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


def _brush(hex_cor):
    return SolidColorBrush(ColorConverter.ConvertFromString(hex_cor))


def _cores_acao(acao):
    if acao == ra.ACAO_CRIAR:
        return ("#DCFCE7", "#166534", u"Criar")
    if acao == ra.ACAO_SUBSTITUIR:
        return ("#FEF3C7", "#92400E", u"Substituir")
    if acao == ra.ACAO_BLOQUEADO:
        return ("#FEE2E2", "#991B1B", u"Bloqueado")
    return ("#F1F5F9", "#475569", u"Ignorar")


class ClonarAcabamentosWindow(object):
    def __init__(self, doc, rooms, cache, idx_origem_inicial=0, prefs=None):
        self._doc = doc
        self._rooms = list(rooms or [])
        self._cache = cache
        self._prefs = prefs if isinstance(prefs, dict) else {}
        self._inspecoes = {}
        self._mapas = _coletar_mapas_tipos(doc)
        self._dest_checks = []
        self._receita_atual = ra.criar_receita_vazia()
        self._preset_carregado = False
        self._plano_atual = {"itens": [], "resumo": {}, "avisos": []}
        self.confirmado = False
        self.resultado = None

        xaml = XAML_CLONAR
        try:
            ff = uit.obter_font_family_xaml()
            if ff:
                xaml = xaml.replace(u'FontFamily="Segoe UI"', u'FontFamily="' + ff + u'"', 1)
        except Exception:
            pass

        self.win = XamlReader.Parse(xaml)
        from Snippets._ui_theme import padronizar_janela
        padronizar_janela(self.win, (
            ("cb_origem", u"Escolha a origem", u"Use um ambiente como referência ou carregue um preset salvo."),
            ("ck_substituir", u"Revise os acabamentos existentes", u"Só marque a substituição se quiser trocar os acabamentos das categorias escolhidas."),
            ("tb_dest_busca", u"Escolha os destinos", u"Filtre e marque os ambientes que receberão os acabamentos."),
            ("sp_previa_itens", u"Revise a prévia", u"Confira o que será criado, substituído, ignorado ou bloqueado."),
        ))
        self._cb_origem = self.win.FindName("cb_origem")
        self._tx_origem_info = self.win.FindName("tx_origem_info")
        self._checks_cat = {
            "piso": self.win.FindName("ck_piso"),
            "forro": self.win.FindName("ck_forro"),
            "revestimento": self.win.FindName("ck_revestimento"),
            "rodape": self.win.FindName("ck_rodape"),
        }
        self._tx_res_cat = {
            "piso": self.win.FindName("tx_res_piso"),
            "forro": self.win.FindName("tx_res_forro"),
            "revestimento": self.win.FindName("tx_res_revestimento"),
            "rodape": self.win.FindName("tx_res_rodape"),
        }
        self._cb_modo_portas = self.win.FindName("cb_modo_portas")
        self._ck_substituir = self.win.FindName("ck_substituir")
        self._tb_dest_busca = self.win.FindName("tb_dest_busca")
        self._sp_destinos = self.win.FindName("sp_destinos")
        self._sp_previa = self.win.FindName("sp_previa_itens")
        self._tx_cnt_criar = self.win.FindName("tx_cnt_criar")
        self._tx_cnt_subst = self.win.FindName("tx_cnt_subst")
        self._tx_cnt_ign = self.win.FindName("tx_cnt_ign")
        self._tx_cnt_bloq = self.win.FindName("tx_cnt_bloq")
        self._bd_avisos = self.win.FindName("bd_avisos")
        self._tx_avisos = self.win.FindName("tx_avisos")
        self._tx_rodape = self.win.FindName("tx_rodape")
        self._btn_ok = self.win.FindName("btn_ok")

        nomes_rooms = [
            u"{0} ({1:.1f} m²)".format(_nome_ambiente(r), float(r.Area) * FT2_TO_M2).replace(u".", u",")
            for r in self._rooms
        ]
        self._sc_origem = uis.SearchableCombo.attach_auto(
            self._cb_origem,
            nomes_rooms,
            placeholder=u"Pesquisar ambiente de origem...",
            initial_index=max(0, min(idx_origem_inicial, len(self._rooms) - 1)),
        )

        self._modos_portas = [ra.MODO_PORTAS_SEM, ra.MODO_PORTAS_SOLEIRA, ra.MODO_PORTAS_CONTINUO]
        for m in self._modos_portas:
            self._cb_modo_portas.Items.Add(ra.ROTULOS_MODO_PORTAS[m])
        modo_pref = self._prefs.get("modo_portas", ra.MODO_PORTAS_SEM)
        self._cb_modo_portas.SelectedIndex = (
            self._modos_portas.index(modo_pref) if modo_pref in self._modos_portas else 0
        )

        self._cb_origem.SelectionChanged += self._on_origem_changed
        self._cb_modo_portas.SelectionChanged += lambda s, e: self._atualizar_previa()
        self._ck_substituir.Click += lambda s, e: self._atualizar_previa()
        self._tb_dest_busca.TextChanged += lambda s, e: self._filtrar_destinos()
        self.win.FindName("btn_dest_todos").Click += lambda s, e: self._marcar_todos(True)
        self.win.FindName("btn_dest_limpar").Click += lambda s, e: self._marcar_todos(False)
        for ck in self._checks_cat.values():
            ck.Click += lambda s, e: self._atualizar_previa()

        self.win.FindName("btn_cancel").Click += lambda s, e: self.win.Close()
        self.win.FindName("btn_salvar_preset").Click += self._on_salvar_preset
        self.win.FindName("btn_carregar_preset").Click += self._on_carregar_preset
        self._btn_ok.Click += self._on_ok

        self._on_origem_changed()

    def ShowDialog(self):
        return self.win.ShowDialog()

    def _obter_inspecao(self, room):
        rid = _eid_int(room.Id)
        if rid not in self._inspecoes:
            self._inspecoes[rid] = inspecionar_ambiente_revit(self._doc, room, cache=self._cache)
        return self._inspecoes[rid]

    def _on_origem_changed(self, sender=None, args=None):
        idx = self._sc_origem.selected_index()
        if idx < 0 or idx >= len(self._rooms):
            if self._preset_carregado:
                return
            self._receita_atual = ra.criar_receita_vazia()
            self._tx_origem_info.Text = u"Selecione um ambiente de origem válido."
            self._atualizar_categorias()
            self._reconstruir_destinos(-1)
            self._atualizar_previa()
            return

        self._preset_carregado = False
        origem = self._rooms[idx]
        insp = self._obter_inspecao(origem)
        self._receita_atual = receita_de_inspecao(insp)
        self._tx_origem_info.Text = u"Área: {0:.1f} m² · Receita gerada sem ElementIds.".format(
            insp.get("area_m2", 0.0)
        ).replace(u".", u",")

        self._atualizar_categorias()
        self._reconstruir_destinos(idx)
        self._atualizar_previa()

    def _atualizar_categorias(self):
        for cat in ra.CATEGORIAS:
            ativo = bool(self._receita_atual.get(cat, {}).get("ativo"))
            ck = self._checks_cat[cat]
            ck.IsEnabled = ativo
            ck.IsChecked = ativo
            self._tx_res_cat[cat].Text = ra.resumir_receita_categoria(self._receita_atual, cat)

    def _categorias_ativas(self):
        return [cat for cat, ck in self._checks_cat.items() if ck.IsEnabled and ck.IsChecked]

    def _on_salvar_preset(self, sender, args):
        from Snippets import _presets_acabamentos_ui as presets
        presets.solicitar_salvar(self._receita_atual, self._categorias_ativas(), owner=self.win)

    def _on_carregar_preset(self, sender, args):
        from Snippets import _presets_acabamentos_ui as presets
        receita = presets.solicitar_carregar(owner=self.win)
        if receita is None:
            return
        self._preset_carregado = True
        self._receita_atual = receita
        self._cb_origem.SelectedIndex = -1
        self._tx_origem_info.Text = u"Preset carregado · {}".format(receita["meta"]["nome"])
        self._atualizar_categorias()
        self._reconstruir_destinos(-1)
        self._ck_substituir.IsChecked = False
        self._cb_modo_portas.SelectedIndex = self._modos_portas.index(receita["piso"]["modo_portas"])
        self._atualizar_previa()

    def _reconstruir_destinos(self, origem_idx):
        self._sp_destinos.Children.Clear()
        self._dest_checks = []
        for i, r in enumerate(self._rooms):
            if i == origem_idx:
                continue
            label = u"{0} ({1:.1f} m²)".format(_nome_ambiente(r), float(r.Area) * FT2_TO_M2).replace(u".", u",")
            ck = CheckBox()
            ck.Content = label
            ck.Margin = Thickness(0, 2, 0, 2)
            ck.IsChecked = False
            ck.Click += lambda s, e: self._atualizar_previa()
            self._sp_destinos.Children.Add(ck)
            self._dest_checks.append((r, label.lower(), ck))
        self._filtrar_destinos()

    def _filtrar_destinos(self):
        termo = unicode(self._tb_dest_busca.Text or u"").strip().lower()
        for _, label_low, ck in self._dest_checks:
            if not termo or termo in label_low:
                ck.Visibility = Visibility.Visible
            else:
                ck.Visibility = Visibility.Collapsed

    def _marcar_todos(self, valor):
        for _, _, ck in self._dest_checks:
            if ck.Visibility == Visibility.Visible:
                ck.IsChecked = bool(valor)
        self._atualizar_previa()

    def _atualizar_previa(self):
        modo_idx = self._cb_modo_portas.SelectedIndex
        modo_portas = self._modos_portas[modo_idx] if 0 <= modo_idx < len(self._modos_portas) else ra.MODO_PORTAS_SEM
        self._receita_atual["piso"]["modo_portas"] = modo_portas
        self._tx_res_cat["piso"].Text = ra.resumir_receita_categoria(self._receita_atual, "piso")

        cats_ativas = self._categorias_ativas()
        politica = ra.POLITICA_SUBSTITUIR if bool(self._ck_substituir.IsChecked) else ra.POLITICA_PRESERVAR
        dest_rooms = [r for r, _, ck in self._dest_checks if bool(ck.IsChecked)]
        dest_insps = [self._obter_inspecao(r) for r in dest_rooms]
        tipos_disp = _tipos_disponiveis_para_planejador(self._mapas, self._receita_atual)

        plano = ra.planejar_aplicacao_receita(
            self._receita_atual,
            cats_ativas,
            dest_insps,
            politica=politica,
            tipos_disponiveis=tipos_disp,
        )
        self._plano_atual = plano

        resumo = plano.get("resumo") or {}
        n_criar = int(resumo.get(ra.ACAO_CRIAR, 0))
        n_subst = int(resumo.get(ra.ACAO_SUBSTITUIR, 0))
        n_ign = int(resumo.get(ra.ACAO_IGNORAR, 0))
        n_bloq = int(resumo.get(ra.ACAO_BLOQUEADO, 0))
        self._tx_cnt_criar.Text = unicode(n_criar)
        self._tx_cnt_subst.Text = unicode(n_subst)
        self._tx_cnt_ign.Text = unicode(n_ign)
        self._tx_cnt_bloq.Text = unicode(n_bloq)

        self._sp_previa.Children.Clear()
        if not plano.get("itens"):
            tb_v = TextBlock()
            tb_v.Text = u"Marque ao menos um ambiente de destino na coluna esquerda."
            tb_v.Foreground = _brush("#64748B")
            tb_v.FontSize = 11.5
            self._sp_previa.Children.Add(tb_v)
        else:
            for item in plano["itens"]:
                card = Border()
                card.Background = _brush("#F8FAFC")
                card.BorderBrush = _brush("#E2E8F0")
                card.BorderThickness = Thickness(1)
                card.CornerRadius = card.CornerRadius.__class__(8)
                card.Padding = Thickness(10, 7, 10, 7)
                card.Margin = Thickness(0, 0, 0, 6)

                sp = StackPanel()
                tb_tit = TextBlock()
                tb_tit.Text = u"{0} ({1:.1f} m²)".format(item["nome"], item["area_m2"]).replace(u".", u",")
                tb_tit.FontWeight = tb_tit.FontWeight.__class__.SemiBold if hasattr(tb_tit.FontWeight.__class__, "SemiBold") else tb_tit.FontWeight
                tb_tit.FontSize = 12
                tb_tit.Foreground = _brush("#0F172A")
                tb_tit.Margin = Thickness(0, 0, 0, 4)
                sp.Children.Add(tb_tit)

                for cat in cats_ativas:
                    ac = item["acoes"][cat]
                    bg_h, fg_h, rot = _cores_acao(ac["acao"])
                    linha = Grid()
                    tb_c = TextBlock()
                    tb_c.Text = u"{0}: [{1}] {2}".format(
                        ra.ROTULOS_CATEGORIA[cat], rot, ac["motivo"]
                    )
                    tb_c.FontSize = 11
                    tb_c.Foreground = _brush(fg_h)
                    tb_c.TextWrapping = tb_c.TextWrapping.__class__.Wrap
                    bd_l = Border()
                    bd_l.Background = _brush(bg_h)
                    bd_l.CornerRadius = bd_l.CornerRadius.__class__(4)
                    bd_l.Padding = Thickness(6, 2, 6, 2)
                    bd_l.Margin = Thickness(0, 1, 0, 1)
                    bd_l.Child = tb_c
                    linha.Children.Add(bd_l)
                    sp.Children.Add(linha)

                card.Child = sp
                self._sp_previa.Children.Add(card)

        avisos = plano.get("avisos") or []
        if avisos:
            self._bd_avisos.Visibility = Visibility.Visible
            self._tx_avisos.Text = u"\n".join([u"• " + a for a in avisos])
        else:
            self._bd_avisos.Visibility = Visibility.Collapsed

        total_exec = n_criar + n_subst
        self._btn_ok.IsEnabled = total_exec > 0
        self._tx_rodape.Text = u"{0} operação(ões) pronta(s) para aplicar em {1} ambiente(s).".format(
            total_exec, len(dest_rooms)
        )

    def _on_ok(self, sender, args):
        if not self._btn_ok.IsEnabled:
            return
        modo_idx = self._cb_modo_portas.SelectedIndex
        modo_portas = self._modos_portas[modo_idx] if 0 <= modo_idx < len(self._modos_portas) else ra.MODO_PORTAS_SEM
        self.resultado = {
            "receita": self._receita_atual,
            "plano": self._plano_atual,
            "modo_portas": modo_portas,
        }
        self.confirmado = True
        self.win.Close()


def run(doc, uidoc, view):
    """Ponto de entrada do botão Clonar Acabamentos."""
    if not HAS_REVIT or not HAS_WPF:
        return

    rooms = [
        r for r in FilteredElementCollector(doc)
        .OfCategory(BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
        if isinstance(r, Room) and float(r.Area) > 1e-4
    ]
    if not rooms:
        forms.alert(
            u"Crie um ambiente com área válida para receber os acabamentos.",
            title=u"Clonar Acabamentos",
        )
        return

    rooms.sort(key=lambda r: _nome_ambiente(r).lower())
    rooms_por_id = dict((_eid_int(r.Id), r) for r in rooms)

    idx_inicial = 0
    try:
        sel_ids = set(_eid_int(eid) for eid in uidoc.Selection.GetElementIds())
        for i, r in enumerate(rooms):
            if _eid_int(r.Id) in sel_ids:
                idx_inicial = i
                break
    except Exception:
        pass

    cache = construir_cache_documento(doc)
    prefs = carregar_preferencias()
    win = ClonarAcabamentosWindow(doc, rooms, cache, idx_origem_inicial=idx_inicial, prefs=prefs)
    win.ShowDialog()
    if not win.confirmado or not win.resultado:
        return

    salvar_preferencias({"modo_portas": win.resultado["modo_portas"]})
    res = aplicar_plano_clonagem(
        doc,
        win.resultado["receita"],
        win.resultado["plano"],
        rooms_por_id,
        opcoes={"modo_portas": win.resultado["modo_portas"]},
    )

    msg = (
        u"Clonagem concluída!\n\n"
        u"✔ Ambientes atualizados: {0}\n"
        u"✘ Ambientes com erro (revertidos): {1}\n\n"
        u"Criados — Piso: {2} | Forro: {3} | Revestimento: {4} | Rodapé: {5}\n"
        u"Substituídos — Piso: {6} | Forro: {7} | Revestimento: {8} | Rodapé: {9}"
    ).format(
        res["ambientes_ok"],
        res["ambientes_erro"],
        res["criados"]["piso"],
        res["criados"]["forro"],
        res["criados"]["revestimento"],
        res["criados"]["rodape"],
        res["substituidos"]["piso"],
        res["substituidos"]["forro"],
        res["substituidos"]["revestimento"],
        res["substituidos"]["rodape"],
    )
    if res["erros"]:
        msg += u"\n\nAvisos/erros:\n" + u"\n".join(res["erros"][:8])
    forms.alert(msg, title=u"Clonar Acabamentos", warn_icon=bool(res["erros"]))

# -*- coding: utf-8 -*-
__title__ = "Forros por\nAmbiente"
__author__ = "AutoBIM"
__version__ = "Versão 1.1"
__doc__ = """Cria forros automaticamente em lote nos ambientes da vista ativa ou selecionados, com recuo perimetral para tabica/sanca e geração opcional da Planta de Forro Refletido (RCP) com View Range ajustado."""

import os
import json
import codecs
import clr
clr.AddReference("System")
clr.AddReference("PresentationFramework")

from System.Collections.Generic import List
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB.Architecture import Room
from pyrevit import forms, revit, script
import Snippets._produtividade_v110 as pv
try:
    reload(pv)
except Exception:
    pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

FT = 1.0 / 0.3048
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_ceilings_settings.json")


def carregar_preferencias():
    try:
        if os.path.exists(SETTINGS_PATH):
            with codecs.open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def salvar_preferencias(dados):
    try:
        atual = carregar_preferencias()
        atual.update(dados)
        with codecs.open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def nome_tipo(el):
    try:
        p = el.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_NAME)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    return el.Name


def nome_ambiente(room):
    try:
        n = room.get_Parameter(BuiltInParameter.ROOM_NAME).AsString()
        num = room.Number
        return u"{} - {}".format(num, n) if num else n
    except Exception:
        return str(room.Id)


ceiling_types = list(FilteredElementCollector(doc).OfClass(CeilingType).ToElements())
if not ceiling_types:
    forms.alert(u"Nenhum tipo de forro encontrado no projeto.", exitscript=True)

ceiling_types.sort(key=lambda c: nome_tipo(c).lower())
nomes_forros = [nome_tipo(c) for c in ceiling_types]

niveis = sorted(
    FilteredElementCollector(doc).OfClass(Level).ToElements(),
    key=lambda l: l.Elevation
)
nomes_niveis = [u"{}  ({:.2f} m)".format(l.Name, l.Elevation * 0.3048) for l in niveis]

nivel_vista = 0
try:
    gl = view.GenLevel
    if gl is not None:
        for i, l in enumerate(niveis):
            if l.Id == gl.Id:
                nivel_vista = i
                break
except Exception:
    pass

prefs = carregar_preferencias()
win = pv.ForrosAmbienteWindow(nomes_forros, nomes_niveis, nivel_vista, prefs)
win.ShowDialog()

if not win.confirmado:
    script.exit()

op = win.resultado
ceiling_type = ceiling_types[op["ceiling_idx"]]
nivel = niveis[op["level_idx"]]
altura_ft = op["altura_m"] * FT
tabica_ft = op["tabica_cm"] / 30.48

op_save = dict(op)
op_save["ceiling"] = nomes_forros[op["ceiling_idx"]]
salvar_preferencias(op_save)

rooms = []
if op["escopo_idx"] == 0:
    todos_vista = [
        r for r in FilteredElementCollector(doc, view.Id)
        .OfCategory(BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
        .ToElements()
        if isinstance(r, Room) and r.Area > 0
    ]
    if not todos_vista:
        forms.alert(u"Nenhum ambiente encontrado na vista ativa.", exitscript=True)

    mapa_rooms = {}
    for r in todos_vista:
        chave = u"{}  ({:.1f} m²)".format(nome_ambiente(r), r.Area * 0.092903)
        mapa_rooms[chave] = r

    selecionados_nomes = forms.SelectFromList.show(
        sorted(mapa_rooms.keys()),
        title=u"Selecione os Ambientes que receberão Forro",
        button_name=u"Criar Forros",
        multiselect=True
    )
    if not selecionados_nomes:
        script.exit()
    rooms = [mapa_rooms[k] for k in selecionados_nomes]
else:
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if isinstance(el, Room) and el.Area > 0:
            rooms.append(el)
    if not rooms:
        with forms.WarningBar(title=u"Selecione os Ambientes para criar o forro e clique em Finish"):
            rooms = revit.pick_elements_by_category(BuiltInCategory.OST_Rooms)
    rooms = [r for r in (rooms or []) if r.Area > 0]

if not rooms:
    forms.alert(u"Nenhum ambiente válido selecionado.", exitscript=True)


def flatten(curve, z):
    dz = z - curve.GetEndPoint(0).Z
    if abs(dz) < 1e-9:
        return curve
    return curve.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, dz)))


def signed_area_pts(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        p = pts[i]
        q = pts[(i + 1) % n]
        a += p.X * q.Y - q.X * p.Y
    return a * 0.5


def make_ccw_curves(curves):
    pts = [c.GetEndPoint(0) for c in curves]
    if signed_area_pts(pts) >= 0:
        return curves
    return [c.CreateReversed() for c in reversed(curves)]


boundary_opts = SpatialElementBoundaryOptions()
boundary_opts.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish

z0 = nivel.Elevation
criados = 0
erros = 0
rcp_criada = None

with Transaction(doc, u"Criar Forros por Ambiente") as t:
    t.Start()

    for room in rooms:
        try:
            seg_lists = room.GetBoundarySegments(boundary_opts)
            if not seg_lists or seg_lists.Count == 0:
                continue

            lacos_curvas = []
            for sl in seg_lists:
                curvas = [flatten(seg.GetCurve(), z0) for seg in sl]
                if len(curvas) >= 3:
                    lacos_curvas.append(curvas)

            if not lacos_curvas:
                continue

            lacos_curvas.sort(
                key=lambda cs: abs(signed_area_pts([c.GetEndPoint(0) for c in cs])),
                reverse=True
            )

            outer_curves = make_ccw_curves(lacos_curvas[0])
            outer_list = List[Curve]()
            for c in outer_curves:
                outer_list.Add(c)
            outer_loop = CurveLoop.Create(outer_list)

            if tabica_ft > 1e-4:
                try:
                    outer_loop = CurveLoop.CreateViaOffset(outer_loop, -tabica_ft, XYZ.BasisZ)
                except Exception:
                    pass

            loops_finais = List[CurveLoop]()
            loops_finais.Add(outer_loop)

            for ilha_cs in lacos_curvas[1:]:
                ilha_list = List[Curve]()
                for c in ilha_cs:
                    ilha_list.Add(c)
                loops_finais.Add(CurveLoop.Create(ilha_list))

            forro = Ceiling.Create(doc, loops_finais, ceiling_type.Id, nivel.Id)
            if forro:
                p_off = forro.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM)
                if p_off and not p_off.IsReadOnly:
                    p_off.Set(altura_ft)
                criados += 1

        except Exception as e:
            erros += 1
            print("Erro no ambiente {}: {}".format(nome_ambiente(room), str(e)))

    if op.get("gerar_rcp", False):
        rcp_criada = pv.criar_ou_ajustar_planta_forro_nivel(
            doc,
            nivel,
            altura_ft,
            prefixo=op.get("prefixo_rcp", u"Forro - "),
        )

    t.Commit()

if rcp_criada is not None and op.get("abrir_rcp", False):
    try:
        uidoc.ActiveView = rcp_criada
    except Exception:
        pass

msg = u"Concluído!\n\n✔ Forros criados: {}\n✘ Com erro: {}".format(criados, erros)
if rcp_criada is not None:
    msg += u"\n✔ Planta de Forro (RCP): {}".format(unicode(rcp_criada.Name))

forms.alert(msg, title=u"Forros por Ambiente", warn_icon=False)

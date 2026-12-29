# -*- coding: utf-8 -*-
"""Testes de integracao do Lote 3 do Overhaul Visual v1.1.0 (AutoBIM)."""

import ast
import builtins
import os
import sys
import types
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CONTAINERS = ("StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer")
FORBIDDEN_ATTRS = ("FontWeight", "FontSize", "Foreground", "FontFamily")
FORBIDDEN_BRANDS = ("OC_", "Oficina Criativa", "MAPA-IA", "OC_MAPA")


def _install_stubs():
    builtins.unicode = str
    builtins.basestring = str

    if "clr" not in sys.modules:
        clr_mod = types.ModuleType("clr")
        clr_mod.AddReference = lambda *a, **kw: None
        sys.modules["clr"] = clr_mod

    for mod_name in (
        "System",
        "System.Collections",
        "System.Collections.Generic",
        "System.Windows",
        "System.Windows.Controls",
        "System.Windows.Media",
        "Autodesk",
        "Autodesk.Revit",
        "Autodesk.Revit.DB",
        "Autodesk.Revit.DB.Architecture",
        "Autodesk.Revit.UI",
        "Autodesk.Revit.UI.Selection",
        "pyrevit",
        "pyrevit.forms",
        "pyrevit.script",
    ):
        if mod_name not in sys.modules:
            sys.modules[mod_name] = types.ModuleType(mod_name)

    sys.modules["System.Collections.Generic"].List = list
    win = sys.modules["System.Windows"]
    if not hasattr(win, "Thickness"):
        win.Thickness = lambda *a: a
    if not hasattr(win, "HorizontalAlignment"):
        win.HorizontalAlignment = types.SimpleNamespace(Right=2)
    if not hasattr(win, "VerticalAlignment"):
        win.VerticalAlignment = types.SimpleNamespace(Center=1)
    if not hasattr(win, "CornerRadius"):
        win.CornerRadius = lambda *a: a

    ctrl = sys.modules["System.Windows.Controls"]
    for cname in ("Border", "StackPanel", "TextBlock", "CheckBox"):
        if not hasattr(ctrl, cname):
            setattr(ctrl, cname, type(cname, (object,), {}))
    if not hasattr(ctrl, "Orientation"):
        ctrl.Orientation = types.SimpleNamespace(Horizontal=0)

    media = sys.modules["System.Windows.Media"]
    if not hasattr(media, "Color"):
        media.Color = types.SimpleNamespace(FromRgb=lambda r, g, b: (r, g, b))
    if not hasattr(media, "SolidColorBrush"):
        media.SolidColorBrush = lambda c: c

    db = sys.modules["Autodesk.Revit.DB"]
    for dname in ("XYZ", "Options", "Solid", "GeometryInstance"):
        if not hasattr(db, dname):
            setattr(db, dname, type(dname, (object,), {}))
    if not hasattr(db, "ViewDetailLevel"):
        db.ViewDetailLevel = types.SimpleNamespace(Coarse=1, Fine=3)
    if not hasattr(db, "BuiltInCategory"):
        db.BuiltInCategory = types.SimpleNamespace(
            OST_Walls=-2000011,
            OST_Floors=-2000032,
            OST_Ceilings=-2000038,
            OST_Roofs=-2000035,
            OST_StructuralFraming=-2001320,
            OST_StructuralColumns=-2001330,
            OST_Columns=-2000100,
            OST_GenericModel=-2000151,
            OST_Stairs=-2000120,
            OST_Ramps=-2000180,
            OST_Parts=-2000269,
            OST_CurtainWallMullions=-2000171,
            OST_CurtainWallPanels=-2000170,
            OST_Doors=-2000023,
            OST_Windows=-2000014,
        )
    if not hasattr(db, "__all__"):
        db.__all__ = ["XYZ", "Options", "ViewDetailLevel", "Solid", "GeometryInstance", "BuiltInCategory"]

    arch = sys.modules["Autodesk.Revit.DB.Architecture"]
    for aname in ("Room", "RoomTag"):
        if not hasattr(arch, aname):
            setattr(arch, aname, type(aname, (object,), {}))

    sel = sys.modules["Autodesk.Revit.UI.Selection"]
    if not hasattr(sel, "ObjectType"):
        sel.ObjectType = types.SimpleNamespace(Element=1)
    if not hasattr(sel, "ObjectSnapTypes"):
        sel.ObjectSnapTypes = types.SimpleNamespace(**{"None": 0})
    if not hasattr(sel, "ISelectionFilter"):
        sel.ISelectionFilter = object

    forms = sys.modules["pyrevit.forms"]
    if not hasattr(forms, "WPFWindow"):
        forms.WPFWindow = type("WPFWindow", (object,), {})
    if not hasattr(forms, "alert"):
        forms.alert = lambda *a, **kw: None
    sys.modules["pyrevit"].forms = forms
    sys.modules["pyrevit"].script = sys.modules["pyrevit.script"]


def _validar_xaml_autobim(testcase, xaml_str, nomes_esperados, nome_teste):
    testcase.assertIn("#0F172A", xaml_str, nome_teste + ": falta cabecalho #0F172A")
    testcase.assertIn("#0284C7", xaml_str, nome_teste + ": falta destaque #0284C7")
    root = ET.fromstring(xaml_str.encode("utf-8"))
    x_names = set()
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        for attr_k, attr_v in elem.attrib.items():
            local_k = attr_k.split("}")[-1]
            if local_k == "Name":
                x_names.add(attr_v)
            if tag in CONTAINERS and local_k in FORBIDDEN_ATTRS:
                testcase.fail(
                    "{}: atributo proibido '{}' em <{}>".format(nome_teste, local_k, tag)
                )
    for n in nomes_esperados:
        testcase.assertIn(n, x_names, "{}: x:Name ausente '{}'".format(nome_teste, n))


class TestUIThemeLote3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        import Snippets._ui_theme as uit
        import Snippets._audit_viz as av
        import Snippets._section_dims as sd
        import Snippets._updater as upd

        cls.uit = uit
        cls.av = av
        cls.sd = sd
        cls.upd = upd

    def test_arquivos_ironpython_e_sem_marcas_externas(self):
        caminhos = [
            os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"),
            os.path.join(LIB_DIR, "Snippets", "_audit_viz.py"),
            os.path.join(LIB_DIR, "Snippets", "_section_dims.py"),
            os.path.join(LIB_DIR, "Snippets", "_updater.py"),
        ]
        for p in caminhos:
            raw = open(p, "rb").read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + p)
            txt = raw.decode("utf-8")
            tree = ast.parse(txt, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + p)
                if isinstance(node, ast.FunctionDef):
                    self.assertIsNone(node.returns, "type annotation em: " + p)
                    for arg in node.args.args:
                        self.assertIsNone(arg.annotation, "type annotation em: " + p)
            for marca in FORBIDDEN_BRANDS:
                self.assertNotIn(marca, txt, "Marca proibida '{}' em: {}".format(marca, p))

        theme_src = open(os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"), "r", encoding="utf-8").read()
        self.assertEqual(theme_src.count("SD.PointF("), 1)
        self.assertIn("Array[SD.PointF]", theme_src)

    def test_xamls_lote3_validos_e_preservam_nomes(self):
        _validar_xaml_autobim(
            self,
            self.av.XAML_COLORIR,
            ["cb_cat", "cb_crit", "tb_transp", "sp_legenda", "btn_reset", "btn_cancel", "btn_ok", "btn_pal_0", "btn_pal_1", "btn_pal_2", "btn_pal_3", "img_previa", "lbl_previa_resumo"],
            "XAML_COLORIR",
        )
        _validar_xaml_autobim(
            self,
            self.sd.XAML_PE_DIREITO,
            ["cb_escopo", "cb_pos", "cb_tipo", "ck_piso_forro", "ck_forro_laje", "ck_cota_total", "ck_prio_acab", "ck_usar_level", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_PE_DIREITO",
        )
        _validar_xaml_autobim(
            self,
            self.sd.XAML_ESQUADRIAS_CORTE,
            ["cb_escopo", "cb_lado", "cb_tipo", "ck_janelas", "ck_portas", "ck_peitoril", "ck_altura", "ck_superior", "ck_largura", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_ESQUADRIAS_CORTE",
        )
        _validar_xaml_autobim(
            self,
            self.sd.XAML_INCLINACAO_TELHADO,
            ["cb_escopo", "cb_estilo", "cb_fmt", "cb_dir", "cb_text_type", "tb_off_mm", "tb_len_mm", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_INCLINACAO_TELHADO",
        )
        _validar_xaml_autobim(
            self,
            self.sd.XAML_CORTE_AUTO,
            ["ck_ca_vert", "ck_ca_pd", "ck_ca_esq", "cb_ca_lado", "cb_ca_tipo", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_CORTE_AUTO",
        )
        _validar_xaml_autobim(
            self,
            self.sd.XAML_SELECAO_CORTE,
            ["ck_sc_tot", "ck_sc_mesclar_piso", "ck_sc_esq", "cb_sc_lado_v", "cb_sc_tipo", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_SELECAO_CORTE",
        )
        _validar_xaml_autobim(
            self,
            self.upd.XAML_UPDATER,
            ["lbl_ver_local", "lbl_status", "lbl_repo_aviso", "tb_notas", "ck_auto_check", "btn_verificar", "btn_ignorar", "btn_atualizar", "btn_fechar"],
            "XAML_UPDATER",
        )

    def test_paletas_colorir_helpers(self):
        self.assertGreaterEqual(len(self.av.PALETAS_COLORIR), 4)
        self.assertEqual(self.av._paleta_cor_idx(0, 0), self.av.PALETA_RGB[0])
        c_pastel = self.av._paleta_cor_idx(0, 1)
        self.assertEqual(len(c_pastel), 3)
        self.assertNotEqual(c_pastel, self.av.PALETA_RGB[0])

    def test_renderizadores_lote3_geram_png_e_resumo(self):
        casos = [
            (self.uit.renderizar_colorir_elementos_png, {"paleta_nome": u"Pastel", "cores": [(100, 150, 200), (200, 120, 80)], "transparencia": 25, "qtd_grupos": 4, "qtd_elems": 18}),
            (self.uit.renderizar_corte_pe_direito_png, {"pd_pf": True, "pd_fl": True, "pd_tot": True, "pd_pos": 0, "pd_acab": True, "pd_lvl": True}),
            (self.uit.renderizar_corte_esquadrias_png, {"eq_jan": True, "eq_por": True, "eq_pei": True, "eq_alt": True, "eq_sup": True, "eq_lar": True, "eq_lado": 0}),
            (self.uit.renderizar_inclinacao_telhado_png, {"it_est": 0, "it_fmt": 2, "it_dir": 0, "it_off": 3.5, "it_len": 14.0}),
            (self.uit.renderizar_inclinacao_telhado_png, {"it_est": 1, "it_fmt": 0, "it_dir": 1, "it_off": 4.0, "it_len": 12.0}),
            (self.uit.renderizar_corte_auto_png, {"modo": u"auto", "ca_vert": True, "ca_pd": True, "ca_esq": True, "ca_lado": 0}),
            (self.uit.renderizar_corte_auto_png, {"modo": u"selecao", "sc_tot": True, "sc_mesclar_piso": True, "sc_esq": True, "sc_lado_v": 2}),
        ]
        for fn, params in casos:
            png, resumo = fn(params)
            self.assertTrue(png.startswith(PNG_SIG), "PNG invalido em " + fn.__name__)
            self.assertTrue(len(png) > 100, "PNG pequeno demais em " + fn.__name__)
            self.assertTrue(bool(unicode(resumo).strip()), "Resumo vazio em " + fn.__name__)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Testes de integracao para Biblioteca AutoBIM e reorganizacao da ribbon."""

import ast
import builtins
import os
import re
import shutil
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path if "sys" in globals() else []:
    pass

import sys
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)


def _install_stubs():
    clr_mod = types.ModuleType("clr")
    clr_mod.AddReference = lambda *a, **kw: None
    sys.modules["clr"] = clr_mod

    db_mod = types.ModuleType("Autodesk.Revit.DB")
    db_mod.Transaction = object
    db_mod.Family = object
    sys.modules["Autodesk"] = types.ModuleType("Autodesk")
    sys.modules["Autodesk.Revit"] = types.ModuleType("Autodesk.Revit")
    sys.modules["Autodesk.Revit.DB"] = db_mod

    forms_mod = types.ModuleType("pyrevit.forms")
    forms_mod.WPFWindow = type("WPFWindow", (object,), {})
    forms_mod.alert = lambda *a, **kw: None
    pyrevit_mod = types.ModuleType("pyrevit")
    pyrevit_mod.forms = forms_mod
    sys.modules["pyrevit"] = pyrevit_mod
    sys.modules["pyrevit.forms"] = forms_mod

    builtins.unicode = str


class TestBibliotecaAutoBIM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        import Snippets._biblioteca_autobim as bib
        cls.bib = bib

    def test_ribbon_sem_ampersand_e_painel_criacao_biblioteca(self):
        tab_dir = os.path.join(REPO_ROOT, "AutoBIM.tab")
        with open(os.path.join(tab_dir, "bundle.yaml"), "r", encoding="utf-8") as ft:
            tab_txt = ft.read()
        self.assertIn("Criação e Biblioteca", tab_txt)

        # Nenhum bundle.yaml da ribbon pode conter '&'
        for root_dir, _, files in os.walk(tab_dir):
            for fn in files:
                if fn.lower() == "bundle.yaml":
                    fp = os.path.join(root_dir, fn)
                    with open(fp, "r", encoding="utf-8") as fb:
                        txt_b = fb.read()
                    self.assertNotIn("&", txt_b, "Caractere '&' encontrado em: " + fp)

        painel_dir = os.path.join(tab_dir, "Criação e Biblioteca.panel")
        self.assertTrue(os.path.isdir(painel_dir))
        with open(os.path.join(painel_dir, "bundle.yaml"), "r", encoding="utf-8") as fp_b:
            painel_txt = fp_b.read()
        for cmd in ("BibliotecaAutoBIM", "GeradorEsquadrias", "CriadorMateriais"):
            self.assertIn(cmd, painel_txt)
            self.assertTrue(os.path.isdir(os.path.join(painel_dir, cmd + ".pushbutton")))

        for menu, comandos in (
            ("ConversaoBlocos", ("ConversorBlocos", "FurarComBloco")),
            ("EscadasProtecoes", ("GeradorEscadas", "GeradorRampas", "GeradorGuardaCorpos")),
        ):
            self.assertIn("  - " + menu, painel_txt.splitlines())
            menu_dir = os.path.join(painel_dir, menu + ".pulldown")
            with open(os.path.join(menu_dir, "bundle.yaml"), "r", encoding="utf-8") as fm:
                layout = [linha.strip()[2:] for linha in fm if linha.strip().startswith("- ")]
            self.assertEqual(layout, list(comandos))
            for cmd in comandos:
                self.assertNotIn("  - " + cmd, painel_txt.splitlines())
                self.assertTrue(os.path.isfile(os.path.join(menu_dir, cmd + ".pushbutton", "script.py")))
            for icone in ("icon.png", "icon.dark.png"):
                with open(os.path.join(menu_dir, icone), "rb") as imagem:
                    self.assertEqual(imagem.read(8), b"\x89PNG\r\n\x1a\n")

        # Compatibilidade IronPython 2.7 + XAML + sem marcas externas
        btn_dir = os.path.join(painel_dir, "BibliotecaAutoBIM.pushbutton")
        for ic in ("icon.png", "icon.dark.png"):
            ic_p = os.path.join(btn_dir, ic)
            self.assertTrue(os.path.isfile(ic_p))
            with open(ic_p, "rb") as fi:
                self.assertEqual(fi.read(8), b"\x89PNG\r\n\x1a\n")

        for py_p in (
            os.path.join(btn_dir, "script.py"),
            os.path.join(LIB_DIR, "Snippets", "_biblioteca_autobim.py"),
        ):
            with open(py_p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + py_p)
            texto = raw.decode("utf-8")
            tree = ast.parse(texto, filename=py_p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + py_p)
            self.assertNotIn("oficina criativa", texto.lower())
            self.assertIsNone(re.search(r"\bOC_", texto))

        xaml = self.bib.XAML_BIBLIOTECA_AUTOBIM
        root = ET.fromstring(xaml.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            t = elem.tag.split("}")[-1]
            if t in proib_tags:
                for attr in elem.attrib:
                    a = attr.split("}")[-1]
                    self.assertNotIn(a, proib_attrs, "Atributo {} proibido em {}".format(a, t))

        for token in ("tb_busca", "pnl_colecoes", "pnl_categorias", "pnl_tipos", "pnl_cards", "sl_zoom", "cb_ordem"):
            self.assertIn(token, xaml)

        with open(os.path.join(LIB_DIR, "Snippets", "_biblioteca_autobim.py"), "r", encoding="utf-8") as f_bib:
            bib_src = f_bib.read()
        self.assertIn('clr.AddReference("System")', bib_src)
        self.assertIn('clr.AddReference("PresentationFramework")', bib_src)
        self.assertIn('clr.AddReference("PresentationCore")', bib_src)
        idx_sys_proc = bib_src.find("from System.Diagnostics import Process as SysProcess")
        idx_has_wpf = bib_src.find("HAS_WPF_BIB = True")
        self.assertGreater(idx_sys_proc, 0)
        self.assertGreater(idx_has_wpf, idx_sys_proc)
        # SysProcess deve ficar em bloco try/except separado antes do bloco HAS_WPF_BIB
        self.assertIn("except Exception:\n    SysProcess = None", bib_src[:idx_has_wpf])

    def test_catalogo_registro_scan_filtros_favorito_e_miniatura(self):
        tmp = tempfile.mkdtemp(prefix="autobim_bib_test_")
        try:
            sub_dir = os.path.join(tmp, "_subfamilias")
            blocos_dir = os.path.join(tmp, "Blocos")
            os.makedirs(sub_dir)
            os.makedirs(blocos_dir)

            rfa_porta = os.path.join(tmp, "AutoBIM_PORTA MADEIRA - Giro - 1 Folha Lisa.rfa")
            rfa_porta_bak = os.path.join(tmp, "AutoBIM_PORTA MADEIRA - Giro - 1 Folha Lisa.0001.rfa")
            rfa_sub = os.path.join(sub_dir, "Sub_Folha.rfa")
            rfa_ducha = os.path.join(blocos_dir, "AutoBIM_DUCHA_Deca.rfa")
            for p in (rfa_porta, rfa_porta_bak, rfa_sub, rfa_ducha):
                with open(p, "wb") as f:
                    f.write(b"RFA_TEST")

            cat_json = os.path.join(tmp, "catalogo_autobim.json")
            self.bib.registrar_familia_catalogo(
                rfa_ducha,
                origem="blocos",
                categoria=u"Peças Hidrossanitárias",
                tipo_produto=u"Automático (pelo nome do arquivo)",
                fabricante=u"Deca",
                modelo=u"Acqua",
                dimensoes=u"124 x 124,2 x 342 mm",
                receita={"arquivo_origem": r"C:\teste\ducha.skp"},
                catalogo_path=cat_json,
            )

            itens = self.bib.escanear_catalogo_familias(pasta_raiz=tmp, catalogo_path=cat_json)
            # Backup .0001.rfa e _subfamilias devem ser ignorados -> 2 familias validas
            self.assertEqual(len(itens), 2)
            ducha_reg = [x for x in itens if "DUCHA" in x.get("nome_arquivo", "")][0]
            self.assertEqual(ducha_reg.get("tipo_produto"), u"CHUVEIRO")

            self.assertTrue(self.bib.alternar_favorito_catalogo(rfa_ducha, catalogo_path=cat_json))
            self.bib.marcar_uso_catalogo(rfa_ducha, catalogo_path=cat_json)

            itens_at = self.bib.escanear_catalogo_familias(pasta_raiz=tmp, catalogo_path=cat_json)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="blocos")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="esquadrias")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="favoritas")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="recentes")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, busca=u"deca")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, categoria=u"Portas")), 1)

            # Miniatura isometrica PNG valida
            partes_cubo = [{
                "nome": "Cubo",
                "vertices": [
                    (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
                    (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
                ],
                "triangulos": [
                    (0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7),
                    (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
                ],
                "rgb": (2, 132, 199),
                "visivel": True,
            }]
            png = self.bib.renderizar_miniatura_bloco_png(partes_cubo, largura_px=160, altura_px=120)
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(png), 150)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

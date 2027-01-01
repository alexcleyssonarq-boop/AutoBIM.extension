# -*- coding: utf-8 -*-
"""Testes de integracao para o Conversor de Blocos 3D (_conversor_blocos)."""

import ast
import builtins
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)


def _install_stubs():
    clr_mod = types.ModuleType("clr")
    clr_mod.AddReference = lambda *a, **kw: None
    sys.modules["clr"] = clr_mod

    sys.modules["System"] = types.ModuleType("System")
    col_gen = types.ModuleType("System.Collections.Generic")
    col_gen.List = list
    sys.modules["System.Collections"] = types.ModuleType("System.Collections")
    sys.modules["System.Collections.Generic"] = col_gen

    wf_mod = types.ModuleType("System.Windows.Forms")
    wf_mod.FolderBrowserDialog = type("FolderBrowserDialog", (object,), {})
    wf_mod.OpenFileDialog = type("OpenFileDialog", (object,), {})
    wf_mod.ColorDialog = type("ColorDialog", (object,), {})
    wf_mod.DialogResult = types.SimpleNamespace(OK=1)
    sys.modules["System.Windows.Forms"] = wf_mod

    db_mod = types.ModuleType("Autodesk.Revit.DB")
    db_mod.IFamilyLoadOptions = object
    sys.modules["Autodesk"] = types.ModuleType("Autodesk")
    sys.modules["Autodesk.Revit"] = types.ModuleType("Autodesk.Revit")
    sys.modules["Autodesk.Revit.DB"] = db_mod

    forms_mod = types.ModuleType("pyrevit.forms")
    forms_mod.WPFWindow = type("WPFWindow", (object,), {})
    forms_mod.alert = lambda *a, **kw: None
    script_mod = types.ModuleType("pyrevit.script")
    pyrevit_mod = types.ModuleType("pyrevit")
    pyrevit_mod.forms = forms_mod
    pyrevit_mod.script = script_mod

    sys.modules["pyrevit"] = pyrevit_mod
    sys.modules["pyrevit.forms"] = forms_mod
    sys.modules["pyrevit.script"] = script_mod

    builtins.unicode = str


class TestConversorBlocos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        import Snippets._conversor_blocos as cb
        import Snippets._viewport3d_wpf as vp3d
        cls.cb = cb
        cls.vp3d = vp3d

    def test_guias_apontam_para_controles_das_duas_telas(self):
        from Snippets import _ui_guia as guia
        root = ET.fromstring(self.cb.XAML_CONVERSOR_BLOCOS.encode("utf-8"))
        key = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
        nomes = set(e.get(key) for e in root.iter())
        for passos, total in ((self.cb.PASSOS_CONVERSOR, 8), (self.cb.PASSOS_AJUSTES, 5)):
            self.assertEqual(len(passos), total)
            for inicio, fim, titulo, texto in passos:
                self.assertIn(inicio, nomes)
                self.assertIn(fim or inicio, nomes)
                self.assertTrue(titulo and texto)
        camada = ET.fromstring(guia.XAML_GUIA.encode("utf-8"))
        self.assertTrue({"fechar", "anterior", "proximo", "pular", "realce"}.issubset(
            set(e.get(key) for e in camada.iter())))

    def test_guias_das_janelas_de_criacao_e_biblioteca(self):
        import ast
        from pathlib import Path
        from Snippets._ui_theme import XAML_OPCAO_C

        key = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
        for nome, constante, total in (
            ("_biblioteca_autobim", "XAML_BIBLIOTECA_AUTOBIM", 5),
            ("_esquadrias_gen", "XAML_ESQUADRIAS", 6),
            ("_materiais_gen", "XAML_CRIADOR_MATERIAIS", 6),
        ):
            codigo = Path(LIB_DIR, "Snippets", nome + ".py").read_text(encoding="utf8")
            arvore = ast.parse(codigo)
            valores = {no.targets[0].id: no.value for no in arvore.body
                       if isinstance(no, ast.Assign) and isinstance(no.targets[0], ast.Name)}
            xaml = ast.get_source_segment(codigo, valores[constante])
            # A constante de Materiais intercala o recurso compartilhado no XAML.
            xaml = xaml.replace('""" + XAML_OPCAO_C + u"""', XAML_OPCAO_C)
            root = ET.fromstring(ast.literal_eval(xaml))
            nomes = {e.get(key) for e in root.iter()}
            self.assertIn("btn_como_usar", nomes)
            passos = ast.literal_eval(valores["PASSOS_GUIA"])
            self.assertEqual(len(passos), total)
            galeria = ast.literal_eval(valores["PASSOS_GALERIA"]) if "PASSOS_GALERIA" in valores else ()
            if nome == "_biblioteca_autobim":
                self.assertIn("def guia_catalogo(self):", codigo)
                nomes.add("guia_catalogo")
                slider = next(e for e in root.iter() if e.get(key) == "sl_zoom")
                self.assertEqual((slider.get("Minimum"), slider.get("Maximum")), ("168", "255"))
            if nome in ("_materiais_gen", "_biblioteca_autobim", "_esquadrias_gen"):
                controles = {e.get(key): e for e in root.iter() if e.get(key)}
                self.assertEqual(controles["brd_cabecalho"].get("Style"), "{StaticResource CabecalhoClaro}")
                pais = {filho: pai for pai in root.iter() for filho in pai}
                self.assertTrue(pais[controles["img_comando"]].tag.endswith("}DockPanel"))
            for inicio, fim, titulo, texto in passos + galeria:
                self.assertIn(inicio, nomes)
                self.assertIn(fim or inicio, nomes)
                self.assertTrue(titulo and texto)

    def test_cartao_nao_cobre_o_realce_na_janela_minima(self):
        from Snippets._ui_guia import posicao_cartao
        for alvo in ((16, 86, 492, 341), (530, 75, 922, 358),
                     (800, 597, 929, 640), (60, 510, 900, 590), (30, 20, 920, 120)):
            x, y = posicao_cartao((944, 641), alvo, (338, 230))
            self.assertTrue(0 <= x <= 606 and 0 <= y <= 411)
            self.assertTrue(x >= alvo[2] or x + 338 <= alvo[0] or
                            y >= alvo[3] or y + 230 <= alvo[1])

    def test_tema_conversor_opcao_c(self):
        self.assertTrue(os.path.isfile(self.cb.ICONE_CONVERSOR))
        root = ET.fromstring(self.cb.XAML_CONVERSOR_BLOCOS.encode("utf-8"))
        key = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
        controls = {e.get(key): e for e in root.iter() if e.get(key)}
        self.assertIn("img_comando", controls)
        self.assertEqual(controls["brd_cabecalho"].get("Style"), "{StaticResource CabecalhoClaro}")
        pais = {filho: pai for pai in root.iter() for filho in pai}
        self.assertTrue(pais[controls["img_comando"]].tag.endswith("}DockPanel"))
        self.assertEqual(controls["cb_tipo_produto"].get("IsEditable"), "True")
        self.assertIn("PART_EditableTextBox", controls)
        self.assertIn("PART_Popup", controls)
        self.assertEqual(controls["btn_ok"].get("IsEnabled"), "False")
        self.assertEqual(controls["ck_planta_limpa"].get("Style"), "{StaticResource OpcaoPill}")

        raios = [int(e.get("CornerRadius")) for e in root.iter() if e.get("CornerRadius")]
        self.assertLessEqual(max(raios), 8)
        for e in root.iter():
            if e.get(key) == "frame":
                self.assertEqual(e.get("CornerRadius"), "5")

    def test_enquadramento_conversor_em_janela_larga(self):
        # Largura de 2, profundidade de 4 e altura de 6, em uma tela 2:1.
        caixa = (-1, 1, -2, 2, 0, 6)
        dist, planta = self.vp3d.enquadramento_bloco(caixa, 2.0, "planta", 0, 0)
        self.assertAlmostEqual(planta, 8.8)
        self.assertGreater(dist, 16.6)
        _, frente = self.vp3d.enquadramento_bloco(caixa, 2.0, "frente", 0, 0)
        self.assertAlmostEqual(frente, 13.2)
        _, retrato = self.vp3d.enquadramento_bloco(caixa, 0.25, "frente", 0, 0)
        self.assertAlmostEqual(retrato, 2.2)

    def test_estrutura_pushbutton_e_compatibilidade_ironpython_xaml(self):
        painel = os.path.join(REPO_ROOT, "AutoBIM.tab", "Criação e Biblioteca.panel")
        menu = os.path.join(painel, "ConversaoBlocos.pulldown")
        pasta_btn = os.path.join(menu, "ConversorBlocos.pushbutton")
        script_p = os.path.join(pasta_btn, "script.py")
        icon_p = os.path.join(pasta_btn, "icon.png")
        icon_d = os.path.join(pasta_btn, "icon.dark.png")
        bundle_p = os.path.join(painel, "bundle.yaml")
        mod_p = os.path.join(LIB_DIR, "Snippets", "_conversor_blocos.py")

        for p in (script_p, icon_p, icon_d, bundle_p, mod_p):
            self.assertTrue(os.path.exists(p), "Arquivo ausente: " + p)

        with open(bundle_p, "r", encoding="utf-8") as fb:
            self.assertIn("  - ConversaoBlocos\n", fb.read())
        with open(os.path.join(menu, "bundle.yaml"), "r", encoding="utf-8") as fb:
            self.assertIn("  - ConversorBlocos\n", fb.read())

        for p_icon in (icon_p, icon_d):
            with open(p_icon, "rb") as fi:
                self.assertTrue(fi.read(8) == b"\x89PNG\r\n\x1a\n")

        vp_p = os.path.join(LIB_DIR, "Snippets", "_viewport3d_wpf.py")
        for p_py in (script_p, mod_p, vp_p):
            with open(p_py, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + p_py)
            texto = raw.decode("utf-8")
            tree = ast.parse(texto, filename=p_py)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + p_py)
            self.assertNotIn("oficina criativa", texto.lower())
            self.assertIsNone(re.search(r"\bOC_", texto))

        xaml = self.cb.XAML_CONVERSOR_BLOCOS
        root = ET.fromstring(xaml.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            t = elem.tag.split("}")[-1]
            if t in proib_tags:
                for attr in elem.attrib:
                    a = attr.split("}")[-1]
                    self.assertNotIn(a, proib_attrs, "Atributo {} proibido em {}".format(a, t))

        for token in (
            "Viewport3D",
            "AllowDrop",
            "cb_categoria",
            "pnl_partes",
            "pnl_tela_ajustar",
            "btn_abrir_ajustar",
            "btn_adj_frente",
            "btn_adj_rot_y90",
            "btn_est_arestas",
        ):
            self.assertIn(token, xaml)

    def test_leitores_obj_mtl_stl_ascii_e_binario(self):
        tmp = tempfile.mkdtemp(prefix="autobim_cb_test_")
        try:
            mtl_p = os.path.join(tmp, "peca.mtl")
            with open(mtl_p, "w", encoding="utf-8") as fm:
                fm.write("newmtl Madeira\nKd 0.8 0.4 0.2\nd 1.0\nnewmtl Vidro\nKd 0.5 0.8 0.9\nd 0.4\n")

            obj_p = os.path.join(tmp, "mesa.obj")
            with open(obj_p, "w", encoding="utf-8") as fo:
                fo.write(
                    "mtllib peca.mtl\n"
                    "o Tampo\nusemtl Madeira\n"
                    "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
                    "f 1 2 3 4\n"
                    "o VidroCentro\nusemtl Vidro\n"
                    "f -4 -3 -2\n"
                )
            partes_obj = self.cb.ler_obj(obj_p)
            self.assertEqual(len(partes_obj), 2)
            self.assertEqual(partes_obj[0]["material"], "Madeira")
            self.assertEqual(partes_obj[0]["rgb"], (204, 102, 51))
            self.assertEqual(len(partes_obj[0]["triangulos"]), 2)
            self.assertEqual(partes_obj[1]["material"], "Vidro")
            self.assertEqual(partes_obj[1]["alpha"], 102)
            self.assertEqual(len(partes_obj[1]["triangulos"]), 1)

            stl_ascii = os.path.join(tmp, "cubo_ascii.stl")
            with open(stl_ascii, "w", encoding="utf-8") as fs:
                fs.write(
                    "solid cubo\n"
                    "facet normal 0 0 1\nouter loop\n"
                    "vertex 0 0 0\nvertex 10 0 0\nvertex 10 10 0\n"
                    "endloop\nendfacet\nendsolid cubo\n"
                )
            p_ascii = self.cb.ler_stl(stl_ascii)
            self.assertEqual(len(p_ascii), 1)
            self.assertEqual(len(p_ascii[0]["triangulos"]), 1)

            stl_bin = os.path.join(tmp, "cubo_bin.stl")
            with open(stl_bin, "wb") as fb:
                fb.write(b"AutoBIM STL".ljust(80, b"\x00"))
                fb.write(struct.pack("<I", 1))
                fb.write(struct.pack("<12fH", 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0))
            p_bin = self.cb.ler_stl(stl_bin)
            self.assertEqual(len(p_bin), 1)
            self.assertEqual(len(p_bin[0]["triangulos"]), 1)
            self.assertEqual(len(p_bin[0]["vertices"]), 3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_leitor_glb_e_extrator_texturas_skp(self):
        tmp = tempfile.mkdtemp(prefix="autobim_cb_glb_")
        try:
            # Monta um GLB v2 minimo com 1 triangulo e 1 material PBR
            verts_bin = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 2.0, 0.0)
            idx_bin = struct.pack("<3H", 0, 1, 2) + b"\x00\x00"  # alinhado a 4 bytes
            bin_chunk = verts_bin + idx_bin

            gltf_dict = {
                "asset": {"version": "2.0"},
                "scene": 0,
                "scenes": [{"nodes": [0]}],
                "nodes": [{"name": "BlocoTeste", "mesh": 0, "translation": [0.0, 0.0, 0.0]}],
                "meshes": [{"name": "MeshTeste", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
                "materials": [{"name": "Cobre", "pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.4, 0.2, 1.0]}}],
                "bufferViews": [
                    {"buffer": 0, "byteOffset": 0, "byteLength": len(verts_bin)},
                    {"buffer": 0, "byteOffset": len(verts_bin), "byteLength": 6},
                ],
                "accessors": [
                    {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
                    {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
                ],
            }
            json_bytes = json.dumps(gltf_dict).encode("utf-8")
            while len(json_bytes) % 4 != 0:
                json_bytes += b" "

            total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_chunk)
            glb_path = os.path.join(tmp, "peca.glb")
            with open(glb_path, "wb") as fg:
                fg.write(struct.pack("<4sII", b"glTF", 2, total_len))
                fg.write(struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes)
                fg.write(struct.pack("<II", len(bin_chunk), 0x004E4942) + bin_chunk)

            partes_glb = self.cb.ler_glb(glb_path)
            self.assertEqual(len(partes_glb), 1)
            self.assertEqual(partes_glb[0]["material"], "Cobre")
            self.assertEqual(partes_glb[0]["rgb"], (204, 102, 51))
            # Y-up (0, 2, 0) -> Z-up (0, 0, 2)
            self.assertAlmostEqual(partes_glb[0]["vertices"][2][2], 2.0, places=5)

            # Simula arquivo .skp contendo 1 PNG e 1 JPG embutidos >= 2048 bytes
            skp_path = os.path.join(tmp, "modelo.skp")
            tex_dir = os.path.join(tmp, "tex")
            fake_png = b"\x89PNG\r\n\x1a\n" + (b"A" * 2200) + b"IEND\xaeB`\x82"
            fake_jpg = b"\xff\xd8\xff\xe0" + (b"B" * 2200) + b"\xff\xd9"
            with open(skp_path, "wb") as fs:
                fs.write(b"SKPHEADER" + fake_png + b"MIDDATA" + fake_jpg + b"END")

            extraidas = self.cb.extrair_texturas_embutidas_skp(skp_path, tex_dir)
            self.assertEqual(len(extraidas), 2)
            self.assertTrue(any(p.endswith(".png") for p in extraidas))
            self.assertTrue(any(p.endswith(".jpg") for p in extraidas))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_pbr_transformacao_silhueta_2d_e_previa(self):
        self.assertEqual(self.cb.clamping_cor_pbr((10, 128, 255)), (50, 128, 240))

        # Poligono em L em 3D (2 caixas formando L no plano XY)
        partes_l = [
            {
                "nome": "Base",
                "material": "Mad",
                "rgb": (255, 20, 100),
                "alpha": 255,
                "vertices": [
                    (0.0, 0.0, 1.0), (2.0, 0.0, 1.0), (2.0, 0.8, 1.0), (0.0, 0.8, 1.0),
                    (0.0, 0.0, 2.0), (2.0, 0.0, 2.0), (2.0, 0.8, 2.0), (0.0, 0.8, 2.0),
                ],
                "triangulos": [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)],
                "visivel": True,
            },
            {
                "nome": "Braco",
                "material": "Mad",
                "rgb": (255, 20, 100),
                "alpha": 255,
                "vertices": [
                    (0.0, 0.8, 1.0), (0.8, 0.8, 1.0), (0.8, 2.0, 1.0), (0.0, 2.0, 1.0),
                    (0.0, 0.8, 2.0), (0.8, 0.8, 2.0), (0.8, 2.0, 2.0), (0.0, 2.0, 2.0),
                ],
                "triangulos": [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)],
                "visivel": True,
            },
        ]

        tr = self.cb.transformar_partes(partes_l, escala=1.0, centralizar_xy=True, apoiar_z0=True)
        x0, x1, y0, y1, z0, z1 = tr["bbox"]
        self.assertAlmostEqual(x0 + x1, 0.0, places=5)
        self.assertAlmostEqual(y0 + y1, 0.0, places=5)
        self.assertAlmostEqual(z0, 0.0, places=5)
        self.assertAlmostEqual(z1, 1.0, places=5)

        loops = self.cb.calcular_silhueta_planta_2d(tr["partes"], grade_res=60, tolerancia_simplif=0.02)
        self.assertGreaterEqual(len(loops), 1)
        self.assertGreaterEqual(len(loops[0]), 4)

        sol_cores = self.cb.montar_solidos_viewport3d(tr["partes"], modo="cores", aplicar_pbr=True)
        sol_somb = self.cb.montar_solidos_viewport3d(tr["partes"], modo="sombreado", aplicar_pbr=True)
        self.assertEqual(len(sol_cores), 2)
        self.assertEqual(sol_cores[0]["rgb"], (240, 50, 100))
        self.assertEqual(sol_somb[0]["rgb"], (195, 202, 212))

        resumo = self.cb.montar_resumo_bloco("AutoBIM_Sofa", u"Mobiliário", tr["dim_cm"], 2, tr["total_tris"], True, r"G:\Out")
        self.assertEqual(resumo["familia"], "AutoBIM_Sofa.rfa")
        self.assertIn("tracejada", resumo["planta"].lower())

        png_2d = self.cb.renderizar_silhueta_2d_png(loops, tr["bbox"], aereo_tracejado=True, largura_px=240, altura_px=220)
        self.assertTrue(png_2d.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png_2d), 100)

    def test_ler_via_revit_importer_skp_chama_import_com_3_argumentos(self):
        chamadas_import = []

        class FakeSKPOpts(object):
            pass

        class FakeView3D(object):
            IsTemplate = False

        class FakeMesh(object):
            NumTriangles = 1
            MaterialElementId = 10
            Vertices = [
                types.SimpleNamespace(X=0.0, Y=0.0, Z=0.0),
                types.SimpleNamespace(X=1.0, Y=0.0, Z=0.0),
                types.SimpleNamespace(X=0.0, Y=1.0, Z=0.0),
            ]

            def get_Triangle(self, k):
                return types.SimpleNamespace(get_Index=lambda i: i)

        class FakeTx(object):
            def __init__(self, d, n):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def Start(self):
                pass

            def Commit(self):
                pass

        class FakeCollector(object):
            def __init__(self, doc_ref):
                self.doc_ref = doc_ref
                self.cls = None

            def OfClass(self, cls):
                self.cls = cls
                return self

            def WhereElementIsNotElementType(self):
                return self

            def ToElements(self):
                if self.cls is FakeView3D:
                    return [self.doc_ref.v3d]
                return list(self.doc_ref.elementos)

        class FakeDoc(object):
            def __init__(self):
                self.v3d = FakeView3D()
                self.elementos = []
                self.fechado = False
                self.imp_elem = types.SimpleNamespace(
                    Id=99,
                    get_Geometry=lambda opts: [FakeMesh()],
                )
                self.mat_elem = types.SimpleNamespace(
                    Name="Louca_Branca",
                    Color=types.SimpleNamespace(Red=240, Green=240, Blue=240),
                    Transparency=0,
                )

            def Import(self, *args):
                chamadas_import.append(args)
                if len(args) != 3:
                    raise TypeError("expected DGNImportOptions")
                self.elementos.append(self.imp_elem)
                return 99

            def GetElement(self, eid):
                if eid == 99:
                    return self.imp_elem
                if eid == 10:
                    return self.mat_elem
                return None

            def Close(self, save):
                self.fechado = True

        fdoc_mock = FakeDoc()
        app_mock = types.SimpleNamespace(NewFamilyDocument=lambda rft: fdoc_mock)

        tmp_skp = os.path.join(tempfile.gettempdir(), "autobim_dummy_skp_test.skp")
        tmp_rft = os.path.join(tempfile.gettempdir(), "autobim_dummy_tpl_test.rft")
        with open(tmp_skp, "wb") as f1:
            f1.write(b"SKP")
        with open(tmp_rft, "wb") as f2:
            f2.write(b"RFT")

        mocks = {
            "SKPImportOptions": FakeSKPOpts,
            "ImportPlacement": types.SimpleNamespace(Origin=0),
            "ImportUnit": types.SimpleNamespace(Default=0),
            "View3D": FakeView3D,
            "View": FakeView3D,
            "FilteredElementCollector": FakeCollector,
            "Transaction": FakeTx,
            "Options": lambda: types.SimpleNamespace(DetailLevel=None, IncludeNonVisibleObjects=False),
            "ViewDetailLevel": types.SimpleNamespace(Fine=3),
            "ElementId": types.SimpleNamespace(InvalidElementId=-1),
            "GeometryInstance": type("GeometryInstance", (object,), {}),
            "Mesh": FakeMesh,
            "Solid": type("Solid", (object,), {}),
            "_encontrar_rft_categoria": lambda a, cat_key="generico": tmp_rft,
        }
        saved = {k: (hasattr(self.cb, k), getattr(self.cb, k, None)) for k in mocks}
        for k, v in mocks.items():
            setattr(self.cb, k, v)
        try:
            partes = self.cb.ler_via_revit_importer(app_mock, tmp_skp)
            self.assertEqual(len(chamadas_import), 1)
            self.assertEqual(len(chamadas_import[0]), 3)
            self.assertIsInstance(chamadas_import[0][1], FakeSKPOpts)
            self.assertIs(chamadas_import[0][2], fdoc_mock.v3d)
            self.assertTrue(fdoc_mock.fechado)
            self.assertEqual(len(partes), 1)
            self.assertEqual(partes[0]["material"], "Louca_Branca")
        finally:
            for k, (had, val) in saved.items():
                if had:
                    setattr(self.cb, k, val)
                elif hasattr(self.cb, k):
                    delattr(self.cb, k)
            for p in (tmp_skp, tmp_rft):
                if os.path.exists(p):
                    os.remove(p)

    def test_fase2_estrutura_furar_e_controles_xaml(self):
        painel = os.path.join(REPO_ROOT, "AutoBIM.tab", "Criação e Biblioteca.panel")
        menu = os.path.join(painel, "ConversaoBlocos.pulldown")
        pasta_furar = os.path.join(menu, "FurarComBloco.pushbutton")
        script_f = os.path.join(pasta_furar, "script.py")
        icon_f = os.path.join(pasta_furar, "icon.png")
        icon_fd = os.path.join(pasta_furar, "icon.dark.png")
        bundle_p = os.path.join(menu, "bundle.yaml")

        for p in (script_f, icon_f, icon_fd):
            self.assertTrue(os.path.exists(p), "Ausente: " + p)
        with open(bundle_p, "r", encoding="utf-8") as fb:
            self.assertIn("FurarComBloco", fb.read())
        with open(os.path.join(painel, "bundle.yaml"), "r", encoding="utf-8") as fb:
            self.assertNotIn("FurarComBloco", fb.read())
        with open(script_f, "rb") as fs:
            raw = fs.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        txt = raw.decode("utf-8")
        tree = ast.parse(txt, filename=script_f)
        for node in ast.walk(tree):
            self.assertFalse(isinstance(node, ast.JoinedStr))
        self.assertNotIn("oficina criativa", txt.lower())
        self.assertIsNone(re.search(r"\bOC_", txt))

        xaml = self.cb.XAML_CONVERSOR_BLOCOS
        root = ET.fromstring(xaml.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            t = elem.tag.split("}")[-1]
            if t in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr.split("}")[-1], proib_attrs)
        for token in (
            "btn_det_alto",
            "cb_portas_2d",
            "cb_conectores",
            "ck_vazio_corte",
            "btn_lote",
            "btn_ins_livre",
            "btn_ins_face",
            "tb_medida_real",
        ):
            self.assertIn(token, xaml)

    def test_fase2_simplificacao_vazio_portas_conectores_lote_e_furar(self):
        # Grade 10x10 de triangulos (200 triangulos) para testar reducao real
        verts_g = []
        tris_g = []
        for iy in range(11):
            for ix in range(11):
                verts_g.append((float(ix) * 0.1, float(iy) * 0.1, 0.0))
        for iy in range(10):
            for ix in range(10):
                i0 = iy * 11 + ix
                i1 = i0 + 1
                i2 = i0 + 11
                i3 = i2 + 1
                tris_g.append((i0, i1, i3))
                tris_g.append((i0, i3, i2))

        partes_densa = [{
            "nome": "Grade", "material": "M", "rgb": (150, 150, 150), "alpha": 255,
            "vertices": verts_g, "triangulos": tris_g, "visivel": True,
        }]
        p_alto = self.cb.simplificar_malha_partes(partes_densa, nivel="alto")
        p_med = self.cb.simplificar_malha_partes(partes_densa, nivel="medio")
        p_leve = self.cb.simplificar_malha_partes(partes_densa, nivel="leve")
        self.assertEqual(len(p_alto[0]["triangulos"]), 200)
        self.assertEqual(len(p_med[0]["triangulos"]), 200)
        # Grade fina 80x80 em [0, 1] (dx=0.0125 < passo_medio=0.015 < passo_leve=0.035)
        n_g = 80
        verts_f = [(float(ix) / float(n_g), float(iy) / float(n_g), 0.0) for iy in range(n_g + 1) for ix in range(n_g + 1)]
        tris_f = []
        for iy in range(n_g):
            for ix in range(n_g):
                i0 = iy * (n_g + 1) + ix
                tris_f.append((i0, i0 + 1, i0 + n_g + 2))
                tris_f.append((i0, i0 + n_g + 2, i0 + n_g + 1))
        partes_f = [{"nome": "Fina", "material": "M", "rgb": (150, 150, 150), "alpha": 255, "vertices": verts_f, "triangulos": tris_f, "visivel": True}]
        red_med = self.cb.simplificar_malha_partes(partes_f, nivel="medio")
        red_leve = self.cb.simplificar_malha_partes(partes_f, nivel="leve")
        self.assertLess(len(red_med[0]["triangulos"]), len(tris_f))
        self.assertLess(len(red_leve[0]["triangulos"]), len(red_med[0]["triangulos"]))

        bbox = (-1.0, 1.0, -0.5, 0.5, 0.0, 2.0)
        vazio = self.cb.planejar_vazio_corte_bancada(bbox, recuo_cm=2.0, prof_cm=30.0)
        self.assertEqual(len(vazio["pts_xy"]), 4)
        self.assertLess(vazio["z0"], 0.0)
        self.assertGreater(vazio["z1"], 0.0)

        for mp, qtd_f in (("1_esq", 1), ("1_dir", 1), ("2_side", 2)):
            p2d = self.cb.planejar_arcos_portas_bloco_2d(bbox, mp)
            self.assertEqual(len(p2d["folhas"]), qtd_f)
            self.assertEqual(len(p2d["arcos"]), qtd_f)

        self.assertEqual(len(self.cb.planejar_conectores_hidro(bbox, "af")), 1)
        self.assertEqual(len(self.cb.planejar_conectores_hidro(bbox, "af_aq")), 2)
        self.assertEqual(len(self.cb.planejar_conectores_hidro(bbox, "esg_af")), 2)

        png_mix = self.cb.renderizar_silhueta_2d_png(
            [[(-1.0, -0.5), (1.0, -0.5), (1.0, 0.5), (-1.0, 0.5)]],
            bbox, aereo_tracejado=False, largura_px=240, altura_px=220,
            portas_2d=self.cb.planejar_arcos_portas_bloco_2d(bbox, "2_side"),
            vazio_corte=vazio,
        )
        self.assertTrue(png_mix.startswith(b"\x89PNG\r\n\x1a\n"))

        # Conversao em lote com 2 arquivos temporarios (.obj e .stl)
        tmp = tempfile.mkdtemp(prefix="autobim_lote_")
        try:
            obj_p = os.path.join(tmp, "b1.obj")
            with open(obj_p, "w", encoding="utf-8") as fo:
                fo.write("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
            stl_p = os.path.join(tmp, "b2.stl")
            with open(stl_p, "w", encoding="utf-8") as fs:
                fs.write("solid s\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid s\n")

            gerados = []
            res_lote = self.cb.converter_lote_arquivos(
                [obj_p, stl_p],
                {"out_dir": tmp, "detalhe_malha": "medio"},
                construtor_fn=lambda app, out_rfa, partes, op: gerados.append(out_rfa),
            )
            self.assertEqual(len(res_lote["sucesso"]), 2)
            self.assertEqual(len(res_lote["erros"]), 0)
            self.assertEqual(len(gerados), 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        # Comando Furar (InstanceVoidCutUtils)
        chamadas_cut = []

        class FakeCutUtils(object):
            @staticmethod
            def CanBeCutWithVoid(el):
                return el.Id in (2, 3)

            @staticmethod
            def InstanceVoidCutExists(alvo, bloco):
                return alvo.Id == 3

            @staticmethod
            def AddInstanceVoidCut(doc_a, alvo, bloco):
                chamadas_cut.append((doc_a, alvo.Id, bloco.Id))

        had_cut = hasattr(self.cb, "InstanceVoidCutUtils")
        orig_cut = getattr(self.cb, "InstanceVoidCutUtils", None)
        self.cb.InstanceVoidCutUtils = FakeCutUtils
        try:
            bloco = types.SimpleNamespace(Id=1)
            alvos = [types.SimpleNamespace(Id=2), types.SimpleNamespace(Id=3), types.SimpleNamespace(Id=4), bloco]
            res_f = self.cb.aplicar_furo_void_revit("DOC", bloco, alvos)
            self.assertEqual(res_f, {"cortados": 1, "ja_cortados": 1, "ignorados": 2})
            self.assertEqual(chamadas_cut, [("DOC", 2, 1)])
        finally:
            if had_cut:
                self.cb.InstanceVoidCutUtils = orig_cut
            elif hasattr(self.cb, "InstanceVoidCutUtils"):
                delattr(self.cb, "InstanceVoidCutUtils")

    def test_cabecalho_compartilhado_tem_icone_e_ajuda(self):
        from xml.etree import ElementTree
        from Snippets._ui_theme import XAML_CABECALHO_JANELA

        raiz = ElementTree.fromstring(XAML_CABECALHO_JANELA)
        nome = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
        elementos = {no.attrib[nome]: no for no in raiz.iter() if nome in no.attrib}
        self.assertTrue(elementos["icone_cabecalho"].tag.endswith("}Image"))
        self.assertEqual(elementos["ajuda_cabecalho"].attrib["Content"], "Como usar")
        self.assertTrue(elementos["titulo_cabecalho"].tag.endswith("}TextBlock"))

    def test_previa_suave_limita_resolucao_e_preserva_outros_comandos(self):
        vp = self.vp3d
        self.assertEqual(vp.resolucao_previa(400, 300), (1200, 900))
        self.assertEqual(vp.resolucao_previa(1000, 600), (2000, 1200))
        self.assertIsNone(vp.resolucao_previa(0, 600))
        self.assertIsNone(vp.resolucao_previa(3000, 2000))
        self.assertTrue(vp.ControladorViewport3D(None).mostrar_arestas)
        ctrl = vp.ControladorViewport3D(None, suavizar=True)
        self.assertTrue(ctrl.mostrar_arestas)
        ctrl.definir_estilo_visual(mostrar_arestas=False)
        self.assertFalse(ctrl.mostrar_arestas)

    def test_helpers_produto_arestas_vinco_e_silhueta_precisao(self):
        # 1) Arestas de vinco num cubo (6 faces, 12 triangulos -> exatamente 12 arestas de 90 graus)
        pos_cubo = [
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
        ]
        idx_cubo = [
            0, 2, 1, 0, 3, 2,  # base -Z
            4, 5, 6, 4, 6, 7,  # topo +Z
            0, 1, 5, 0, 5, 4,  # frente -Y
            1, 2, 6, 1, 6, 5,  # direita +X
            2, 3, 7, 2, 7, 6,  # tras +Y
            3, 0, 4, 3, 4, 7,  # esquerda -X
        ]
        arestas = self.vp3d.extrair_arestas_vinco_malha(pos_cubo, idx_cubo, angulo_vinco_deg=28.0)
        self.assertEqual(len(arestas), 12)
        a_pos, a_idx = self.vp3d.malha_arestas_3d(pos_cubo, arestas, espessura=0.01)
        self.assertEqual(len(a_pos), 12 * 8)
        self.assertEqual(len(a_idx), 12 * 12)

        self.assertEqual(self.vp3d.calcular_bbox_solidos([{"posicoes": pos_cubo}]), (0.0, 1.0, 0.0, 1.0, 0.0, 1.0))
        arestas_n = self.vp3d.extrair_arestas_vinco_malha(pos_cubo, idx_cubo, angulo_vinco_deg=28.0, incluir_normal=True)
        self.assertEqual(len(arestas_n), 12)
        self.assertEqual(len(arestas_n[0]), 3)
        a_pos_bias, _ = self.vp3d.malha_arestas_3d(pos_cubo, arestas_n, espessura=0.004, bias_normal=0.02)
        self.assertLess(min(p[0] for p in a_pos_bias), 0.0)
        self.assertGreater(max(p[0] for p in a_pos_bias), 1.0)

        # 2) Helpers de produto, escala real e cotas L x P x A
        cat_chuveiro, aereo_c = self.cb.resolver_categoria_por_tipo_produto(u"CHUVEIRO / DUCHA")
        self.assertEqual(cat_chuveiro, "hidro")
        self.assertTrue(aereo_c)

        nome_fam = self.cb.montar_nome_familia_produto(u"Ducha", u"Deca", u"Acqua", u"Preto")
        self.assertEqual(nome_fam, u"AutoBIM_DUCHA_Deca_Acqua_Preto")

        # Altura base = 1.0 ft (30.48 cm); se medida real = 60.96 cm -> 200%
        pct = self.cb.calcular_escala_por_medida_real((0.5, 0.5, 1.0), "altura", 60.96, "cm")
        self.assertAlmostEqual(pct, 200.0, places=2)
        pct_mm = self.cb.calcular_escala_por_medida_real((0.5, 0.5, 1.0), "altura", 304.8, "mm")
        self.assertAlmostEqual(pct_mm, 100.0, places=2)

        self.assertEqual(self.cb.formatar_cotas_lpa((12.4, 12.42, 34.2)), u"124 x 124,2 x 342 mm")
        self.assertEqual(self.cb.formatar_cotas_lpa((120.0, 65.5, 85.0)), u"120 x 65,5 x 85 cm")

        # 3) Precisao proporcional da silhueta 2D em peca pequena (~12.4 cm de diametro)
        import math
        r_ft = 6.2 * self.cb.CM
        segs = 24
        verts_c = [(0.0, 0.0, 0.0)]
        tris_c = []
        for i in range(segs):
            ang = (2.0 * math.pi * i) / float(segs)
            verts_c.append((r_ft * math.cos(ang), r_ft * math.sin(ang), 0.0))
        for i in range(segs):
            tris_c.append((0, 1 + i, 1 + ((i + 1) % segs)))
        partes_c = [{"nome": "Disco", "material": "Cromado", "vertices": verts_c, "triangulos": tris_c, "visivel": True}]
        loops_c = self.cb.calcular_silhueta_planta_2d(partes_c)
        self.assertEqual(len(loops_c), 1)
        self.assertGreaterEqual(len(loops_c[0]), 12)

    def test_hospedagem_rft_e_alinhamento_planos_colocacao(self):
        templates_pt = [
            r"C:\TPL\Porta métrica.rft",
            r"C:\TPL\Janela métrica.rft",
            r"C:\TPL\Modelo genérico métrico.rft",
            r"C:\TPL\Modelo genérico métrico baseado na parede.rft",
            r"C:\TPL\Peça hidrossanitária métrica baseada na parede.rft",
            r"C:\TPL\Modelo genérico métrico baseado no forro.rft",
            r"C:\TPL\Modelo genérico métrico baseado na face.rft",
            r"C:\TPL\Modelo genérico métrico baseado no piso.rft",
        ]

        # Parede + hidro escolhe template de peca hidrossanitaria baseada na parede (nunca porta/janela)
        rft_p, tipo_p = self.cb.selecionar_rft_por_insercao(templates_pt, cat_key="hidro", modo_insercao="parede")
        self.assertIn("hidrossanitaria", self.cb._norm_ascii_lower(rft_p))
        self.assertEqual(tipo_p, "parede")

        # Parede + mobiliario cai em Modelo generico metrico baseado na parede
        rft_m, tipo_m = self.cb.selecionar_rft_por_insercao(templates_pt, cat_key="mobiliario", modo_insercao="parede")
        self.assertIn("generico", self.cb._norm_ascii_lower(rft_m))
        self.assertIn("parede", self.cb._norm_ascii_lower(rft_m))
        self.assertEqual(tipo_m, "parede")

        # Forro escolhe baseado no forro
        rft_f, tipo_f = self.cb.selecionar_rft_por_insercao(templates_pt, cat_key="luminarias", modo_insercao="forro")
        self.assertIn("forro", self.cb._norm_ascii_lower(rft_f))
        self.assertEqual(tipo_f, "forro")

        # No piso ou tampo escolhe face based primeiro (funciona em tampo e piso)
        rft_t, tipo_t = self.cb.selecionar_rft_por_insercao(templates_pt, cat_key="hidro", modo_insercao="tampo")
        self.assertIn("face", self.cb._norm_ascii_lower(rft_t))
        self.assertEqual(tipo_t, "face")

        # Livre NAO escolhe template baseado em parede
        rft_l, tipo_l = self.cb.selecionar_rft_por_insercao(templates_pt, cat_key="hidro", modo_insercao="livre")
        self.assertEqual(tipo_l, "livre")
        self.assertNotIn("parede", self.cb._norm_ascii_lower(rft_l))

        # Fallback quando so existe face based para parede -> face_vertical
        rft_fv, tipo_fv = self.cb.selecionar_rft_por_insercao(
            [r"C:\TPL\Metric Generic Model.rft", r"C:\TPL\Metric Generic Model face based.rft"],
            cat_key="hidro",
            modo_insercao="parede",
        )
        self.assertIn("face based", rft_fv.lower())
        self.assertEqual(tipo_fv, "face_vertical")

        # Alinhamento de vertices ao plano de colocacao
        caixa = [{
            "nome": "Corpo",
            "material": "Cromado",
            "vertices": [
                (-0.2, -0.2, 0.0),
                (0.2, -0.2, 0.0),
                (0.2, 0.2, 0.0),
                (-0.2, 0.2, 0.0),
                (-0.2, -0.2, 1.0),
                (0.2, 0.2, 1.0),
            ],
            "triangulos": [(0, 1, 2)],
            "visivel": True,
        }]

        al_parede = self.cb.ajustar_partes_para_hospedeiro(caixa, tipo_hospedeiro="parede", host_coord=-0.25)
        ys_p = [v[1] for v in al_parede[0]["vertices"]]
        zs_p = [v[2] for v in al_parede[0]["vertices"]]
        self.assertAlmostEqual(max(ys_p), -0.25, places=5)
        self.assertAlmostEqual(min(ys_p), -0.65, places=5)
        self.assertAlmostEqual(min(zs_p), 0.0, places=5)

        al_forro = self.cb.ajustar_partes_para_hospedeiro(caixa, tipo_hospedeiro="forro", host_coord=0.0)
        zs_f = [v[2] for v in al_forro[0]["vertices"]]
        self.assertAlmostEqual(max(zs_f), 0.0, places=5)
        self.assertAlmostEqual(min(zs_f), -1.0, places=5)

        al_fv = self.cb.ajustar_partes_para_hospedeiro(caixa, tipo_hospedeiro="face_vertical", host_coord=0.0)
        zs_fv = [v[2] for v in al_fv[0]["vertices"]]
        self.assertAlmostEqual(min(zs_fv), 0.0, places=5)
        self.assertAlmostEqual(max(zs_fv), 0.4, places=5)

    def test_preview_hospedeiro_3d_para_parede_forro_e_tampo(self):
        bbox = (-0.2, 0.2, -0.3, 0.3, 0.0, 1.0)
        self.assertIsNone(self.cb.montar_solido_hospedeiro_preview(bbox, "livre"))

        sol_p = self.cb.montar_solido_hospedeiro_preview(bbox, "parede")
        self.assertIsNotNone(sol_p)
        self.assertTrue(sol_p["eh_hospedeiro"])
        self.assertEqual(sol_p["alpha"], 105)
        self.assertTrue(all(v[1] >= 0.3 - 1e-6 for v in sol_p["posicoes"]))

        sol_f = self.cb.montar_solido_hospedeiro_preview(bbox, "forro")
        self.assertIsNotNone(sol_f)
        self.assertTrue(all(v[2] >= 1.0 - 1e-6 for v in sol_f["posicoes"]))

        sol_t = self.cb.montar_solido_hospedeiro_preview(bbox, "tampo")
        self.assertIsNotNone(sol_t)
        self.assertTrue(all(v[2] <= 0.0 + 1e-6 for v in sol_t["posicoes"]))

        sol_fa = self.cb.montar_solido_hospedeiro_preview(bbox, "face")
        self.assertIsNotNone(sol_fa)
        self.assertTrue(all(v[2] <= 0.0 + 1e-6 for v in sol_fa["posicoes"]))

    def test_selecionar_rft_nomes_reais_revit_ptbr_com_base_na(self):
        templates_reais = [
            r"C:\TPL\Modelo genérico métrico.rft",
            r"C:\TPL\Modelo genérico métrico com base na parede.rft",
            r"C:\TPL\Peça hidrossanitária métrica com base na parede.rft",
            r"C:\TPL\Modelo genérico métrico com base no forro.rft",
            r"C:\TPL\Modelo genérico métrico com base na face.rft",
            r"C:\TPL\Modelo genérico métrico com base no piso.rft",
        ]
        r_p, t_p = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="hidro", modo_insercao="parede")
        self.assertIn("hidrossanitaria metrica com base na parede", self.cb._norm_ascii_lower(r_p))
        self.assertEqual(t_p, "parede")

        r_m, t_m = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="mobiliario", modo_insercao="parede")
        self.assertIn("generico metrico com base na parede", self.cb._norm_ascii_lower(r_m))
        self.assertEqual(t_m, "parede")

        r_f, t_f = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="luminarias", modo_insercao="forro")
        self.assertIn("com base no forro", self.cb._norm_ascii_lower(r_f))
        self.assertEqual(t_f, "forro")

        r_t, t_t = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="hidro", modo_insercao="tampo")
        self.assertIn("com base na face", self.cb._norm_ascii_lower(r_t))
        self.assertEqual(t_t, "face")

        r_fa, t_fa = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="hidro", modo_insercao="face")
        self.assertIn("com base na face", self.cb._norm_ascii_lower(r_fa))
        self.assertEqual(t_fa, "face")

        r_l, t_l = self.cb.selecionar_rft_por_insercao(templates_reais, cat_key="hidro", modo_insercao="livre")
        self.assertEqual(t_l, "livre")
        self.assertNotIn("com base", self.cb._norm_ascii_lower(r_l))

    def test_reparar_buracos_malha_e_exportar_obj_suave(self):
        # Cubo sem a face superior (+Z -> buraco quadrado de 4 arestas entre vertices 4,5,6,7)
        pos_cubo = [
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
        ]
        tris_abertos = [
            (0, 2, 1), (0, 3, 2),  # base -Z
            (0, 1, 5), (0, 5, 4),  # frente -Y
            (1, 2, 6), (1, 6, 5),  # direita +X
            (2, 3, 7), (2, 7, 6),  # tras +Y
            (3, 0, 4), (3, 4, 7),  # esquerda -X
        ]
        parte = [{"nome": "Caixa", "material": "Ceramica", "vertices": pos_cubo, "triangulos": tris_abertos, "visivel": True}]
        reparadas, qtd_bur = self.cb.reparar_buracos_malha_partes(parte)
        self.assertEqual(qtd_bur, 1)
        self.assertEqual(len(reparadas[0]["vertices"]), 9)
        self.assertEqual(len(reparadas[0]["triangulos"]), 14)

        tmp = tempfile.mkdtemp(prefix="autobim_obj_suave_")
        try:
            obj_out = os.path.join(tmp, "cuba.obj")
            out_o, out_m, n_tris = self.cb.exportar_grupo_para_obj_suave(
                reparadas, obj_out, nome_mat=u"Louca_Branca", rgb=(240, 240, 240), alpha=255
            )
            self.assertEqual(n_tris, 14)
            self.assertTrue(os.path.isfile(out_o))
            self.assertTrue(os.path.isfile(out_m))
            with open(out_o, "r", encoding="utf-8") as fo:
                txt_o = fo.read()
            self.assertIn("mtllib ", txt_o)
            self.assertIn("v ", txt_o)
            self.assertIn("vn ", txt_o)
            self.assertIn("//", txt_o)
            with open(out_m, "r", encoding="utf-8") as fm:
                txt_m = fm.read()
            self.assertIn("newmtl ", txt_m)
            self.assertIn("Kd ", txt_m)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_tentar_importar_obj_suave_calibra_yup_e_chama_import_3_args(self):
        # Grupo assimetrico: X in [-1.0, 1.0], Y in [-0.6, 0.6], Z in [0.0, 0.4]
        grupo = [{
            "nome": "Cuba",
            "material": "Louca",
            "vertices": [
                (-1.0, -0.6, 0.0), (1.0, -0.6, 0.0), (1.0, 0.6, 0.0), (-1.0, 0.6, 0.0),
                (-1.0, -0.6, 0.4), (1.0, 0.6, 0.4),
            ],
            "triangulos": [(0, 1, 2), (0, 2, 3), (0, 1, 4), (1, 2, 5)],
            "visivel": True,
        }]

        class FakeOBJOpts(object):
            pass

        chamadas = []
        apagados = []

        class FakeFDoc(object):
            def __init__(self):
                self.elems = {}
                self.seq = 100

            def Import(self, obj_p, opts, view):
                self.seq += 1
                eid = self.seq
                with open(obj_p, "r", encoding="utf-8") as f:
                    vs = []
                    for ln in f:
                        if ln.startswith("v "):
                            p = ln.split()
                            vs.append((float(p[1]), float(p[2]), float(p[3])))
                # Simula Revit aplicando Y-up -> Z-up: (vx, vy, vz) -> (vx, -vz, vy)
                trans = [(x, -z, y) for (x, y, z) in vs]
                bb = types.SimpleNamespace(
                    Min=types.SimpleNamespace(X=min(p[0] for p in trans), Y=min(p[1] for p in trans), Z=min(p[2] for p in trans)),
                    Max=types.SimpleNamespace(X=max(p[0] for p in trans), Y=max(p[1] for p in trans), Z=max(p[2] for p in trans)),
                )
                self.elems[eid] = types.SimpleNamespace(Id=eid, Pinned=True, get_BoundingBox=lambda v: bb)
                chamadas.append((len(vs), opts, view))
                return eid

            def GetElement(self, eid):
                return self.elems.get(eid)

            def Delete(self, eid):
                apagados.append(eid)
                self.elems.pop(eid, None)

            def Regenerate(self):
                pass

        had_obj = hasattr(self.cb, "OBJImportOptions")
        orig_obj = getattr(self.cb, "OBJImportOptions", None)
        self.cb.OBJImportOptions = FakeOBJOpts
        try:
            fdoc = FakeFDoc()
            res = self.cb._tentar_importar_obj_suave_revit(
                fdoc, grupo, u"AutoBIM - Louca", (240, 240, 240), 255, view_imp="VIEW_PLAN"
            )
            self.assertIsNotNone(res)
            self.assertEqual(len(chamadas), 2)
            self.assertEqual(len(apagados), 1)
            self.assertEqual(chamadas[0][2], "VIEW_PLAN")
            self.assertIsInstance(chamadas[0][1], FakeOBJOpts)
            bb_final = res.get_BoundingBox(None)
            self.assertAlmostEqual(bb_final.Max.Z - bb_final.Min.Z, 0.4, places=3)
            self.assertAlmostEqual(bb_final.Max.Y - bb_final.Min.Y, 1.2, places=3)
        finally:
            if had_obj:
                self.cb.OBJImportOptions = orig_obj
            elif hasattr(self.cb, "OBJImportOptions"):
                delattr(self.cb, "OBJImportOptions")

    def test_tentar_importar_obj_suave_move_centro_e_prefere_view3d(self):
        # Grupo fora da origem: X in [2.5, 3.5], Y in [1.5, 2.5], Z in [0.5, 1.5]
        grupo = [{
            "nome": "LogoOffCenter",
            "material": "Cromado",
            "vertices": [
                (2.5, 1.5, 0.5), (3.5, 1.5, 0.5), (3.5, 2.5, 0.5), (2.5, 2.5, 0.5),
                (2.5, 1.5, 1.5), (3.5, 2.5, 1.5),
            ],
            "triangulos": [(0, 1, 2), (0, 2, 3), (0, 1, 4), (1, 2, 5)],
            "visivel": True,
        }]

        class FakeOBJOpts(object):
            pass

        movimentos = []

        class FakeETU(object):
            @staticmethod
            def MoveElement(doc, eid, vec):
                movimentos.append((eid, float(vec.X), float(vec.Y), float(vec.Z)))
                el = doc.GetElement(eid)
                el._shift = (
                    el._shift[0] + float(vec.X),
                    el._shift[1] + float(vec.Y),
                    el._shift[2] + float(vec.Z),
                )

        class FakeXYZ(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        class FakeCollector(object):
            def __init__(self, doc):
                self._cls = None

            def OfClass(self, cls):
                self._cls = cls
                return self

            def ToElements(self):
                if self._cls == "CLS_VIEW3D":
                    return [types.SimpleNamespace(IsTemplate=False, Name="V3D")]
                return []

        class FakeFDoc(object):
            def __init__(self):
                self.elems = {}
                self.views_usadas = []

            def Import(self, obj_p, opts, view):
                self.views_usadas.append(getattr(view, "Name", view))
                # Simula Import centralizado na origem [-0.5, 0.5]^3
                state = {"_shift": (0.0, 0.0, 0.0), "Id": 77, "Pinned": True}

                def _bb(v):
                    sx, sy, sz = state["_shift"]
                    return types.SimpleNamespace(
                        Min=types.SimpleNamespace(X=-0.5 + sx, Y=-0.5 + sy, Z=-0.5 + sz),
                        Max=types.SimpleNamespace(X=0.5 + sx, Y=0.5 + sy, Z=0.5 + sz),
                    )

                el = types.SimpleNamespace(Id=77, Pinned=True, get_BoundingBox=_bb, _shift=(0.0, 0.0, 0.0))

                class _Wrap(object):
                    def __init__(self):
                        self.Id = 77
                        self.Pinned = True
                        self._shift = (0.0, 0.0, 0.0)

                    def get_BoundingBox(self, v):
                        sx, sy, sz = self._shift
                        return types.SimpleNamespace(
                            Min=types.SimpleNamespace(X=-0.5 + sx, Y=-0.5 + sy, Z=-0.5 + sz),
                            Max=types.SimpleNamespace(X=0.5 + sx, Y=0.5 + sy, Z=0.5 + sz),
                        )

                self.elems[77] = _Wrap()
                return 77

            def GetElement(self, eid):
                return self.elems.get(eid)

            def Delete(self, eid):
                self.elems.pop(eid, None)

            def Regenerate(self):
                pass

        salvos = {}
        for k in ("OBJImportOptions", "ElementTransformUtils", "XYZ", "FilteredElementCollector", "View3D"):
            salvos[k] = (hasattr(self.cb, k), getattr(self.cb, k, None))
        self.cb.OBJImportOptions = FakeOBJOpts
        self.cb.ElementTransformUtils = FakeETU
        self.cb.XYZ = FakeXYZ
        self.cb.FilteredElementCollector = FakeCollector
        self.cb.View3D = "CLS_VIEW3D"
        diag_log = []
        try:
            fdoc = FakeFDoc()
            res = self.cb._tentar_importar_obj_suave_revit(
                fdoc, grupo, u"AutoBIM - Cromado", (190, 190, 190), 255, view_imp="VIEW_PLAN", diag_log=diag_log
            )
            self.assertIsNotNone(res)
            self.assertEqual(fdoc.views_usadas, ["V3D"])
            self.assertEqual(len(movimentos), 1)
            self.assertAlmostEqual(movimentos[0][1], 3.0, places=3)
            self.assertAlmostEqual(movimentos[0][2], 2.0, places=3)
            self.assertAlmostEqual(movimentos[0][3], 1.0, places=3)
            self.assertTrue(any("obj_moved_ok" in ln for ln in diag_log))
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.cb, k, val_k)
                elif hasattr(self.cb, k):
                    delattr(self.cb, k)

    def test_sincronizar_metadados_cache_atualiza_cor_nome_e_olho(self):
        fake_win = self.cb.ConversorBlocosWindow.__new__(self.cb.ConversorBlocosWindow)
        fake_win._partes_brutas = [
            {"nome": "Cuba", "material": "Porcelana", "rgb": (240, 240, 240), "alpha": 255, "visivel": True, "visivel_vista": False},
            {"nome": "Logo", "material": "Cromado", "rgb": (60, 120, 200), "alpha": 255, "visivel": True, "visivel_vista": True},
        ]
        fake_win._transf_cache = {
            "partes": [
                {"nome": "Cuba", "material": "LoucaAntiga", "rgb": (100, 100, 100), "alpha": 255, "visivel": True, "visivel_vista": True},
                {"nome": "Logo", "material": "Cromado", "rgb": (180, 180, 180), "alpha": 255, "visivel": True, "visivel_vista": True},
            ],
            "dim_cm": (60.0, 38.0, 15.0),
        }
        fake_win._sincronizar_metadados_cache()
        self.assertEqual(fake_win._transf_cache["partes"][0]["rgb"], (240, 240, 240))
        self.assertEqual(fake_win._transf_cache["partes"][0]["material"], "Porcelana")
        self.assertFalse(fake_win._transf_cache["partes"][0]["visivel_vista"])
        self.assertEqual(fake_win._transf_cache["partes"][1]["rgb"], (60, 120, 200))

    def test_exportar_obj_suave_solda_vertices_e_agrupa_normais(self):
        # Parte 1 e Parte 2: dois triangulos coplanares no plano XY com vertices duplicados na aresta (0,0,0)-(1,0,0)
        # Parte 3: triangulo dobrado a 90 graus compartilhando a mesma aresta (0,0,0)-(1,0,0)
        grupo = [
            {
                "vertices": [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, 1.0, 0.0)],
                "triangulos": [(0, 1, 2)],
            },
            {
                "vertices": [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, -1.0, 0.0)],
                "triangulos": [(0, 2, 1)],
            },
            {
                "vertices": [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)],
                "triangulos": [(0, 1, 2)],
            },
        ]
        tmp = tempfile.mkdtemp(prefix="ab_obj_weld_")
        try:
            obj_p = os.path.join(tmp, "solda.obj")
            res_obj, _, n_f = self.cb.exportar_grupo_para_obj_suave(grupo, obj_p, rgb=(240, 240, 240))
            self.assertEqual(n_f, 3)
            with open(res_obj, "r", encoding="utf-8") as f:
                linhas = [ln.strip() for ln in f.readlines()]
            vs = [ln for ln in linhas if ln.startswith("v ")]
            fs = [ln for ln in linhas if ln.startswith("f ")]
            # 3+3+3 = 9 vertices brutos soldados em apenas 5 posicoes unicas
            self.assertEqual(len(vs), 5)
            self.assertEqual(len(fs), 3)
            pares_f = []
            for fl in fs:
                toks = fl.split()[1:]
                pares_f.append([tuple(int(x) for x in t.split("//")) for t in toks])
            # Os dois triangulos no plano XY compartilham (v, vn) na aresta (0,0,0)-(1,0,0)
            f0_pairs = dict(pares_f[0])
            f1_pairs = dict(pares_f[1])
            f2_pairs = dict(pares_f[2])
            self.assertIn(1, f0_pairs)
            self.assertIn(1, f1_pairs)
            self.assertIn(2, f0_pairs)
            self.assertIn(2, f1_pairs)
            self.assertEqual(f0_pairs[1], f1_pairs[1])
            self.assertEqual(f0_pairs[2], f1_pairs[2])
            # O triangulo a 90 graus compartilha o vertice v=1 e v=2, mas usa vn distinto
            self.assertNotEqual(f2_pairs[1], f0_pairs[1])
            self.assertNotEqual(f2_pairs[2], f0_pairs[2])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_tentar_importar_obj_suave_promove_import_para_directshape(self):
        grupo = [{
            "nome": "Cuba",
            "material": "Louca",
            "vertices": [
                (-1.0, -0.5, 0.0), (1.0, -0.5, 0.0), (1.0, 0.5, 0.0), (-1.0, 0.5, 0.0),
                (-1.0, -0.5, 0.4), (1.0, 0.5, 0.4),
            ],
            "triangulos": [(0, 1, 2), (0, 2, 3), (0, 1, 4), (1, 2, 5)],
            "visivel": True,
        }]

        class FakeOBJOpts(object):
            pass

        class FakeOptions(object):
            pass

        class FakeColor(object):
            def __init__(self, r, g, b):
                self.Red, self.Green, self.Blue = r, g, b

        class FakeMesh(object):
            def __init__(self, mid):
                self.NumTriangles = 4
                self.Vertices = [0, 1, 2, 3, 4, 5]
                self.MaterialElementId = mid

        class FakeGeomInst(object):
            def __init__(self, items):
                self._items = items

            def GetInstanceGeometry(self):
                return self._items

        class FakeDS(object):
            criados = []

            def __init__(self, cat_id):
                self.CategoryId = cat_id
                self.shape = None

            @staticmethod
            def CreateElement(doc, cat_id):
                ds = FakeDS(cat_id)
                FakeDS.criados.append(ds)
                return ds

            def SetShape(self, geoms):
                self.shape = list(geoms)

        apagados = []

        class FakeFDoc(object):
            def __init__(self):
                self.OwnerFamily = types.SimpleNamespace(FamilyCategory=types.SimpleNamespace(Id="CAT_HIDRO"))
                self.mat = types.SimpleNamespace(Color=None, UseRenderAppearanceForShading=True)
                self.elems = {555: self.mat}

            def Import(self, obj_p, opts, view):
                bb = types.SimpleNamespace(
                    Min=types.SimpleNamespace(X=-1.0, Y=-0.5, Z=0.0),
                    Max=types.SimpleNamespace(X=1.0, Y=0.5, Z=0.4),
                )
                imp = types.SimpleNamespace(
                    Id=88,
                    Pinned=True,
                    get_BoundingBox=lambda v: bb,
                    get_Geometry=lambda o: [FakeGeomInst([FakeMesh(555)])],
                )
                self.elems[88] = imp
                return 88

            def GetElement(self, eid):
                return self.elems.get(eid)

            def Delete(self, eid):
                apagados.append(eid)
                self.elems.pop(eid, None)

            def Regenerate(self):
                pass

        chaves = (
            "OBJImportOptions", "Options", "DirectShape", "Mesh",
            "GeometryInstance", "Color", "NetList", "GeometryObject",
        )
        salvos = {k: (hasattr(self.cb, k), getattr(self.cb, k, None)) for k in chaves}
        self.cb.OBJImportOptions = FakeOBJOpts
        self.cb.Options = FakeOptions
        self.cb.DirectShape = FakeDS
        self.cb.Mesh = FakeMesh
        self.cb.GeometryInstance = FakeGeomInst
        self.cb.Color = FakeColor
        self.cb.NetList = None
        self.cb.GeometryObject = None
        diag_log = []
        mats_efetivos = []
        try:
            fdoc = FakeFDoc()
            res = self.cb._tentar_importar_obj_suave_revit(
                fdoc,
                grupo,
                u"AutoBIM - Louca",
                (210, 220, 230),
                255,
                view_imp="V3D_STUB",
                diag_log=diag_log,
                mats_efetivos_out=mats_efetivos,
            )
            self.assertIsInstance(res, FakeDS)
            self.assertEqual(res.CategoryId, "CAT_HIDRO")
            self.assertEqual(len(res.shape), 1)
            self.assertEqual(apagados, [88])
            self.assertFalse(fdoc.mat.UseRenderAppearanceForShading)
            self.assertEqual((fdoc.mat.Color.Red, fdoc.mat.Color.Green, fdoc.mat.Color.Blue), (210, 220, 230))
            self.assertEqual(mats_efetivos, [fdoc.mat])
            self.assertTrue(any("mat_ok" in ln and "rgb=(210,220,230)" in ln for ln in diag_log))
            self.assertTrue(any("obj_directshape_ok verts=6 tris=4" in ln for ln in diag_log))
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.cb, k, val_k)
                elif hasattr(self.cb, k):
                    delattr(self.cb, k)

    def test_exportar_obj_suave_escreve_mtl_completo_e_copia_textura(self):
        grupo = [{
            "vertices": [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)],
            "triangulos": [(0, 1, 2)],
        }]
        tmp_tex = tempfile.mkdtemp(prefix="ab_tex_src_")
        tmp_obj = tempfile.mkdtemp(prefix="ab_obj_dst_")
        try:
            tex_src = os.path.join(tmp_tex, "louca_tex.png")
            with open(tex_src, "wb") as ft:
                ft.write(b"\x89PNG\r\n\x1a\nFAKEPNG")
            obj_p = os.path.join(tmp_obj, "bloco.obj")
            _, mtl_p, n_f = self.cb.exportar_grupo_para_obj_suave(
                grupo, obj_p, nome_mat=u"Louca", rgb=(180, 90, 60), alpha=200, textura_path=tex_src
            )
            self.assertEqual(n_f, 1)
            with open(mtl_p, "r", encoding="utf-8") as fm:
                mtl_txt = fm.read()
            self.assertIn("newmtl Louca", mtl_txt)
            self.assertIn("Ka ", mtl_txt)
            self.assertIn("Kd ", mtl_txt)
            self.assertIn("Ks 0.1500 0.1500 0.1500", mtl_txt)
            self.assertIn("Ns 32.0", mtl_txt)
            self.assertIn("d ", mtl_txt)
            self.assertIn("illum 2", mtl_txt)
            self.assertIn("map_Kd louca_tex.png", mtl_txt)
            self.assertTrue(os.path.isfile(os.path.join(tmp_obj, "louca_tex.png")))
        finally:
            shutil.rmtree(tmp_tex, ignore_errors=True)
            shutil.rmtree(tmp_obj, ignore_errors=True)

    def test_aplicar_cor_e_aparencia_material_atualiza_cor_e_retorna_bool(self):
        class FakeColor(object):
            def __init__(self, r, g, b):
                self.Red, self.Green, self.Blue = r, g, b

        had_c = hasattr(self.cb, "Color")
        orig_c = getattr(self.cb, "Color", None)
        self.cb.Color = FakeColor
        try:
            mat = types.SimpleNamespace(
                Color=None,
                Transparency=0,
                Smoothness=0,
                UseRenderAppearanceForShading=True,
                AppearanceAssetId=None,
            )
            ok = self.cb._aplicar_cor_e_aparencia_material(
                object(), mat, u"AutoBIM - Bloco - Louca", (75, 130, 210), alpha=128, textura_path=None
            )
            self.assertFalse(ok)
            self.assertEqual((mat.Color.Red, mat.Color.Green, mat.Color.Blue), (75, 130, 210))
            self.assertEqual(mat.Transparency, 50)
            self.assertGreaterEqual(mat.Smoothness, 60)
            self.assertFalse(mat.UseRenderAppearanceForShading)
        finally:
            if had_c:
                self.cb.Color = orig_c
            elif hasattr(self.cb, "Color"):
                delattr(self.cb, "Color")


if __name__ == "__main__":
    unittest.main()

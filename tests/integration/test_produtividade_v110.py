# -*- coding: utf-8 -*-
"""Testes de integracao das Automacoes de Produtividade v1.1.0 (AutoBIM)."""

import ast
import builtins
import os
import struct
import sys
import types
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, Mock, patch


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
TAB_DIR = os.path.join(REPO_ROOT, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CONTAINERS = ("StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer")
FORBIDDEN_ATTRS = ("FontWeight", "FontSize", "Foreground", "FontFamily")
FORBIDDEN_BRANDS = ("OC_", "Oficina Criativa", "MAPA-IA", "OC_MAPA")


def _validar_xaml(testcase, xaml_str, nomes_esperados, nome_teste):
    testcase.assertIn("#0F172A", xaml_str, nome_teste + ": falta #0F172A")
    testcase.assertIn("#0284C7", xaml_str, nome_teste + ": falta #0284C7")
    root = ET.fromstring(xaml_str.encode("utf-8"))
    x_names = set()
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        for attr_k, attr_v in elem.attrib.items():
            local_k = attr_k.split("}")[-1]
            if local_k == "Name":
                x_names.add(attr_v)
            if tag in CONTAINERS and local_k in FORBIDDEN_ATTRS:
                testcase.fail("{}: atributo proibido '{}' em <{}>".format(nome_teste, local_k, tag))
    for n in nomes_esperados:
        testcase.assertIn(n, x_names, "{}: x:Name ausente '{}'".format(nome_teste, n))


class TestProdutividadeV110(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        builtins.unicode = str
        builtins.basestring = str
        import Snippets._ui_theme as uit
        import Snippets._produtividade_v110 as pv

        cls.uit = uit
        cls.pv = pv

    def test_corte_pronto_cria_tag_apenas_para_ambiente_sem_tag_na_vista(self):
        class Point:
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

            def __mul__(self, fator):
                return Point(self.X * fator, self.Y * fator, self.Z * fator)

            def __add__(self, outro):
                return Point(self.X + outro.X, self.Y + outro.Y, self.Z + outro.Z)

        class ViewSection:
            Id = 10
            Scale = 50
            UpDirection = Point(0, 0, 1)

        class Room:
            Area = 12.0
            Location = types.SimpleNamespace(Point=Point(2, 3, 0))

            def __init__(self, room_id):
                self.Id = types.SimpleNamespace(IntegerValue=room_id)

        class RoomTag:
            def __init__(self, room):
                self.TaggedLocalRoomId = room.Id

        existente, sem_tag = Room(21), Room(22)
        tags = {10: [RoomTag(existente)], 11: [RoomTag(sem_tag)]}
        categorias = types.SimpleNamespace(OST_RoomTags=-2000480, OST_Rooms=-2000160)

        class Collector:
            def __init__(self, doc, view_id=None):
                self.view_id = view_id
                self.category = None

            def OfClass(self, cls):
                if cls is RoomTag:
                    raise ValueError("RoomTag is not supported by ElementClassFilter")
                return self

            def OfCategory(self, category):
                self.category = category
                return self

            def WhereElementIsNotElementType(self):
                return self

            def ToElements(self):
                if self.category == categorias.OST_RoomTags:
                    return tags[self.view_id]
                if self.category == categorias.OST_Rooms:
                    return [existente, sem_tag]
                return []

        doc = types.SimpleNamespace(ActiveView=ViewSection(), Create=Mock())
        win = Mock(confirmado=True, resultado={
            "tpl_idx": 0, "cotas_ext": False, "pe_direito": False, "esquadrias": False,
            "spot_nivel": False, "tag_amb": True, "tag_esq": False, "bolhas": False,
            "indices_tags": {"amb": 2, "porta": 0, "janela": 0},
        })
        tipo_1 = types.SimpleNamespace(Id=31)
        tipo_2 = types.SimpleNamespace(Id=32)
        alertas = Mock()
        section_dims = types.SimpleNamespace(_listar_tipos_cota_linear=Mock(return_value=[]))
        with patch.multiple(
            self.pv, create=True,
            __revit__=types.SimpleNamespace(ActiveUIDocument=types.SimpleNamespace(Document=doc)),
            ViewSection=ViewSection, View=object, Room=Room, RoomTag=RoomTag,
            FilteredElementCollector=Collector, BuiltInCategory=categorias,
            Transaction=Mock(return_value=MagicMock()),
            CorteProntoWindow=Mock(return_value=win), forms=alertas,
            _carregar_prefs=dict, _salvar_prefs=Mock(), _listar_tipos_spot_elevation=Mock(return_value=[]),
            _tipos_tags_corte=Mock(return_value={"amb": [("Nome", tipo_1), ("Nome e número", tipo_2)],
                                               "porta": [], "janela": []}),
            SpatialElementGeometryCalculator=Mock(),
            _ancora_ambiente_corte=lambda room, view, loc, calculador: loc,
            _faces_piso_corte=Mock(return_value=[]),
            LinkElementId=lambda eid: eid, UV=lambda x, y: (x, y),
        ), patch.dict(sys.modules, {"Snippets._section_dims": section_dims}), patch(
            "Snippets._section_dims", section_dims, create=True,
        ):
            self.pv.run_corte_pronto()

        doc.Create.NewRoomTag.assert_called_once_with(sem_tag.Id, (2, 3), doc.ActiveView.Id)
        tag = doc.Create.NewRoomTag.return_value
        tag.ChangeTypeId.assert_called_once_with(tipo_2.Id)
        self.assertGreater(tag.TagHeadPosition.Z, 0)
        self.assertIn("Tags de ambiente criadas: 1", alertas.alert.call_args.args[0])

    def test_centro_do_ambiente_usa_maior_trecho_dentro_do_recorte(self):
        self.assertEqual(self.pv.centro_trecho_corte([(0, 4), (15, 8)], 2, 14), 11)
        self.assertIsNone(self.pv.centro_trecho_corte([(0, 4)], 5, 8))

    def test_cota_usa_face_do_acabamento_sobre_a_laje(self):
        class Point:
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

            def __sub__(self, outro):
                return Point(self.X - outro.X, self.Y - outro.Y, self.Z - outro.Z)

            def DotProduct(self, normal):
                return self.X * normal.X + self.Y * normal.Y + self.Z * normal.Z

        def face(z, dentro):
            return types.SimpleNamespace(
                FaceNormal=Point(0, 0, 1), Origin=Point(0, 0, z),
                Project=lambda ponto: types.SimpleNamespace(UVPoint=(ponto.X, ponto.Y)),
                IsInside=lambda uv: dentro,
            )

        def ref(element_id):
            return types.SimpleNamespace(ElementId=types.SimpleNamespace(IntegerValue=element_id))

        laje, acabamento, externo, acima = [ref(i) for i in (10, 11, 12, 13)]
        faces = [(face(0, True), laje), (face(0.3, True), acabamento),
                 (face(0.5, False), externo), (face(10, True), acima)]
        pisos_do_ambiente = set()
        with patch.object(self.pv, "XYZ", Point, create=True):
            ponto, referencia = self.pv._nivel_no_piso(faces, Point(2, 3, 0), pisos_do_ambiente)

        self.assertIs(referencia, acabamento)
        self.assertEqual(pisos_do_ambiente, {10, 11})
        self.assertEqual((ponto.X, ponto.Y, ponto.Z), (2, 3, 0.3))

    def test_arquivos_ironpython_e_sem_marcas_externas(self):
        caminhos = [
            os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"),
            os.path.join(LIB_DIR, "Snippets", "_produtividade_v110.py"),
            os.path.join(TAB_DIR, "Modelagem.panel", "GessoMolduras.pulldown", "ForrosPorAmbiente.pushbutton", "script.py"),
            os.path.join(TAB_DIR, "Modelagem.panel", "GessoMolduras.pulldown", "LuminariasPorAmbiente.pushbutton", "script.py"),
            os.path.join(TAB_DIR, "Cotas Automáticas.panel", "CotarLuminarias.pushbutton", "script.py"),
            os.path.join(TAB_DIR, "Documentação.panel", "CotasNivelAuto.pulldown", "AfastadorBolhasNivel.pushbutton", "script.py"),
            os.path.join(TAB_DIR, "Documentação.panel", "AmbientesVistas.pulldown", "CortePronto.pushbutton", "script.py"),
        ]
        for p in caminhos:
            self.assertTrue(os.path.isfile(p), "Arquivo ausente: " + p)
            with open(p, "rb") as f:
                raw = f.read()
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

        with open(os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"), "r", encoding="utf-8") as ft:
            theme_src = ft.read()
        self.assertEqual(theme_src.count("SD.PointF("), 1)
        self.assertIn("Array[SD.PointF]", theme_src)

    def test_ribbon_sem_ampersand_e_icones_validos(self):
        for rdir, _, files in os.walk(TAB_DIR):
            for fn in files:
                if fn.lower() == "bundle.yaml":
                    fp = os.path.join(rdir, fn)
                    with open(fp, "r", encoding="utf-8") as fb:
                        self.assertNotIn("&", fb.read(), "Caractere '&' em: " + fp)

        novos_btns = [
            os.path.join(TAB_DIR, "Modelagem.panel", "GessoMolduras.pulldown", "LuminariasPorAmbiente.pushbutton"),
            os.path.join(TAB_DIR, "Cotas Automáticas.panel", "CotarLuminarias.pushbutton"),
            os.path.join(TAB_DIR, "Documentação.panel", "CotasNivelAuto.pulldown", "AfastadorBolhasNivel.pushbutton"),
            os.path.join(TAB_DIR, "Documentação.panel", "AmbientesVistas.pulldown", "CortePronto.pushbutton"),
        ]
        for bdir in novos_btns:
            self.assertTrue(os.path.isdir(bdir), "Botao ausente: " + bdir)
            for ic in ("icon.png", "icon.dark.png"):
                ic_p = os.path.join(bdir, ic)
                self.assertTrue(os.path.isfile(ic_p), "Icone ausente: " + ic_p)
                with open(ic_p, "rb") as fi:
                    hdr = fi.read(26)
                self.assertEqual(hdr[:8], PNG_SIG)
                w, h = struct.unpack(">II", hdr[16:24])
                self.assertEqual((w, h), (96, 96))

    def test_xamls_produtividade_validos(self):
        _validar_xaml(
            self,
            self.pv.XAML_FORROS_AMBIENTE,
            ["cb_escopo", "cb_ceiling", "cb_level", "tb_altura", "tb_tabica", "ck_gerar_rcp", "tb_prefixo_rcp", "ck_abrir_rcp", "btn_cancel", "btn_ok", "img_previa"],
            "XAML_FORROS_AMBIENTE",
        )
        _validar_xaml(
            self,
            self.pv.XAML_LUMINARIAS_AMBIENTE,
            ["cb_escopo", "cb_familia", "cb_modo_grade", "tb_nx", "tb_ny", "tb_espac_x", "tb_espac_y", "tb_margem_cm", "tb_altura_m", "tb_rot_graus", "ck_usar_forro", "ck_cotar_auto", "ck_tag_auto", "btn_cancel", "btn_ok"],
            "XAML_LUMINARIAS_AMBIENTE",
        )
        _validar_xaml(
            self,
            self.pv.XAML_COTAR_LUMINARIAS,
            ["cb_escopo", "ck_eixo_x", "ck_eixo_y", "cb_modo_fileiras", "tb_offset_cm", "cb_tipo_cota", "ck_inserir_tags", "btn_cancel", "btn_ok"],
            "XAML_COTAR_LUMINARIAS",
        )
        _validar_xaml(
            self,
            self.pv.XAML_AFASTADOR_BOLHAS,
            ["cb_acao", "cb_lado_bolha", "tb_dist_min_mm", "tb_recuo_mm", "btn_cancel", "btn_ok"],
            "XAML_AFASTADOR_BOLHAS",
        )
        _validar_xaml(
            self,
            self.pv.XAML_CORTE_PRONTO,
            ["cb_template", "ck_cp_cotas_ext", "ck_cp_pe_direito", "ck_cp_esquadrias", "cb_cp_dim_type", "ck_cp_spot_nivel", "cb_cp_spot_type", "ck_cp_tag_amb", "ck_cp_tag_esq", "cb_cp_tag_amb", "cb_cp_tag_porta", "cb_cp_tag_janela", "ck_cp_bolhas", "btn_cancel", "btn_ok"],
            "XAML_CORTE_PRONTO",
        )

    def test_ponto_em_poligono_e_grade_luminarias(self):
        ret = [(0.0, 0.0), (16.0, 0.0), (16.0, 12.0), (0.0, 12.0)]
        self.assertTrue(self.pv.ponto_em_poligono_2d((8.0, 6.0), ret))
        self.assertFalse(self.pv.ponto_em_poligono_2d((20.0, 6.0), ret))

        g1 = self.pv.calcular_grade_luminarias_poligono(ret, modo_grade="nxm", nx=3, ny=2, recuo_borda_ft=1.0)
        self.assertEqual(len(g1["pontos"]), 6)
        self.assertEqual((g1["nx"], g1["ny"]), (3, 2))

        g2 = self.pv.calcular_grade_luminarias_poligono(ret, modo_grade="espacamento", espac_x_ft=5.0, espac_y_ft=5.0, recuo_borda_ft=1.0)
        self.assertEqual(g2["nx"], 3)
        self.assertEqual(g2["ny"], 2)
        self.assertEqual(len(g2["pontos"]), 6)

        # Sala em L: ponto do canto superior direito deve ser descartado
        sala_l = [(0.0, 0.0), (16.0, 0.0), (16.0, 6.0), (8.0, 6.0), (8.0, 12.0), (0.0, 12.0)]
        g_l = self.pv.calcular_grade_luminarias_poligono(sala_l, modo_grade="nxm", nx=2, ny=2, recuo_borda_ft=0.5)
        self.assertEqual(len(g_l["pontos"]), 3)

        # Com ilha interna
        ilha = [(6.0, 4.0), (10.0, 4.0), (10.0, 8.0), (6.0, 8.0)]
        g_ilha = self.pv.calcular_grade_luminarias_poligono(ret, ilhas_xy=[ilha], modo_grade="nxm", nx=3, ny=3, recuo_borda_ft=0.5)
        self.assertEqual(len(g_ilha["pontos"]), 8)

        # Agrupamento X/Y
        grp = self.pv.agrupar_pontos_para_cotas_xy(g1["pontos"], tol_ft=0.1, todas_fileiras=False)
        self.assertEqual(len(grp["fileiras_x"]), 1)
        self.assertEqual(len(grp["fileiras_x"][0]), 3)
        self.assertEqual(len(grp["fileiras_y"]), 1)
        self.assertEqual(len(grp["fileiras_y"][0]), 2)

    def test_view_range_bolhas_e_hospedagem(self):
        ft = 1.0 / 0.3048
        vr = self.pv.calcular_view_range_planta_forro(2.60 * ft)
        self.assertLess(vr["cut_ft"], 2.60 * ft)
        self.assertGreater(vr["top_ft"], 2.60 * ft)
        self.assertGreater(vr["depth_ft"], vr["top_ft"])

        # Dois niveis muito proximos (0.10m = 0.328 ft) numa escala 1:50 (min = 7.5mm * 50 = 375mm = 1.23 ft)
        niveis = [("T", 0.0), ("P1", 10.0), ("P2", 10.2), ("C", 20.0)]
        res = self.pv.calcular_desvios_bolhas_nivel(niveis, dist_min_papel_mm=7.5, escala_vista=50)
        self.assertEqual(len(res), 4)
        self.assertFalse(res[0]["precisa_elbow"])
        self.assertTrue(res[1]["precisa_elbow"])
        self.assertTrue(res[2]["precisa_elbow"])
        self.assertGreaterEqual(res[2]["z_bolha_ft"] - res[1]["z_bolha_ft"], 1.20)
        self.assertFalse(res[3]["precisa_elbow"])

        # Deteccao de hospedagem
        sym_face = types.SimpleNamespace(Family=types.SimpleNamespace(FamilyPlacementType="WorkPlaneBased"))
        sym_ceil = types.SimpleNamespace(Family=types.SimpleNamespace(FamilyPlacementType="OneLevelBasedHosted"))
        sym_lvl = types.SimpleNamespace(Family=types.SimpleNamespace(FamilyPlacementType="OneLevelBased"))
        self.assertEqual(self.pv.detectar_modo_hospedagem_luminaria(sym_face), "face")
        self.assertEqual(self.pv.detectar_modo_hospedagem_luminaria(sym_ceil), "ceiling")
        self.assertEqual(self.pv.detectar_modo_hospedagem_luminaria(sym_lvl), "level")

    def test_renderizadores_produtividade_geram_png_e_resumo(self):
        casos = [
            (self.uit.renderizar_forro_ambiente_png, {"altura_m": 2.60, "tabica_cm": 3.0, "gerar_rcp": True, "abrir_rcp": False, "prefixo_rcp": u"Forro - "}),
            (self.uit.renderizar_luminarias_ambiente_png, {"modo_grade": 0, "nx": 3, "ny": 2, "margem_cm": 30, "rot_graus": 0, "usar_forro": True, "cotar_auto": True, "tag_auto": True}),
            (self.uit.renderizar_cotar_luminarias_png, {"eixo_x": True, "eixo_y": True, "todas_fileiras": True, "offset_cm": 35, "inserir_tags": True}),
            (self.uit.renderizar_afastador_bolhas_png, {"lado_bolha": 3, "dist_min_mm": 7.5, "recuo_mm": 10.0, "modo_reset": False}),
            (self.uit.renderizar_corte_pronto_png, {"usar_template": True, "cotas_ext": True, "pe_direito": True, "esquadrias": True, "spot_nivel": True, "tag_amb": True, "tag_esq": True, "bolhas": True}),
        ]
        for fn, params in casos:
            png, resumo = fn(params)
            self.assertTrue(png.startswith(PNG_SIG), "PNG invalido em " + fn.__name__)
            self.assertGreater(len(png), 100, "PNG muito curto em " + fn.__name__)
            self.assertTrue(bool(unicode(resumo).strip()), "Resumo vazio em " + fn.__name__)

    def test_static_resources_e_ajustes_modelagem(self):
        import re
        # Todo StaticResource referenciado nos XAMLs de _ui_theme deve existir em XAML_RESOURCES_AUTOBIM
        chaves_def = set(re.findall(r'x:Key="([^"]+)"', self.uit.XAML_RESOURCES_AUTOBIM))
        self.assertIn("Card", chaves_def)
        for nm_var in (
            "XAML_FORROS_AMBIENTE",
            "XAML_LUMINARIAS_AMBIENTE",
            "XAML_COTAR_LUMINARIAS",
            "XAML_AFASTADOR_BOLHAS",
            "XAML_CORTE_PRONTO",
        ):
            xaml = getattr(self.pv, nm_var)
            self.assertIn('SizeToContent="Height"', xaml)
            for ref in re.findall(r'\{StaticResource\s+([^}\s]+)\}', xaml):
                self.assertIn(ref, chaves_def, "{}: StaticResource '{}' ausente".format(nm_var, ref))

        # Tabicas (Pe Solto) titulo e resumo em cm
        tab_py = os.path.join(TAB_DIR, "Modelagem.panel", "GessoMolduras.pulldown", "Tabicas.pushbutton", "script.py")
        with open(tab_py, "r", encoding="utf-8") as ft:
            self.assertIn("Pé Solto", ft.read())
        png_t, res_t = self.uit.renderizar_corte_tabica_png({"gap_cm": 2.1, "encaixe_cm": 1.4, "altura_cm": 1.4, "esp_cm": 0.1})
        self.assertTrue(png_t.startswith(PNG_SIG))
        self.assertIn("cm", res_t)
        self.assertNotIn("mm", res_t)

        # Revestimento resumo em metros
        png_r, res_r = self.uit.renderizar_corte_revestimento_png({"altura_m": 2.60, "base_m": -0.02, "join": True, "no_room_bound": True})
        self.assertTrue(png_r.startswith(PNG_SIG))
        self.assertIn("-0,02 m", res_r)
        self.assertNotIn("cm", res_r)

        # Sancas com invertida True/False em todos os 8 modelos
        for t_idx in range(8):
            for inv in (False, True):
                png_s, res_s = self.uit.renderizar_corte_sanca_png({"tipo_idx": t_idx, "invertida": inv})
                self.assertTrue(png_s.startswith(PNG_SIG))
                self.assertTrue(len(res_s) > 5)

        # Geometria 3D inclinada: ripas/tercas da trama e tercas metalicas devem acompanhar inclinacao (zs distintos)
        for cena_fn in (
            lambda: self.uit.cena_3d_trama({"ripas": True, "caibros": True, "tercas": True}),
            lambda: self.uit.cena_3d_estrutura_metalica({"tercas": True, "vigas": True}),
        ):
            cena = cena_fn()
            achou_inclinada = False
            for s in cena["solidos_3d"]:
                xs = [round(p[0], 3) for p in s["posicoes"]]
                zs = [round(p[2], 3) for p in s["posicoes"]]
                # Uma barra transversal inclinada tem mais de 2 valores distintos de Z
                if len(set(zs)) > 2 and len(set(xs)) > 2:
                    achou_inclinada = True
                    break
            self.assertTrue(achou_inclinada, "Esperada secao inclinada na cena 3D")

    def test_listar_tipos_spot_elevation_usa_style_type(self):
        est = types.SimpleNamespace(SpotElevation=4, SpotCoordinate=5, SpotSlope=8)
        SpotDimensionType = type("SpotDimensionType", (), {})
        tipos = [
            types.SimpleNamespace(Name=u"Nível Planta", StyleType=est.SpotElevation, Category=None),
            types.SimpleNamespace(Name=u"Coordenada", StyleType=est.SpotCoordinate, Category=None),
            types.SimpleNamespace(Name=u"Inclinação", StyleType=est.SpotSlope, Category=None),
            types.SimpleNamespace(Name=u"Alvo (Projeto)", StyleType=est.SpotElevation, Category=None),
        ]

        class Collector:
            def __init__(self, doc):
                self.cls = None

            def OfClass(self, cls):
                self.cls = cls
                return self

            def ToElements(self):
                if self.cls is SpotDimensionType:
                    return list(tipos)
                return []

        with patch.multiple(
            self.pv, create=True,
            FilteredElementCollector=Collector,
            SpotDimensionType=SpotDimensionType,
            DimensionStyleType=est,
            BuiltInCategory=types.SimpleNamespace(OST_SpotElevations=-2000263),
        ):
            resultado = self.pv._listar_tipos_spot_elevation(object())

        self.assertEqual([self.pv._elem_name(st) for st in resultado], [u"Alvo (Projeto)", u"Nível Planta"])

    def test_planejar_e_aplicar_bolhas_com_erros_por_extremidade(self):
        pv = self.pv

        class XYZ(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

            def __add__(self, outro):
                return XYZ(self.X + outro.X, self.Y + outro.Y, self.Z + outro.Z)

            def __sub__(self, outro):
                return XYZ(self.X - outro.X, self.Y - outro.Y, self.Z - outro.Z)

            def __mul__(self, fator):
                return XYZ(self.X * fator, self.Y * fator, self.Z * fator)

            def DotProduct(self, outro):
                return self.X * outro.X + self.Y * outro.Y + self.Z * outro.Z

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = v

        class FakeCurve(object):
            def __init__(self, z):
                self._p0 = XYZ(-10.0, 0.0, z)
                self._p1 = XYZ(10.0, 0.0, z)

            def GetEndPoint(self, i):
                return self._p0 if i == 0 else self._p1

        class FakeCurves(object):
            def __init__(self, z):
                self._c = [FakeCurve(z)]
                self.Count = 1

            def __getitem__(self, i):
                return self._c[i]

        class FakeLeader(object):
            def __init__(self):
                self.Elbow = XYZ(0.0, 0.0, 0.0)
                self.End = XYZ(0.0, 0.0, 0.0)

        class FakeLevel(object):
            def __init__(self, lid, nome, elevacao, falhar=False):
                self.Id = FakeId(lid)
                self.Name = nome
                self.Elevation = elevacao
                self.leader = None
                self.falhar = falhar
                self.set_calls = 0

            def IsBubbleVisibleInView(self, end, view):
                return end == "End1"

            def GetCurvesInView(self, tipo, view):
                return FakeCurves(self.Elevation)

            def GetLeader(self, end, view):
                return self.leader

            def AddLeader(self, end, view):
                if self.falhar:
                    raise RuntimeError(u"sem leader")
                self.leader = FakeLeader()
                return self.leader

            def SetLeader(self, end, view, leader):
                self.set_calls += 1

            def get_Parameter(self, bip):
                return None

        niveis = [FakeLevel(301, u"P1", 10.0), FakeLevel(302, u"P2", 10.2),
                  FakeLevel(303, u"P3", 20.0),
                  FakeLevel(304, u"P4", 20.2, falhar=True)]
        view = types.SimpleNamespace(
            Id=FakeId(900), Name=u"Corte 01", Scale=50,
            Origin=XYZ(0.0, 0.0, 0.0), RightDirection=XYZ(1.0, 0.0, 0.0))

        class FakeCollector(object):
            def __init__(self, doc, view_id=None):
                pass

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return list(niveis)

        with patch.multiple(
            pv, create=True,
            FilteredElementCollector=FakeCollector,
            Level=object,
            DatumEnds=types.SimpleNamespace(End0="End0", End1="End1"),
            DatumExtentType=types.SimpleNamespace(ViewSpecific="ViewSpecific"),
            XYZ=XYZ,
            HAS_REVIT=False,
        ):
            plano = pv.planejar_afastador_bolhas(object(), view)
            # Somente leitura: nenhum leader criado na previa.
            self.assertTrue(all(n.leader is None for n in niveis))
            self.assertEqual(plano["resumo"]["total"], 4)
            self.assertTrue(all(i["acao"] == "criar_leader" for i in plano["itens"]))
            self.assertTrue(all(i["lado"] == u"direita" for i in plano["itens"]))
            self.assertEqual(plano["estado"]["view_id"], 900)

            resultado = pv.aplicar_plano_bolhas(object(), view, plano)
            self.assertEqual(resultado["aplicados"], 3)
            self.assertEqual(len(resultado["erros"]), 1)
            self.assertIn(u"P4", resultado["erros"][0])

            # Reset: realinha os leaders existentes.
            plano_reset = pv.planejar_afastador_bolhas(
                object(), view, modo_reset=True)
            self.assertEqual(plano_reset["resumo"]["total"], 3)
            self.assertTrue(all(
                i["acao"] == "realinhar_leader" for i in plano_reset["itens"]))
            res_reset = pv.aplicar_plano_bolhas(object(), view, plano_reset)
            self.assertEqual(res_reset["aplicados"], 3)
            self.assertEqual(res_reset["erros"], [])


    def test_bolhas_leader_end_na_curva_anchor_somente_leitura(self):
        # Regressao (validacao 2a, Revit 2021): SetLeader recusava a
        # geometria antiga (End deslocado em Z, fora da curva do
        # datum). Anchor e somente leitura; o deslocamento entra no
        # Elbow e o End fica sobre a curva, validado via IsLeaderValid.
        pv = self.pv

        class XYZ(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

            def __add__(self, outro):
                return XYZ(self.X + outro.X, self.Y + outro.Y, self.Z + outro.Z)

            def __sub__(self, outro):
                return XYZ(self.X - outro.X, self.Y - outro.Y, self.Z - outro.Z)

            def __mul__(self, fator):
                return XYZ(self.X * fator, self.Y * fator, self.Z * fator)

            def DotProduct(self, outro):
                return self.X * outro.X + self.Y * outro.Y + self.Z * outro.Z

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = v

        class FakeCurve(object):
            def __init__(self, z):
                self._p0 = XYZ(-10.0, 0.0, z)
                self._p1 = XYZ(10.0, 0.0, z)

            def GetEndPoint(self, i):
                return self._p0 if i == 0 else self._p1

        class FakeCurves(object):
            def __init__(self, z):
                self._c = [FakeCurve(z)]
                self.Count = 1

            def __getitem__(self, i):
                return self._c[i]

        class FakeLeader(object):
            def __init__(self, elevacao):
                self._anchor = XYZ(11.0, 0.0, elevacao)
                self.Elbow = XYZ(10.5, 0.0, elevacao)
                self.End = XYZ(10.0, 0.0, elevacao)

            @property
            def Anchor(self):
                return self._anchor

            @Anchor.setter
            def Anchor(self, valor):
                raise AttributeError("Anchor somente leitura")

        class FakeLevel(object):
            def __init__(self, lid, nome, elevacao):
                self.Id = FakeId(lid)
                self.Name = nome
                self.Elevation = elevacao
                self.leader = None

            def IsBubbleVisibleInView(self, end, view):
                return end == "End1"

            def GetCurvesInView(self, tipo, view):
                return FakeCurves(self.Elevation)

            def GetLeader(self, end, view):
                return self.leader

            def AddLeader(self, end, view):
                self.leader = FakeLeader(self.Elevation)
                return self.leader

            def IsLeaderValid(self, end, view, leader):
                # Regras do SetLeader: End na curva do datum e Elbow
                # entre End e Anchor (projecao horizontal da vista).
                if abs(leader.End.Z - self.Elevation) > 1e-9:
                    return False
                if not (-10.0 - 1e-9 <= leader.End.X <= 10.0 + 1e-9):
                    return False
                lo = min(leader.End.X, leader.Anchor.X)
                hi = max(leader.End.X, leader.Anchor.X)
                return lo - 1e-9 <= leader.Elbow.X <= hi + 1e-9

            def SetLeader(self, end, view, leader):
                if not self.IsLeaderValid(end, view, leader):
                    raise RuntimeError(u"leader invalido")
                self.leader = leader

            def get_Parameter(self, bip):
                return None

        niveis = [FakeLevel(301, u"P1", 10.0), FakeLevel(302, u"P2", 10.2)]
        view = types.SimpleNamespace(
            Id=FakeId(900), Name=u"Elevacao North", Scale=100,
            Origin=XYZ(0.0, 0.0, 0.0), RightDirection=XYZ(1.0, 0.0, 0.0),
            UpDirection=XYZ(0.0, 0.0, 1.0))

        class FakeCollector(object):
            def __init__(self, doc, view_id=None):
                pass

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return list(niveis)

        with patch.multiple(
            pv, create=True,
            FilteredElementCollector=FakeCollector,
            Level=object,
            DatumEnds=types.SimpleNamespace(End0="End0", End1="End1"),
            DatumExtentType=types.SimpleNamespace(ViewSpecific="ViewSpecific"),
            XYZ=XYZ,
            HAS_REVIT=False,
        ):
            plano = pv.planejar_afastador_bolhas(object(), view)
            self.assertGreaterEqual(plano["resumo"]["total"], 1)
            resultado = pv.aplicar_plano_bolhas(object(), view, plano)
            self.assertEqual(resultado["erros"], [])
            self.assertGreaterEqual(resultado["aplicados"], 1)
            for nivel in niveis:
                if nivel.leader is not None:
                    self.assertAlmostEqual(
                        nivel.leader.End.Z, nivel.Elevation)
            plano_reset = pv.planejar_afastador_bolhas(
                object(), view, modo_reset=True)
            res_reset = pv.aplicar_plano_bolhas(object(), view, plano_reset)
            self.assertEqual(res_reset["erros"], [])
            self.assertGreaterEqual(res_reset["aplicados"], 1)




if __name__ == "__main__":
    unittest.main()

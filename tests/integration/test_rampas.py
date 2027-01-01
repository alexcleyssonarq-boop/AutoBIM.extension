# -*- coding: utf-8 -*-
import os
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
TAB_DIR = os.path.join(ROOT_DIR, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _rampas as rp
from Snippets import _rampas_preview as rpv
from Snippets import _rampas_ui as rui

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class TestRampasNBR9050(unittest.TestCase):
    def test_quatro_lances_em_u_ocupam_faixas_distintas(self):
        for giro in rp.GIROS:
            dados = rp.calcular_rampa(320.0, tracado=rp.TRACADO_U, giro=giro)
            lances = [peca for peca in dados["pecas"] if peca["tipo"] == "rampa"]
            self.assertEqual(len(set((peca["y0"], peca["y1"]) for peca in lances)), 4)
            self.assertAlmostEqual(dados["total_y_cm"], 540.0)

    def test_reserva_patamares_nas_duas_extremidades_e_mantem_giro(self):
        reta = rp.calcular_rampa(80.0)
        self.assertEqual([peca["tipo"] for peca in reta["pecas"]], ["patamar", "rampa", "patamar"])
        self.assertAlmostEqual(reta["total_x_cm"], 1200.4, places=1)
        for tracado in (rp.TRACADO_L, rp.TRACADO_U):
            dados = rp.calcular_rampa(40.0, tracado=tracado)
            self.assertEqual(dados["num_segmentos"], 2)
            self.assertEqual(dados["num_patamares"], 3)

    def test_inclinacao_excepcional_exige_confirmacao(self):
        self.assertFalse(rp.calcular_rampa(6.0, 12.5, regra=rp.REGRA_REFORMA)["conforme_nbr9050"])
        self.assertTrue(rp.calcular_rampa(
            6.0, 12.5, regra=rp.REGRA_REFORMA, reforma_excepcional=True)["conforme_nbr9050"])

    def test_limites_tabela_4_e_tabela_5(self):
        self.assertEqual(rp.limites_nbr9050(5.0)["h_max_seg_cm"], 150.0)
        self.assertIsNone(rp.limites_nbr9050(5.0)["max_segmentos"])
        self.assertEqual(rp.limites_nbr9050(6.25)["h_max_seg_cm"], 100.0)
        self.assertEqual(rp.limites_nbr9050(8.33)["h_max_seg_cm"], 80.0)
        self.assertEqual(rp.limites_nbr9050(8.33)["max_segmentos"], 15)
        self.assertFalse(rp.limites_nbr9050(10.0, regra=rp.REGRA_OBRA_NOVA)["ok"])

        # Reforma excepcional (Tabela 5)
        lim_10 = rp.limites_nbr9050(10.0, regra=rp.REGRA_REFORMA)
        self.assertTrue(lim_10["ok"])
        self.assertEqual((lim_10["h_max_seg_cm"], lim_10["max_segmentos"]), (20.0, 4))
        lim_125 = rp.limites_nbr9050(12.5, regra=rp.REGRA_REFORMA)
        self.assertTrue(lim_125["ok"])
        self.assertEqual((lim_125["h_max_seg_cm"], lim_125["max_segmentos"]), (7.5, 1))
        self.assertFalse(rp.limites_nbr9050(13.0, regra=rp.REGRA_REFORMA)["ok"])

    def test_sugerir_inclinacao(self):
        self.assertEqual(rp.sugerir_inclinacao_nbr9050(160.0), 8.33)
        self.assertEqual(rp.sugerir_inclinacao_nbr9050(1300.0), 6.25)
        self.assertEqual(rp.sugerir_inclinacao_nbr9050(6.0, regra=rp.REGRA_REFORMA), 8.33)

    def test_calculo_reta_l_e_u_com_cotas_e_avisos(self):
        # Reta 160 cm @ 8,33% => 2 segmentos de 80 cm e 3 patamares de 120 cm
        r_reta = rp.calcular_rampa(160.0, 8.33, 120.0, 120.0, tracado=rp.TRACADO_RETA)
        self.assertTrue(r_reta["conforme_nbr9050"])
        self.assertEqual(r_reta["num_segmentos"], 2)
        self.assertEqual(r_reta["num_patamares"], 3)
        self.assertAlmostEqual(r_reta["total_y_cm"], 120.0, delta=0.5)
        self.assertAlmostEqual(r_reta["total_x_cm"], 2 * r_reta["comp_seg_cm"] + 360.0, delta=1.0)

        # L e U com ambos os giros
        for trac in (rp.TRACADO_L, rp.TRACADO_U):
            for giro in (rp.GIRO_ESQ, rp.GIRO_DIR):
                d = rp.calcular_rampa(160.0, 8.33, 120.0, 120.0, tracado=trac, giro=giro, vao_u_cm=20.0)
                self.assertTrue(d["conforme_nbr9050"])
                xs = [p["x0"] for p in d["pecas"]] + [p["x1"] for p in d["pecas"]]
                ys = [p["y0"] for p in d["pecas"]] + [p["y1"] for p in d["pecas"]]
                self.assertAlmostEqual(d["total_x_cm"], max(xs) - min(xs), delta=0.2)
                self.assertAlmostEqual(d["total_y_cm"], max(ys) - min(ys), delta=0.2)

        # Em U: largura total em Y = 2*120 + 20 = 260 cm
        r_u = rp.calcular_rampa(160.0, 8.33, 120.0, 120.0, tracado=rp.TRACADO_U, vao_u_cm=20.0)
        self.assertAlmostEqual(r_u["total_y_cm"], 260.0, delta=0.5)

        # Avisos quando viola largura, patamar ou máximo de segmentos
        r_ruin = rp.calcular_rampa(1300.0, 8.33, 100.0, 100.0)
        self.assertFalse(r_ruin["conforme_nbr9050"])
        self.assertGreaterEqual(len(r_ruin["avisos"]), 3)

    def test_previas_planta_e_corte(self):
        d = rp.calcular_rampa(160.0, 8.33, 120.0, 120.0, tracado=rp.TRACADO_U)
        png_p, res_p = rpv.renderizar_planta_rampa_png(d)
        png_c, res_c = rpv.renderizar_corte_rampa_png(d)
        self.assertTrue(png_p.startswith(PNG_SIG))
        self.assertTrue(png_c.startswith(PNG_SIG))
        self.assertIn(u"Dimensões verificadas", res_p)
        self.assertIn(u"2 seg.", res_c)

    def test_estrutura_ribbon_xaml_icones_e_regras(self):
        menu_dir = os.path.join(TAB_DIR, "Criação e Biblioteca.panel", "EscadasProtecoes.pulldown")
        with open(os.path.join(menu_dir, "bundle.yaml"), "r", encoding="utf-8") as fb:
            btxt = fb.read()
        self.assertNotIn("&", btxt)
        layout = [ln.strip()[2:].strip() for ln in btxt.splitlines() if ln.strip().startswith("- ")]
        self.assertEqual(layout, ["GeradorEscadas", "GeradorRampas", "GeradorGuardaCorpos"])

        rampa_dir = os.path.join(menu_dir, "GeradorRampas.pushbutton")
        for d_ic in (menu_dir, rampa_dir):
            for ic in ("icon.png", "icon.dark.png"):
                with open(os.path.join(d_ic, ic), "rb") as fi:
                    hdr = fi.read(26)
                self.assertEqual(hdr[:8], PNG_SIG)
                self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        for path in (
            os.path.join(LIB_DIR, "Snippets", "_rampas.py"),
            os.path.join(LIB_DIR, "Snippets", "_rampas_preview.py"),
            os.path.join(LIB_DIR, "Snippets", "_rampas_ui.py"),
            os.path.join(rampa_dir, "script.py"),
        ):
            with open(path, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), path)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), path)
            self.assertNotIn(u"Oficina Criativa", txt, path)

        root = ET.fromstring(rui.XAML_RAMPAS.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))

    def test_planejar_guias_e_corrimao_duplo(self):
        d = rp.calcular_rampa(80.0)  # patamar + lance + patamar
        segs = rp.planejar_protecoes(d)
        resumo = rp.resumo_protecoes(segs)
        self.assertEqual(resumo["guia"], 6)       # 3 pecas x 2 lados
        self.assertEqual(resumo["corrimao"], 12)  # 3 pecas x 2 lados x 2 alturas
        self.assertGreater(resumo["poste"], 0)
        guias = [x for x in segs if x["tipo"] == "guia"]
        self.assertTrue(all(x["altura_cm"] == 5.0 for x in guias))
        # Guia do lance acompanha a inclinacao (z sobe 80 cm)
        lance = [x for x in guias if x["peca_tipo"] == "rampa"][0]
        self.assertAlmostEqual(lance["p1"][2] - lance["p0"][2], 80.0)
        alturas = sorted(set(x["altura_cm"] for x in segs if x["tipo"] == "corrimao"))
        self.assertEqual(alturas, [70.0, 92.0])
        # Topo do corrimao na altura nominal (base = altura - espessura)
        topo = [x for x in segs if x["tipo"] == "corrimao" and x["altura_cm"] == 92.0
                and x["peca_tipo"] == "patamar" and x["peca_indice"] == 0][0]
        self.assertAlmostEqual(topo["p0"][2] + topo["espessura_cm"], 92.0)
        # Prolongamento horizontal de 30 cm nas extremidades
        self.assertAlmostEqual(topo["p0"][0], -30.0)
        fim = [x for x in segs if x["tipo"] == "corrimao" and x["peca_indice"] == 1
               and x["peca_tipo"] == "patamar"][0]
        self.assertAlmostEqual(fim["p1"][0], d["total_x_cm"] + 30.0, delta=0.1)

    def test_planejar_protecoes_opcoes_e_validacao(self):
        d = rp.calcular_rampa(80.0, tracado=rp.TRACADO_L)
        so_guia_esq = rp.planejar_protecoes(
            d, guia_lados=rp.LADO_ESQUERDO, guia_altura_cm=7.5, corrimao=False)
        self.assertTrue(so_guia_esq)
        self.assertTrue(all(x["tipo"] == "guia" and x["lado"] == 1.0
                            and x["altura_cm"] == 7.5 for x in so_guia_esq))
        sem_nada = rp.planejar_protecoes(d, guia=False, corrimao=False)
        self.assertEqual(sem_nada, [])
        with self.assertRaises(ValueError):
            rp.planejar_protecoes(d, guia_altura_cm=0)
        with self.assertRaises(ValueError):
            rp.planejar_protecoes(d, corrimao_alturas_cm=(500.0,))

    def test_previa_3d_e_fiacao_ui(self):
        d = rp.calcular_rampa(160.0, tracado=rp.TRACADO_U)
        png, _res = rpv.renderizar_3d_rampa_png(d)
        self.assertTrue(png.startswith(PNG_SIG))
        for nome in ("ck_guia", "cb_guia_lados", "tb_guia_altura",
                     "ck_corrimao", "cb_corrimao_lados"):
            self.assertIn(nome, rui.XAML_RAMPAS)
        self.assertTrue(hasattr(rui, "modelar_rampa_completa"))
        self.assertTrue(hasattr(rui, "prever_rampa_3d"))
        self.assertIn(u"Prévia 3D no modelo", open(
            os.path.join(LIB_DIR, "Snippets", "_rampas_ui.py"), encoding="utf-8").read())

    def test_previa_3d_poligono_usa_array_pointf(self):
        # Regressao Revit 2021: FillPolygon/DrawPolygon do System.Drawing
        # no IronPython exigem Array[PointF]; lista crua levanta TypeError.
        with open(os.path.join(LIB_DIR, "Snippets", "_rampas_preview.py"),
                  encoding="utf-8") as f:
            fonte = f.read()
        trecho = fonte.split("def renderizar_3d_rampa_png", 1)[1]
        self.assertIn("arr = uit._sd_pointf_array(", trecho)
        self.assertNotIn("arr.append(SD.PointF", trecho)
        self.assertNotIn("arr = []", trecho)


if __name__ == "__main__":
    unittest.main()

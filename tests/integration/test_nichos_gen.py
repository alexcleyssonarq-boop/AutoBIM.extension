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

from Snippets import _biblioteca_autobim as bib
from Snippets import _nichos_gen as ng
from Snippets import _nichos_preview as npv
from Snippets import _nichos_ui as nui

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class TestNichosGen(unittest.TestCase):
    def test_presets_e_normalizacao(self):
        self.assertEqual(len(ng.PRESETS_NICHOS), 4)
        for item in ng.PRESETS_NICHOS:
            rec = ng.normalizar_receita_nicho(item["cfg"])
            geom = ng.calcular_geometria_nicho(rec)
            self.assertTrue(geom["valido"], item["id"])
            self.assertTrue(rec["nome_familia"].startswith(u"AutoBIM_NICHO - "))

        rec_lim = ng.normalizar_receita_nicho({
            "largura_cm": 5,
            "altura_cm": 999,
            "profundidade_cm": 2,
            "qtd_prateleiras": 12,
            "borda_moldura": "bisotada",
            "mesmo_mat_fundo": True,
            "mat_caixa": u"Mármore Branco",
            "mat_fundo": u"Outro",
            "nome_familia": u"Meu/Nicho:Especial",
        })
        self.assertEqual(rec_lim["largura_cm"], 15.0)
        self.assertEqual(rec_lim["altura_cm"], 280.0)
        self.assertEqual(rec_lim["profundidade_cm"], 4.0)
        self.assertEqual(rec_lim["qtd_prateleiras"], 5)
        self.assertEqual(rec_lim["borda_moldura"], u"rebaixada")
        self.assertEqual(rec_lim["mat_fundo"], u"Mármore Branco")
        self.assertNotIn(u"/", rec_lim["nome_familia"])
        self.assertNotIn(u":", rec_lim["nome_familia"])

    def test_calcular_geometria_vao_prateleiras_e_alertas(self):
        geom = ng.calcular_geometria_nicho({
            "largura_cm": 60,
            "altura_cm": 80,
            "profundidade_cm": 12,
            "parede_ref_cm": 15,
            "com_caixa": True,
            "esp_caixa_cm": 2.0,
            "esp_fundo_cm": 2.0,
            "qtd_prateleiras": 2,
            "esp_prateleira_cm": 2.0,
        })
        self.assertTrue(geom["valido"])
        self.assertAlmostEqual(geom["vao_int"]["larg_int_cm"], 56.0)
        self.assertAlmostEqual(geom["vao_int"]["alt_int_cm"], 76.0)
        self.assertAlmostEqual(geom["vao_int"]["prof_int_cm"], 10.0)
        self.assertEqual(len(geom["prateleiras_z_cm"]), 2)
        self.assertLess(geom["prateleiras_z_cm"][0], geom["prateleiras_z_cm"][1])

        geom_prof = ng.calcular_geometria_nicho({
            "largura_cm": 60,
            "altura_cm": 35,
            "profundidade_cm": 16,
            "parede_ref_cm": 15,
        })
        self.assertTrue(any(u"vazar" in a.lower() for a in geom_prof["alertas"]))

        geom_inv = ng.calcular_geometria_nicho({
            "largura_cm": 15,
            "altura_cm": 15,
            "profundidade_cm": 4,
            "com_caixa": True,
            "esp_caixa_cm": 5.0,
            "esp_fundo_cm": 3.0,
        })
        self.assertFalse(geom_inv["valido"])

    def test_gerar_nome_familia(self):
        nome = ng.gerar_nome_familia_nicho({
            "largura_cm": 90,
            "altura_cm": 40,
            "profundidade_cm": 12.5,
            "com_moldura": False,
            "qtd_prateleiras": 1,
            "com_led": True,
        })
        self.assertEqual(nome, u"AutoBIM_NICHO - 90x40x12,5 cm - Borda Seca - 1 Prat - LED")

    def test_gerar_solidos_3d_nicho(self):
        solidos = ng.gerar_solidos_3d_nicho({
            "largura_cm": 60,
            "altura_cm": 45,
            "profundidade_cm": 12,
            "com_caixa": True,
            "com_moldura": True,
            "borda_moldura": "rebaixada",
            "qtd_prateleiras": 2,
            "com_led": True,
        }, incluir_parede_ref=True)
        # 2 parede + 1 caixa + 1 fundo + 2 moldura rebaixada + 2 prateleiras + 1 LED = 9
        self.assertEqual(len(solidos), 9)
        for pos, idx, cor, op in solidos:
            self.assertGreater(len(pos), 0)
            self.assertGreater(len(idx), 0)
            self.assertEqual(len(idx) % 3, 0)
            self.assertEqual(len(cor), 3)
            self.assertGreater(op, 0.0)
            self.assertLessEqual(op, 1.0)

    def test_layout_previa_2d_todos_modos(self):
        cfg = ng.obter_preset_nicho("box_vertical")
        for modo in ("elevacao", "corte", "planta"):
            lay = npv.calcular_layout_previa_2d(cfg, modo=modo, largura_px=420, altura_px=310)
            self.assertEqual(lay["modo"], modo)
            self.assertTrue(lay["valido"])
            self.assertIn("parede", lay["rects"])
            self.assertIn("vao_int", lay["rects"])
            self.assertEqual(len(lay["cotas"]), 2)
            if modo in ("elevacao", "corte"):
                self.assertEqual(len(lay["prateleiras"]), 2)

    def test_biblioteca_infere_nicho(self):
        inf = bib.inferir_metadados_rfa(r"C:\tmp\AutoBIM_NICHO - 60x35x10 cm - Com Moldura.rfa")
        self.assertEqual(inf["origem"], "nichos")
        self.assertEqual(inf["categoria"], u"Nichos")
        self.assertEqual(inf["tipo_produto"], u"NICHO")

    def test_ribbon_icones_bom_marcas_e_xaml(self):
        pull_dir = os.path.join(TAB_DIR, "Modelagem.panel", "RevestimentoRodape.pulldown")
        with open(os.path.join(pull_dir, "bundle.yaml"), "r", encoding="utf-8") as fb:
            btxt = fb.read()
        self.assertIn("GeradorNichos", btxt)
        self.assertNotIn("&", btxt)

        btn_dir = os.path.join(pull_dir, "GeradorNichos.pushbutton")
        with open(os.path.join(btn_dir, "bundle.yaml"), "r", encoding="utf-8") as fb2:
            btxt2 = fb2.read()
        self.assertNotIn("&", btxt2)

        for ic in ("icon.png", "icon.dark.png"):
            with open(os.path.join(btn_dir, ic), "rb") as fi:
                hdr = fi.read(26)
            self.assertEqual(hdr[:8], PNG_SIG)
            self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        arquivos = (
            os.path.join(LIB_DIR, "Snippets", "_nichos_gen.py"),
            os.path.join(LIB_DIR, "Snippets", "_nichos_preview.py"),
            os.path.join(LIB_DIR, "Snippets", "_nichos_ui.py"),
            os.path.join(btn_dir, "script.py"),
        )
        for path in arquivos:
            with open(path, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), path)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), path)
            self.assertNotIn(u"Oficina Criativa", txt, path)
            self.assertIsNone(re.search(r"\bMAPA\b", txt), path)

        root = ET.fromstring(nui.XAML_NICHOS.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))


if __name__ == "__main__":
    unittest.main()

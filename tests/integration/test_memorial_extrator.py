# -*- coding: utf-8 -*-
import os
import re
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
TAB_DIR = os.path.join(ROOT_DIR, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _memorial_extrator as me
from Snippets import _presets_acabamentos as pa

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class TestMemorialExtrator(unittest.TestCase):
    def test_preserva_homonimo_e_confirma_substituicao_individual(self):
        original = me.extrair_receitas_heuristica(u"Cozinha: piso em porcelanato.")
        nova = me.extrair_receitas_heuristica(u"cozinha: piso em madeira.")
        with tempfile.TemporaryDirectory() as tmp:
            me.salvar_receitas_como_presets(original, pasta=tmp)
            salvos, erros = me.salvar_receitas_como_presets(nova, pasta=tmp)
            self.assertEqual(salvos, [])
            self.assertTrue(erros)
            self.assertEqual(pa.carregar_preset(u"Cozinha", pasta=tmp)["piso"]["tipo_nome"], u"porcelanato")
            salvos, erros = me.salvar_receitas_como_presets(
                nova, pasta=tmp, confirmar_substituicao=lambda nome: nome == u"cozinha")
            self.assertEqual((salvos, erros), ([u"cozinha"], []))
            self.assertEqual(pa.carregar_preset(u"Cozinha", pasta=tmp)["piso"]["tipo_nome"], u"madeira")

    def test_respeita_ausencia_de_acabamento_e_altura_em_cm(self):
        recs = me.extrair_receitas_heuristica(
            u"Sala: piso em porcelanato, sem forro e sem rodapé.\n"
            u"Cozinha: forro em gesso altura 240 cm.")
        self.assertEqual(recs[0]["piso"]["tipo_nome"], u"porcelanato")
        self.assertFalse(recs[0]["forro"]["ativo"])
        self.assertFalse(recs[0]["rodape"]["ativo"])
        self.assertEqual(recs[1]["forro"]["altura_m"], 2.4)
        rec = me.extrair_receitas_heuristica(u"Sala: piso em porcelanato sem rodapé, forro: não previsto.")[0]
        self.assertEqual(rec["piso"]["tipo_nome"], u"porcelanato")
        self.assertFalse(rec["rodape"]["ativo"])
        self.assertFalse(rec["forro"]["ativo"])
        rec = me.extrair_receitas_heuristica(u"Sala: sem forro existente; forro em gesso altura 240 cm.")[0]
        self.assertEqual(rec["forro"]["tipo_nome"], u"gesso")
        self.assertEqual(rec["forro"]["altura_m"], 2.4)

    def test_extrair_receitas_heuristica_e_rastreabilidade(self):
        texto = (
            u"Sala de Estar: piso em porcelanato acetinado 90x90 cm, rodapé embutido de 10 cm, "
            u"forro de gesso com tabica de 2 cm.\n"
            u"Banheiro Social: piso em porcelanato fosco 60x60 cm, revestimento cerâmico branco até 2,60 m."
        )
        recs = me.extrair_receitas_heuristica(texto)
        self.assertEqual(len(recs), 2)

        sala = recs[0]
        self.assertEqual(sala["meta"]["origem"], u"memorial")
        self.assertEqual(sala["meta"]["nome"], u"Sala de Estar")
        self.assertIn(u"porcelanato acetinado", sala["piso"]["tipo_nome"].lower())
        self.assertTrue(sala["forro"]["ativo"])
        self.assertAlmostEqual(sala["forro"]["tabica_cm"], 2.0, places=1)
        self.assertTrue(sala["rodape"]["ativo"])
        self.assertAlmostEqual(sala["rodape"]["altura_cm"], 10.0, places=1)
        self.assertIn(u"Sala de Estar:", sala["meta"]["fonte_trecho"])

        bwc = recs[1]
        self.assertTrue(bwc["revestimento"]["ativo"])
        self.assertAlmostEqual(bwc["revestimento"]["altura_m"], 2.60, places=2)

    def test_extrair_receitas_de_resultado_langextract(self):
        payload = {
            "extractions": [
                {
                    "class": "acabamento",
                    "text": u"piso em madeira laminada",
                    "attributes": {"ambiente": u"Quarto", "elemento": u"piso", "material": u"madeira laminada"},
                },
                {
                    "class": "acabamento",
                    "text": u"rodapé branco 12 cm",
                    "attributes": {"ambiente": u"Quarto", "elemento": u"rodape", "altura": u"12 cm"},
                },
            ]
        }
        recs = me.extrair_receitas_de_resultado(payload)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["piso"]["tipo_nome"], u"madeira laminada")
        self.assertAlmostEqual(recs[0]["rodape"]["altura_cm"], 12.0, places=1)
        self.assertIn(u"piso em madeira laminada", recs[0]["meta"]["fonte_trecho"])

    def test_salvar_receitas_como_presets(self):
        recs = me.extrair_receitas_heuristica(u"Cozinha: piso em porcelanato 80x80 cm, forro de gesso liso.")
        with tempfile.TemporaryDirectory() as tmp:
            salvos, erros = me.salvar_receitas_como_presets(recs, pasta=tmp)
            self.assertEqual(erros, [])
            self.assertEqual(salvos, [u"Cozinha"])
            lida = pa.carregar_preset(u"Cozinha", pasta=tmp)
            self.assertTrue(lida["piso"]["ativo"])
            self.assertEqual(lida["meta"]["origem"], u"preset")

    def test_estrutura_ribbon_xaml_bom_e_marcas(self):
        menu = os.path.join(TAB_DIR, "Documentação.panel", "Quadros.pulldown")
        with open(os.path.join(menu, "bundle.yaml"), "r", encoding="utf-8") as fb:
            btxt = fb.read()
        self.assertIn("ExtratorMemorial", btxt)
        self.assertNotIn("&", btxt)

        btn_dir = os.path.join(menu, "ExtratorMemorial.pushbutton")
        for ic in ("icon.png", "icon.dark.png"):
            with open(os.path.join(btn_dir, ic), "rb") as fi:
                hdr = fi.read(26)
            self.assertEqual(hdr[:8], PNG_SIG)
            self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        for path in (
            os.path.join(LIB_DIR, "Snippets", "_memorial_extrator.py"),
            os.path.join(btn_dir, "script.py"),
        ):
            with open(path, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), path)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), path)
            self.assertNotIn(u"Oficina Criativa", txt, path)

        root = ET.fromstring(me.XAML_MEMORIAL_EXTRATOR.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))


if __name__ == "__main__":
    unittest.main()

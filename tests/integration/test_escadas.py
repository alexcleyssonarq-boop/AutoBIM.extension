# -*- coding: utf-8 -*-
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _escadas as motor
from Snippets import _escadas_preview as preview
from Snippets import _escadas_ui as ui


class Dimensionamento(unittest.TestCase):
    def test_sugestao_e_limites(self):
        for h in (272, 280, 288, 300, 320, 342):
            plano = motor.escada(desnivel=h)
            self.assertAlmostEqual(plano["n"] * plano["espelho"], h)
            self.assertTrue(63 <= plano["passo"] <= 65)
            self.assertTrue(28 <= plano["piso"] <= 32)
            self.assertTrue(16 <= plano["espelho"] <= 18)
            self.assertEqual(bool(plano["avisos"]), h > 320)
        for e, p in ((16, 31), (18, 29), (17.5, 28), (16.5, 32)):
            self.assertFalse(motor.escada(desnivel=e * 10, n=10, piso=p)["avisos"])

    def test_ajustes_e_invalidos(self):
        self.assertTrue(motor.escada(n=12, piso=24, largura=90)["avisos"])
        for kw in (dict(n=2.5), dict(n=-1), dict(desnivel=0), dict(piso=-5),
                   dict(largura=float("nan")), dict(nariz=35), dict(esp_piso=50)):
            with self.assertRaises(ValueError):
                motor.escada(**kw)

    def test_corrimaos(self):
        for d in (3, 4.5):
            self.assertFalse(motor.guarda(diametro=d)["avisos"])
        for k in ("diametro", "folga", "inicio", "fim", "alto", "baixo"):
            self.assertTrue(motor.guarda(**{k: {"alto": 94, "baixo": 69}.get(k, 2)})["avisos"])
        self.assertTrue(motor.guarda(retangular=True)["avisos"])
        for kw in (dict(baixo=95), dict(inicio=-1), dict(topo=90), dict(travessas=2.2)):
            with self.assertRaises(ValueError):
                motor.guarda(**kw)

    def test_perfis_e_cenas(self):
        esc = motor.escada()
        self.assertEqual(len(esc["perfis"]["nariz"]["pontos"]), 5)
        for plano in (esc, motor.guarda(), motor.guarda(retangular=True, travessas=3)):
            for perfil in plano["perfis"].values():
                pts = perfil["pontos"]
                self.assertGreaterEqual(len(pts), 3)
                self.assertEqual(len(set(pts)), len(pts))
                self.assertGreater(abs(sum(x * v - y * u for (x, y), (u, v)
                                           in zip(pts, pts[1:] + pts[:1]))), 0)
            self.assertTrue(preview.imagem(plano)[0].startswith(b"\x89PNG"))
            cena = preview.cena(plano)
            self.assertGreater(len(cena["solidos_3d"]), 2)
            for obj in cena["solidos_3d"]:
                self.assertLess(max(obj["indices"]), len(obj["posicoes"]))

    def test_janelas(self):
        for modo in ("escada", "guarda"):
            raiz = ET.fromstring(ui.janela(modo))
            nomes = []
            for el in raiz.iter():
                if el.tag.split("}")[-1] in ("StackPanel", "Grid", "Border", "ScrollViewer", "WrapPanel"):
                    self.assertFalse(set(el.attrib) & {"Foreground", "FontSize", "FontFamily", "FontWeight"})
                nomes.extend(v for k, v in el.attrib.items() if k.endswith("}Name"))
            self.assertEqual(len(nomes), len(set(nomes)))
            self.assertIn("vp_3d", nomes)

    def test_corrimaos_nas_duas_faces_e_travessa_coincidente(self):
        solidos = preview.cena(motor.guarda(travessas=10))["solidos_3d"]
        apoios = [s for s in solidos if s["rgb"] == preview.AZUL]
        self.assertEqual(len(apoios), 4)
        for apoio in apoios:
            self.assertAlmostEqual(min(pt[0] for pt in apoio["posicoes"]), -0.30)

    def test_espelho_encosta_no_piso(self):
        solidos = preview.cena(motor.escada())["solidos_3d"]
        self.assertAlmostEqual(min(pt[2] for s in solidos for pt in s["posicoes"]), 0.)

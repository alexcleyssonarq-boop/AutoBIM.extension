# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _cota_ao_vivo as guia


class TestCotaAoVivo(unittest.TestCase):
    def test_planta_varredura_e_zoom(self):
        # Janela em outro monitor, 100 px/pé.
        x, y, texto = guia.medir((-900, 20, 100, 820), (0, 0, 10, 8),
                                  (2, 6), (-400, 620), False)
        self.assertEqual((x, y), (200, 200))
        self.assertEqual(texto, u"Varredura · 1,52 m")
        self.assertEqual(guia.medir((-900, 20, 100, 820), (1, 4, 6, 8),
                                     (2, 6), (-400, 620), False)[:2], (200, 400))

    def test_corte_projeta_e_desempata_na_vertical(self):
        for ponto, esperado in [((80, 60), u"Horizontal · 2,44 m"),
                                ((30, 20), u"Vertical · 2,44 m"),
                                ((50, 50), u"Vertical · 1,52 m")]:
            self.assertEqual(guia.medir((0, 0, 100, 100), (10, 10, 0, 0),
                                        (0, 0), ponto, True)[2], esperado)

    def test_segundo_clique_unico_e_limpeza_inclusive_esc(self):
        eventos = []

        class Camada(object):
            def abrir(self, *args):
                eventos.append("abrir")

            def fechar(self):
                eventos.append("fechar")

        class Documento(object):
            Selection = None

            def PickPoint(self, snap, msg):
                eventos.append("pick")
                if msg == "esc":
                    raise RuntimeError("esc")
                return 123

        doc = Documento()
        doc.Selection = doc
        self.assertEqual(guia.segundo_ponto(doc, None, None, 0, "ok", camada=Camada()), 123)
        with self.assertRaises(RuntimeError):
            guia.segundo_ponto(doc, None, None, 0, "esc", camada=Camada())
        self.assertEqual(eventos, ["abrir", "pick", "fechar"] * 2)

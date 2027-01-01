# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _correcao_memorial as correcao


class TestCorrecaoMemorial(unittest.TestCase):
    def test_preserva_alvos_ambiguos_e_compartilhados(self):
        piso = dict(existe=True, element_ids=[3], compartilhado=True)
        inspecao = dict(valido=True, existentes={"piso": piso, "revestimento": piso})
        self.assertIsNone(correcao.acao_disponivel("piso", inspecao, True))
        piso["compartilhado"] = False
        self.assertEqual(correcao.acao_disponivel("piso", inspecao, True), "substituir")
        self.assertIsNone(correcao.acao_disponivel("piso", inspecao, False))
        self.assertIsNone(correcao.acao_disponivel("revestimento", inspecao, True))
        self.assertEqual(correcao.acao_disponivel("forro", inspecao, False), "criar")

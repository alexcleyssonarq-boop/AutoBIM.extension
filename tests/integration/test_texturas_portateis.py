# -*- coding: utf-8 -*-
import os
import sys
import shutil
import tempfile
import unittest

LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lib"))
if LIB not in sys.path:
    sys.path.insert(0, LIB)

from Snippets import _texturas_portateis as texturas


class TestTexturasPortateis(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)

    def _imagem(self, subpasta, dados):
        pasta = os.path.join(self.pasta, subpasta)
        os.mkdir(pasta)
        caminho = os.path.join(pasta, u"Cor — azulejo.png")
        with open(caminho, "wb") as arquivo:
            arquivo.write(dados)
        return caminho

    def test_religa_depois_de_mover_pacote_sem_confundir_nomes_iguais(self):
        origem_a = self._imagem("a", b"cor A")
        origem_b = self._imagem("b", b"cor B")
        ausente = os.path.join(self.pasta, "ausente.png")
        pacote, faltantes = texturas.exportar([origem_a, origem_b, ausente], self.pasta)
        self.assertEqual(faltantes, [ausente])
        destino = os.path.join(self.pasta, "outro computador")
        shutil.move(pacote, destino)
        for caminho in (origem_a, origem_b):
            os.remove(caminho)
        plano = texturas.resolver_pacote(destino, [origem_a, origem_b, ausente])
        self.assertIsNone(plano[ausente])
        for caminho, esperado in ((origem_a, b"cor A"), (origem_b, b"cor B")):
            with open(plano[caminho], "rb") as arquivo:
                self.assertEqual(arquivo.read(), esperado)

    def test_ignora_copia_alterada(self):
        origem = self._imagem("a", b"original")
        pasta, _ = texturas.exportar([origem], self.pasta)
        caminho = texturas.resolver_pacote(pasta, [origem])[origem]
        with open(caminho, "wb") as arquivo:
            arquivo.write(b"mudou")
        self.assertIsNone(texturas.resolver_pacote(pasta, [origem])[origem])

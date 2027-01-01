# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))

from Snippets import _busca_comandos as busca


class TestBuscaComandos(unittest.TestCase):
    def test_busca_por_nome_descricao_e_painel_sem_acentos(self):
        comandos = [
            dict(id="a", nome=u"Exportar pranchas", caminho=u"Documentação", descricao=u"PDF e DWG"),
            dict(id="b", nome=u"Projeto Executivo", caminho=u"Documentação", descricao=u"Exportar pranchas"),
        ]
        self.assertEqual(busca.filtrar(comandos, "exportar documentacao", "todos", {}), comandos)
        self.assertEqual(busca.filtrar(comandos, "dwg", "todos", {}), [comandos[0]])
        self.assertEqual(busca.filtrar(comandos, "", "recentes", {"recentes": ["b", "sumiu", "a"]}),
                         list(reversed(comandos)))

    def test_favoritos_e_reabertura_de_comandos_persistem(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "busca.json")
            chave_acentuada = busca._chave_comando([u"Documentação.panel", u"Exportação.pushbutton"])
            chave_acentuada.encode("ascii")
            busca._atualizar(caminho, "favoritos", chave_acentuada)
            for chave in range(18):
                busca._atualizar(caminho, "recentes", str(chave))
            busca._atualizar(caminho, "recentes", "3")
            dados = busca._ler(caminho)
            self.assertEqual(dados["favoritos"], [chave_acentuada])
            self.assertEqual(len(dados["recentes"]), 15)
            self.assertEqual(dados["recentes"][:2], ["3", "17"])
            self.assertEqual(dados["recentes"].count("3"), 1)
            busca._atualizar(caminho, "favoritos", chave_acentuada, remover=True)
            self.assertEqual(busca._ler(caminho)["favoritos"], [])

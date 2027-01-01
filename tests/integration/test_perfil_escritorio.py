# -*- coding: utf-8 -*-
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _perfil_escritorio as perfil
from Snippets import _presets_acabamentos as presets
from Snippets import _receita_ambiente as receitas


class TestPerfilEscritorio(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)
        self.arquivo = os.path.join(self.pasta, "_floors_settings.json")
        self.presets = os.path.join(self.pasta, "presets")

    def gravar(self, dados):
        with open(self.arquivo, "w") as arq:
            json.dump(dados, arq)

    def ler(self):
        with open(self.arquivo) as arq:
            return json.load(arq)

    def test_exporta_e_mescla_sem_substituir_por_padrao(self):
        self.gravar({"offset": 2, "opcoes": {"a": 1}})
        pacote, avisos = perfil.exportar(self.pasta, self.presets)
        self.assertFalse(avisos)
        self.gravar({"offset": 7, "local": True})
        plano = perfil.prever(pacote, self.pasta, self.presets)
        self.assertEqual(self.ler(), {"offset": 7, "local": True})
        perfil.importar(plano)
        self.assertEqual(self.ler(), {"offset": 7, "local": True, "opcoes": {"a": 1}})
        perfil.importar(perfil.prever(pacote, self.pasta, self.presets), substituir=True)
        self.assertEqual(self.ler()["offset"], 2)

    def test_rejeita_destino_fora_da_lista_e_detecta_edicao_posterior(self):
        self.gravar({"offset": 1})
        pacote, _ = perfil.exportar(self.pasta, self.presets)
        invalido = dict(pacote, preferencias={"../outro.json": {}})
        with self.assertRaises(ValueError):
            perfil.prever(invalido, self.pasta, self.presets)
        self.gravar({"offset": 2})
        plano = perfil.prever(pacote, self.pasta, self.presets)
        self.gravar({"offset": 3})
        feitos, falhas = perfil.importar(plano, substituir=True)
        self.assertEqual(feitos, 0)
        self.assertEqual(len(falhas), 1)
        self.assertEqual(self.ler()["offset"], 3)


    def test_presets_homonimos_so_substituem_com_confirmacao(self):
        origem = os.path.join(self.pasta, "origem")
        receita = receitas.criar_receita_vazia()
        receita["piso"].update(ativo=True, tipo_nome=u"Porcelanato", offset_cm=2)
        presets.salvar_preset(u"Suíte", receita, pasta=origem)
        pacote, _ = perfil.exportar(self.pasta, origem)
        receita["piso"]["offset_cm"] = 7
        presets.salvar_preset(u"Suíte", receita, pasta=self.presets)
        plano = perfil.prever(pacote, self.pasta, self.presets)
        self.assertEqual(plano[0]["conflitos"], 1)
        self.assertEqual(perfil.importar(plano), (0, []))
        self.assertEqual(presets.carregar_preset(u"Suíte", self.presets)["piso"]["offset_cm"], 7)
        self.assertEqual(perfil.importar(plano, substituir=True), (1, []))
        self.assertEqual(presets.carregar_preset(u"Suíte", self.presets)["piso"]["offset_cm"], 2)

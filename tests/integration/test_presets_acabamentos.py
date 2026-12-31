# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest
from pathlib import Path

LIB = str(Path(__file__).resolve().parents[2] / "lib")
if LIB not in sys.path:
    sys.path.insert(0, LIB)

from Snippets import _receita_ambiente as receitas
from Snippets import _presets_acabamentos as presets


class TestPresetsAcabamentos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        self.receita = receitas.criar_receita_vazia(u"Origem")
        self.receita["piso"].update(ativo=True, tipo_nome=u"Porcelanato", offset_cm=-2.5, id=32)

    def test_reutiliza_em_outro_projeto_com_preservacao_e_tipo_ausente(self):
        presets.salvar_preset(u"Suíte / padrão", self.receita, pasta=self.pasta)
        self.assertEqual(presets.listar_presets(self.pasta), [u"Suíte / padrão"])
        rec = presets.carregar_preset(u"Suíte / padrão", self.pasta)
        self.assertEqual(self.receita["meta"]["nome"], u"Origem")
        self.assertEqual(rec["meta"]["origem"], "preset")
        self.assertNotIn("id", rec["piso"])
        self.assertEqual(rec["piso"]["offset_cm"], -2.5)
        destino = {"room_id": 99, "area_m2": 12, "existentes": {"piso": {"existe": True}}}
        plano = receitas.planejar_aplicacao_receita(rec, ["piso"], [destino])
        self.assertEqual(plano["itens"][0]["acoes"]["piso"]["acao"], "ignorar")
        destino["existentes"] = {}
        plano = receitas.planejar_aplicacao_receita(rec, ["piso"], [destino], tipos_disponiveis={"piso": []})
        self.assertEqual(plano["itens"][0]["acoes"]["piso"]["acao"], "bloqueado")

    def test_substituicao_explicita_e_sem_duplicar_nome(self):
        presets.salvar_preset(u"Suíte", self.receita, pasta=self.pasta)
        self.receita["piso"]["offset_cm"] = 3
        with self.assertRaises(presets.PresetExistente):
            presets.salvar_preset(u" SUÍTE ", self.receita, pasta=self.pasta)
        self.assertEqual(presets.carregar_preset(u"suíte", self.pasta)["piso"]["offset_cm"], -2.5)
        presets.salvar_preset(u"Suíte", self.receita, substituir=True, pasta=self.pasta)
        self.assertEqual(presets.carregar_preset(u"suíte", self.pasta)["piso"]["offset_cm"], 3)
        self.assertEqual(len(os.listdir(self.pasta)), 1)

    def test_recusa_receita_vazia_e_versao_incompativel(self):
        for receita in (receitas.criar_receita_vazia(), dict(self.receita, schema_version=999)):
            with self.assertRaises(ValueError):
                presets.salvar_preset(u"Banheiro", receita, pasta=self.pasta)
        self.assertEqual(os.listdir(self.pasta), [])

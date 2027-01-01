# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _conferencia_memorial as conferencia
from Snippets import _memorial_extrator as memorial


class TestConferenciaMemorial(unittest.TestCase):
    def test_ambiguidades_de_nome_e_numero(self):
        sala_a = {"nome": u"Suíte", "numero": "101"}
        sala_b = {"nome": u"Suíte", "numero": "102"}
        ambientes = [sala_a, sala_b]
        self.assertEqual(conferencia.candidatos(" suite ", ambientes), ambientes)
        self.assertEqual(conferencia.candidatos("102 - Suite", ambientes), [sala_b])
        self.assertEqual(conferencia.candidatos("103", ambientes), [])

    def test_compara_tipo_ou_material_sem_inventar_categoria_ausente(self):
        receita = memorial.extrair_receitas_heuristica(
            u"Banheiro: piso em porcelanato fosco, forro de gesso liso.")[0]
        atual = {"room_id": 42, "valido": True, "detectados": {
            "piso": {"tipo_nome": "Piso 01", "materiais_acabamento": ["Porcelanato Fosco"]},
            "forro": {"tipo_nome": "Forro metálico"},
            "rodape": {"tipo_nome": "Madeira"},
        }}
        itens = conferencia.comparar(receita, atual)
        self.assertEqual([i["estado"] for i in itens], [
            u"Identificação coincide", u"Divergência de identificação"])
        self.assertEqual(itens[0]["room_id"], 42)
        self.assertIn("porcelanato", itens[0]["fonte"])
        atual["valido"] = False
        self.assertEqual(conferencia.comparar(receita, atual)[0]["estado"], u"Inspeção indisponível")

    def test_distingue_falta_de_acabamento_e_cobertura_parcial(self):
        receita = memorial.extrair_receitas_heuristica(u"Banheiro: revestimento cerâmico branco.")[0]
        info = {"valido": True, "detectados": {}}
        self.assertEqual(conferencia.comparar(receita, info)[0]["estado"], u"Acabamento não detectado")
        info["detectados"]["revestimento"] = {
            "tipo_nome": receita["revestimento"]["tipo_nome"], "origem_parcial": True}
        self.assertEqual(conferencia.comparar(receita, info)[0]["estado"], u"Identificação coincide, cobertura parcial")


    def test_medidas_e_nome_provisorio_nao_geram_falsa_divergencia(self):
        receita = memorial.extrair_receitas_heuristica(
            u"Banheiro: piso em porcelanato fosco 60x60 cm, forro.")[0]
        modelo = {"valido": True, "detectados": {
            "piso": {"tipo_nome": u"Porcelanato fosco"},
            "forro": {"tipo_nome": u"Forro de gesso"},
        }}
        self.assertEqual([r["estado"] for r in conferencia.comparar(receita, modelo)], [
            u"Identificação coincide", u"Especificação sem identificação"])

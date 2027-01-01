# -*- coding: utf-8 -*-
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _autobim_check as check


class TestAutoBIMCheck(unittest.TestCase):
    def test_escopo_combina_escolhas_e_pranchas_sem_duplicatas(self):
        planta, corte, detalhe = [SimpleNamespace(Id=i) for i in (2, 3, 4)]
        vistas = [planta, corte, detalhe]
        self.assertEqual(check.escopo_vistas(vistas, [3], [2, 3, 99], False), [corte])
        self.assertEqual(check.escopo_vistas(vistas, [3], [2, 3, 99], True), [planta, corte])

    def test_parametro_vazio_ausente_e_zero_valido(self):
        self.assertEqual(check.problema_parametro([]), u"parâmetro indisponível")
        vazio = SimpleNamespace(HasValue=True, StorageType="String", AsString=lambda: "  ")
        self.assertEqual(check.problema_parametro([vazio]), u"valor em branco")
        zero = SimpleNamespace(HasValue=True, StorageType="Integer", AsInteger=lambda: 0)
        self.assertIsNone(check.problema_parametro([zero]))

    def test_auditoria_de_tags_usa_cada_vista_isoladamente(self):
        porta = SimpleNamespace(Id=42)
        vistas = [SimpleNamespace(Name="Planta"), SimpleNamespace(Name="Corte")]
        dados = {"tags": True}
        with patch.object(check, "_elementos", side_effect=lambda d, c, v: [porta] if c == "OST_Doors" else []):
            with patch.object(check, "_ids_tags", side_effect=lambda d, c, v, a: {42} if v.Name == "Planta" else set()):
                self.assertEqual(check.auditar(None, dados, vistas), [(42, "Portas", u"Possível falta de tag na vista Corte")])

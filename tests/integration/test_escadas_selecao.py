# -*- coding: utf-8 -*-
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _escadas_api as api
from Snippets import _escadas_selecao as selecao


class Guarda:
    def __init__(self, ident, falhar=False):
        self.Id = ident
        self.tipo = 10
        self.falhar = falhar

    def GetTypeId(self):
        return self.tipo

    def IsValidType(self, tipo):
        return True

    def ChangeTypeId(self, tipo):
        if self.falhar:
            raise RuntimeError("Falha na troca de tipo")
        self.tipo = tipo
        return -1


class SelecaoGuardaCorpos(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.Architecture.Railing = Guarda
        self.db.ElementId.InvalidElementId = -1
        self.doc = Mock()
        self.doc.Application = object()
        self.a, self.b, self.fora = Guarda(1), Guarda(3), Guarda(4)
        tipo = Mock()
        tipo.get_Parameter.return_value.AsString.return_value = "Tipo original"
        self.doc.GetElement.side_effect = {1: self.a, 2: object(), 3: self.b, 4: self.fora,
                                           10: tipo}.get
        status = self.db.TransactionStatus
        self.grupo = self.db.TransactionGroup.return_value
        self.grupo.Start.return_value = self.grupo.GetStatus.return_value = status.Started
        self.grupo.Assimilate.return_value = status.Committed
        self.tx = self.db.Transaction.return_value
        self.tx.Start.return_value = self.tx.GetStatus.return_value = status.Started
        self.tx.Commit.return_value = status.Committed

    def test_previa_lista_somente_instancias_compativeis(self):
        alvos, ignorados = selecao.inspecionar(self.db, self.doc, [1, 2, 3])
        self.assertEqual((alvos, ignorados), ([(1, "Tipo original"), (3, "Tipo original")], 1))
        self.db.TransactionGroup.assert_not_called()

    def aplicar(self, ids, plano=None):
        with patch.object(api, "aplicar", return_value=(SimpleNamespace(Id=20),)) as criar, \
                patch.object(selecao.presets, "aplicar_preset", return_value=SimpleNamespace(Id=20)) as importar:
            quantidade = selecao.aplicar(self.db, self.doc, object(), "Novo", plano or {}, {}, ids)
        return quantidade, criar, importar

    def test_aplica_somente_aos_guardas_previstos(self):
        n, criar, importar = self.aplicar([1, 3])
        self.assertEqual((n, self.a.tipo, self.b.tipo, self.fora.tipo), (2, 20, 20, 10))
        criar.assert_called_once()
        importar.assert_not_called()
        self.grupo.Assimilate.assert_called_once()

    def test_suporta_tipo_importado(self):
        n, criar, importar = self.aplicar([1], {"preset": "vidro"})
        self.assertEqual((n, self.a.tipo), (1, 20))
        criar.assert_not_called()
        importar.assert_called_once()

    def test_selecao_invalida_aborta_antes_de_criar_tipo(self):
        for ids in ([], [1, 2]):
            with self.assertRaises(ValueError):
                self.aplicar(ids)
        self.db.TransactionGroup.assert_not_called()

    def test_falha_reverte_troca_e_criacao_do_tipo(self):
        self.b.falhar = True
        with self.assertRaises(RuntimeError):
            self.aplicar([1, 3])
        self.tx.RollBack.assert_called_once()
        self.grupo.RollBack.assert_called_once()
        self.grupo.Assimilate.assert_not_called()

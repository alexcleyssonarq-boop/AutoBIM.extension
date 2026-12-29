# -*- coding: utf-8 -*-
import os
import copy
import sys
import tempfile
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _escadas as motor
from Snippets import _escadas_api as api
from Snippets import _escadas_perfis as perfis


class Tipo(object):
    def __init__(self, nome):
        self.Id = nome
        self.IsMonolithic = True
        self.param = Mock(IsReadOnly=False)
        self.param.Set.return_value = True

    def get_Parameter(self, chave):
        return self.param

    def Duplicate(self, nome):
        novo = Tipo(nome)
        novo.__dict__.update(self.__dict__)
        if hasattr(self, "RailStructure"):
            novo.RailStructure = copy.deepcopy(self.RailStructure)
        novo.Id = nome
        return novo


class Aplicacao(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.doc = Mock()
        self.tr = self.db.Transaction.return_value
        self.tr.Commit.return_value = self.db.TransactionStatus.Committed
        self.tr.Start.return_value = self.db.TransactionStatus.Started
        self.tr.GetStatus.return_value = self.db.TransactionStatus.Started
        self.base = Tipo("Base")
        self.base.RunType = "L"
        self.base.LandingType = "P"
        self.base.TopRailType = "T"
        self.base.PrimaryHandrailType = "A"
        self.base.SecondaryHandrailType = "B"
        self.originais = {i: Tipo(i) for i in "LPTAB"}
        self.doc.GetElement.side_effect = self.originais.get
        self.simbolos = dict(piso=1, espelho=2, nariz=3, barra=4)
        self.perfis = patch.object(perfis, "carregar", return_value=self.simbolos)
        self.perfis.start()
        self.addCleanup(self.perfis.stop)
        self.arquivos = patch.object(perfis, "gerar", return_value={})
        self.arquivos.start()
        self.addCleanup(self.arquivos.stop)

    def aplicar(self, p, editar=False):
        return api.aplicar(self.db, self.doc, self.base, "Novo", p, {"piso": 42}, editar)

    def test_duplicacao_escada(self):
        tipo, lance, patamar = self.aplicar(motor.escada())
        self.assertEqual(self.base.RunType, "L")
        self.assertEqual(tipo.RunType, lance.Id)
        self.assertEqual(tipo.LandingType, patamar.Id)
        self.assertEqual((lance.TreadProfile, lance.RiserProfile, lance.NosingProfile), (1, 2, 3))
        self.assertAlmostEqual(patamar.Thickness * 30.48, 15)
        self.assertAlmostEqual(tipo.MinRunWidth * 30.48, 120)
        lance.param.Set.assert_called_with(42)
        self.tr.Commit.assert_called_once()

    def test_edicao_sem_nariz(self):
        tipo, lance, patamar = self.aplicar(motor.escada(nariz=0), True)
        self.assertIs(tipo, self.base)
        self.assertNotEqual(tipo.RunType, "L")
        self.assertEqual(lance.NosingProfile, self.db.ElementId.InvalidElementId)

    def test_leitura_para_editar(self):
        self.base.MinRunWidth = 130 * api.CM
        self.base.MinTreadDepth = 29 * api.CM
        lance = self.originais["L"]
        lance.HasRisers = lance.HasTreads = True
        lance.RiserThickness = 2 * api.CM
        lance.TreadThickness = 4 * api.CM
        lance.NosingLength = 1 * api.CM
        self.originais["P"].Thickness = 17 * api.CM
        valores = api.dimensoes(self.doc, self.base, "escada")
        self.assertAlmostEqual(valores["largura"], 130)
        self.assertAlmostEqual(valores["esp_piso"], 4)
        self.assertAlmostEqual(valores["patamar"], 17)

    def test_corrimaos(self):
        self.base.RailStructure = Mock()
        self.base.RailStructure.GetNonContinuousRailCount.return_value = 2
        self.base.RailStructure.GetNonContinuousRail.return_value.MaterialId = 17
        self.base.param.AsInteger.return_value = 1
        for chave in ("A", "B"):
            self.originais[chave].param.AsInteger.return_value = 0
        tipo, topo, a, b = self.aplicar(motor.guarda(travessas=3))
        self.base.RailStructure.RemoveNonContinuousRail.assert_not_called()
        rs = tipo.RailStructure
        self.assertEqual(rs.AddNonContinuousRail.return_value.MaterialId, 17)
        self.assertEqual(rs.RemoveNonContinuousRail.call_args_list[0].args, (1,))
        self.assertEqual(rs.AddNonContinuousRail.call_count, 3)
        self.assertEqual(tipo.TopRailType, topo.Id)
        self.assertEqual(tipo.PrimaryHandrailType, a.Id)
        self.assertEqual(tipo.SecondaryHandrailType, b.Id)
        self.assertAlmostEqual(a.Height * 30.48, 92)
        self.assertAlmostEqual(b.Height * 30.48, 70)
        for barra in (a, b):
            self.assertEqual(barra.ProfileId, 4)
            self.assertAlmostEqual(barra.StartOrBottomExtensionLength * 30.48, 30)
            self.assertAlmostEqual(barra.EndOrTopExtensionLength * 30.48, 30)

    def test_barras_retangulares_reabrem_com_as_dimensoes(self):
        self.base.RailStructure = Mock()
        self.base.RailStructure.GetNonContinuousRailCount.return_value = 3
        self.base.TopRailHeight = 110 * api.CM
        superior = self.originais["A"]
        superior.Height = 92 * api.CM
        superior.HandClearance = 4 * api.CM
        superior.StartOrBottomExtensionLength = 30 * api.CM
        superior.EndOrTopExtensionLength = 35 * api.CM
        superior.ProfileId = 23
        self.originais[23] = Obj(Family=Obj(Name="AutoBIM_barra_abc_R_5_3"))
        self.originais["B"].Height = 70 * api.CM
        p = motor.guarda(**api.dimensoes(self.doc, self.base, "guarda"))
        self.assertTrue(p["retangular"])
        self.assertAlmostEqual(p["altura_secao"], 3)
        self.assertAlmostEqual(p["diametro"], 5)
        self.assertAlmostEqual(p["fim"], 35)
        self.assertEqual(p["travessas"], 3)

    def test_extensao_bloqueada(self):
        self.base.RailStructure = Mock()
        self.base.RailStructure.GetNonContinuousRailCount.return_value = 0
        self.originais["A"].param.AsInteger.return_value = 1
        self.originais["A"].param.IsReadOnly = True
        with self.assertRaises(ValueError):
            self.aplicar(motor.guarda())
        self.tr.RollBack.assert_called_once()

    def test_patamar_montado(self):
        self.originais["P"].IsMonolithic = False
        _, _, patamar = self.aplicar(motor.escada())
        self.assertFalse(hasattr(patamar, "Thickness"))

    def test_erro_reverte(self):
        self.originais["L"].param.IsReadOnly = True
        with self.assertRaises(ValueError):
            self.aplicar(motor.escada())
        self.tr.RollBack.assert_called_once()
        self.tr.Commit.assert_not_called()

    def test_nome_repetido(self):
        self.base.Duplicate = Mock(side_effect=ValueError("repetido"))
        with self.assertRaises(ValueError):
            self.aplicar(motor.escada())
        self.tr.RollBack.assert_called_once()

    def test_commit_cancelado(self):
        self.tr.Commit.return_value = self.db.TransactionStatus.RolledBack
        with self.assertRaises(ValueError):
            self.aplicar(motor.escada())

    def test_commit_interrompido(self):
        self.tr.Commit.side_effect = RuntimeError("commit")
        self.tr.GetStatus.return_value = self.db.TransactionStatus.Started
        with self.assertRaises(RuntimeError):
            self.aplicar(motor.escada())
        self.tr.RollBack.assert_called_once()


class Perfis(unittest.TestCase):
    def test_contornos_fechados_e_unidades(self):
        db = Mock()
        db.FilteredElementCollector.return_value.OfClass.return_value = [Obj(IsTemplate=False)]
        db.XYZ.side_effect = lambda x, y, z: Obj(x=x, y=y, DistanceTo=lambda p: 1.)
        p = motor.escada(piso=30)
        for chave, perfil in p["perfis"].items():
            db.Line.CreateBound.reset_mock()
            setattr(db.ProfileFamilyUsage, perfil["uso"], 1)
            perfis._desenhar(db, Mock(), perfil, 0.0026)
            linhas = db.Line.CreateBound.call_args_list
            self.assertEqual(len(linhas), 5 if chave == "nariz" else 4)
            self.assertIs(linhas[0].args[0], linhas[-1].args[1])
            if chave == "piso":
                self.assertAlmostEqual(linhas[0].args[1].x, 30. / 30.48)

    def test_geracao_e_reuso(self):
        with tempfile.TemporaryDirectory() as pasta:
            template = os.path.join(pasta, u"Perfil métrico.rft")
            open(template, "wb").close()
            app = Mock(VersionNumber="2026", FamilyTemplatePath=pasta, ShortCurveTolerance=0.0026)
            db = Mock()
            db.Transaction.return_value.Start.return_value = db.TransactionStatus.Started
            db.Transaction.return_value.Commit.return_value = db.TransactionStatus.Committed
            db.FilteredElementCollector.return_value.OfClass.return_value = [Obj(IsTemplate=False)]
            db.ProfileFamilyUsage.Railing = 4
            fam = app.NewFamilyDocument.return_value
            fam.SaveAs.side_effect = lambda path: open(path, "wb").close()
            plano = motor.guarda()
            caminhos = perfis.gerar(db, app, plano, pasta)
            self.assertTrue(os.path.isfile(caminhos["barra"]))
            self.assertIn("2026", caminhos["barra"])
            self.assertEqual(db.Arc.Create.call_count, 2)
            fam.Close.assert_called_once_with(False)
            self.assertEqual(perfis.gerar(db, app, plano, pasta), caminhos)
            app.NewFamilyDocument.assert_called_once()

    def test_perfil_invalido(self):
        db, doc = Mock(), Mock()
        db.ElementId.return_value = 8
        fam = Obj(Name="barra", FamilyCategory=Obj(Id=8), GetFamilySymbolIds=lambda: [3])
        db.FilteredElementCollector.return_value.OfClass.return_value = [fam]
        db.FamilyUtils.GetProfileSymbols.return_value = []
        with self.assertRaises(ValueError):
            perfis.carregar(db, doc, motor.guarda(), {"barra": "barra.rfa"})
        db.FamilyUtils.GetProfileSymbols.assert_called_once()
        doc.LoadFamily.assert_not_called()

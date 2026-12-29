# -*- coding: utf-8 -*-
import os
import sys
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as Obj

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _escadas as motor, _escadas_preview as preview
from Snippets import _escadas_modelar as modelo, _escadas_presets as presets


class Escadas(unittest.TestCase):
    def test_limites_e_blondel(self):
        cm = modelo.CM
        tipo = Obj(MaxRiserHeight=18 * cm, MinTreadDepth=32 * cm, MinRunWidth=100 * cm)
        p = modelo.dimensionar(dict(desnivel=288), tipo)
        self.assertEqual((p["n"], p["passo"], p["avisos"]), (18, 64, []))
        manual = modelo.dimensionar(dict(desnivel=288, n=17, piso=33), tipo)
        self.assertEqual(manual["n"], 17)
        self.assertIn(u"e ≤ 18,00  ·  p ≥ 32,00", preview.resumo(manual))
        self.assertIn(u"Piso 33,00", preview.resumo(manual))
        with self.assertRaises(ValueError):
            modelo.dimensionar(dict(desnivel=288, piso=31), tipo)

    def test_conversao_de_niveis(self):
        cm = modelo.CM
        tipo = Obj(MaxRiserHeight=18 * cm, MinTreadDepth=32 * cm, MinRunWidth=100 * cm)
        for h in ((888 * cm - 600 * cm) / cm, 287.99999999999994):
            p = modelo.dimensionar(dict(desnivel=h), tipo)
            self.assertEqual((p["n"], p["avisos"]), (18, []))

    def test_lances(self):
        for forma in ("Reta", "L", "U"):
            p = modelo.planejar(motor.escada(desnivel=289, n=17, piso=30), forma, 1)
            self.assertEqual(sum(x[2] for x in p["lances"]), 17)
            self.assertEqual(len(p["lances"]), 1 if forma == "Reta" else 2)
            self.assertEqual(p["lances"][0][1], (480 if forma == "Reta" else 240, 0))
            self.assertTrue(preview.imagem(p)[0])
            self.assertGreater(len(preview.cena(p)["solidos_3d"]), 5)

    def test_dimensoes_totais_em_planta(self):
        dados = motor.escada(desnivel=289, n=17, piso=30, largura=120)
        for forma, total, patamar, vao in (
                ("Reta", u"480 × 120", None, None),
                ("L", u"360 × 330", u"120 × 120", None),
                ("U", u"360 × 250", u"120 × 250", "10")):
            for giro in (-1, 1):
                with self.subTest(forma=forma, giro=giro):
                    plano = modelo.planejar(dados, forma, giro)
                    _, legenda = preview.imagem(plano)
                    self.assertIn(u"Total em planta  {} cm".format(total), legenda)
                    if patamar:
                        self.assertIn(u"Patamar  {} cm".format(patamar), legenda)
                    else:
                        self.assertNotIn(u"Patamar", legenda)
                    if vao:
                        self.assertIn(u"Vão entre lances  {} cm".format(vao), legenda)
                    else:
                        self.assertNotIn(u"Vão entre lances", legenda)

    def test_dimensoes_refletem_piso_e_largura_editados(self):
        plano = modelo.planejar(motor.escada(desnivel=306, n=18, piso=29.25, largura=131.5), "U", -1)
        self.assertIn(u"Total em planta  365,5 × 273 cm", preview.resumo(plano))
        self.assertIn(u"Patamar  131,5 × 273 cm", preview.resumo(plano))
        self.assertNotIn(u"Total em planta", preview.resumo(motor.escada()))

    def test_giro(self):
        for sinal in (1, -1):
            p = motor.escada(desnivel=300, n=18, piso=30)
            self.assertEqual(modelo.planejar(p, "L", sinal)["lances"][1][:2],
                             ((300, 60 * sinal), (300, 300 * sinal)))
            self.assertEqual(modelo.planejar(p, "U", sinal)["lances"][1][:2],
                             ((240, 130 * sinal), (0, 130 * sinal)))

    def test_invalido(self):
        with self.assertRaises(ValueError):
            modelo.planejar(motor.escada(n=3, desnivel=51), "L", 1)
        with self.assertRaises(ValueError):
            modelo.eixo((2, 1), (2, 1))

    def test_rollback(self):
        db, doc = Mock(), Mock()
        db.Transaction.return_value.Start.return_value = db.TransactionStatus.Started
        db.Transaction.return_value.GetStatus.return_value = db.TransactionStatus.Started
        doc.GetElement.side_effect = RuntimeError("falha")
        with self.assertRaises(RuntimeError):
            modelo.criar(db, doc, Mock(), Obj(Id=1), Obj(Id=2),
                         modelo.planejar(motor.escada(), "L", 1), (0, 0), (1, 0))
        db.Transaction.return_value.RollBack.assert_called_once()
        db.StairsEditScope.return_value.Cancel.assert_called_once()


class Presets(unittest.TestCase):
    def test_catalogo(self):
        for chave in ("metal", "vidro"):
            p = presets.configurar(motor.guarda(), chave)
            self.assertGreater(len(preview.cena(p)["solidos_3d"]), 5)
            self.assertNotEqual(preview.imagem(p)[0], preview.imagem(motor.guarda())[0])
        with self.assertRaises(ValueError):
            presets.configurar(motor.guarda(), "inexistente")

    def test_conflitos(self):
        db = Mock()
        self.assertEqual(presets.duplicados(db, ["base"]), db.DuplicateTypeAction.Abort)
        self.assertEqual(presets.duplicados(db, []), db.DuplicateTypeAction.UseDestinationTypes)

    def test_nomes_reservados(self):
        nome = presets.CATALOGO["metal"]
        for nomes, final in (([nome.lower()], "Novo"), (["Novo"], "novo"), ([], nome)):
            with self.assertRaises(ValueError):
                presets.validar_nomes(nomes, "metal", final)

    def test_modulos(self):
        for chave, passo in (("metal", 27.5), ("vidro", 80)):
            plano = presets.configurar(motor.guarda(), chave)
            solidos = preview.cena(plano)["solidos_3d"]
            pilares = [s for s in solidos if min(z for _, _, z in s["posicoes"]) == 0
                       and s.get("alpha", 255) == 255]
            xs = sorted(min(x for x, _, _ in s["posicoes"]) for s in pilares)
            self.assertGreaterEqual(len(xs), 3)
            self.assertAlmostEqual((xs[1] - xs[0]) * 100, passo)
            if chave == "vidro":
                paineis = [s for s in solidos if s.get("alpha") == 115]
                self.assertEqual(len(paineis), 2)
                xs, ys, zs = zip(*paineis[0]["posicoes"])
                self.assertAlmostEqual(max(xs) - min(xs), 0.8)
                self.assertAlmostEqual(max(ys) - min(ys), 0.005)
                self.assertAlmostEqual(min(zs), 0.1)
                self.assertAlmostEqual(max(zs), 0.96)

    def test_cancelamentos(self):
        for etapa in ("Start", "Commit", "Assimilate"):
            db, doc, origem, aplicar = Mock(), Mock(), Mock(), Mock()
            status = db.TransactionStatus
            grupo = db.TransactionGroup.return_value
            tx = db.Transaction.return_value
            grupo.Start.return_value = status.Started
            grupo.GetStatus.return_value = status.Started
            tx.Start.return_value = status.Started
            tx.Commit.return_value = status.Committed
            grupo.Assimilate.return_value = status.Committed
            getattr(tx if etapa == "Commit" else grupo, etapa).return_value = status.RolledBack
            with patch.object(presets, "abrir", return_value=origem), patch.object(presets, "importar"):
                with self.assertRaises(ValueError):
                    presets.aplicar_preset(db, doc, "Novo", dict(preset="metal"), {}, aplicar)
            origem.Close.assert_called_once_with(False)
            if etapa != "Assimilate":
                aplicar.assert_not_called()
            if etapa == "Commit":
                grupo.RollBack.assert_called_once()

    def test_selecao(self):
        nome = presets.CATALOGO["metal"]
        origem = Obj(Name=nome)
        self.assertIs(presets.selecionar([origem], "metal", lambda t: t.Name), origem)
        for itens in ([], [origem, origem]):
            with self.assertRaises(ValueError):
                presets.selecionar(itens, "metal", lambda t: t.Name)

    def test_copia_incompativel(self):
        db = Mock()
        db.IDuplicateTypeNamesHandler = object
        opcoes = db.CopyPasteOptions.return_value

        def conflito(*args):
            handler = opcoes.SetDuplicateTypeNamesHandler.call_args[0][0]
            acao = handler.OnDuplicateTypeNamesFound(Obj(GetTypeIds=lambda: [42]))
            self.assertEqual(acao, db.DuplicateTypeAction.Abort)
            raise RuntimeError("cancelado")

        db.ElementTransformUtils.CopyElements.side_effect = conflito
        with self.assertRaisesRegex(ValueError, "mesmo nome"):
            presets.copiar(db, Mock(), Mock(), [1])
        opcoes.Dispose.assert_called_once()

    def test_copia(self):
        db, origem, destino = Mock(), Mock(), Mock()
        db.IDuplicateTypeNamesHandler = object
        db.ElementTransformUtils.CopyElements.return_value = [4, 5]
        self.assertEqual(presets.copiar(db, origem, destino, [1]), [4, 5])
        db.CopyPasteOptions.return_value.SetDuplicateTypeNamesHandler.assert_called_once()
        db.ElementTransformUtils.CopyElements.assert_called_once_with(
            origem, [1], destino, db.Transform.Identity, db.CopyPasteOptions.return_value)

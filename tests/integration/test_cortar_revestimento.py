# -*- coding: utf-8 -*-
import os
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
TAB_DIR = os.path.join(ROOT_DIR, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _cortar_revestimento as cr

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class FakeStatus(object):
    Started = "started"
    Committed = "committed"
    RolledBack = "rolled back"


class FakeTx(object):
    def __init__(self, doc, nome=None):
        self.doc = doc
        self.started = False

    def GetFailureHandlingOptions(self):
        return self

    def SetFailuresPreprocessor(self, pp):
        pass

    def Start(self):
        self.started = True
        self.doc.eventos.append("tx_start")
        return FakeStatus.Started

    def Commit(self):
        self.started = False
        self.doc.eventos.append("tx_commit")
        return FakeStatus.Committed

    def RollBack(self):
        self.started = False
        self.doc.eventos.append("tx_rollback")

    def HasStarted(self):
        return self.started


class FakeSubTx(FakeTx):
    def Start(self):
        self.started = True
        self.doc.eventos.append("sub_start")
        return FakeStatus.Started

    def GetStatus(self):
        return FakeStatus.Started if self.started else FakeStatus.RolledBack

    def Commit(self):
        self.started = False
        self.doc.eventos.append("sub_commit")
        return FakeStatus.Committed

    def RollBack(self):
        self.doc.eventos.append("sub_rollback")


class FakeDoc(object):
    def __init__(self):
        self.eventos = []


class TestCortarRevestimento(unittest.TestCase):
    def test_previa_usa_o_recorte_mesmo_quando_a_caixa_alcanca_outro_trecho(self):
        class FamiliaVazia(object):
            Id = 99

            def get_BoundingBox(self, _):
                return SimpleNamespace(Min=SimpleNamespace(X=3, Y=-0.2, Z=2),
                                       Max=SimpleNamespace(X=9, Y=0.2, Z=7))

        class Solido(object):
            Faces = [Mock(**{"Triangulate.return_value.Vertices": [
                SimpleNamespace(X=3, Y=0.2, Z=2), SimpleNamespace(X=5, Y=0.2, Z=2),
                SimpleNamespace(X=5, Y=0.2, Z=4), SimpleNamespace(X=3, Y=0.2, Z=4),
            ]})]

        nicho = FamiliaVazia()
        host = Mock(**{"get_Geometry.return_value": [Solido()], "GetGeneratingElementIds.return_value": [99]})
        parede = {"el": host, "id": 1, "nome": "h", "inserts": [], "p0": (0, 0),
                  "p1": (10, 0), "width_ft": 0.5, "width_m": 0.15, "room_bounding": True,
                  "z_min": 0, "z_max": 9}
        acabamento = dict(parede, el="fin", id=2, nome="f", width_ft=0.05, width_m=0.015)
        doc = Mock()
        doc.GetElement.return_value = nicho
        cortes = Mock(spec=["GetCuttingVoidInstances", "CanBeCutWithVoid", "IsVoidInstanceCuttingElement", "InstanceVoidCutExists"])
        cortes.GetCuttingVoidInstances.return_value = [99]
        cortes.CanBeCutWithVoid.return_value = True
        cortes.IsVoidInstanceCuttingElement.return_value = True
        cortes.InstanceVoidCutExists.return_value = False
        with patch.multiple(cr, InstanceVoidCutUtils=cortes, FamilyInstance=FamiliaVazia,
                            Solid=Solido, Options=Mock()):
            with patch.object(cr, "_coletar_info_parede", side_effect=[parede, acabamento]):
                pares, elementos = cr.inspecionar_pares_revit(doc, [host, "fin"])
                plano = cr.planejar_cortes_revestimento(pares)
            self.assertEqual(plano["itens"][0]["vazios_pendentes"], [99])
            self.assertIs(elementos[99], nicho)

            for trecho in (dict(acabamento, p0=(6, 0)), dict(acabamento, z_min=5)):
                with patch.object(cr, "_coletar_info_parede", side_effect=[parede, trecho]):
                    pares, _ = cr.inspecionar_pares_revit(doc, [host, "fin"])
                self.assertEqual(pares[0]["vazios_pendentes"], [])
                self.assertEqual(cr.planejar_cortes_revestimento(pares)["itens"], [])
                plano = cr.planejar_cortes_revestimento(pares, {"somente_com_aberturas": False})
                self.assertEqual(plano["itens"][0]["acoes"], [cr.ACAO_UNIR])

    def test_eh_parede_acabamento(self):
        self.assertTrue(cr.eh_parede_acabamento(0.02, True, max_esp_m=0.06))
        self.assertTrue(cr.eh_parede_acabamento(0.15, False, max_esp_m=0.06))
        self.assertFalse(cr.eh_parede_acabamento(0.15, True, max_esp_m=0.06))

    def test_avaliar_par_paredes_sobrepostas(self):
        host = {"p0": (0.0, 0.0), "p1": (10.0, 0.0), "width_ft": 0.50, "z_min": 0.0, "z_max": 9.0}
        fin_ok = {"p0": (0.5, 0.30), "p1": (9.5, 0.30), "width_ft": 0.05, "z_min": 0.0, "z_max": 8.0}
        res = cr.avaliar_par_paredes_sobrepostas(host, fin_ok, tol_dist_ft=0.10)
        self.assertIsNotNone(res)
        self.assertAlmostEqual(res["overlap_ft"], 9.0, places=3)

        # Muito afastada
        fin_longe = dict(fin_ok, p0=(0.5, 2.0), p1=(9.5, 2.0))
        self.assertIsNone(cr.avaliar_par_paredes_sobrepostas(host, fin_longe, tol_dist_ft=0.10))

        # Perpendicular
        fin_perp = dict(fin_ok, p0=(0.5, 0.0), p1=(0.5, 5.0))
        self.assertIsNone(cr.avaliar_par_paredes_sobrepostas(host, fin_perp, tol_dist_ft=0.10))

        # Sem sobreposição em Z
        fin_alto = dict(fin_ok, z_min=10.0, z_max=15.0)
        self.assertIsNone(cr.avaliar_par_paredes_sobrepostas(host, fin_alto, tol_dist_ft=0.10))

    def test_planejar_cortes_e_filtros(self):
        pares = [
            {
                "host_id": 1, "host_nome": u"Alvenaria", "finish_id": 2, "finish_nome": u"Revestimento",
                "qtd_aberturas": 2, "ja_unido": False, "ordem_invertida": False, "vazios_pendentes": [],
            },
            {
                "host_id": 3, "host_nome": u"Alvenaria", "finish_id": 4, "finish_nome": u"Gesso",
                "qtd_aberturas": 1, "ja_unido": True, "ordem_invertida": True, "vazios_pendentes": [99],
            },
            {
                "host_id": 5, "host_nome": u"Alvenaria", "finish_id": 6, "finish_nome": u"Cerâmica",
                "qtd_aberturas": 0, "ja_unido": False, "ordem_invertida": False, "vazios_pendentes": [],
            },
            {
                "host_id": 7, "host_nome": u"Alvenaria", "finish_id": 8, "finish_nome": u"Porcelanato",
                "qtd_aberturas": 1, "ja_unido": True, "ordem_invertida": False, "vazios_pendentes": [],
            },
        ]
        plano = cr.planejar_cortes_revestimento(pares, {"somente_com_aberturas": True})
        self.assertEqual(len(plano["itens"]), 3)
        self.assertEqual(plano["resumo"][cr.ACAO_UNIR], 1)
        self.assertEqual(plano["resumo"][cr.ACAO_INVERTER], 1)
        self.assertEqual(plano["resumo"][cr.ACAO_CORTAR_VAZIO], 1)
        self.assertEqual(plano["resumo"][cr.ACAO_OK], 1)

        plano_todos = cr.planejar_cortes_revestimento(pares, {"somente_com_aberturas": False})
        self.assertEqual(len(plano_todos["itens"]), 4)
        self.assertEqual(plano_todos["resumo"][cr.ACAO_UNIR], 2)

    def test_aplicar_plano_cortes_com_rollback_isolado(self):
        doc = FakeDoc()
        pares = [
            {
                "host_id": 1, "host_nome": u"P1", "finish_id": 2, "finish_nome": u"R1",
                "qtd_aberturas": 1, "ja_unido": False, "ordem_invertida": False, "vazios_pendentes": [],
            },
            {
                "host_id": 3, "host_nome": u"P2", "finish_id": 4, "finish_nome": u"R2",
                "qtd_aberturas": 1, "ja_unido": True, "ordem_invertida": True, "vazios_pendentes": [50],
            },
        ]
        plano = cr.planejar_cortes_revestimento(pares)

        def _inv(d, h, f):
            raise RuntimeError(u"Erro simulado ao inverter ordem")

        with patch.object(cr, "Transaction", FakeTx), patch.object(cr, "SubTransaction", FakeSubTx), \
                patch.object(cr, "TransactionStatus", FakeStatus):
            res = cr.aplicar_plano_cortes(
                doc,
                plano,
                {1: "h1", 2: "f1", 3: "h2", 4: "f2", 50: "v50"},
                executores={
                    "unir": lambda d, h, f: None,
                    "inverter": _inv,
                    "cortar_vazio": lambda d, f, v: None,
                },
            )
        self.assertEqual(res["unidos"], 1)
        self.assertEqual(res["invertidos"], 0)
        self.assertEqual(res["vazios_cortados"], 0)
        self.assertEqual(len(res["erros"]), 1)
        self.assertIn("sub_commit", doc.eventos)
        self.assertIn("sub_rollback", doc.eventos)
        self.assertEqual(doc.eventos[-1], "tx_commit")

    def test_estrutura_ribbon_xaml_bom_e_marcas(self):
        pulldown = os.path.join(TAB_DIR, "Modelagem.panel", "RevestimentoRodape.pulldown")
        with open(os.path.join(pulldown, "bundle.yaml"), "r", encoding="utf-8") as fb:
            btxt = fb.read()
        self.assertIn("CortarRevestimento", btxt)
        self.assertNotIn("&", btxt)

        btn_dir = os.path.join(pulldown, "CortarRevestimento.pushbutton")
        for ic in ("icon.png", "icon.dark.png"):
            with open(os.path.join(btn_dir, ic), "rb") as fi:
                hdr = fi.read(26)
            self.assertEqual(hdr[:8], PNG_SIG)
            self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        for path in (
            os.path.join(LIB_DIR, "Snippets", "_cortar_revestimento.py"),
            os.path.join(btn_dir, "script.py"),
        ):
            with open(path, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), path)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), path)
            self.assertNotIn(u"Oficina Criativa", txt, path)

        root = ET.fromstring(cr.XAML_CORTAR_REVESTIMENTO.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))


if __name__ == "__main__":
    unittest.main()

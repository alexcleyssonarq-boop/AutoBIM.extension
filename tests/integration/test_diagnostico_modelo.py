# -*- coding: utf-8 -*-
import os
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
TAB_DIR = os.path.join(ROOT_DIR, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _diagnostico_modelo as dm

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class FakeStatus(object):
    Started = "started"
    Committed = "committed"
    RolledBack = "rolled back"


class FakeTx(object):
    def __init__(self, doc, nome=None):
        self.doc = doc
        self.started = False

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


class TestDiagnosticoModelo(unittest.TestCase):
    def setUp(self):
        status = patch.object(dm, "TransactionStatus", FakeStatus)
        status.start()
        self.addCleanup(status.stop)

    def test_limpeza_bloqueia_dependente_fora_da_previa(self):
        doc = FakeDoc()
        with patch.object(dm, "Transaction", FakeTx), patch.object(dm, "SubTransaction", FakeSubTx):
            res = dm.executar_limpeza_lote(doc, [10], executores={"deletar": lambda d, eid: [eid, 99]})
        self.assertEqual(res["removidos"], 0)
        self.assertIn("99", res["erros"][0])
        self.assertIn("sub_rollback", doc.eventos)

    def test_planejar_limpeza_inclui_dependentes_no_conjunto_aprovado(self):
        # Excluir uma vista apaga os dependentes dela junto: eles entram na
        # previa de forma explicita, fora dos alvos primarios.
        achados = [{
            "id": 4, "categoria": dm.CAT_VISTAS_SOLTAS, "nome": u"Vista solta",
            "eh_vista_ativa": False,
            "dependentes": [
                {"id": 41, "nome": u"Cota", "categoria": u"Cotas"},
                {"id": 42, "nome": u"Texto", "categoria": u"Notas de texto"},
            ],
        }]
        plano = dm.planejar_limpeza(achados, dm.CATEGORIAS)
        self.assertEqual(plano["ids"], [4])
        self.assertEqual(plano["ids_aprovados"], [4, 41, 42])
        self.assertEqual(plano["total_dependentes"], 2)
        self.assertEqual(plano["dependentes"][0]["pai_id"], 4)
        self.assertEqual(plano["dependentes"][0]["papel"], "dependente")
        self.assertEqual(plano["bloqueados"], 0)

    def test_planejar_limpeza_bloqueia_cascata_na_vista_ativa(self):
        achados = [
            {"id": 9, "categoria": dm.CAT_VISTAS_SOLTAS, "nome": u"Ativa",
             "eh_vista_ativa": True, "dependentes": []},
            {"id": 4, "categoria": dm.CAT_VISTAS_SOLTAS, "nome": u"Pai da ativa",
             "eh_vista_ativa": False,
             "dependentes": [{"id": 9, "nome": u"Ativa", "categoria": u"Vistas"}]},
        ]
        plano = dm.planejar_limpeza(achados, dm.CATEGORIAS)
        self.assertEqual(plano["ids"], [])
        self.assertEqual(plano["bloqueados"], 2)

    def test_executar_limpeza_aceita_dependentes_aprovados(self):
        doc = FakeDoc()
        with patch.object(dm, "Transaction", FakeTx), patch.object(dm, "SubTransaction", FakeSubTx):
            res = dm.executar_limpeza_lote(
                doc, [4], ids_aprovados=[4, 41, 42],
                executores={"deletar": lambda d, eid: [eid, 41, 42]})
        self.assertEqual(res["erros"], [])
        self.assertEqual(res["removidos"], 3)
        self.assertEqual(res["ids_removidos"], [4, 41, 42])
        self.assertIn("sub_commit", doc.eventos)

    def test_executar_limpeza_reverte_id_extra_fora_do_aprovado(self):
        # Mesmo com dependentes aprovados, ID fora do conjunto reverte o item.
        doc = FakeDoc()
        with patch.object(dm, "Transaction", FakeTx), patch.object(dm, "SubTransaction", FakeSubTx):
            res = dm.executar_limpeza_lote(
                doc, [4], ids_aprovados=[4, 41],
                executores={"deletar": lambda d, eid: [eid, 41, 99]})
        self.assertEqual(res["removidos"], 0)
        self.assertEqual(res["ids_removidos"], [])
        self.assertIn("99", res["erros"][0])
        self.assertIn("sub_rollback", doc.eventos)

    def test_limpeza_so_executa_apos_confirmacao(self):
        janela = dm.DiagnosticoModeloWindow.__new__(dm.DiagnosticoModeloWindow)
        janela._plano_atual = {"ids": [10]}
        with patch.object(dm, "executar_limpeza_lote") as limpar:
            with patch.object(dm, "forms", None):
                janela._on_limpar(None, None)
            with patch.object(dm, "forms") as forms:
                forms.alert.return_value = False
                janela._on_limpar(None, None)
            limpar.assert_not_called()

    def test_resumir_e_planejar_limpeza_com_protecoes(self):
        achados = [
            {"id": 1, "categoria": dm.CAT_CAD_IMP, "nome": u"planta.dwg", "eh_vista_ativa": False},
            {"id": 2, "categoria": dm.CAT_CAD_LINK, "nome": u"base.dwg", "eh_vista_ativa": False},
            {"id": 3, "categoria": dm.CAT_ROOMS_VAZIOS, "nome": u"Room 1", "eh_vista_ativa": False},
            {"id": 4, "categoria": dm.CAT_VISTAS_SOLTAS, "nome": u"Vista Ativa", "eh_vista_ativa": True},
        ]
        res = dm.resumir_diagnostico(achados)
        self.assertEqual(res["total"], 4)
        self.assertEqual(res["por_categoria"][dm.CAT_CAD_IMP], 1)
        self.assertLess(res["indice_saude"], 100)

        # Por padrão bloqueia CAD vinculado e vista ativa
        plano = dm.planejar_limpeza(achados, dm.CATEGORIAS, incluir_vinculos=False)
        self.assertEqual(plano["ids"], [1, 3])
        self.assertEqual(plano["bloqueados"], 2)

        # Com incluir_vinculos=True inclui ID 2, mas continua bloqueando vista ativa
        plano2 = dm.planejar_limpeza(achados, dm.CATEGORIAS, incluir_vinculos=True)
        self.assertEqual(plano2["ids"], [1, 2, 3])
        self.assertEqual(plano2["bloqueados"], 1)

    def test_executar_limpeza_lote_rollback_isolado(self):
        doc = FakeDoc()
        removidos = []

        def _del(d, eid):
            if eid == 20:
                raise RuntimeError(u"Elemento travado")
            removidos.append(eid)
            return [eid]

        with patch.object(dm, "Transaction", FakeTx), patch.object(dm, "SubTransaction", FakeSubTx):
            res = dm.executar_limpeza_lote(doc, [10, 20, 30], executores={"deletar": _del})

        self.assertEqual(res["removidos"], 2)
        self.assertEqual(removidos, [10, 30])
        self.assertEqual(len(res["erros"]), 1)
        self.assertIn("sub_rollback", doc.eventos)
        self.assertEqual(doc.eventos[-1], "tx_commit")

    def test_filtro_vistas_sistema_fora_prancha(self):
        for vt in (
            u"ProjectBrowser",
            u"SystemBrowser",
            u"Internal",
            u"Undefined",
            u"PanelSchedule",
            u"",
        ):
            self.assertFalse(dm._eh_vista_auditavel_fora_prancha(vt), vt)
        for vt in (
            u"FloorPlan",
            u"CeilingPlan",
            u"Section",
            u"Elevation",
            u"ThreeD",
            u"DraftingView",
            u"Legend",
        ):
            self.assertTrue(dm._eh_vista_auditavel_fora_prancha(vt), vt)

    def test_rankear_familias_pesadas_por_peso_estimado(self):
        familias = [
            {"id": 1, "nome": u"Leve repetida", "categoria": u"Mobiliário",
             "instancias": 100, "tipos": 2, "faces_amostradas": 10,
             "geometria_amostrada": True},
            {"id": 2, "nome": u"Pesada sem uso", "categoria": u"Equipamentos",
             "instancias": 0, "tipos": 1, "faces_amostradas": 2000,
             "aninhadas": 2, "geometria_amostrada": True},
            {"id": 3, "nome": u"Média", "categoria": u"Portas",
             "instancias": 10, "tipos": 25, "faces_amostradas": 50,
             "geometria_amostrada": False},
            "lixo",
        ]
        ranking = dm.rankear_familias_pesadas(familias, limite=2)
        self.assertEqual([f["id"] for f in ranking], [2, 1])
        self.assertEqual(ranking[0]["posicao"], 1)
        # 2000 faces x max(1, 0 inst.) + 1 tipo x 10 + 2 aninhadas x 50
        self.assertEqual(ranking[0]["peso_estimado"], 2110)
        self.assertIn(u"sem instâncias colocadas", ranking[0]["sinalizacoes"])
        self.assertIn(u"geometria muito detalhada", ranking[0]["sinalizacoes"])
        self.assertIn(u"muitas instâncias", ranking[1]["sinalizacoes"])
        completo = dm.rankear_familias_pesadas(familias)
        self.assertIn(u"geometria não amostrada", completo[2]["sinalizacoes"])
        self.assertIn(u"muitos tipos", completo[2]["sinalizacoes"])

    def test_agrupar_avisos_repetidos(self):
        avisos = [
            {"descricao": u"Elementos sobrepostos", "definicao_id": "guid-1",
             "severidade": "Warning", "elementos": [10, 11]},
            {"descricao": u"Elementos sobrepostos", "definicao_id": "guid-1",
             "severidade": "Warning", "elementos": [11, 12],
             "elementos_adicionais": [99]},
            {"descricao": u"Ambiente não fechado", "elementos": [20]},
            {"descricao": u"ambiente não fechado", "elementos": [21]},
            "lixo",
        ]
        res = dm.agrupar_avisos_repetidos(avisos)
        self.assertEqual(res["total"], 4)
        self.assertEqual(res["total_grupos"], 2)
        self.assertEqual(res["total_elementos"], 6)
        primeiro = res["grupos"][0]
        self.assertEqual(primeiro["ocorrencias"], 2)
        self.assertTrue(primeiro["repetido"])
        self.assertEqual(primeiro["total_elementos"], 4)
        self.assertEqual(primeiro["elementos_exemplo"], [10, 11, 12, 99])
        # Sem definicao_id, agrupa pela descricao normalizada.
        self.assertEqual(res["grupos"][1]["ocorrencias"], 2)
        vazio = dm.agrupar_avisos_repetidos([])
        self.assertEqual(vazio["total"], 0)
        self.assertEqual(vazio["grupos"], [])

    def test_coletar_avisos_repetidos_com_fake_doc(self):
        class FakeGuid(object):
            Guid = "guid-x"

        class FakeMsg(object):
            Severity = "Warning"

            def GetDescriptionText(self):
                return u"Paredes sobrepostas"

            def GetFailureDefinitionId(self):
                return FakeGuid()

            def GetFailingElements(self):
                return [5, 6]

            def GetAdditionalElements(self):
                return []

        class FakeDocAvisos(object):
            def GetWarnings(self):
                return [FakeMsg(), FakeMsg()]

        res = dm.coletar_avisos_repetidos(FakeDocAvisos())
        self.assertEqual(res["total"], 2)
        self.assertEqual(res["grupos"][0]["ocorrencias"], 2)
        self.assertEqual(res["grupos"][0]["definicao_id"], "guid-x")
        self.assertEqual(dm.coletar_avisos_repetidos(None)["total"], 0)

    def test_contar_geometria_com_teto_e_instancia(self):
        class FakeFaces(object):
            Size = 7

        class FakeSolido(object):
            Faces = FakeFaces()

        class FakeInstanciaGeom(object):
            def GetSymbolGeometry(self):
                return [FakeSolido(), FakeSolido()]

        class FakeElemento(object):
            def get_Geometry(self, opts):
                return [FakeSolido(), FakeInstanciaGeom()]

        with patch.object(dm, "Options", object):
            contagem = dm._contar_geometria(FakeElemento())
            self.assertEqual(contagem["faces"], 21)
            self.assertEqual(contagem["solidos"], 3)
            self.assertFalse(contagem["truncada"])
            truncada = dm._contar_geometria(FakeElemento(), limite_objetos=1)
            self.assertTrue(truncada["truncada"])

    def test_xaml_tem_cards_familias_e_avisos(self):
        self.assertIn('x:Name="sp_familias"', dm.XAML_DIAGNOSTICO_MODELO)
        self.assertIn('x:Name="sp_avisos"', dm.XAML_DIAGNOSTICO_MODELO)
        self.assertIn(u"FAMÍLIAS PESADAS", dm.XAML_DIAGNOSTICO_MODELO)
        self.assertIn(u"AVISOS REPETIDOS", dm.XAML_DIAGNOSTICO_MODELO)

    def test_estrutura_ribbon_xaml_bom_e_marcas(self):
        painel = os.path.join(TAB_DIR, "Auditoria e Visualização.panel")
        with open(os.path.join(painel, "bundle.yaml"), "r", encoding="utf-8") as fb:
            btxt = fb.read()
        self.assertIn("DiagnosticoModelo", btxt)
        self.assertNotIn("&", btxt)

        btn_dir = os.path.join(painel, "DiagnosticoModelo.pushbutton")
        for ic in ("icon.png", "icon.dark.png"):
            with open(os.path.join(btn_dir, ic), "rb") as fi:
                hdr = fi.read(26)
            self.assertEqual(hdr[:8], PNG_SIG)
            self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        for path in (
            os.path.join(LIB_DIR, "Snippets", "_diagnostico_modelo.py"),
            os.path.join(btn_dir, "script.py"),
        ):
            with open(path, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), path)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), path)
            self.assertNotIn(u"Oficina Criativa", txt, path)

        root = ET.fromstring(dm.XAML_DIAGNOSTICO_MODELO.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))


if __name__ == "__main__":
    unittest.main()

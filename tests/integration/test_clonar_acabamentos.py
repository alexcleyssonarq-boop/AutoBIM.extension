# -*- coding: utf-8 -*-
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _receita_ambiente as ra
from Snippets import _clonar_acabamentos as ca


class FakeTx(object):
    def __init__(self, doc, nome=None):
        self.doc = doc
        self.nome = nome
        self.started = False
        self.committed = False
        self.rolled_back = False

    def GetFailureHandlingOptions(self):
        return self

    def SetFailuresPreprocessor(self, pp):
        pass

    def Start(self):
        self.started = True
        self.doc.tx_events.append(("tx_start", self.nome))

    def Commit(self):
        self.committed = True
        self.started = False
        self.doc.tx_events.append(("tx_commit", self.nome))

    def RollBack(self):
        self.rolled_back = True
        self.started = False
        self.doc.tx_events.append(("tx_rollback", self.nome))

    def HasStarted(self):
        return self.started


class FakeSubTx(object):
    def __init__(self, doc):
        self.doc = doc
        self.committed = False
        self.rolled_back = False

    def Start(self):
        self.doc.tx_events.append(("sub_start",))

    def Commit(self):
        self.committed = True
        self.doc.tx_events.append(("sub_commit",))

    def RollBack(self):
        self.rolled_back = True
        self.doc.tx_events.append(("sub_rollback",))


class FakeDoc(object):
    def __init__(self):
        self.tx_events = []


class TestReceitaAmbiente(unittest.TestCase):
    def test_serializacao_desserializacao_e_normalizacao(self):
        rec = ra.criar_receita_vazia(nome=u"Suíte Padrão", origem=u"room", room_origem=u"01 - Suíte")
        rec["piso"].update({
            "ativo": True,
            "tipo_nome": u"Porcelanato 80x80",
            "offset_cm": u"2,5",
            "modo_portas": "invalido",
        })
        rec["revestimento"].update({
            "ativo": True,
            "tipo_nome": u"Cerâmica Branca",
            "altura_m": 2.70,
            "origem_parcial": True,
            "cobertura_origem": 0.45,
        })
        rec["rodape"].update({
            "ativo": True,
            "modo": u"familia",
            "familia_nome": u"AutoBIM_Rodape_Reto",
            "tipo_nome": u"10 cm",
            "altura_cm": 10.0,
        })

        raw = ra.serializar_receita_json(rec)
        lida = ra.desserializar_receita_json(raw)

        self.assertEqual(lida["schema_version"], ra.SCHEMA_VERSION)
        self.assertEqual(lida["meta"]["nome"], u"Suíte Padrão")
        self.assertEqual(lida["piso"]["offset_cm"], 2.5)
        self.assertEqual(lida["piso"]["modo_portas"], ra.MODO_PORTAS_SEM)
        self.assertIn(u"origem parcial (45%)", ra.resumir_receita_categoria(lida, "revestimento"))
        self.assertNotIn("ElementId", raw)
        self.assertNotIn("element_ids", raw)

    def test_geometria_poligono_retangulo_l_e_ilha(self):
        ret = [(0.0, 0.0), (10.0, 0.0), (10.0, 8.0), (0.0, 8.0)]
        self.assertTrue(ra.ponto_no_poligono_2d(5.0, 4.0, ret))
        self.assertFalse(ra.ponto_no_poligono_2d(12.0, 4.0, ret))

        # Polígono em L: centroide do bbox (5,5) fica fora do L se recortado
        em_l = [(0.0, 0.0), (10.0, 0.0), (10.0, 3.0), (3.0, 3.0), (3.0, 10.0), (0.0, 10.0)]
        pts_l = ra.gerar_pontos_amostra_poligono(em_l)
        self.assertGreaterEqual(len(pts_l), 3)
        for px, py in pts_l:
            self.assertTrue(ra.ponto_no_poligono_2d(px, py, em_l))

        ilha = [(3.0, 3.0), (7.0, 3.0), (7.0, 5.0), (3.0, 5.0)]
        pts_ilha = ra.gerar_pontos_amostra_poligono(ret, ilhas=[ilha])
        self.assertGreaterEqual(len(pts_ilha), 2)
        for px, py in pts_ilha:
            self.assertTrue(ra.ponto_no_poligono_2d(px, py, ret))
            self.assertFalse(ra.ponto_no_poligono_2d(px, py, ilha))

    def test_pontuacao_piso_prefere_acabamento_sobre_laje_estrutural(self):
        laje = {"is_structural": True, "hit_ratio": 1.0, "elem_area": 1000.0, "top_z": -0.05}
        acab = {"is_structural": False, "hit_ratio": 1.0, "elem_area": 120.0, "top_z": 0.02}

        score_laje, comp_laje = ra.pontuar_candidato_piso(laje, 120.0, 0.0)
        score_acab, comp_acab = ra.pontuar_candidato_piso(acab, 120.0, 0.0)

        self.assertTrue(comp_laje)
        self.assertFalse(comp_acab)
        self.assertGreater(score_acab, score_laje)

    def test_classificacao_e_adjacencia_parede(self):
        self.assertEqual(ra.classificar_parede_acabamento(0.10), "rodape")
        self.assertEqual(ra.classificar_parede_acabamento(0.30), "rodape")
        self.assertEqual(ra.classificar_parede_acabamento(1.20), "revestimento")

        # Parede paralela deslocada para dentro em 0.05 ft
        res = ra.avaliar_segmento_parede_adjacente(
            (0.0, 0.0), (10.0, 0.0), (0.0, 1.0),
            (0.5, 0.05), (9.5, 0.05), 0.10
        )
        self.assertIsNotNone(res)
        self.assertAlmostEqual(res["overlap_ft"], 9.0, places=3)

        # Parede perpendicular deve ser rejeitada
        res_perp = ra.avaliar_segmento_parede_adjacente(
            (0.0, 0.0), (10.0, 0.0), (0.0, 1.0),
            (0.05, 0.0), (0.05, 10.0), 0.10
        )
        self.assertIsNone(res_perp)

        # Parede do lado de fora (inward negativo) deve ser rejeitada
        res_fora = ra.avaliar_segmento_parede_adjacente(
            (0.0, 0.0), (10.0, 0.0), (0.0, 1.0),
            (0.5, -0.50), (9.5, -0.50), 0.10
        )
        self.assertIsNone(res_fora)

    def test_planejador_preservar_substituir_e_bloqueios(self):
        rec = ra.criar_receita_vazia(u"Banho Padrão")
        rec["piso"].update({"ativo": True, "tipo_nome": u"Porcelanato"})
        rec["forro"].update({"ativo": True, "tipo_nome": u"Gesso Tabicado"})
        rec["revestimento"].update({
            "ativo": True,
            "tipo_nome": u"Cerâmica",
            "origem_parcial": True,
            "cobertura_origem": 0.50,
        })

        destinos = [
            {
                "room_id": 1,
                "nome": u"Banho 2",
                "area_m2": 4.5,
                "valido": True,
                "existentes": {
                    "piso": {"existe": True, "element_ids": [101], "compartilhado": True, "tipo_nome": u"Laje Geral"},
                    "forro": {"existe": True, "element_ids": [102], "compartilhado": False, "tipo_nome": u"Gesso Antigo"},
                    "revestimento": {"existe": False, "element_ids": [], "compartilhado": False, "tipo_nome": u""},
                },
            },
            {
                "room_id": 2,
                "nome": u"Área Vazia",
                "area_m2": 0.0,
                "valido": False,
                "existentes": {},
            },
        ]

        # Modo preservar (padrão)
        plano_pres = ra.planejar_aplicacao_receita(
            rec, ["piso", "forro", "revestimento"], destinos, politica=ra.POLITICA_PRESERVAR
        )
        ac1 = plano_pres["itens"][0]["acoes"]
        self.assertEqual(ac1["piso"]["acao"], ra.ACAO_IGNORAR)
        self.assertEqual(ac1["forro"]["acao"], ra.ACAO_IGNORAR)
        self.assertEqual(ac1["revestimento"]["acao"], ra.ACAO_CRIAR)
        self.assertEqual(plano_pres["itens"][1]["acoes"]["piso"]["acao"], ra.ACAO_BLOQUEADO)
        self.assertTrue(any(u"parcial" in a.lower() for a in plano_pres["avisos"]))

        # Modo substituir explícito: piso compartilhado continua bloqueado
        plano_sub = ra.planejar_aplicacao_receita(
            rec, ["piso", "forro", "revestimento"], destinos, politica=ra.POLITICA_SUBSTITUIR
        )
        ac_sub = plano_sub["itens"][0]["acoes"]
        self.assertEqual(ac_sub["piso"]["acao"], ra.ACAO_BLOQUEADO)
        self.assertEqual(ac_sub["forro"]["acao"], ra.ACAO_SUBSTITUIR)
        self.assertEqual(ac_sub["revestimento"]["acao"], ra.ACAO_CRIAR)

        # Tipo ausente bloqueia criação
        plano_tipo = ra.planejar_aplicacao_receita(
            rec,
            ["revestimento"],
            [destinos[0]],
            politica=ra.POLITICA_PRESERVAR,
            tipos_disponiveis={"revestimento": set([u"Outro Tipo"])},
        )
        self.assertEqual(plano_tipo["itens"][0]["acoes"]["revestimento"]["acao"], ra.ACAO_BLOQUEADO)


class TestClonarAcabamentosAplicacao(unittest.TestCase):
    def test_aplicacao_reverte_somente_ambiente_com_erro(self):
        doc = FakeDoc()
        rec = ra.criar_receita_vazia(u"Quarto")
        rec["piso"].update({"ativo": True, "tipo_nome": u"Madeira"})
        rec["forro"].update({"ativo": True, "tipo_nome": u"Gesso"})

        destinos = [
            {"room_id": 10, "nome": u"Quarto OK", "area_m2": 12.0, "valido": True, "existentes": {}},
            {
                "room_id": 20,
                "nome": u"Quarto Erro",
                "area_m2": 12.0,
                "valido": True,
                "existentes": {
                    "forro": {"existe": True, "element_ids": [202], "compartilhado": False, "tipo_nome": u"Antigo"},
                },
            },
        ]
        plano = ra.planejar_aplicacao_receita(
            rec, ["piso", "forro"], destinos, politica=ra.POLITICA_SUBSTITUIR
        )
        deletados = []

        def _exec_piso(d, room, cfg, modo):
            return 1

        def _exec_forro(d, room, cfg):
            if room == "room_erro":
                raise RuntimeError(u"Falha simulada no forro")
            return 1

        with patch.object(ca, "Transaction", FakeTx), patch.object(ca, "SubTransaction", FakeSubTx):
            res = ca.aplicar_plano_clonagem(
                doc,
                rec,
                plano,
                {10: "room_ok", 20: "room_erro"},
                executores={
                    "piso": _exec_piso,
                    "forro": _exec_forro,
                    "deletar": lambda d, ids: deletados.extend(ids),
                },
            )

        self.assertEqual(res["ambientes_ok"], 1)
        self.assertEqual(res["ambientes_erro"], 1)
        self.assertEqual(res["criados"]["piso"], 1)
        self.assertEqual(res["criados"]["forro"], 1)
        self.assertEqual(res["substituidos"]["forro"], 0)
        self.assertEqual(deletados, [202])
        self.assertIn(("sub_commit",), doc.tx_events)
        self.assertIn(("sub_rollback",), doc.tx_events)
        self.assertEqual(doc.tx_events[-1][0], "tx_commit")


class TestRegrasEstaticasClonarAcabamentos(unittest.TestCase):
    def test_arquivos_sem_bom_e_sem_marcas_externas(self):
        caminhos = [
            os.path.join(LIB_DIR, "Snippets", "_receita_ambiente.py"),
            os.path.join(LIB_DIR, "Snippets", "_clonar_acabamentos.py"),
            os.path.join(ROOT_DIR, "AutoBIM.tab", "Modelagem.panel", "ClonarAcabamentos.pushbutton", "script.py"),
        ]
        for path in caminhos:
            with open(path, "rb") as fb:
                raw = fb.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), u"BOM encontrado em " + path)
            texto = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", texto), u"Marca externa em " + path)
            self.assertNotIn(u"Oficina Criativa", texto, u"Marca externa em " + path)

    def test_xaml_sem_atributos_proibidos_em_containers(self):
        root = ET.fromstring(ca.XAML_CLONAR.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com atributo {1}".format(tag, attr))

    def test_botao_registrado_no_modelagem_panel(self):
        bundle_path = os.path.join(ROOT_DIR, "AutoBIM.tab", "Modelagem.panel", "bundle.yaml")
        with open(bundle_path, "r", encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("ClonarAcabamentos", txt)


if __name__ == "__main__":
    unittest.main()


class TestExclusaoAprovada(unittest.TestCase):
    def test_dependente_fora_da_previa_causa_erro(self):
        from unittest.mock import patch
        from Snippets import _clonar_acabamentos as motor
        class Id(object):
            def __init__(self, valor): self.Value = valor
        class Resultado(list):
            def Contains(self, item): return any(x.Value == item.Value for x in self)
        class Documento(object):
            def Delete(self, eid): return Resultado([eid, Id(99)])
        import sys
        import types
        sistema = types.ModuleType("System")
        sistema.Int32 = int
        sistema.Int64 = int
        with patch.dict(sys.modules, {"System": sistema}):
            with patch.object(motor, "ElementId", Id):
                with self.assertRaises(RuntimeError):
                    motor._deletar_ids(Documento(), [3])

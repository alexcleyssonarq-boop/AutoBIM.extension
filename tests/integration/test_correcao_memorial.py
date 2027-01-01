# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _correcao_memorial as correcao


class TestCorrecaoMemorial(unittest.TestCase):
    def test_preserva_alvos_ambiguos_e_compartilhados(self):
        piso = dict(existe=True, element_ids=[3], compartilhado=True)
        inspecao = dict(valido=True, existentes={"piso": piso, "revestimento": piso})
        self.assertIsNone(correcao.acao_disponivel("piso", inspecao, True))
        piso["compartilhado"] = False
        self.assertEqual(correcao.acao_disponivel("piso", inspecao, True), "substituir")
        self.assertIsNone(correcao.acao_disponivel("piso", inspecao, False))
        self.assertIsNone(correcao.acao_disponivel("revestimento", inspecao, True))
        self.assertEqual(correcao.acao_disponivel("forro", inspecao, False), "criar")


class _FakeTipo(object):
    def __init__(self, tipo_id, nome):
        self.Id = tipo_id
        self.Name = nome


class _FakeElemento(object):
    def __init__(self, eid=701, tipo_id=801, pinned=False, grupo=None):
        self.Id = eid
        self._tipo_id = tipo_id
        self.Pinned = pinned
        self.GroupId = grupo
        self.DesignOption = None

    def GetTypeId(self):
        return self._tipo_id

    def IsValidType(self, tipo_id):
        return tipo_id in (801, 802)


class _FakeRoom(object):
    def __init__(self, room_id=601):
        self.Id = room_id
        self.DesignOption = None


class _FakeDoc(object):
    def __init__(self, elementos=None):
        self.elementos = elementos or {}
        self.ActiveView = None

    def GetElement(self, eid):
        return self.elementos.get(int(eid))


class _FakeClonar(object):
    def __init__(self, tipos_piso=None):
        self.mapas = {
            "floor_types": {u"Piso A": _FakeTipo(801, u"Piso A"),
                            u"Piso B": _FakeTipo(802, u"Piso B")},
            "ceiling_types": {u"Forro A": _FakeTipo(811, u"Forro A")},
            "wall_types": {u"Parede Rev": _FakeTipo(821, u"Parede Rev")},
            "rodape_syms": {},
            "materials": {},
        }
        self.tipos_piso = tipos_piso
        self.aplicado = None

    def _coletar_mapas_tipos(self, doc):
        return self.mapas

    def _tipos_disponiveis_para_planejador(self, mapas, receita):
        return {
            "piso": set(self.tipos_piso if self.tipos_piso is not None
                        else mapas["floor_types"].keys()),
            "forro": set(mapas["ceiling_types"].keys()),
            "revestimento": set(mapas["wall_types"].keys()),
            "rodape": set(mapas["wall_types"].keys()),
        }

    def aplicar_plano_clonagem(self, doc, receita, plano, rooms_por_id, opcoes=None):
        self.aplicado = (receita, plano, rooms_por_id)
        return {"ambientes_ok": 1, "ambientes_erro": 0,
                "criados": {"piso": 0, "forro": 0, "revestimento": 4, "rodape": 0},
                "substituidos": {"piso": 0, "forro": 0, "revestimento": 0, "rodape": 0},
                "erros": []}


class _FakeDiag(object):
    @staticmethod
    def _revit_id(valor):
        return int(valor)


def _inspecao(existentes=None, diagnostico=None):
    return {"valido": True, "room_id": 601, "nome": u"Banho", "area_m2": 4.0,
            "existentes": existentes or {}, "detectados": {},
            "diagnostico": diagnostico or []}


class TestPlanejarExecutarCorrecao(unittest.TestCase):
    def test_criar_revestimento_ausente_e_executar(self):
        clonar = _FakeClonar()
        plano = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "revestimento", _inspecao(),
            {"tipo_nome": u"Ceramica memorial"}, False,
            tipo_nome=u"Parede Rev", medida="2,40", clonar=clonar)
        self.assertEqual(plano["acao"], "criar")
        self.assertEqual(plano["medida"], 2.40)
        self.assertEqual(plano["medida_campo"], "altura_m")
        self.assertIsNone(clonar.aplicado)
        res = correcao.executar_correcao(_FakeDoc(), _FakeRoom(), plano, clonar=clonar)
        self.assertEqual(res["aplicados"], 4)
        self.assertEqual(clonar.aplicado[0]["revestimento"]["tipo_nome"], u"Parede Rev")
        self.assertFalse(clonar.aplicado[0]["revestimento"]["unir_hospedeira"])

    def test_criar_bloqueios_paint_wallsweep_sem_tipos_e_tipo_invalido(self):
        clonar = _FakeClonar()
        paint = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "revestimento",
            _inspecao(diagnostico=[u"Revestimento (Paint) detectado"]),
            {}, False, tipo_nome=u"Parede Rev", clonar=clonar)
        self.assertEqual(paint["acao"], "bloqueado")
        self.assertIn(u"Paint", paint["motivo"])
        sweep = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "rodape",
            _inspecao(diagnostico=[u"Rodape (WallSweep) detectado"]),
            {}, False, tipo_nome=u"Parede Rev", clonar=clonar)
        self.assertEqual(sweep["acao"], "bloqueado")
        sem_tipos = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "piso", _inspecao(), {}, False,
            tipo_nome=u"Piso A", clonar=_FakeClonar(tipos_piso=[]))
        self.assertEqual(sem_tipos["acao"], "bloqueado")
        self.assertIn(u"Nenhum tipo", sem_tipos["motivo"])
        invalido = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "revestimento", _inspecao(), {}, False,
            tipo_nome=u"Nao Existe", clonar=clonar)
        self.assertEqual(invalido["acao"], "bloqueado")
        self.assertIn(u"não disponível", invalido["motivo"])
        with self.assertRaises(ValueError):
            correcao.executar_correcao(_FakeDoc(), _FakeRoom(), invalido, clonar=clonar)

    def test_medida_invalida_levanta(self):
        with self.assertRaises(ValueError):
            correcao.planejar_correcao(
                _FakeDoc(), _FakeRoom(), "revestimento", _inspecao(), {}, False,
                tipo_nome=u"Parede Rev", medida=0, clonar=_FakeClonar())
        with self.assertRaises(ValueError):
            correcao.planejar_correcao(
                _FakeDoc(), _FakeRoom(), "forro", _inspecao(), {}, False,
                tipo_nome=u"Forro A", medida="abc", clonar=_FakeClonar())

    def _inspecao_piso(self, compartilhado=False, ids=None):
        return _inspecao({"piso": {"existe": True, "element_ids": ids or [701],
                                   "compartilhado": compartilhado,
                                   "tipo_nome": u"Piso A"}})

    def test_trocar_tipo_piso_divergente_e_executar(self):
        clonar = _FakeClonar()
        elemento = _FakeElemento()
        doc = _FakeDoc({701: elemento})
        plano = correcao.planejar_correcao(
            doc, _FakeRoom(), "piso", self._inspecao_piso(),
            {"tipo_nome": u"Piso B memorial"}, True,
            tipo_nome=u"Piso B", clonar=clonar, diagnostico=_FakeDiag,
            confirmar_alvo=lambda d, r, e, c: None)
        self.assertEqual(plano["acao"], "substituir")
        self.assertEqual(plano["tipo_atual"], u"Piso A")
        trocas = []
        res = correcao.executar_correcao(
            doc, _FakeRoom(), plano, clonar=clonar,
            trocar_tipo=lambda d, e, t: trocas.append((e.Id, t.Name)))
        self.assertEqual(res["aplicados"], 1)
        self.assertEqual(res["elemento_id"], 701)
        self.assertEqual(trocas, [(701, u"Piso B")])

    def test_trocar_tipo_bloqueios(self):
        clonar = _FakeClonar()
        sem_div = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "piso", self._inspecao_piso(), {}, False,
            tipo_nome=u"Piso B", clonar=clonar)
        self.assertEqual(sem_div["acao"], "bloqueado")
        self.assertIn(u"Sem divergência", sem_div["motivo"])
        compartilhado = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "piso",
            self._inspecao_piso(compartilhado=True), {}, True,
            tipo_nome=u"Piso B", clonar=clonar)
        self.assertIn(u"compartilhado", compartilhado["motivo"])
        multiplo = correcao.planejar_correcao(
            _FakeDoc(), _FakeRoom(), "piso",
            self._inspecao_piso(ids=[701, 702]), {}, True,
            tipo_nome=u"Piso B", clonar=clonar)
        self.assertIn(u"múltiplos", multiplo["motivo"])
        fixado = correcao.planejar_correcao(
            _FakeDoc({701: _FakeElemento(pinned=True)}), _FakeRoom(), "piso",
            self._inspecao_piso(), {}, True, tipo_nome=u"Piso B",
            clonar=clonar, diagnostico=_FakeDiag,
            confirmar_alvo=lambda d, r, e, c: None)
        self.assertEqual(fixado["acao"], "bloqueado")
        self.assertTrue(fixado["fixado"])
        agrupado = correcao.planejar_correcao(
            _FakeDoc({701: _FakeElemento(grupo=999)}), _FakeRoom(), "piso",
            self._inspecao_piso(), {}, True, tipo_nome=u"Piso B",
            clonar=clonar, diagnostico=_FakeDiag,
            confirmar_alvo=lambda d, r, e, c: None)
        self.assertTrue(agrupado["agrupado"])
        mesmo_tipo = correcao.planejar_correcao(
            _FakeDoc({701: _FakeElemento()}), _FakeRoom(), "piso",
            self._inspecao_piso(), {}, True, tipo_nome=u"Piso A",
            clonar=clonar, diagnostico=_FakeDiag,
            confirmar_alvo=lambda d, r, e, c: None)
        self.assertEqual(mesmo_tipo["acao"], "bloqueado")


if __name__ == "__main__":
    unittest.main()

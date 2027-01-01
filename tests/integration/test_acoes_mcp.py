# -*- coding: utf-8 -*-
"""Testes do padrao previa -> confirmacao -> execucao (AutoBIM + IA)."""

import os
import sys
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _acoes_mcp as acoes  # noqa: E402
from Snippets import _routes_api  # noqa: E402


class _FakeView(object):
    def __init__(self, view_id=900, name="Planta 01"):
        self.Id = view_id
        self.Name = name


class _FakeTipo(object):
    def __init__(self, tipo_id=555, name="Piso generico"):
        self.Id = tipo_id
        self.Name = name


class _FakeDoc(object):
    def __init__(self, title="Teste.rvt"):
        self.Title = title
        self.PathName = r"C:\Temp\Teste.rvt"
        self.ActiveView = _FakeView()
        self.elementos = {555: _FakeTipo()}

    def GetElement(self, elem_id):
        return self.elementos.get(int(elem_id))


def _diag_fake(erros=None):
    diag = mock.Mock()
    diag.CATEGORIAS = ("cad_importados", "cad_vinculados", "vistas_fora_prancha")
    diag.inspecionar_modelo_revit.return_value = [
        {"id": 10, "categoria": "vistas_fora_prancha", "nome": "Vista solta", "detalhe": "FloorPlan", "eh_vista_ativa": False},
        {"id": 11, "categoria": "cad_vinculados", "nome": "link.dwg", "detalhe": "Vinculo", "eh_vista_ativa": False},
        {"id": 12, "categoria": "vistas_fora_prancha", "nome": "Ativa", "detalhe": "FloorPlan", "eh_vista_ativa": True},
    ]
    diag.planejar_limpeza.side_effect = lambda achados, cats, incluir_vinculos=False: {
        "itens": [a for a in achados if a["categoria"] in cats and not a["eh_vista_ativa"]
                  and (incluir_vinculos or a["categoria"] != "cad_vinculados")],
        "ids": [a["id"] for a in achados if a["categoria"] in cats and not a["eh_vista_ativa"]
                and (incluir_vinculos or a["categoria"] != "cad_vinculados")],
        "bloqueados": 2,
    }
    diag.executar_limpeza_lote.return_value = {"removidos": 1, "erros": erros or []}
    return diag


def _cortes_fake():
    corte = mock.Mock()
    pares = [{
        "host_id": 100, "host_nome": "Parede 20", "finish_id": 101, "finish_nome": "Revestimento",
        "qtd_aberturas": 1, "ja_unido": False, "ordem_invertida": False, "vazios_pendentes": [102],
    }]
    corte.inspecionar_pares_revit.return_value = (pares, {100: object(), 101: object(), 102: object()})
    corte.planejar_cortes_revestimento.return_value = {
        "itens": [{
            "host_id": 100, "host_nome": "Parede 20", "finish_id": 101,
            "finish_nome": "Revestimento", "qtd_aberturas": 1,
            "vazios_pendentes": [102], "acoes": ["unir", "cortar_vazio"],
        }],
        "resumo": {"unir": 1, "inverter": 0, "cortar_vazio": 1, "ok": 0},
    }
    corte.aplicar_plano_cortes.return_value = {
        "unidos": 1, "invertidos": 0, "vazios_cortados": 1, "erros": [],
    }
    return corte


def _sinapi_fake():
    sinapi = mock.Mock()
    estado = {"piso": "999"}
    sinapi.codigos.side_effect = lambda tipo: dict(estado)
    sinapi.preferencias.return_value = {}

    def _vincular(doc, tipo, categoria, codigo):
        if codigo:
            estado[categoria] = codigo
        else:
            estado.pop(categoria, None)
    sinapi.vincular.side_effect = _vincular
    sinapi._estado = estado
    return sinapi


class TestAcoesMcp(unittest.TestCase):
    def setUp(self):
        acoes.limpar_previas()
        self.doc = _FakeDoc()

    def test_limpeza_previa_nao_altera_e_executar_aplica(self):
        diag = _diag_fake()
        motores = {"diagnostico": diag}
        previa = acoes.criar_previa(
            self.doc, "limpeza_diagnostico",
            {"categorias": ["vistas_fora_prancha", "cad_vinculados"]},
            motores=motores, agora=1000.0,
        )
        self.assertTrue(previa["ok"])
        self.assertEqual([i["id"] for i in previa["itens"]], [10])
        self.assertEqual(len(previa["bloqueados"]), 2)
        diag.executar_limpeza_lote.assert_not_called()

        sem_confirmar = acoes.executar_previa(self.doc, previa["previa_id"], motores=motores, agora=1001.0)
        self.assertFalse(sem_confirmar["ok"])
        self.assertEqual(sem_confirmar["codigo"], "confirmacao_ausente")

        res = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1002.0
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["aplicados"], 1)
        self.assertEqual(res["ids_removidos"], [10])
        diag.executar_limpeza_lote.assert_called_once_with(
            self.doc, [10], ids_aprovados=[10])

        reuso = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1003.0
        )
        self.assertFalse(reuso["ok"])
        self.assertEqual(reuso["codigo"], "previa_reusada")

    def test_limpeza_previa_lista_dependentes_e_executa_conjunto_aprovado(self):
        # Excluir uma vista apaga os dependentes dela junto: a previa precisa
        # lista-los e a execucao aprova o conjunto completo (primario + deps).
        diag = _diag_fake()
        diag.inspecionar_modelo_revit.return_value = [{
            "id": 10, "categoria": "vistas_fora_prancha", "nome": "Vista solta",
            "detalhe": "FloorPlan", "eh_vista_ativa": False,
            "dependentes": [
                {"id": 21, "nome": "Cota", "categoria": "Cotas"},
                {"id": 22, "nome": "Texto", "categoria": "Notas de texto"},
            ],
        }]
        diag.planejar_limpeza.side_effect = lambda achados, cats, incluir_vinculos=False: {
            "itens": achados,
            "ids": [10],
            "ids_aprovados": [10, 21, 22],
            "dependentes": [
                {"id": 21, "nome": "Cota", "categoria": "Cotas", "pai_id": 10, "papel": "dependente"},
                {"id": 22, "nome": "Texto", "categoria": "Notas de texto", "pai_id": 10, "papel": "dependente"},
            ],
            "total_dependentes": 2,
            "bloqueados": 0,
            "bloqueados_itens": [],
        }
        diag.executar_limpeza_lote.return_value = {
            "removidos": 3, "erros": [], "ids_removidos": [10, 21, 22],
        }
        motores = {"diagnostico": diag}
        previa = acoes.criar_previa(
            self.doc, "limpeza_diagnostico",
            {"categorias": ["vistas_fora_prancha"]}, motores=motores, agora=1000.0,
        )
        self.assertTrue(previa["ok"])
        self.assertEqual(previa["resumo"]["total_dependentes"], 2)
        deps = previa["itens"][0]["dependentes"]
        self.assertEqual([d["id"] for d in deps], [21, 22])
        self.assertTrue(all(d["papel"] == "dependente" and d["pai_id"] == 10 for d in deps))
        diag.executar_limpeza_lote.assert_not_called()

        res = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1001.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["aplicados"], 3)
        self.assertEqual(res["ids_removidos"], [10, 21, 22])
        diag.executar_limpeza_lote.assert_called_once_with(
            self.doc, [10], ids_aprovados=[10, 21, 22])

    def test_executar_sem_previa_expirada_e_documento_divergente(self):
        motores = {"diagnostico": _diag_fake()}
        inexistente = acoes.executar_previa(self.doc, "nada", confirmar=True, motores=motores)
        self.assertEqual(inexistente["codigo"], "previa_inexistente")

        previa = acoes.criar_previa(self.doc, "limpeza_diagnostico", {}, motores=motores, agora=0.0, ttl_segundos=10)
        expirada = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=11.0
        )
        self.assertEqual(expirada["codigo"], "previa_expirada")

        previa2 = acoes.criar_previa(self.doc, "limpeza_diagnostico", {}, motores=motores, agora=0.0)
        outro = acoes.executar_previa(
            _FakeDoc("Outro.rvt"), previa2["previa_id"], confirmar=True, motores=motores, agora=1.0
        )
        self.assertEqual(outro["codigo"], "documento_divergente")

    def test_hash_divergente_recusa_vinculo(self):
        sinapi = _sinapi_fake()
        motores = {"sinapi": sinapi}
        previa = acoes.criar_previa(
            self.doc, "vinculo_sinapi",
            {"tipo_id": 555, "categoria": "piso", "codigo": "104658"},
            motores=motores, agora=100.0,
        )
        self.assertTrue(previa["ok"])
        self.assertEqual(previa["itens"][0]["antes"]["codigo"], "999")
        self.assertEqual(previa["itens"][0]["depois"]["codigo"], "104658")
        sinapi.vincular.assert_not_called()

        # Modelo muda entre previa e execucao.
        sinapi._estado["piso"] = "777"
        res = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=101.0
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["codigo"], "estado_divergente")
        sinapi.vincular.assert_not_called()

    def test_vinculo_executar_e_desvincular(self):
        sinapi = _sinapi_fake()
        motores = {"sinapi": sinapi}
        previa = acoes.criar_previa(
            self.doc, "vinculo_sinapi",
            {"tipo_id": 555, "categoria": "piso", "codigo": "104658", "unidade": "m2"},
            motores=motores,
        )
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res["ok"])
        self.assertEqual(res["codigo_antes"], "999")
        self.assertEqual(res["codigo_depois"], "104658")

        previa2 = acoes.criar_previa(
            self.doc, "vinculo_sinapi",
            {"tipo_id": 555, "categoria": "piso", "codigo": ""},
            motores=motores,
        )
        res2 = acoes.executar_previa(self.doc, previa2["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res2["ok"])
        self.assertIsNone(res2["codigo_depois"])

    def test_cortes_previa_e_execucao(self):
        corte = _cortes_fake()
        motores = {"cortes": corte, "paredes": [object(), object()]}
        previa = acoes.criar_previa(self.doc, "cortes_revestimento", {}, motores=motores)
        self.assertTrue(previa["ok"])
        self.assertEqual(previa["itens"][0]["depois"]["acoes"], ["unir", "cortar_vazio"])
        corte.aplicar_plano_cortes.assert_not_called()
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res["ok"])
        self.assertEqual((res["unidos"], res["vazios_cortados"]), (1, 1))

    def test_resetar_graficos_previa_conta_overrides(self):
        audit = mock.Mock()
        audit.elementos_com_override_vista.return_value = [201, 202]
        audit._resetar_overrides_vista.return_value = 40
        motores = {"auditoria": audit}
        previa = acoes.criar_previa(self.doc, "resetar_graficos", {}, motores=motores)
        self.assertTrue(previa["ok"])
        self.assertEqual(previa["resumo"]["total"], 2)
        audit._resetar_overrides_vista.assert_not_called()
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res["ok"])
        self.assertEqual(res["aplicados"], 2)
        self.assertEqual(res["elementos_processados"], 40)

    def test_criar_material_previa_homonimo_e_execucao(self):
        mat = mock.Mock()
        existente = mock.Mock()
        existente.Id = 321
        mat._procurar_material_por_nome.return_value = existente
        executor = mock.Mock(return_value={
            "ok": True,
            "material": {"material_id": 321, "nome_material": "Teste"},
            "arquivos": {},
        })
        motores = {"materiais": mat, "executar_criar_material": executor}
        previa = acoes.criar_previa(
            self.doc, "criar_material", {"nome_material": "Teste"}, motores=motores
        )
        self.assertTrue(previa["ok"])
        self.assertTrue(previa["resumo"]["atualiza_existente"])
        executor.assert_not_called()
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res["ok"])
        self.assertTrue(res["atualizou_existente"])
        executor.assert_called_once()

    def test_erro_parcial_no_relatorio(self):
        diag = _diag_fake(erros=["ID 10: falhou"])
        diag.executar_limpeza_lote.return_value = {"removidos": 0, "erros": ["ID 10: falhou"]}
        motores = {"diagnostico": diag}
        previa = acoes.criar_previa(
            self.doc, "limpeza_diagnostico", {"categorias": ["vistas_fora_prancha"]}, motores=motores
        )
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertFalse(res["ok"])
        self.assertEqual(res["erros"], ["ID 10: falhou"])
        self.assertEqual(res["ids_removidos"], [])

    def test_acao_desconhecida_e_sem_documento(self):
        self.assertFalse(acoes.criar_previa(self.doc, "explodir", {})["ok"])
        self.assertEqual(acoes.criar_previa(None, "limpeza_diagnostico", {})["codigo"], "sem_documento")

    def test_rotas_previa_executar_repassam(self):
        motores = {"diagnostico": _diag_fake()}
        previa = _routes_api.previa_acao_via_rota(
            self.doc,
            {"acao": "limpeza_diagnostico", "parametros": {"categorias": ["vistas_fora_prancha"]}},
            motores=motores,
        )
        self.assertTrue(previa["ok"])
        res = _routes_api.executar_acao_via_rota(
            self.doc,
            {"previa_id": previa["previa_id"], "confirmar": True},
            motores=motores,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["acao"], "limpeza_diagnostico")


if __name__ == "__main__":
    unittest.main()

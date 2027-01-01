# -*- coding: utf-8 -*-
"""Testes do padrao previa -> confirmacao -> execucao (AutoBIM + IA)."""

import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _acoes_mcp as acoes  # noqa: E402
from Snippets import _conferencia_memorial as conferencia_mod  # noqa: E402
from Snippets import _receita_ambiente as receita_mod  # noqa: E402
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

    # ------------------------------------------------------------------
    # Fase 2a: biblioteca_carregar, afastar_bolhas, clonar_acabamentos
    # ------------------------------------------------------------------

    def _bib_fake(self, homonima=None, no_catalogo=False):
        bib = mock.Mock()
        bib.inferir_metadados_rfa.return_value = {
            "titulo": "Porta Giro", "origem": "esquadrias",
            "categoria": "Portas", "tipo_produto": "PORTA",
        }
        bib.item_catalogo_por_caminho.return_value = (
            {"titulo": "Porta do Catalogo", "categoria": "Portas"}
            if no_catalogo else None
        )
        bib.familia_por_nome.return_value = homonima
        bib.carregar_familia_no_documento.return_value = {
            "carregada": True,
            "recarregada": homonima is not None,
            "ja_presente": homonima is not None,
            "sem_alteracao": False,
            "sobrescreveu_valores": homonima is not None,
            "on_family_found": homonima is not None,
            "familia": {"id": 42, "nome": "porta", "tipos": [
                {"id": 43, "nome": "80x210", "ativo": True}]},
            "tipos_ativados": 1,
            "no_catalogo": no_catalogo,
            "marcou_uso_catalogo": no_catalogo,
        }
        return bib

    def test_biblioteca_carregar_previa_homonima_e_execucao(self):
        homonima = {"id": 40, "nome": "porta", "tipos": [
            {"id": 41, "nome": "70x210", "ativo": True}]}
        bib = self._bib_fake(homonima=homonima)
        motores = {"biblioteca": bib}
        fd, caminho = tempfile.mkstemp(suffix="_porta.rfa")
        os.close(fd)
        try:
            with open(caminho, "wb") as fh:
                fh.write(b"conteudo-v1")
            previa = acoes.criar_previa(
                self.doc, "biblioteca_carregar", {"caminho_rfa": caminho},
                motores=motores, agora=100.0)
            self.assertTrue(previa["ok"], previa)
            self.assertTrue(previa["resumo"]["homonima_existente"])
            self.assertTrue(previa["resumo"]["sobrescreve_valores"])
            self.assertTrue(any(u"sobrescritos" in a for a in previa["resumo"]["avisos"]))
            self.assertEqual(
                previa["itens"][0]["antes"]["tipos_existentes"][0]["nome"], "70x210")
            self.assertIn(u"desconhecidos", previa["itens"][0]["depois"]["tipos_que_entram"])
            bib.carregar_familia_no_documento.assert_not_called()

            # Arquivo muda entre previa e execucao: hash recusa.
            with open(caminho, "wb") as fh:
                fh.write(b"conteudo-v2-maior")
            divergente = acoes.executar_previa(
                self.doc, previa["previa_id"], confirmar=True,
                motores=motores, agora=101.0)
            self.assertFalse(divergente["ok"])
            self.assertEqual(divergente["codigo"], "estado_divergente")
            bib.carregar_familia_no_documento.assert_not_called()

            previa2 = acoes.criar_previa(
                self.doc, "biblioteca_carregar", {"caminho_rfa": caminho},
                motores=motores, agora=102.0)
            res = acoes.executar_previa(
                self.doc, previa2["previa_id"], confirmar=True,
                motores=motores, agora=103.0)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["aplicados"], 1)
            self.assertTrue(res["sobrescreveu_valores"])
            self.assertFalse(res["marcou_uso_catalogo"])
            self.assertEqual(res["familia"]["tipos"][0]["nome"], "80x210")
        finally:
            if os.path.exists(caminho):
                os.remove(caminho)

    def test_biblioteca_carregar_sem_homonima_no_catalogo(self):
        bib = self._bib_fake(homonima=None, no_catalogo=True)
        motores = {"biblioteca": bib}
        fd, caminho = tempfile.mkstemp(suffix="_porta.rfa")
        os.close(fd)
        try:
            previa = acoes.criar_previa(
                self.doc, "biblioteca_carregar", {"caminho_rfa": caminho},
                motores=motores)
            self.assertTrue(previa["ok"], previa)
            self.assertFalse(previa["resumo"]["sobrescreve_valores"])
            self.assertTrue(previa["resumo"]["no_catalogo"])
            self.assertEqual(previa["resumo"]["metadados"]["titulo"], "Porta do Catalogo")
            res = acoes.executar_previa(
                self.doc, previa["previa_id"], confirmar=True, motores=motores)
            self.assertTrue(res["ok"])
            self.assertTrue(res["marcou_uso_catalogo"])
        finally:
            if os.path.exists(caminho):
                os.remove(caminho)
        invalida = acoes.criar_previa(
            self.doc, "biblioteca_carregar",
            {"caminho_rfa": r"C:\nao_existe\x.rfa"}, motores=motores)
        self.assertFalse(invalida["ok"])


    def test_biblioteca_carregar_hash_muda_com_ativo_do_simbolo(self):
        # Regressao (validacao 2a): desativar um simbolo da homonima
        # entre a previa e a execucao precisa divergir o hash.
        homonima_ativa = {"id": 40, "nome": "porta", "tipos": [
            {"id": 41, "nome": "70x210", "ativo": True}]}
        homonima_inativa = {"id": 40, "nome": "porta", "tipos": [
            {"id": 41, "nome": "70x210", "ativo": False}]}
        bib = self._bib_fake(homonima=homonima_ativa)
        # previa, replanejamento divergente, previa2, replanejamento ok
        bib.familia_por_nome.side_effect = [
            homonima_ativa, homonima_inativa,
            homonima_inativa, homonima_inativa]
        motores = {"biblioteca": bib}
        fd, caminho = tempfile.mkstemp(suffix="_porta.rfa")
        os.close(fd)
        try:
            previa = acoes.criar_previa(
                self.doc, "biblioteca_carregar", {"caminho_rfa": caminho},
                motores=motores, agora=0.0)
            self.assertTrue(previa["ok"], previa)
            divergente = acoes.executar_previa(
                self.doc, previa["previa_id"], confirmar=True,
                motores=motores, agora=1.0)
            self.assertFalse(divergente["ok"])
            self.assertEqual(divergente["codigo"], "estado_divergente")
            bib.carregar_familia_no_documento.assert_not_called()

            previa2 = acoes.criar_previa(
                self.doc, "biblioteca_carregar", {"caminho_rfa": caminho},
                motores=motores, agora=2.0)
            res = acoes.executar_previa(
                self.doc, previa2["previa_id"], confirmar=True,
                motores=motores, agora=3.0)
            self.assertTrue(res["ok"], res)
            bib.carregar_familia_no_documento.assert_called_once()
        finally:
            if os.path.exists(caminho):
                os.remove(caminho)

    def _prod_fake(self, erros=None):
        prod = mock.Mock()
        estado = {"leader": False}
        def _planejar(doc, view, dist_min_mm=7.5, recuo_mm=10.0,
                      lado_bolha=0, modo_reset=False):
            return {
                "itens": [{
                    "nivel_id": 301, "nivel": "P1", "elevacao_m": 3.0,
                    "lado": "direita",
                    "acao": "ajustar_leader" if estado["leader"] else "criar_leader",
                    "leader_existe": estado["leader"],
                    "deslocamento_mm_papel": -3.75,
                }],
                "resumo": {"total": 1, "niveis": 2, "ignoradas": 3,
                           "modo_reset": modo_reset, "view": "Corte 01",
                           "escala": 50.0},
                "estado": {"view_id": 900, "escala": 50.0,
                           "leader_existe": estado["leader"]},
            }
        prod.planejar_afastador_bolhas.side_effect = _planejar
        prod.aplicar_plano_bolhas.return_value = {
            "aplicados": 0 if erros else 1, "erros": erros or [], "itens": [],
        }
        prod._estado = estado
        return prod

    def test_afastar_bolhas_previa_hash_e_execucao(self):
        prod = self._prod_fake()
        motores = {"produtividade": prod}
        previa = acoes.criar_previa(self.doc, "afastar_bolhas", {}, motores=motores, agora=0.0)
        self.assertTrue(previa["ok"], previa)
        self.assertEqual(previa["itens"][0]["depois"]["acao"], "criar_leader")
        self.assertEqual(previa["itens"][0]["antes"]["lado"], "direita")
        prod.aplicar_plano_bolhas.assert_not_called()

        prod._estado["leader"] = True
        divergente = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1.0)
        self.assertEqual(divergente["codigo"], "estado_divergente")
        prod.aplicar_plano_bolhas.assert_not_called()

        previa2 = acoes.criar_previa(self.doc, "afastar_bolhas", {}, motores=motores, agora=2.0)
        res = acoes.executar_previa(
            self.doc, previa2["previa_id"], confirmar=True, motores=motores, agora=3.0)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["aplicados"], 1)
        self.assertEqual(res["view"], "Planta 01")

    def test_afastar_bolhas_view_id_explicito(self):
        # Lote 1 (menores): view_id indica o corte/elevacao alvo sem
        # depender da vista ativa; previa/hash/relatorio usam essa
        # vista, mesmo se a ativa mudar entre previa e execucao.
        prod = self._prod_fake()
        vistas_usadas = []
        planejar_original = prod.planejar_afastador_bolhas.side_effect

        def _planejar(doc, view, **kw):
            vistas_usadas.append(view)
            plano = planejar_original(doc, view, **kw)
            plano["resumo"]["view"] = view.Name
            plano["estado"]["view_id"] = view.Id
            return plano
        prod.planejar_afastador_bolhas.side_effect = _planejar
        corte = _FakeView(view_id=901, name="Corte 01")
        self.doc.elementos[901] = corte
        motores = {"produtividade": prod}
        previa = acoes.criar_previa(
            self.doc, "afastar_bolhas", {"view_id": 901}, motores=motores)
        self.assertTrue(previa["ok"], previa)
        self.assertEqual(previa["resumo"]["view"], "Corte 01")
        self.assertEqual(previa["resumo"]["view_id"], 901)
        self.assertIs(vistas_usadas[-1], corte)
        self.doc.ActiveView = _FakeView(view_id=902, name="Planta 02")
        res = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["view"], "Corte 01")
        self.assertEqual(res["view_id"], 901)
        prod.aplicar_plano_bolhas.assert_called_once()
        self.assertIs(prod.aplicar_plano_bolhas.call_args[0][1], corte)

    def test_afastar_bolhas_view_id_invalido(self):
        prod = self._prod_fake()
        motores = {"produtividade": prod}
        inexistente = acoes.criar_previa(
            self.doc, "afastar_bolhas", {"view_id": 9999}, motores=motores)
        self.assertFalse(inexistente["ok"])
        self.assertIn("9999", inexistente["error"])
        nao_numerico = acoes.criar_previa(
            self.doc, "afastar_bolhas", {"view_id": "abc"}, motores=motores)
        self.assertFalse(nao_numerico["ok"])
        self.assertIn("view_id", nao_numerico["error"])
        # Elemento existe mas nao e corte/elevacao (ViewSection fake).
        class _ViewSectionFake(object):
            pass
        motores_db = {
            "produtividade": prod,
            "obter_elemento": lambda doc, elem_id: doc.GetElement(elem_id),
            "db": mock.Mock(ViewSection=_ViewSectionFake),
        }
        self.doc.elementos[903] = _FakeView(view_id=903, name="Planta 03")
        nao_corte = acoes.criar_previa(
            self.doc, "afastar_bolhas", {"view_id": 903}, motores=motores_db)
        self.assertFalse(nao_corte["ok"])
        self.assertIn("corte/elevacao", nao_corte["error"])
        prod.planejar_afastador_bolhas.assert_not_called()

    def test_afastar_bolhas_erro_por_extremidade_no_relatorio(self):
        prod = self._prod_fake(erros=[u"P1 (direita): falhou"])
        motores = {"produtividade": prod}
        previa = acoes.criar_previa(
            self.doc, "afastar_bolhas", {"modo_reset": True}, motores=motores)
        res = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores)
        self.assertFalse(res["ok"])
        self.assertEqual(res["erros"], [u"P1 (direita): falhou"])
        self.assertTrue(res["modo_reset"])

    def _clonar_fake(self, tipos_piso=None):
        clonar = mock.Mock()
        receita = receita_mod.criar_receita_vazia(u"Banho")
        receita["piso"].update({"ativo": True, "tipo_nome": u"Porcelanato"})
        receita["revestimento"].update({
            "ativo": True, "tipo_nome": u"Ceramica",
            "origem_parcial": True, "cobertura_origem": 0.5,
        })
        clonar.construir_cache_documento.return_value = {}
        inspecoes = {
            601: {"room_id": 601, "nome": u"Banho Origem", "area_m2": 4.0,
                  "valido": True, "existentes": {}, "detectados": {}},
            602: {"room_id": 602, "nome": u"Banho Destino", "area_m2": 5.0,
                  "valido": True,
                  "existentes": {
                      "piso": {"existe": True, "element_ids": [701],
                               "compartilhado": False, "tipo_nome": u"Laje"},
                  },
                  "detectados": {}},
        }
        clonar.inspecionar_ambiente_revit.side_effect = (
            lambda doc, room, cache=None: inspecoes[int(room.Id)])
        clonar.receita_de_inspecao.return_value = receita
        clonar.tipos_disponiveis_para_planejador.return_value = {
            "piso": set(tipos_piso if tipos_piso is not None else [u"Porcelanato"]),
            "forro": set(),
            "revestimento": set([u"Ceramica"]),
            "rodape": set(),
        }
        clonar.aplicar_plano_clonagem.return_value = {
            "ambientes_ok": 1, "ambientes_erro": 0,
            "criados": {"piso": 0, "forro": 0, "revestimento": 4, "rodape": 0},
            "substituidos": {"piso": 1, "forro": 0, "revestimento": 0, "rodape": 0},
            "erros": [],
        }
        clonar._inspecoes = inspecoes
        return clonar

    def test_clonar_previa_origem_substituir_e_execucao(self):
        clonar = self._clonar_fake()
        self.doc.elementos[601] = _FakeTipo(601, "Banho Origem")
        self.doc.elementos[602] = _FakeTipo(602, "Banho Destino")
        motores = {"clonar": clonar, "receita": receita_mod}
        previa = acoes.criar_previa(
            self.doc, "clonar_acabamentos",
            {"origem_room_id": 601, "destinos_room_ids": [602],
             "categorias": ["piso", "revestimento"], "politica": "substituir"},
            motores=motores, agora=0.0)
        self.assertTrue(previa["ok"], previa)
        por_cat = dict((i["categoria"], i) for i in previa["itens"]
                       if i["categoria"] in ("piso", "revestimento"))
        self.assertEqual(por_cat["piso"]["acao"], "substituir")
        self.assertEqual(por_cat["piso"]["antes"]["tipo_nome"], u"Laje")
        self.assertEqual(por_cat["piso"]["antes"]["existentes_ids"], [701])
        self.assertEqual(por_cat["revestimento"]["acao"], "criar")
        self.assertTrue(any(u"parcial" in a for a in previa["resumo"]["avisos"]))
        self.assertTrue(any(u"Delete simples" in a for a in previa["resumo"]["avisos"]))
        clonar.aplicar_plano_clonagem.assert_not_called()

        # Destino muda entre previa e execucao: hash recusa.
        clonar._inspecoes[602]["existentes"]["piso"]["element_ids"] = [702]
        divergente = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1.0)
        self.assertEqual(divergente["codigo"], "estado_divergente")
        clonar.aplicar_plano_clonagem.assert_not_called()

        previa2 = acoes.criar_previa(
            self.doc, "clonar_acabamentos",
            {"origem_room_id": 601, "destinos_room_ids": [602],
             "categorias": ["piso", "revestimento"], "politica": "substituir"},
            motores=motores, agora=2.0)
        res = acoes.executar_previa(
            self.doc, previa2["previa_id"], confirmar=True, motores=motores, agora=3.0)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["aplicados"], 5)
        self.assertEqual(res["ambientes_ok"], 1)
        self.assertEqual(res["substituidos"]["piso"], 1)

    def test_clonar_preset_receita_inline_e_validacoes(self):
        clonar = self._clonar_fake(tipos_piso=[])
        self.doc.elementos[602] = _FakeTipo(602, "Banho Destino")
        presets = mock.Mock()
        receita_preset = receita_mod.criar_receita_vazia(u"Preset Banho")
        receita_preset["piso"].update({"ativo": True, "tipo_nome": u"Porcelanato"})
        presets.carregar_preset.return_value = receita_preset
        motores = {"clonar": clonar, "receita": receita_mod, "presets": presets}

        previa = acoes.criar_previa(
            self.doc, "clonar_acabamentos",
            {"preset_nome": "Preset Banho", "destinos_room_ids": [602],
             "categorias": ["piso"]},
            motores=motores)
        self.assertTrue(previa["ok"], previa)
        item_piso = [i for i in previa["itens"] if i["categoria"] == "piso"][0]
        # Sem tipos de piso disponiveis (ex.: Revit 2021): bloqueado declarado.
        self.assertEqual(item_piso["acao"], "bloqueado")
        self.assertTrue(any(u"bloqueada" in a for a in previa["resumo"]["avisos"]))

        sem_fonte = acoes.criar_previa(
            self.doc, "clonar_acabamentos", {"destinos_room_ids": [602]},
            motores=motores)
        self.assertFalse(sem_fonte["ok"])
        duas_fontes = acoes.criar_previa(
            self.doc, "clonar_acabamentos",
            {"preset_nome": "X", "receita": {}, "destinos_room_ids": [602]},
            motores=motores)
        self.assertFalse(duas_fontes["ok"])
        origem_destino = acoes.criar_previa(
            self.doc, "clonar_acabamentos",
            {"origem_room_id": 602, "destinos_room_ids": [602]},
            motores=motores)
        self.assertFalse(origem_destino["ok"])


    def _correcao_fake(self):
        correcao = mock.Mock()
        estado = {"acao": "criar", "existentes_ids": []}

        def _planejar(doc, room, categoria, inspecao, previsto, divergente,
                      tipo_nome=None, medida=None, exigir_fase_vista=False,
                      clonar=None):
            bloqueado = estado["acao"] == "bloqueado"
            return {
                "acao": estado["acao"],
                "motivo": u"Sem divergência de identificação com o memorial; nada a corrigir." if bloqueado else u"",
                "categoria": categoria, "room_id": inspecao["room_id"],
                "nome": inspecao["nome"], "divergente": divergente,
                "tipo_nome": tipo_nome, "tipo_atual": u"Piso A" if estado["existentes_ids"] else u"",
                "existentes_ids": list(estado["existentes_ids"]),
                "compartilhado": False, "fixado": False, "agrupado": False,
                "opcoes_tipos": [u"Parede Rev"], "medida": medida,
                "medida_rotulo": u"Altura do revestimento (m)", "avisos": [],
            }
        correcao.planejar_correcao.side_effect = _planejar
        correcao.executar_correcao.return_value = {
            "aplicados": 4, "erros": [], "acao": "criar",
            "categoria": "revestimento", "criados": {"revestimento": 4},
            "ids": [], "tipo_nome": u"Parede Rev",
        }
        correcao._estado = estado
        return correcao

    def _motores_correcao(self, correcao, inspecao):
        conferencia = mock.Mock()
        conferencia.inspecionar.return_value = inspecao
        conferencia.comparar.side_effect = conferencia_mod.comparar
        clonar = mock.Mock()
        clonar.construir_cache_documento.return_value = {}
        return {"correcao": correcao, "conferencia": conferencia,
                "clonar": clonar, "receita": receita_mod}

    def test_correcao_memorial_criar_previa_hash_e_execucao(self):
        correcao = self._correcao_fake()
        self.doc.elementos[601] = _FakeTipo(601, "Banho")
        inspecao = {"valido": True, "room_id": 601, "nome": u"Banho",
                    "existentes": {}, "detectados": {}, "diagnostico": []}
        motores = self._motores_correcao(correcao, inspecao)
        params = {"room_id": 601, "categoria": "revestimento",
                  "tipo_nome": u"Parede Rev", "medida": 2.4,
                  "previsto": {"tipo_nome": u"Ceramica 30x60"}}
        previa = acoes.criar_previa(self.doc, "correcao_memorial", params,
                                    motores=motores, agora=0.0)
        self.assertTrue(previa["ok"], previa)
        self.assertEqual(previa["itens"][0]["acao"], "criar")
        self.assertEqual(previa["itens"][0]["depois"]["medida"], 2.4)
        self.assertEqual(previa["resumo"]["divergencia"], u"Acabamento não detectado")
        correcao.executar_correcao.assert_not_called()

        correcao._estado["existentes_ids"] = [701]
        divergente = acoes.executar_previa(
            self.doc, previa["previa_id"], confirmar=True, motores=motores, agora=1.0)
        self.assertEqual(divergente["codigo"], "estado_divergente")
        correcao.executar_correcao.assert_not_called()

        previa2 = acoes.criar_previa(self.doc, "correcao_memorial", params,
                                     motores=motores, agora=2.0)
        res = acoes.executar_previa(self.doc, previa2["previa_id"], confirmar=True,
                                    motores=motores, agora=3.0)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["aplicados"], 4)
        self.assertEqual(res["acao_correcao"], "criar")

    def test_correcao_memorial_bloqueado_e_validacoes(self):
        correcao = self._correcao_fake()
        correcao._estado["acao"] = "bloqueado"
        self.doc.elementos[601] = _FakeTipo(601, "Banho")
        inspecao = {"valido": True, "room_id": 601, "nome": u"Banho",
                    "existentes": {"piso": {"existe": True, "element_ids": [701],
                                            "compartilhado": False,
                                            "tipo_nome": u"Piso A"}},
                    "detectados": {"piso": {"tipo_nome": u"Piso A"}},
                    "diagnostico": []}
        motores = self._motores_correcao(correcao, inspecao)
        previa = acoes.criar_previa(
            self.doc, "correcao_memorial",
            {"room_id": 601, "categoria": "piso", "tipo_nome": u"Piso B",
             "previsto": {"tipo_nome": u"Piso A"}},
            motores=motores, agora=0.0)
        self.assertTrue(previa["ok"], previa)
        self.assertEqual(previa["itens"][0]["acao"], "bloqueado")
        self.assertEqual(len(previa["bloqueados"]), 1)
        self.assertEqual(previa["resumo"]["divergencia"], u"Identificação coincide")
        res = acoes.executar_previa(self.doc, previa["previa_id"], confirmar=True,
                                    motores=motores, agora=1.0)
        self.assertFalse(res["ok"])
        self.assertEqual(res["aplicados"], 0)
        self.assertTrue(res["erros"])
        correcao.executar_correcao.assert_not_called()

        for params in ({}, {"room_id": 601}, {"room_id": 601, "categoria": "teto",
                                              "tipo_nome": "X"},
                       {"room_id": 601, "categoria": "piso", "tipo_nome": "X",
                        "divergente": "sim"},
                       {"room_id": 999, "categoria": "piso", "tipo_nome": "X"}):
            recusada = acoes.criar_previa(self.doc, "correcao_memorial", params,
                                          motores=motores)
            self.assertFalse(recusada["ok"], params)

    def test_catalogo_inclui_correcao_memorial(self):
        ids = [a["id"] for a in acoes.catalogo_acoes()]
        self.assertEqual(len(ids), 9)
        self.assertIn("correcao_memorial", ids)


if __name__ == "__main__":
    unittest.main()

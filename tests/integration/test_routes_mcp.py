# -*- coding: utf-8 -*-
"""Testes das rotas pyRevit Routes e do servidor MCP bridge do AutoBIM."""

import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")

for _p in (LIB_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from Snippets import _routes_api  # noqa: E402
import autobim_mcp_server  # noqa: E402


class _FakeResponse(object):
    def __init__(self, data):
        self.data = data


class _FakeAPI(object):
    def __init__(self, name):
        self.name = name
        self.routes = {}
        self.methods = {}

    def route(self, path, methods=None):
        def _decorator(fn):
            self.routes[path] = fn
            self.methods[path] = list(methods) if methods else ["GET"]
            return fn
        return _decorator


class _FakeRoutesModule(object):
    def __init__(self):
        self.apis = []

    def API(self, name):
        api = _FakeAPI(name)
        self.apis.append(api)
        return api

    def make_response(self, data=None):
        return _FakeResponse(data)


class _FakeRequest(object):
    def __init__(self, query=None, data=None):
        self.query = query or {}
        self.data = data if data is not None else {}


class _FakeId(object):
    def __init__(self, val):
        self.IntegerValue = val


class _FakeElem(object):
    def __init__(self, elem_id):
        self.Id = _FakeId(elem_id)


class _FakeView(object):
    def __init__(self, name="Corte A"):
        self.Name = name


class _FakeDoc(object):
    def __init__(self, title="Projeto Teste.rvt", path_name=r"C:\Temp\Projeto Teste.rvt", active_view=None):
        self.Title = title
        self.PathName = path_name
        self.ActiveView = active_view
        self.loaded = []

    def LoadFamily(self, path):
        self.loaded.append(path)
        return True


class _FakeBuiltInCategory(object):
    OST_Rooms = "OST_Rooms"
    OST_Walls = "OST_Walls"
    OST_Doors = "OST_Doors"
    OST_Windows = "OST_Windows"


class _FakeCollector(object):
    def __init__(self, db, doc):
        self._db = db
        self._doc = doc
        self._key = None

    def OfCategory(self, cat):
        self._key = cat
        return self

    def OfClass(self, cls):
        self._key = cls
        return self

    def WhereElementIsNotElementType(self):
        return self

    def GetElementCount(self):
        return self._db.counts.get(self._key, 0)


class _FakeTransaction(object):
    def __init__(self, doc, name):
        self.doc = doc
        self.name = name
        self.started = False
        self.committed = False
        self.rolled_back = False

    def Start(self):
        self.started = True

    def Commit(self):
        self.committed = True

    def RollBack(self):
        self.rolled_back = True


class _FakeDB(object):
    BuiltInCategory = _FakeBuiltInCategory
    Level = "Level"
    View = "View"
    Transaction = _FakeTransaction

    def __init__(self, counts=None):
        self.counts = counts or {}

    def FilteredElementCollector(self, doc):
        return _FakeCollector(self, doc)


class _FakeHttpBody(object):
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


class TestRoutesAndMcp(unittest.TestCase):
    def test_arquivos_ironpython_sem_bom_fstring_ou_marcas(self):
        alvos = [
            os.path.join(LIB_DIR, "Snippets", "_routes_api.py"),
            os.path.join(LIB_DIR, "Snippets", "_acoes_mcp.py"),
            os.path.join(ROOT_DIR, "startup.py"),
        ]
        for caminho in alvos:
            with open(caminho, "rb") as fh:
                raw = fh.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM encontrado em " + caminho)
            txt = raw.decode("utf-8")
            self.assertIsNone(
                re.search(r'(?<!\w)[fF]["\']', txt),
                "Possivel f-string encontrada em " + caminho,
            )
            self.assertNotIn("OC_", txt, "Marca externa encontrada em " + caminho)
            self.assertNotIn("Oficina Criativa", txt, "Marca externa encontrada em " + caminho)
            self.assertIsNone(re.search(r"\bMAPA\b", txt), "Marca externa encontrada em " + caminho)

    def test_obter_health_sem_e_com_doc(self):
        h_off = _routes_api.obter_health(None)
        self.assertEqual(h_off["status"], "ok")
        self.assertEqual(h_off["plugin"], "AutoBIM")
        self.assertEqual(h_off["routes_namespace"], "autobim")
        self.assertFalse(h_off["revit_connected"])
        self.assertIsNone(h_off["active_document"])
        self.assertTrue(bool(h_off["version"]))

        h_on = _routes_api.obter_health(_FakeDoc("Casa Modelo.rvt"))
        self.assertTrue(h_on["revit_connected"])
        self.assertEqual(h_on["active_document"], "Casa Modelo.rvt")

    def test_obter_catalogo_ferramentas(self):
        cat = _routes_api.obter_catalogo_ferramentas()
        self.assertEqual(cat["namespace"], "autobim")
        paths = [e["path"] for e in cat["endpoints"]]
        for esperado in (
            "/autobim/health",
            "/autobim/catalog",
            "/autobim/biblioteca",
            "/autobim/model/summary",
            "/autobim/esquadrias/modelos",
            "/autobim/materiais/receitas",
            "/autobim/materiais/criar",
            "/autobim/biblioteca/escanear",
            "/autobim/biblioteca/carregar",
            "/autobim/produtividade/afastar-bolhas",
            "/autobim/auditoria/resetar-graficos",
            "/autobim/diagnostico",
            "/autobim/acabamentos/ambientes",
            "/autobim/rampas/calcular",
            "/autobim/revestimentos/cortes-previa",
            "/autobim/memorial/pdf",
            "/autobim/acoes/previa",
            "/autobim/acoes/executar",
        ):
            self.assertIn(esperado, paths)
        ids_acoes = [a["id"] for a in cat["acoes_seguras"]]
        self.assertEqual(
            ids_acoes,
            ["limpeza_diagnostico", "cortes_revestimento", "vinculo_sinapi",
             "resetar_graficos", "criar_material", "biblioteca_carregar",
             "afastar_bolhas", "clonar_acabamentos", "correcao_memorial"],
        )

    def test_obter_biblioteca_com_filtros(self):
        fd, tmp_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            payload = {
                "versao": 1,
                "itens": [
                    {
                        "titulo": "Porta Giro Lisa",
                        "origem": "esquadrias",
                        "categoria": "Portas",
                        "tipo_produto": "PORTA",
                    },
                    {
                        "titulo": "Cuba Esculpida",
                        "origem": "blocos",
                        "categoria": "Equipamento Hidrossanitario",
                        "tipo_produto": "LOUCA",
                    },
                ],
            }
            with io.open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)

            todos = _routes_api.obter_biblioteca(catalogo_path=tmp_path)
            self.assertEqual(todos["total"], 2)

            por_origem = _routes_api.obter_biblioteca(catalogo_path=tmp_path, origem="esquadrias")
            self.assertEqual(por_origem["total"], 1)
            self.assertEqual(por_origem["itens"][0]["titulo"], "Porta Giro Lisa")

            por_filtro = _routes_api.obter_biblioteca(catalogo_path=tmp_path, filtro="cuba")
            self.assertEqual(por_filtro["total"], 1)
            self.assertEqual(por_filtro["itens"][0]["origem"], "blocos")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_obter_resumo_modelo_sem_e_com_doc(self):
        sem_doc = _routes_api.obter_resumo_modelo(None)
        self.assertFalse(sem_doc["connected"])
        self.assertIn("error", sem_doc)

        fake_db = _FakeDB({
            "Level": 3,
            "View": 12,
            "OST_Rooms": 5,
            "OST_Walls": 24,
            "OST_Doors": 6,
            "OST_Windows": 8,
        })
        com_doc = _routes_api.obter_resumo_modelo(_FakeDoc("Apto 101.rvt"), db_mod=fake_db)
        self.assertTrue(com_doc["connected"])
        self.assertEqual(com_doc["title"], "Apto 101.rvt")
        self.assertEqual(com_doc["counts"]["levels"], 3)
        self.assertEqual(com_doc["counts"]["rooms"], 5)
        self.assertEqual(com_doc["counts"]["walls"], 24)
        self.assertEqual(com_doc["counts"]["doors"], 6)
        self.assertEqual(com_doc["counts"]["windows"], 8)
        self.assertEqual(com_doc["counts"]["views"], 12)

    def test_obter_modelos_esquadrias(self):
        res = _routes_api.obter_modelos_esquadrias()
        self.assertEqual(res["total_portas"], 10)
        self.assertEqual(res["total_janelas"], 21)
        self.assertEqual(len(res["portas"]), 10)
        self.assertEqual(len(res["janelas"]), 21)

    def test_obter_materiais_receitas_e_criar_material(self):
        sem_doc = _routes_api.obter_materiais_receitas(None)
        self.assertFalse(sem_doc["connected"])

        fake_mat_mod = mock.Mock()
        fake_mat_mod.listar_materiais_com_receita.return_value = [
            ("Porcelanato Cinza", _FakeElem(101), {"padrao": "alinhado", "largura_mm": 600.0}),
        ]
        res_rec = _routes_api.obter_materiais_receitas(_FakeDoc("Mat.rvt"), mat_mod=fake_mat_mod)
        self.assertTrue(res_rec["connected"])
        self.assertEqual(res_rec["total"], 1)
        self.assertEqual(res_rec["materiais"][0]["material_id"], 101)
        self.assertEqual(res_rec["materiais"][0]["nome"], "Porcelanato Cinza")

        recusa = _routes_api.criar_material_via_rota(
            _FakeDoc("Mat.rvt"), {"nome_material": "Teste"}, mat_mod=fake_mat_mod
        )
        self.assertFalse(recusa["ok"])
        self.assertEqual(recusa["codigo"], "previa_obrigatoria")
        fake_mat_mod.criar_ou_atualizar_material_completo.assert_not_called()

        err_sem_doc = _routes_api.criar_material_via_rota(
            None, {"nome_material": "Teste"}, _confirmado=True
        )
        self.assertFalse(err_sem_doc["ok"])

        fake_mat_mod.criar_ou_atualizar_material_completo.return_value = {
            "material": object(),
            "material_id": 202,
            "nome_material": "AutoBIM - Teste",
            "aparencia_pbr_aplicada": True,
            "texturas": {"path_cor": r"C:\Temp\cor.png"},
            "arquivos_pat": [r"C:\Temp\mod.pat"],
        }
        res_cria = _routes_api.criar_material_via_rota(
            _FakeDoc("Mat.rvt"),
            {"nome_material": "AutoBIM - Teste", "cor_hex": "#CCCCCC"},
            mat_mod=fake_mat_mod,
            _confirmado=True,
        )
        self.assertTrue(res_cria["ok"])
        self.assertEqual(res_cria["material"]["material_id"], 202)
        self.assertTrue(res_cria["material"]["aparencia_pbr_aplicada"])
        chamada_cfg = fake_mat_mod.criar_ou_atualizar_material_completo.call_args[0][1]
        self.assertEqual(chamada_cfg["cores_hex_lista"], ["#CCCCCC"])

    def test_escanear_e_carregar_biblioteca(self):
        fake_bib = mock.Mock()
        fake_bib.escanear_catalogo_familias.return_value = [
            {
                "titulo": "Porta Giro",
                "origem": "esquadrias",
                "categoria": "Portas",
                "tipo_produto": "PORTA",
                "caminho_rfa": r"C:\Temp\porta.rfa",
                "favorito": True,
            }
        ]
        scan = _routes_api.escanear_biblioteca_via_rota(bib_mod=fake_bib)
        self.assertTrue(scan["ok"])
        self.assertEqual(scan["total"], 1)
        self.assertTrue(scan["itens_resumo"][0]["favorito"])

        # Escrita direta recusada (fase 2a): carregar exige previa aprovada.
        recusa = _routes_api.carregar_familia_biblioteca(
            _FakeDoc("Bib.rvt"),
            {"caminho_rfa": r"C:\Temp\familia.rfa"},
            bib_mod=fake_bib,
        )
        self.assertFalse(recusa["ok"])
        self.assertEqual(recusa["codigo"], "previa_obrigatoria")
        self.assertEqual(recusa["acao"], "biblioteca_carregar")
        fake_bib.carregar_familia_no_documento.assert_not_called()

        fake_bib.carregar_familia_no_documento.return_value = {
            "carregada": True,
            "caminho_rfa": r"C:\Temp\familia.rfa",
            "familia": {"id": 42, "nome": "familia", "tipos": []},
            "tipos_ativados": 2,
            "marcou_uso_catalogo": False,
        }
        ok_load = _routes_api.carregar_familia_biblioteca(
            _FakeDoc("Bib.rvt"),
            {"caminho_rfa": r"C:\Temp\familia.rfa"},
            bib_mod=fake_bib,
            _confirmado=True,
        )
        self.assertTrue(ok_load["ok"])
        self.assertTrue(ok_load["loaded"])
        self.assertEqual(ok_load["familia"]["id"], 42)
        self.assertEqual(ok_load["tipos_ativados"], 2)

    def test_afastar_bolhas_e_resetar_graficos(self):
        doc = _FakeDoc("Prod.rvt", active_view=_FakeView("Corte 01"))
        fake_prod = mock.Mock()
        # Escrita direta recusada (fase 2a): afastar bolhas exige previa.
        recusa_bolhas = _routes_api.afastar_bolhas_via_rota(
            doc,
            {"dist_min_mm": 8.0, "recuo_mm": 12.0, "lado_bolha": 1, "modo_reset": False},
            prod_mod=fake_prod,
            db_mod=_FakeDB(),
        )
        self.assertFalse(recusa_bolhas["ok"])
        self.assertEqual(recusa_bolhas["codigo"], "previa_obrigatoria")
        self.assertEqual(recusa_bolhas["acao"], "afastar_bolhas")
        fake_prod.planejar_afastador_bolhas.assert_not_called()
        fake_prod.aplicar_plano_bolhas.assert_not_called()

        fake_prod.planejar_afastador_bolhas.return_value = {"itens": [1, 2, 3]}
        fake_prod.aplicar_plano_bolhas.return_value = {
            "aplicados": 3, "erros": [], "itens": [],
        }
        res_bolhas = _routes_api.afastar_bolhas_via_rota(
            doc,
            {"dist_min_mm": 8.0, "recuo_mm": 12.0, "lado_bolha": 1, "modo_reset": False},
            prod_mod=fake_prod,
            db_mod=_FakeDB(),
            _confirmado=True,
        )
        self.assertTrue(res_bolhas["ok"])
        self.assertEqual(res_bolhas["view"], "Corte 01")
        self.assertEqual(res_bolhas["resultado"], 3)
        self.assertEqual(res_bolhas["erros"], [])

        fake_audit = mock.Mock()
        fake_audit._resetar_overrides_vista.return_value = 17
        recusa_reset = _routes_api.resetar_graficos_via_rota(doc, audit_mod=fake_audit)
        self.assertFalse(recusa_reset["ok"])
        self.assertEqual(recusa_reset["codigo"], "previa_obrigatoria")
        fake_audit._resetar_overrides_vista.assert_not_called()
        res_reset = _routes_api.resetar_graficos_via_rota(doc, audit_mod=fake_audit, _confirmado=True)
        self.assertTrue(res_reset["ok"])
        self.assertEqual(res_reset["view"], "Corte 01")
        self.assertEqual(res_reset["elementos_resetados"], 17)

    def test_registrar_rotas_stub_pyrevit(self):
        fake_routes = _FakeRoutesModule()
        api = _routes_api.registrar_rotas(routes_mod=fake_routes, revit_mod=mock.Mock(doc=_FakeDoc("Revit.rvt")))
        self.assertIsNotNone(api)
        self.assertEqual(api.name, "autobim")
        esperadas = {
            "/health": ["GET"],
            "/catalog": ["GET"],
            "/biblioteca": ["GET"],
            "/model/summary": ["GET"],
            "/esquadrias/modelos": ["GET"],
            "/materiais/receitas": ["GET"],
            "/materiais/criar": ["POST"],
            "/biblioteca/escanear": ["POST"],
            "/biblioteca/carregar": ["POST"],
            "/produtividade/afastar-bolhas": ["POST"],
            "/auditoria/resetar-graficos": ["POST"],
            "/diagnostico": ["GET"],
            "/acabamentos/ambientes": ["GET"],
            "/rampas/calcular": ["GET"],
            "/revestimentos/cortes-previa": ["GET"],
            "/memorial/pdf": ["GET"],
            "/acoes/previa": ["POST"],
            "/acoes/executar": ["POST"],
        }
        self.assertEqual(len(api.routes), 18)
        for rota, metodos in esperadas.items():
            self.assertIn(rota, api.routes)
            self.assertEqual(api.methods[rota], metodos)

        resp_health = api.routes["/health"]()
        self.assertEqual(resp_health.data["status"], "ok")
        self.assertTrue(resp_health.data["revit_connected"])

        resp_cat = api.routes["/catalog"]()
        self.assertEqual(resp_cat.data["namespace"], "autobim")

        resp_bib = api.routes["/biblioteca"](_FakeRequest(query={"filtro": "inexistente_xyz_123"}))
        self.assertEqual(resp_bib.data["total"], 0)

        resp_sum = api.routes["/model/summary"]()
        self.assertTrue(resp_sum.data["connected"])

        resp_esq = api.routes["/esquadrias/modelos"]()
        self.assertEqual(resp_esq.data["total_portas"], 10)

    def test_mcp_consultar_e_enviar_rota(self):
        with mock.patch("urllib.request.urlopen", return_value=_FakeHttpBody({"status": "ok"})) as m_open:
            res = autobim_mcp_server.consultar_rota(
                "/biblioteca",
                params={"filtro": "porta", "origem": ""},
                base_url="http://127.0.0.1:48884/autobim",
                timeout=5.0,
            )
            self.assertEqual(res, {"status": "ok"})
            req = m_open.call_args[0][0]
            self.assertEqual(req.full_url, "http://127.0.0.1:48884/autobim/biblioteca?filtro=porta")

        with mock.patch("urllib.request.urlopen", return_value=_FakeHttpBody({"ok": True})) as m_post:
            res_post = autobim_mcp_server.enviar_rota(
                "/materiais/criar",
                payload={"nome_material": "Teste"},
                base_url="http://127.0.0.1:48884/autobim",
                timeout=5.0,
            )
            self.assertEqual(res_post, {"ok": True})
            req_post = m_post.call_args[0][0]
            self.assertEqual(req_post.get_method(), "POST")
            self.assertEqual(req_post.full_url, "http://127.0.0.1:48884/autobim/materiais/criar")
            self.assertEqual(json.loads(req_post.data.decode("utf-8")), {"nome_material": "Teste"})

        with mock.patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ):
            err = autobim_mcp_server.enviar_rota("/biblioteca/escanear", base_url="http://127.0.0.1:48884/autobim")
            self.assertFalse(err["ok"])
            self.assertIn("hint", err)
            self.assertIn("48884", err["hint"])

        self.assertEqual(len(autobim_mcp_server.REGISTERED_TOOLS), 18)
        self.assertIn("autobim_memorial_pdf", autobim_mcp_server.REGISTERED_TOOLS)

    def test_tools_carregar_e_bolhas_geram_previa(self):
        # As tools homonimas geram previa; escrita direta nao e mais chamada.
        caminho = os.path.join(SCRIPTS_DIR, "autobim_mcp_server.py")
        with io.open(caminho, "r", encoding="utf-8") as fh:
            fonte = fh.read()
        self.assertIn('"acao": "biblioteca_carregar"', fonte)
        self.assertIn('"acao": "afastar_bolhas"', fonte)
        self.assertIn("clonar_acabamentos", fonte)
        self.assertNotIn('enviar_rota("/biblioteca/carregar"', fonte)
        self.assertNotIn('enviar_rota("/produtividade/afastar-bolhas"', fonte)

    def test_novas_rotas_consulta_v120(self):
        fake_diag = mock.Mock()
        fake_diag.inspecionar_modelo_revit.return_value = [{"id": 1, "categoria": "cad_importados"}]
        fake_diag.resumir_diagnostico.return_value = {"total": 1, "indice_saude": 88}
        fake_diag.inspecionar_peso_e_avisos.return_value = {
            "familias_pesadas": [{"nome": "Pesada", "peso_estimado": 10}],
            "total_familias": 3,
            "avisos_repetidos": {"total": 2, "grupos": []},
        }
        res_diag = _routes_api.obter_diagnostico_modelo(_FakeDoc("Modelo.rvt"), diag_mod=fake_diag)
        self.assertTrue(res_diag["ok"])
        self.assertEqual(res_diag["resumo"]["total"], 1)
        self.assertEqual(res_diag["familias_pesadas"][0]["nome"], "Pesada")
        self.assertEqual(res_diag["avisos_repetidos"]["total"], 2)

        res_rampa = _routes_api.obter_calculo_rampa(160.0, 8.33, 120.0, 120.0, "U", "esquerda", "obra_nova")
        self.assertTrue(res_rampa["ok"])
        self.assertTrue(res_rampa["conforme_nbr9050"])
        self.assertEqual(res_rampa["qtd_pecas"], 5)
        self.assertNotIn("pecas", res_rampa)

        self.assertFalse(_routes_api.obter_acabamentos_ambientes(None)["connected"])
        self.assertFalse(_routes_api.obter_previa_cortes_revestimento(None)["connected"])

    def test_rotas_leem_query_params_do_pyrevit(self):
        api = _routes_api.registrar_rotas(routes_mod=_FakeRoutesModule(), revit_mod=mock.Mock(doc=None))
        req = mock.Mock(query_params={"desnivel_cm": ["160"], "tracado": ["U"]})
        dados = api.routes["/rampas/calcular"](request=req).data
        self.assertEqual((dados["desnivel_cm"], dados["tracado"]), (160.0, "U"))

        with mock.patch.object(_routes_api, "obter_acabamentos_ambientes") as acab:
            req.query_params = {"limite": ["4"]}
            api.routes["/acabamentos/ambientes"](request=req)
            self.assertEqual(acab.call_args.kwargs["limite"], "4")

        with mock.patch.object(_routes_api, "obter_previa_cortes_revestimento") as cortes:
            req.query_params = {"max_esp_cm": ["10"], "tol_dist_cm": ["2"]}
            api.routes["/revestimentos/cortes-previa"](request=req)
            self.assertEqual(cortes.call_args.kwargs, {"max_esp_cm": "10", "tol_dist_cm": "2"})


if __name__ == "__main__":
    unittest.main()

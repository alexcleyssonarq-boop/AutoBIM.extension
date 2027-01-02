# -*- coding: utf-8 -*-
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _biblioteca_autobim as bib
from Snippets import _catalogo_online as co


class TestCatalogoOnline(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="autobim_cat_online_")
        self.srv_dir = os.path.join(self.tmp_dir, "remoto")
        self.dst_dir = os.path.join(self.tmp_dir, "local")
        os.makedirs(self.srv_dir)
        os.makedirs(self.dst_dir)
        self.cat_path = os.path.join(self.dst_dir, "catalogo_autobim.json")

        self.rfa_v1_bytes = b"REVIT-FAKE-RFA-CONTENT-V1"
        self.rfa_v2_bytes = b"REVIT-FAKE-RFA-CONTENT-V2-UPDATED"
        self.rfa_v1_path = os.path.join(self.srv_dir, "AutoBIM_NICHO - Box.rfa")
        self.rfa_v2_path = os.path.join(self.srv_dir, "AutoBIM_NICHO - Box_v2.rfa")
        with open(self.rfa_v1_path, "wb") as f:
            f.write(self.rfa_v1_bytes)
        with open(self.rfa_v2_path, "wb") as f:
            f.write(self.rfa_v2_bytes)

        self.sha_v1 = co.calcular_sha256_bytes(self.rfa_v1_bytes)
        self.sha_v2 = co.calcular_sha256_bytes(self.rfa_v2_bytes)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _item_remoto(self, versao=u"1.0.0", sha=None, url_rfa=None, revit_min=2021, publicado=True, item_id=u"nicho-box-60x35"):
        return {
            "id": item_id,
            "titulo": u"Nicho Box 60x35",
            "nome_arquivo": u"AutoBIM_NICHO - Box.rfa",
            "origem": u"nichos",
            "categoria": u"Nichos",
            "tipo_produto": u"NICHO",
            "dimensoes": u"60x35x10 cm",
            "versao": versao,
            "revit_min": revit_min,
            "sha256": sha or self.sha_v1,
            "tamanho_bytes": len(self.rfa_v1_bytes),
            "url_rfa": url_rfa or self.rfa_v1_path,
            "url_thumb": u"",
            "changelog": u"Versão inicial",
            "publicado": publicado,
        }

    def test_semver_e_url_segura(self):
        self.assertEqual(co.parse_semver("1.2.5"), (1, 2, 5))
        self.assertEqual(co.parse_semver("v2.0.1"), (2, 0, 1))
        self.assertIsNone(co.parse_semver("1.2"))
        self.assertEqual(co.comparar_semver("1.1.0", "1.0.9"), 1)
        self.assertEqual(co.comparar_semver("1.0.0", "1.0.0"), 0)
        self.assertEqual(co.comparar_semver("1.0.0", "2.0.0"), -1)

        self.assertTrue(co.validar_url_fonte("https://exemplo.supabase.co/storage/v1/a.rfa", permitir_local=False))
        self.assertFalse(co.validar_url_fonte("http://inseguro.com/a.rfa", permitir_local=True))
        self.assertFalse(co.validar_url_fonte("javascript:alert(1)", permitir_local=True))
        self.assertFalse(co.validar_url_fonte(self.rfa_v1_path, permitir_local=False))
        self.assertTrue(co.validar_url_fonte(self.rfa_v1_path, permitir_local=True))

    def test_validar_manifesto_rejeita_inseguros_e_duplicados(self):
        ok_item = self._item_remoto()
        nao_pub = self._item_remoto(item_id=u"rascunho-1", publicado=False)
        res_ok = co.validar_manifesto_remoto({"schema_version": 1, "itens": [ok_item, nao_pub]})
        self.assertTrue(res_ok["ok"])
        self.assertEqual(len(res_ok["itens"]), 1)

        dup = co.validar_manifesto_remoto({"schema_version": 1, "itens": [ok_item, ok_item]})
        self.assertFalse(dup["ok"])

        trav = self._item_remoto(item_id=u"bad-path")
        trav["nome_arquivo"] = u"..\\evil.rfa"
        res_trav = co.validar_manifesto_remoto([trav])
        self.assertFalse(res_trav["ok"])

    def test_ciclo_completo_estados_e_politicas_de_conflito(self):
        man_path = os.path.join(self.srv_dir, "manifesto.json")
        co.salvar_manifesto_exemplo(man_path, [self._item_remoto(versao=u"1.0.0", sha=self.sha_v1, url_rfa=self.rfa_v1_path)])

        man = co.carregar_manifesto(man_path)
        self.assertTrue(man["ok"])
        item_v1 = man["itens"][0]

        # 1) Novo
        comp1 = co.comparar_catalogo_online(man, bib.carregar_catalogo_json(self.cat_path), self.dst_dir, revit_version=2026)
        self.assertEqual(comp1["contagem"][co.STATUS_NOVO], 1)

        # 2) Incompatível com Revit 2021 se revit_min=2022
        item_2022 = self._item_remoto(revit_min=2022)
        comp_inc = co.comparar_catalogo_online([item_2022], [], self.dst_dir, revit_version=2021)
        self.assertEqual(comp_inc["contagem"][co.STATUS_INCOMPATIVEL_REVIT], 1)

        # 3) Download com sucesso e registro no catálogo local
        dl1 = co.baixar_item_catalogo(item_v1, self.dst_dir, catalogo_path=self.cat_path, revit_version=2026)
        self.assertTrue(dl1["ok"])
        self.assertEqual(dl1["acao"], u"baixado")
        self.assertTrue(os.path.isfile(dl1["caminho_rfa"]))

        # 4) Atualizado
        comp2 = co.comparar_catalogo_online(man, bib.carregar_catalogo_json(self.cat_path), self.dst_dir, revit_version=2026)
        self.assertEqual(comp2["contagem"][co.STATUS_ATUALIZADO], 1)

        # 5) Nova versão remota (v1.1.0) -> desatualizado
        item_v2 = self._item_remoto(versao=u"1.1.0", sha=self.sha_v2, url_rfa=self.rfa_v2_path)
        comp3 = co.comparar_catalogo_online([item_v2], bib.carregar_catalogo_json(self.cat_path), self.dst_dir, revit_version=2026)
        self.assertEqual(comp3["contagem"][co.STATUS_DESATUALIZADO], 1)

        # 6) Conflito bloqueado por padrão
        dl_blk = co.baixar_item_catalogo(item_v2, self.dst_dir, catalogo_path=self.cat_path, politica_conflito=co.POLITICA_BLOQUEAR)
        self.assertFalse(dl_blk["ok"])
        self.assertTrue(dl_blk.get("conflito"))

        # 7) Salvar como cópia
        dl_cp = co.baixar_item_catalogo(item_v2, self.dst_dir, catalogo_path=self.cat_path, politica_conflito=co.POLITICA_COPIA)
        self.assertTrue(dl_cp["ok"])
        self.assertIn(u"(v1.1.0)", dl_cp["caminho_rfa"])

        # 8) Substituir com backup .bak
        dl_sub = co.baixar_item_catalogo(item_v2, self.dst_dir, catalogo_path=self.cat_path, politica_conflito=co.POLITICA_SUBSTITUIR)
        self.assertTrue(dl_sub["ok"])
        self.assertTrue(os.path.isfile(dl_sub["backup_path"]))
        self.assertEqual(co.calcular_sha256_arquivo(dl_sub["caminho_rfa"]), self.sha_v2)

        # 9) Edição manual no disco -> conflito_local
        with open(dl_sub["caminho_rfa"], "wb") as fm:
            fm.write(b"MODIFICADO-PELO-USUARIO")
        comp4 = co.comparar_catalogo_online([item_v2], bib.carregar_catalogo_json(self.cat_path), self.dst_dir, revit_version=2026)
        self.assertEqual(comp4["contagem"][co.STATUS_CONFLITO_LOCAL], 1)

    def test_download_rejeita_sha256_corrompido_sem_residuo(self):
        item_corrompido = self._item_remoto(versao=u"1.0.0", sha=self.sha_v2, url_rfa=self.rfa_v1_path)
        res = co.baixar_item_catalogo(item_corrompido, self.dst_dir, catalogo_path=self.cat_path)
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("sha256_invalido"))
        self.assertFalse(os.path.exists(os.path.join(self.dst_dir, item_corrompido["nome_arquivo"])))
        self.assertFalse(os.path.exists(os.path.join(self.dst_dir, item_corrompido["nome_arquivo"] + u".part")))

    def test_config_badges_e_filtro_nichos(self):
        old = os.environ.pop("AUTOBIM_CATALOG_URL", None)
        try:
            url, hdrs, local_ok = bib.obter_config_catalogo_online()
            self.assertTrue(url.startswith(u"https://xnnaqrkaelipxiiekilm.supabase.co/"))
            self.assertIn("apikey", hdrs)
            self.assertFalse(local_ok)

            os.environ["AUTOBIM_CATALOG_URL"] = self.rfa_v1_path
            url2, hdrs2, local_ok2 = bib.obter_config_catalogo_online()
            self.assertEqual(url2, self.rfa_v1_path)
            self.assertEqual(hdrs2, {})
            self.assertTrue(local_ok2)
        finally:
            if old is not None:
                os.environ["AUTOBIM_CATALOG_URL"] = old
            else:
                os.environ.pop("AUTOBIM_CATALOG_URL", None)

        self.assertEqual(bib._badge_status_online(u"novo", {"versao": u"1.0.0"})[0], u"NOVO")
        self.assertEqual(bib._badge_status_online(u"atualizado", {"versao": u"1.0.0"})[0], u"ATUALIZADO")
        self.assertEqual(bib._badge_status_online(u"desatualizado", {"versao": u"1.2.0"})[0], u"ATUALIZAR v1.2.0")
        self.assertEqual(bib._badge_status_online(u"conflito_local", {})[0], u"CONFLITO")
        self.assertEqual(bib._badge_status_online(u"incompativel_revit", {"revit_min": 2022})[0], u"REVIT 2022+")

        itens = [
            {"titulo": u"Nicho A", "origem": "nichos", "categoria": u"Nichos"},
            {"titulo": u"Porta A", "origem": "esquadrias", "categoria": u"Portas"},
        ]
        filt = bib.filtrar_catalogo_familias(itens, colecao="nichos")
        self.assertEqual(len(filt), 1)
        self.assertEqual(filt[0]["titulo"], u"Nicho A")

    def test_thumb_online_cache_download_e_falha(self):
        from Snippets import _biblioteca_autobim as bib
        tmp = tempfile.mkdtemp(prefix="autobim_thumb_test_")
        try:
            chamadas = []

            def fake_ok(url):
                chamadas.append(url)
                return b"png_bytes_simulados"

            item = {
                "id": u"porta-visor",
                "versao": u"1.0.0",
                "url_thumb": u"https://exemplo.invalid/miniatura.png",
            }
            falhos = set()
            p1 = bib._obter_caminho_thumb_online(item, thumbs_dir=tmp, falhos=falhos, fetcher=fake_ok)
            self.assertTrue(os.path.isfile(p1))
            self.assertFalse(os.path.exists(p1 + u".part"))
            self.assertEqual(len(chamadas), 1)
            with open(p1, "rb") as f:
                self.assertEqual(f.read(), b"png_bytes_simulados")

            # Segunda chamada usa cache local sem baixar novamente
            p2 = bib._obter_caminho_thumb_online(item, thumbs_dir=tmp, falhos=falhos, fetcher=fake_ok)
            self.assertEqual(p1, p2)
            self.assertEqual(len(chamadas), 1)

            # Falha memoiza URL para nao repetir em redraws
            chamadas_erro = []

            def fake_err(url):
                chamadas_erro.append(url)
                raise IOError("timeout")

            item_err = {
                "id": u"porta-erro",
                "versao": u"1.0.0",
                "url_thumb": u"https://exemplo.invalid/erro.png",
            }
            self.assertEqual(bib._obter_caminho_thumb_online(item_err, thumbs_dir=tmp, falhos=falhos, fetcher=fake_err), u"")
            self.assertEqual(bib._obter_caminho_thumb_online(item_err, thumbs_dir=tmp, falhos=falhos, fetcher=fake_err), u"")
            self.assertEqual(len(chamadas_erro), 1)
            self.assertIn(item_err["url_thumb"], falhos)

            # Fallback local quando download falha
            fb = os.path.join(tmp, u"porta-erro.png")
            with open(fb, "wb") as f:
                f.write(b"fallback_local")
            self.assertEqual(bib._obter_caminho_thumb_online(item_err, thumbs_dir=tmp, falhos=falhos, fetcher=fake_err), fb)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bom_e_marcas(self):
        p = os.path.join(LIB_DIR, "Snippets", "_catalogo_online.py")
        with open(p, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        txt = raw.decode("utf-8")
        self.assertIsNone(re.search(r"\bOC_", txt))
        self.assertNotIn(u"Oficina Criativa", txt)
        self.assertIsNone(re.search(r"\bMAPA\b", txt))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
import ast
import os
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _ui_theme as uit


ARQUIVOS_LOTE2 = [
    os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"),
    os.path.join(LIB_DIR, "Snippets", "_roof_framing.py"),
    os.path.join(LIB_DIR, "Snippets", "_doc_extra.py"),
    os.path.join(LIB_DIR, "Snippets", "_doc_sheets.py"),
]


def _extrair_xaml_montado(caminho_py, nome_var):
    with open(caminho_py, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src, filename=caminho_py)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == nome_var:
                    if isinstance(node.value, ast.Call):
                        kwargs = {}
                        for kw in node.value.keywords:
                            if isinstance(kw.value, ast.Constant):
                                kwargs[kw.arg] = kw.value.value
                        return uit.montar_janela_duas_colunas_xaml(**kwargs)
    raise AssertionError("Variavel {} nao encontrada em {}".format(nome_var, caminho_py))


def _validar_xaml_autobim(tc, xaml_str, nomes_esperados=(), exigir_3d=False):
    root = ET.fromstring(xaml_str.encode("utf-8"))
    proibidos_tag = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
    proibidos_attr = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
    for elem in root.iter():
        tag_local = elem.tag.split("}")[-1]
        if tag_local in proibidos_tag:
            for attr in elem.attrib:
                attr_local = attr.split("}")[-1]
                tc.assertNotIn(
                    attr_local,
                    proibidos_attr,
                    "Atributo {} proibido em {}".format(attr_local, tag_local),
                )
    tc.assertIn("#0F172A", xaml_str)
    tc.assertIn("#0284C7", xaml_str)
    tc.assertIn("img_previa", xaml_str)
    tc.assertIn("lbl_previa_resumo", xaml_str)
    if exigir_3d:
        tc.assertIn("Viewport3D", xaml_str)
        tc.assertIn("btn_prev_2d", xaml_str)
        tc.assertIn("btn_prev_3d", xaml_str)
    for nm in nomes_esperados:
        tc.assertIn('x:Name="{}"'.format(nm), xaml_str)


class TestUiThemeLote2(unittest.TestCase):
    def test_compatibilidade_ironpython_e_pointf_unico(self):
        for p in ARQUIVOS_LOTE2:
            with open(p, "rb") as fb:
                raw = fb.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM UTF-8 em {}".format(p))
            src = raw.decode("utf-8")
            tree = ast.parse(src, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em {}".format(p))
                self.assertFalse(isinstance(node, ast.AnnAssign), "type annotation em {}".format(p))
                if isinstance(node, ast.FunctionDef):
                    self.assertIsNone(node.returns, "return annotation em {}".format(p))
            if os.path.basename(p) == "_ui_theme.py":
                self.assertEqual(src.count("SD.PointF("), 1)
                self.assertIn("Array[SD.PointF]", src)

    def test_todos_8_xamls_lote2_validos_e_com_3d_na_cobertura(self):
        roof_p = os.path.join(LIB_DIR, "Snippets", "_roof_framing.py")
        doc_e = os.path.join(LIB_DIR, "Snippets", "_doc_extra.py")
        doc_s = os.path.join(LIB_DIR, "Snippets", "_doc_sheets.py")

        alvos_3d = [
            (roof_p, "XAML_TRAMA", ("cb_face_ref", "ck_ripas", "tb_ripa_h", "ck_caibros", "tb_caibro_h", "ck_tercas", "tb_terca_h", "cb_agrupar", "btn_cancel", "btn_ok")),
            (roof_p, "XAML_TESOURAS", ("cb_tipo_tes", "tb_esp_linhas", "cb_direcao", "tb_desconto_trama", "ck_auto_trama", "tb_peca_b", "tb_peca_h", "ck_frechais", "btn_cancel", "btn_ok")),
            (roof_p, "XAML_PONTALETES", ("rb_mad", "rb_met", "cb_perfil", "tb_lin", "tb_h_min", "ck_tercas", "ck_berco", "cb_grp", "btn_cancel", "btn_ok")),
            (roof_p, "XAML_ESTRUTURA_METALICA", ("ck_met_tercas", "cb_met_t_perfil", "tb_met_tesp", "ck_met_vigas", "cb_met_v_perfil", "tb_met_vesp", "btn_cancel", "btn_ok")),
            (roof_p, "XAML_TRELICAS", ("cb_forma", "cb_malha", "tb_h_tr", "tb_esp_painel", "cb_b_perf", "cb_m_perf", "ck_chapas", "btn_cancel", "btn_ok")),
        ]
        for caminho, var_nm, nomes in alvos_3d:
            xaml = _extrair_xaml_montado(caminho, var_nm)
            _validar_xaml_autobim(self, xaml, nomes, exigir_3d=True)

        alvos_2d = [
            (doc_e, "XAML_VISTAS_AMB", ("cb_escopo", "cb_escala", "tb_margem", "tb_pref", "ck_planta", "ck_3d", "ck_elev", "ck_cropv", "btn_cancel", "btn_ok")),
            (doc_e, "XAML_PRANCHAS", ("tabs_modo", "cb_orig_sheet", "tb_dup_qtd", "ck_cp_sched", "ck_cp_leg", "ck_cp_anot", "cb_tb", "tb_am_car", "tb_am_gap", "lb_vistas", "btn_all", "btn_none", "btn_cancel", "btn_ok")),
            (doc_s, "XAML_ALINHAR_VP", ("cb_ref_sheet", "cb_ref_vp", "cb_modo", "tb_busca", "btn_all", "btn_none", "btn_plans", "sp_destinos", "ck_titulo", "ck_len_fixo", "tb_len_mm", "btn_cancel", "btn_ok")),
        ]
        for caminho, var_nm, nomes in alvos_2d:
            xaml = _extrair_xaml_montado(caminho, var_nm)
            _validar_xaml_autobim(self, xaml, nomes, exigir_3d=False)

    def test_renderizadores_2d_e_cenas_3d_lote2(self):
        hdr = b"\x89PNG\r\n\x1a\n"

        png, res = uit.renderizar_corte_trama_png({"ripas": True, "caibros": True, "tercas": True})
        self.assertTrue(png.startswith(hdr))
        self.assertIn("Ripa", res)

        for t_i in range(4):
            png, res = uit.renderizar_tesoura_png({"tipo_idx": t_i, "frechais": True})
            self.assertTrue(png.startswith(hdr))
            self.assertGreater(len(png), 100)

        for is_met in (False, True):
            png, res = uit.renderizar_pontaletes_png({"metal": is_met, "h_min_cm": 20, "tercas": True, "berco": True})
            self.assertTrue(png.startswith(hdr))

        png, _ = uit.renderizar_estrutura_metalica_png({"tercas": True, "vigas": True})
        self.assertTrue(png.startswith(hdr))

        for f_i in range(3):
            for m_i in range(5):
                png, _ = uit.renderizar_trelica_metalica_png({"forma_idx": f_i, "malha_idx": m_i, "chapas": True})
                self.assertTrue(png.startswith(hdr))

        for aba in (0, 1):
            png, _ = uit.renderizar_miniatura_prancha_png({"aba_idx": aba, "qtd_copias": 3, "qtd_vistas": 5, "carimbo_cm": 18, "gap_cm": 2})
            self.assertTrue(png.startswith(hdr))

        for modo in (0, 1, 2):
            png, _ = uit.renderizar_miniatura_alinhar_vp_png({"modo_idx": modo, "ck_titulo": True, "ck_len_fixo": True, "len_mm": 80})
            self.assertTrue(png.startswith(hdr))

        png, res = uit.renderizar_miniatura_vistas_amb_png({"escala_txt": u"1:25", "margem_cm": 40, "prefixo": u"DET-", "planta": True, "v3d": True, "elev": True, "crop_vis": True})
        self.assertTrue(png.startswith(hdr))
        self.assertIn("1:25", res)

        cenas = [
            uit.cena_3d_trama({"ripas": True, "caibros": True, "tercas": True}),
            uit.cena_3d_tesoura({"tipo_idx": 3, "frechais": True}),
            uit.cena_3d_pontaletes({"metal": True, "tercas": True, "berco": True}),
            uit.cena_3d_estrutura_metalica({"tercas": True, "vigas": True}),
            uit.cena_3d_trelica_metalica({"forma_idx": 0, "malha_idx": 2}),
        ]
        for c in cenas:
            self.assertGreater(len(c["solidos_3d"]), 2)
            for s in c["solidos_3d"]:
                n_v = len(s["posicoes"])
                self.assertGreater(n_v, 0)
                self.assertTrue(all(0 <= idx < n_v for idx in s["indices"]))


if __name__ == "__main__":
    unittest.main()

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


ARQUIVOS_LOTE1 = [
    os.path.join(LIB_DIR, "Snippets", "_ui_theme.py"),
    os.path.join(LIB_DIR, "Snippets", "_finishes_ceilings.py"),
    os.path.join(LIB_DIR, "Snippets", "_floors_by_room.py"),
    os.path.join(
        ROOT_DIR,
        "AutoBIM.tab",
        "Modelagem.panel",
        "RevestimentoRodape.pulldown",
        "RevestimentoParede.pushbutton",
        "script.py",
    ),
    os.path.join(
        ROOT_DIR,
        "AutoBIM.tab",
        "Modelagem.panel",
        "PisoPorAmbiente.pulldown",
        "SoleirasPeitoris.pushbutton",
        "script.py",
    ),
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


def _validar_xaml_autobim(tc, xaml_str, nomes_esperados=()):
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
    for nm in nomes_esperados:
        tc.assertIn('x:Name="{}"'.format(nm), xaml_str)


class TestUiThemeLote1(unittest.TestCase):
    def test_compatibilidade_ironpython_e_sem_marcas_externas(self):
        for p in ARQUIVOS_LOTE1:
            with open(p, "rb") as fb:
                raw = fb.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM UTF-8 em {}".format(p))
            src = raw.decode("utf-8")
            tree = ast.parse(src, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string encontrada em {}".format(p))
                self.assertFalse(isinstance(node, ast.AnnAssign), "type annotation em {}".format(p))
                if isinstance(node, ast.FunctionDef):
                    self.assertIsNone(node.returns, "return annotation em {}".format(p))
            if os.path.basename(p) == "_ui_theme.py":
                self.assertNotIn("OC_", src)
                self.assertNotIn("MAPA", src)
                self.assertNotIn("Oficina Criativa", src)
                self.assertEqual(src.count("SD.PointF("), 1)
                self.assertIn("Array[SD.PointF]", src)

    def test_todos_8_xamls_lote1_validos_e_sem_atributos_texto_em_containers(self):
        fin_path = os.path.join(LIB_DIR, "Snippets", "_finishes_ceilings.py")
        fl_path = os.path.join(LIB_DIR, "Snippets", "_floors_by_room.py")
        rev_path = os.path.join(
            ROOT_DIR, "AutoBIM.tab", "Modelagem.panel", "RevestimentoRodape.pulldown", "RevestimentoParede.pushbutton", "script.py"
        )
        sol_path = os.path.join(
            ROOT_DIR, "AutoBIM.tab", "Modelagem.panel", "PisoPorAmbiente.pulldown", "SoleirasPeitoris.pushbutton", "script.py"
        )

        alvos = [
            (fin_path, "XAML_TABICAS", ("cb_escopo", "cb_modo", "cb_familia", "cb_material", "tb_gap_padrao", "tb_encaixe_mm", "tb_altura", "tb_esp_mm", "tb_desloc_z", "chk_inverter", "btn_cancelar", "btn_ok")),
            (fin_path, "XAML_CORTINEIROS", ("cb_escopo", "cb_sistema", "cb_wall_type", "cb_familia", "cb_material", "tb_sobra", "tb_prof", "tb_alt", "tb_cota_forro", "chk_topo", "btn_cancelar", "btn_ok")),
            (fin_path, "XAML_SANCAS", ("cb_escopo", "cb_tipo_sanca", "cb_wall_type", "cb_ceiling_type", "cb_familia", "cb_material", "tb_larg", "tb_alt", "tb_cota", "tb_aba_led", "tb_cort_prof", "btn_cancelar", "btn_ok")),
            (fin_path, "XAML_RODAMEIOS", ("cb_escopo", "cb_sistema", "cb_familia", "cb_wall_type", "cb_material", "tb_elev", "tb_esp", "tb_h", "cb_rot_perfil", "btn_cancelar", "btn_ok")),
            (fin_path, "XAML_RODAPES_FAM", ("cb_escopo", "cb_origem", "cb_familia", "cb_material", "tb_desloc", "tb_esp", "tb_h", "btn_cancelar", "btn_ok")),
            (fl_path, "XAML", ("tx_modo", "cb_floor", "sp_soleira", "cb_sill_floor", "cb_level", "tb_offset", "cb_boundary", "ck_aberturas", "btn_cancel", "btn_ok")),
            (rev_path, "XAML", ("cb_wall_type", "cb_level", "tb_altura", "tb_base", "ck_join", "ck_no_room_bound", "btn_cancel", "btn_ok")),
            (sol_path, "XAML", ("cb_escopo", "ck_janelas", "ck_portas", "cb_floor", "tb_orelha", "tb_ext", "tb_int", "btn_cancel", "btn_ok")),
        ]
        for caminho, var_nm, nomes in alvos:
            xaml = _extrair_xaml_montado(caminho, var_nm)
            _validar_xaml_autobim(self, xaml, nomes)

    def test_todos_8_renderizadores_previa_ao_vivo_png_e_resumo(self):
        png_hdr = b"\x89PNG\r\n\x1a\n"

        png, res = uit.renderizar_corte_tabica_png({"gap_cm": 2.5, "encaixe_mm": 14, "altura_mm": 16, "esp_mm": 1.0, "desloc_z_cm": 1.0})
        self.assertTrue(png.startswith(png_hdr))
        self.assertGreater(len(png), 100)
        self.assertIn("2,5", res)

        png, res = uit.renderizar_corte_cortineiro_png({"sistema_idx": 2, "prof_cm": 18, "alt_cm": 20, "sobra_cm": 25, "cota_forro_m": 2.7})
        self.assertTrue(png.startswith(png_hdr))
        self.assertIn("Perfil U", res)

        for t_idx in range(8):
            png, res = uit.renderizar_corte_sanca_png({"tipo_idx": t_idx, "larg_cm": 35, "alt_cm": 15, "cota_m": 2.6, "aba_cm": 6, "cort_cm": 15})
            self.assertTrue(png.startswith(png_hdr))
            self.assertGreater(len(png), 100)
            self.assertTrue(len(res) > 5)

        for s_idx in range(5):
            png, res = uit.renderizar_corte_rodameio_png({"sis_idx": s_idx, "elev_cm": 110, "esp_cm": 1.7, "h_cm": 7.0})
            self.assertTrue(png.startswith(png_hdr))
            self.assertGreater(len(png), 100)

        for o_idx in range(6):
            png, res = uit.renderizar_corte_rodape_png({"orig_idx": o_idx, "desloc_cm": 0, "esp_cm": 1.6, "h_cm": 12.0})
            self.assertTrue(png.startswith(png_hdr))
            self.assertGreater(len(png), 100)

        png_r, res_r = uit.renderizar_corte_revestimento_png({"altura_m": 0.10, "base_cm": 0, "join": True, "no_room_bound": True})
        self.assertTrue(png_r.startswith(png_hdr))
        self.assertIn("Rodapé fino", res_r)

        png_s, res_s = uit.renderizar_corte_soleira_peitoril_png({"janelas": True, "portas": True, "orelha_cm": 3.0, "ext_cm": 2.5, "int_cm": 1.0})
        self.assertTrue(png_s.startswith(png_hdr))
        self.assertIn("Peitoris + Soleiras", res_s)

        for modo in ("sem", "soleira", "continuo"):
            png_p, res_p = uit.renderizar_planta_piso_png(modo, {"offset_cm": -2.0, "boundary_idx": 1, "aberturas": True})
            self.assertTrue(png_p.startswith(png_hdr))
            self.assertGreater(len(png_p), 100)
            self.assertIn("Eixo parede", res_p)


if __name__ == "__main__":
    unittest.main()

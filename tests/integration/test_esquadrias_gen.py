# -*- coding: utf-8 -*-
"""Testes de integracao para o Gerador Parametrico de Esquadrias (_esquadrias_gen)."""

import ast
import builtins
import math
import os
import re
import sys
import types
import unittest


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)


def _install_stubs():
    clr_mod = types.ModuleType("clr")
    clr_mod.AddReference = lambda *a, **kw: None
    sys.modules["clr"] = clr_mod

    sys.modules["System"] = types.ModuleType("System")
    col_gen = types.ModuleType("System.Collections.Generic")
    col_gen.List = list
    sys.modules["System.Collections"] = types.ModuleType("System.Collections")
    sys.modules["System.Collections.Generic"] = col_gen

    wf_mod = types.ModuleType("System.Windows.Forms")
    wf_mod.FolderBrowserDialog = type("FolderBrowserDialog", (object,), {})
    wf_mod.DialogResult = types.SimpleNamespace(OK=1)
    sys.modules["System.Windows.Forms"] = wf_mod

    db_mod = types.ModuleType("Autodesk.Revit.DB")
    db_mod.IFamilyLoadOptions = object
    db_mod.Parameter = type("Parameter", (object,), {})
    db_mod.BuiltInParameter = type("BuiltInParameter", (object,), {})
    db_mod.__all__ = ["IFamilyLoadOptions", "Parameter", "BuiltInParameter"]
    str_mod = types.ModuleType("Autodesk.Revit.DB.Structure")
    str_mod.StructuralType = types.SimpleNamespace(NonStructural=0)

    sys.modules["Autodesk"] = types.ModuleType("Autodesk")
    sys.modules["Autodesk.Revit"] = types.ModuleType("Autodesk.Revit")
    sys.modules["Autodesk.Revit.DB"] = db_mod
    sys.modules["Autodesk.Revit.DB.Structure"] = str_mod

    forms_mod = types.ModuleType("pyrevit.forms")
    forms_mod.WPFWindow = type("WPFWindow", (object,), {})
    forms_mod.alert = lambda *a, **kw: None
    script_mod = types.ModuleType("pyrevit.script")
    pyrevit_mod = types.ModuleType("pyrevit")
    pyrevit_mod.forms = forms_mod
    pyrevit_mod.script = script_mod

    sys.modules["pyrevit"] = pyrevit_mod
    sys.modules["pyrevit.forms"] = forms_mod
    sys.modules["pyrevit.script"] = script_mod

    builtins.unicode = str


class TestEsquadriasGen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        import Snippets._esquadrias_gen as eg

        cls.eg = eg

    def test_compatibilidade_ironpython_sem_bom_fstring_ou_mencoes_externas(self):
        arquivos = [
            os.path.join(REPO_ROOT, "AutoBIM.tab", "Criação e Biblioteca.panel", "GeradorEsquadrias.pushbutton", "script.py"),
            os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py"),
        ]
        for p in arquivos:
            self.assertTrue(os.path.exists(p), "Arquivo ausente: " + p)
            with open(p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + p)
            texto = raw.decode("utf-8")
            tree = ast.parse(texto, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + p)
            self.assertNotIn("oficina criativa", texto.lower())
            self.assertIsNone(re.search(r"\bOC_", texto))

    def test_catalogo_modelos_porta_sem_colonial_com_novos_modelos(self):
        chaves = [m[0] for m in self.eg.PORTA_MODELOS]
        self.assertNotIn("colonial", chaves)
        self.assertNotIn("almofadada", chaves)
        for esp in (
            "lisa", "frisada", "visor", "pivotante", "correr", "correr_2f",
            "camarao_2f", "camarao_4f", "balcao_giro_2f", "balcao_correr_2f",
        ):
            self.assertIn(esp, chaves)

    def test_metricas_vao_livre_vs_vao_bruto_80x210(self):
        met = self.eg._calcular_metricas_porta_giro(0.80, 2.10, modelo="lisa")
        cm_per_ft = 30.48
        self.assertAlmostEqual(met["w_livre_ft"] * cm_per_ft, 80.00, places=4)
        self.assertAlmostEqual(met["h_livre_ft"] * cm_per_ft, 210.00, places=4)
        self.assertAlmostEqual(met["w_bruto_ft"] * cm_per_ft, 86.00, places=4)
        self.assertAlmostEqual(met["h_bruto_ft"] * cm_per_ft, 213.00, places=4)
        self.assertAlmostEqual(met["folha_w_ft"] * cm_per_ft, 81.60, places=4)
        self.assertAlmostEqual(met["folha_h_ft"] * cm_per_ft, 210.10, places=4)
        self.assertAlmostEqual(met["rebaixo_prof_ft"] * cm_per_ft, 3.70, places=4)
        self.assertAlmostEqual(met["guarn_ext_w_ft"] * cm_per_ft, 81.50, places=4)
        self.assertAlmostEqual(met["guarn_ext_h_ft"] * cm_per_ft, 210.75, places=4)
        self.assertAlmostEqual(met["guarn_int_w_ft"] * cm_per_ft, 83.50, places=4)
        self.assertAlmostEqual(met["guarn_int_h_ft"] * cm_per_ft, 211.75, places=4)

    def test_portas_lisa_frisada_visor_pivotante_correr_nos_limites(self):
        eps = 1e-6
        for w_m, h_m in [(0.70, 2.10), (0.80, 2.10), (0.90, 2.10), (1.00, 2.10)]:
            for modelo in ("lisa", "frisada", "visor", "pivotante", "correr"):
                dados = self.eg._planejar_caixas_porta(w_m, h_m, modelo=modelo)
                W = dados["w_ft"]
                H = dados["h_ft"]
                bd = dados["bd_ft"]

                self.assertEqual(len(dados["batente_montantes_xy"]), 2)
                n_esp = 4 if modelo in ("correr", "pivotante") else 6
                for m_xy in dados["batente_montantes_xy"]:
                    self.assertEqual(len(m_xy["pts_xy"]), n_esp)
                    for px, py in m_xy["pts_xy"]:
                        self.assertGreaterEqual(px, -W * 0.5 - eps)
                        self.assertLessEqual(px, W * 0.5 + eps)
                        self.assertGreaterEqual(py, -bd * 0.5 - eps)
                        self.assertLessEqual(py, bd * 0.5 + eps)

                for grupo in ("batente", "folha", "vidro"):
                    for cx in dados[grupo]:
                        x0, x1, y0, y1, z0, z1 = cx[:6]
                        self.assertGreater(x1, x0, "X invalido em {} {}".format(modelo, w_m))
                        self.assertGreater(y1, y0, "Y invalido em {} {}".format(modelo, w_m))
                        self.assertGreater(z1, z0, "Z invalido em {} {}".format(modelo, w_m))
                        self.assertGreaterEqual(x0, -W * 0.5 - eps, "Vazou esquerda em {} {}".format(modelo, w_m))
                        self.assertLessEqual(x1, W * 0.5 + eps, "Vazou direita em {} {}".format(modelo, w_m))
                        self.assertGreaterEqual(z0, -eps, "Vazou abaixo em {} {}".format(modelo, w_m))
                        self.assertLessEqual(z1, H + eps, "Vazou acima em {} {}".format(modelo, w_m))

                self.assertEqual(len(dados["guarnicoes_vert"]), 4)
                self.assertEqual(len(dados["guarnicoes_topo"]), 2)
                for cx in dados["guarnicoes"]:
                    x0, x1, y0, y1, z0, z1 = cx[:6]
                    self.assertGreater(x1, x0)
                    self.assertGreater(y1, y0)
                    self.assertGreater(z1, z0)
                    self.assertTrue(y1 <= -bd * 0.5 + eps or y0 >= bd * 0.5 - eps)

    def test_porta_frisada_baixo_relevo_e_faixas_horizontais(self):
        dados = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="frisada", frisos_qtd=5, friso_larg_cm=1.0)
        folha = dados["folha"]
        # 5 frisos + 6 faixas cheias = 11 pecas continuas em Z
        self.assertEqual(len(folha), 11)
        frisos = [f for f in folha if f[10] == "friso"]
        cheias = [f for f in folha if f[10] == "cheia"]
        self.assertEqual(len(frisos), 5)
        self.assertEqual(len(cheias), 6)
        # Cada friso e mais estreito em Y (baixo-relevo dos 2 lados) do que as faixas cheias
        fy0_c, fy1_c = cheias[0][2], cheias[0][3]
        for fr in frisos:
            self.assertGreater(fr[2], fy0_c)
            self.assertLess(fr[3], fy1_c)

    def test_porta_visor_centralizado_com_moldura_suave_45_graus(self):
        dados = self.eg._planejar_caixas_porta(
            0.80, 2.10, modelo="visor", visor_larg_cm=45.0, visor_alt_cm=55.0, visor_peit_cm=135.0, visor_mold_cm=2.0
        )
        self.assertEqual(len(dados["folha"]), 4)
        self.assertEqual(len(dados["vidro"]), 1)
        vb = dados["visor_bounds"]
        self.assertIsNotNone(vb)
        vx0, vx1, vz0, vz1 = vb
        # Centralizado horizontalmente em X=0
        self.assertAlmostEqual(vx0 + vx1, 0.0, places=5)
        cm_per_ft = 30.48
        self.assertAlmostEqual((vx1 - vx0) * cm_per_ft, 45.0, places=3)
        self.assertAlmostEqual((vz1 - vz0) * cm_per_ft, 55.0, places=3)
        self.assertAlmostEqual(vz0 * cm_per_ft, 135.0, places=3)
        furo = dados.get("folha_com_furo")
        self.assertIsNotNone(furo)
        fx0, fx1, fy0, fy1, fz0, fz1, vx0_f, vx1_f, vz0_f, vz1_f = furo
        self.assertGreater(vx0_f, fx0)
        self.assertLess(vx1_f, fx1)
        self.assertGreater(vz0_f, fz0)
        self.assertLess(vz1_f, fz1)
        # Moldura suave nos 2 lados: 2 aneis x 4 lados x 2 faces = 16 trapezios 45 graus
        mold = dados["molduras_visor"]
        self.assertEqual(len(mold), 16)
        for m in mold:
            self.assertEqual(len(m["pts_xz"]), 4)
            self.assertGreater(m["y1"], m["y0"])

    def test_porta_pivotante_puxador_barra_duplo_arco_e_duplo_v_elevacao(self):
        dados = self.eg._planejar_caixas_porta(
            1.00, 2.10, modelo="pivotante", recuo_pivo_cm=10.0, puxador_comp_cm=80.0, formato_macaneta="quadrada"
        )
        self.assertAlmostEqual(dados["reb_x"], 0.0, places=6)
        self.assertAlmostEqual(dados["metricas"]["recuo_pivo_ft"] * 30.48, 10.0, places=3)
        s2d = dados["simbologia_2d"]
        self.assertEqual(s2d["tipo"], "pivotante")
        # 2 arcos de giro (nariz +Y e calcanhar -Y)
        self.assertEqual(len(s2d["arcos"]), 2)
        # 4 linhas de elevacao: 2 do V maior + 2 do V menor (sem linha vertical central)
        self.assertEqual(len(s2d["linhas_elevacao"]), 4)

        # Batedores: 2 verticais + 2 topos bipartidos sem cruzar a folha fechada [fy0, fy1]
        bats = dados["batedores_pivotante"]
        self.assertEqual(len(bats), 4)
        fy0 = -dados["ft_ft"] * 0.5
        fy1 = dados["ft_ft"] * 0.5
        for b in bats:
            bx0, bx1, by0_b, by1_b, bz0, bz1 = b["box"]
            self.assertGreater(bx1, bx0)
            self.assertGreater(by1_b, by0_b)
            self.assertGreater(bz1, bz0)
            if b["grupo_join"] == "esq":
                self.assertGreater(by0_b, fy1)
            else:
                self.assertLess(by1_b, fy0)

        # Testa puxador barra nos dois formatos (quadrada e redonda) e eixos separados da chave vs barra
        fer_q = self.eg._planejar_puxador_barra_pivotante(0.0, -0.05, 0.05, 1.0, formato="quadrada")
        fer_r = self.eg._planejar_puxador_barra_pivotante(0.0, -0.05, 0.05, 1.0, formato="redonda")
        self.assertGreaterEqual(len(fer_q), 12)
        self.assertGreaterEqual(len(fer_r), 12)
        cils = [x for x in fer_r if x["tipo"] == "cilindro_y"]
        self.assertEqual(len(cils), 6)
        xs_cils = sorted(set([round(c["cx"] * 30.48, 2) for c in cils]))
        self.assertEqual(xs_cils, [-11.5, -4.0])

    def test_ferragens_sem_dobradicas_roseta_quadrada_e_redonda(self):
        pts = self.eg._poligono_chanfrado_xz(0.0, 0.0, 0.2, 0.2, 0.02)
        self.assertEqual(len(pts), 8)
        cm_per_ft = 30.48
        ft_ft = 3.5 * self.eg.CM

        fer_q = self.eg._planejar_ferragens_porta(0.0, -ft_ft * 0.5, ft_ft * 0.5, 0.0, formato="quadrada")
        self.assertEqual(len(fer_q), 14)
        self.assertEqual(len([f for f in fer_q if f["tipo"] == "poly"]), 10)
        self.assertEqual(len([f for f in fer_q if f["tipo"] == "box"]), 4)

        fer_r = self.eg._planejar_ferragens_porta(0.0, -ft_ft * 0.5, ft_ft * 0.5, 0.0, formato="redonda")
        self.assertEqual(len(fer_r), 14)
        cils = [f for f in fer_r if f["tipo"] == "cilindro_y"]
        self.assertEqual(len(cils), 6)
        zs_distintos = sorted(set([round(abs(c["cz"]) * cm_per_ft, 2) for c in cils]))
        self.assertEqual(zs_distintos, [0.0, 7.0])
        xs_broca = sorted(set([round(c["cx"] * cm_per_ft, 2) for c in cils]))
        self.assertEqual(xs_broca, [-5.5])

    def test_simbologia_multi_planta_e_elevacao_abnt(self):
        dados = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="lisa")
        s2d = dados["simbologia_2d"]
        self.assertEqual(s2d["tipo"], "giro")
        rx0, ry0, rx1, ry1 = s2d["folha_rect"]
        self.assertAlmostEqual(rx1 - rx0, dados["ft_ft"], places=6)
        self.assertAlmostEqual(ry0, dados["by1"], places=6)

        p_start, p_end, p_mid = s2d["arco"]
        self.assertAlmostEqual(p_end[0], rx1, places=6)
        self.assertAlmostEqual(p_start[1], ry0, places=6)
        r_start = math.hypot(p_start[0] - rx0, p_start[1] - ry0)
        r_end = math.hypot(p_end[0] - rx0, p_end[1] - ry0)
        r_mid = math.hypot(p_mid[0] - rx0, p_mid[1] - ry0)
        self.assertAlmostEqual(r_start, r_end, places=5)
        self.assertAlmostEqual(r_start, r_mid, places=5)

        linhas_v = s2d["linhas_elevacao"]
        self.assertEqual(len(linhas_v), 2)
        self.assertAlmostEqual(linhas_v[0][1][0], dados["x_l1"], places=6)
        self.assertAlmostEqual(linhas_v[1][1][0], dados["x_l1"], places=6)
        self.assertAlmostEqual(linhas_v[0][1][1], linhas_v[1][1][1], places=6)

        dados_c = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="correr")
        self.assertEqual(dados_c["simbologia_2d"]["tipo"], "correr")
        self.assertIsNone(dados_c["simbologia_2d"]["arco"])
        self.assertEqual(len(dados_c["simbologia_2d"]["linhas_elevacao"]), 3)

    def test_ocultar_em_planta_usa_propriedade_correta_revit_api(self):
        class FakeVis(object):
            def __init__(self):
                self.IsShownInTopBottom = True
                self.IsShownInPlanRCPCut = True

        class FakeExtr(object):
            def __init__(self):
                self._vis = FakeVis()
                self.applied = None

            def GetVisibility(self):
                return self._vis

            def SetVisibility(self, v):
                self.applied = v

        ex_folha = FakeExtr()
        self.eg._ocultar_total_em_planta(ex_folha)
        self.assertIsNotNone(ex_folha.applied)
        self.assertFalse(ex_folha.applied.IsShownInTopBottom)
        self.assertFalse(ex_folha.applied.IsShownInPlanRCPCut)

        ex_marco = FakeExtr()
        self.eg._mostrar_apenas_corte_em_planta(ex_marco)
        self.assertIsNotNone(ex_marco.applied)
        self.assertFalse(ex_marco.applied.IsShownInTopBottom)
        self.assertTrue(ex_marco.applied.IsShownInPlanRCPCut)

    def test_janelas_permanecem_nos_limites(self):
        eps = 1e-6
        for modelo in ("correr_2f", "maxim_ar", "fixa", "basculante"):
            dados = self.eg._planejar_caixas_janela(1.50, 1.20, sill_m=1.10, modelo=modelo)
            W = dados["w_ft"]
            Z0 = dados["z0_ft"]
            Z1 = Z0 + dados["h_ft"]
            for grupo in ("batente", "folha", "vidro"):
                for cx in dados[grupo]:
                    x0, x1, y0, y1, z0, z1 = cx[:6]
                    self.assertGreater(x1, x0)
                    self.assertGreater(y1, y0)
                    self.assertGreater(z1, z0)
                    self.assertGreaterEqual(x0, -W * 0.5 - eps)
                    self.assertLessEqual(x1, W * 0.5 + eps)
                    self.assertGreaterEqual(z0, Z0 - eps)
                    self.assertLessEqual(z1, Z1 + eps)

    def test_selecao_inteligente_rft_multidisco_e_versao(self):
        candidatos = [
            r"C:\ProgramData\Autodesk\RVT 2021\Family Templates\English\Metric Door.rft",
            r"C:\ProgramData\Autodesk\RVT 2025_Backup\Family Templates\Portuguese\Porta métrica.rft",
            r"G:\ProgramData\Autodesk\RVT 2026\Family Templates\Portuguese\Porta métrica.rft",
            r"G:\ProgramData\Autodesk\RVT 2027\Family Templates\Portuguese\Porta métrica.rft",
        ]
        esc_2026 = self.eg._selecionar_melhor_rft(candidatos, versao_revit=2026)
        self.assertEqual(esc_2026, r"G:\ProgramData\Autodesk\RVT 2026\Family Templates\Portuguese\Porta métrica.rft")

        esc_2025 = self.eg._selecionar_melhor_rft(candidatos, versao_revit=2025)
        self.assertEqual(esc_2025, r"C:\ProgramData\Autodesk\RVT 2025_Backup\Family Templates\Portuguese\Porta métrica.rft")

        custom = r"D:\BibliotecaEmpresa\Templates\Porta métrica.rft"
        esc_pref = self.eg._selecionar_melhor_rft(
            candidatos + [custom],
            versao_revit=2026,
            pasta_preferida=r"D:\BibliotecaEmpresa\Templates",
        )
        self.assertEqual(esc_pref, custom)

    def test_criar_param_tipo_familia_sem_builtinparametergroup_revit2026(self):
        class FakeCat(object):
            Id = 123

        class FakeFM(object):
            def __init__(self, fail_all=False):
                self.Parameters = []
                self.fail_all = fail_all
                self.calls = []

            def AddParameter(self, nome, grp, tipo, is_inst):
                self.calls.append((nome, grp, tipo, is_inst))
                if self.fail_all:
                    raise RuntimeError("boom")
                return types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))

            def Set(self, fp, val):
                pass

            def SetFormula(self, fp, f):
                pass

        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.GroupTypeId = types.SimpleNamespace(
            Construction="GRP_CONST",
            Data="GRP_DATA",
            Materials="GRP_MAT",
            Graphics="GRP_GFX",
            Visibility="GRP_VIS",
            Geometry="GRP_GEO",
            Other="GRP_OTH",
        )
        self.eg.SpecTypeId = types.SimpleNamespace(
            Reference=types.SimpleNamespace(Material="SPEC_MAT"),
            Boolean=types.SimpleNamespace(YesNo="SPEC_YN"),
            Length="SPEC_LEN",
            Int=types.SimpleNamespace(Integer="SPEC_INT"),
        )
        try:
            fdoc_ok = types.SimpleNamespace(FamilyManager=FakeFM(fail_all=False))
            self.assertIsNotNone(self.eg._criar_param_tipo_familia(fdoc_ok, "Tipo_Fech", FakeCat()))
            self.assertIsNotNone(self.eg._criar_param_material(fdoc_ok, "Mat_Painel"))
            self.assertIsNotNone(self.eg._criar_param_booleano(fdoc_ok, "Guarn_Ext"))
            self.assertIsNotNone(self.eg._criar_param_visibilidade(fdoc_ok, "Vis_A"))
            self.assertIsNotNone(self.eg._criar_param_comprimento(fdoc_ok, "Largura da Forra", 0.5))
            self.assertIsNotNone(self.eg._criar_param_inteiro(fdoc_ok, "Quantidade de Frisos", 5))

            fdoc_fail = types.SimpleNamespace(FamilyManager=FakeFM(fail_all=True))
            self.assertIsNone(self.eg._criar_param_tipo_familia(fdoc_fail, "Tipo_Fech", FakeCat()))
            self.assertIsNone(self.eg._criar_param_material(fdoc_fail, "Mat_Painel"))
            self.assertIsNone(self.eg._criar_param_booleano(fdoc_fail, "Guarn_Ext"))
            self.assertIsNone(self.eg._criar_param_visibilidade(fdoc_fail, "Vis_A"))
            self.assertIsNone(self.eg._criar_param_comprimento(fdoc_fail, "Largura da Forra", 0.5))
            self.assertIsNone(self.eg._criar_param_inteiro(fdoc_fail, "Quantidade de Frisos", 5))
        finally:
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            else:
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            else:
                delattr(self.eg, "SpecTypeId")

    def test_parametros_dimensao_porta_sem_operadores_proibidos(self):
        class FakeFMRec(object):
            def __init__(self):
                self.Parameters = []
                self.criados = []

            def AddParameter(self, nome, grp, tipo, is_inst):
                p = types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))
                self.Parameters.append(p)
                self.criados.append(nome)
                return p

            def Set(self, fp, val):
                pass

            def SetFormula(self, fp, f):
                pass

        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.GroupTypeId = types.SimpleNamespace(
            Geometry="G", Construction="C", Other="O"
        )
        self.eg.SpecTypeId = types.SimpleNamespace(
            Length="L", Int=types.SimpleNamespace(Integer="I")
        )
        try:
            for mod in (
                "lisa", "frisada", "visor", "pivotante", "correr", "correr_2f",
                "camarao_2f", "camarao_4f", "balcao_giro_2f", "balcao_correr_2f",
            ):
                fm = FakeFMRec()
                fdoc = types.SimpleNamespace(FamilyManager=fm)
                dados = self.eg._planejar_caixas_porta(0.90, 2.10, modelo=mod)
                self.eg._criar_parametros_dimensao_porta(fdoc, mod, dados, {})
                for nome_p in fm.criados:
                    for op_char in ("-", "+", "*", "/", "(", ")"):
                        self.assertNotIn(op_char, nome_p, "Operador {} em nome {}".format(op_char, nome_p))
                self.assertIn("Largura da Forra", fm.criados)
                self.assertIn("Espessura da Folha", fm.criados)
                self.assertIn("Altura da Maçaneta", fm.criados)
        finally:
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            else:
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            else:
                delattr(self.eg, "SpecTypeId")

    def test_nome_elemento_familysymbol_sem_atributo_name_ironpython(self):
        class FakeParam(object):
            def __init__(self, val):
                self._val = val

            def AsString(self):
                return self._val

        class FakeFamilySymbol(object):
            @property
            def Name(self):
                raise AttributeError("Name")

            def get_Parameter(self, bip):
                if bip == "SYMBOL_NAME_PARAM":
                    return FakeParam("Maçaneta e rosetas quadradas - Chave - Cromado")
                return None

        self.eg.BuiltInParameter.SYMBOL_NAME_PARAM = "SYMBOL_NAME_PARAM"
        self.assertEqual(
            self.eg._nome_elemento(FakeFamilySymbol()),
            "Maçaneta e rosetas quadradas - Chave - Cromado",
        )
        self.assertEqual(self.eg._nome_elemento(None), "")

        class FakeElementCls(object):
            class _NameDesc(object):
                def __get__(self, inst, owner=None):
                    if inst is None:
                        return self
                    return "NomeViaElement"

            Name = _NameDesc()

        orig_elem = getattr(self.eg, "Element", None)
        had_elem = hasattr(self.eg, "Element")
        self.eg.Element = FakeElementCls
        try:
            self.assertEqual(self.eg._nome_elemento(FakeFamilySymbol()), "NomeViaElement")
        finally:
            if had_elem:
                self.eg.Element = orig_elem
            else:
                delattr(self.eg, "Element")

    def test_visibilidade_guarnicao_apenas_nivel_alto(self):
        class FakeVisNivel(object):
            def __init__(self):
                self.IsShownInTopBottom = True
                self.IsShownInPlanRCPCut = True
                self.IsShownInCoarse = True
                self.IsShownInMedium = True
                self.IsShownInFine = False

        class FakeExtrNivel(object):
            def __init__(self):
                self._v = FakeVisNivel()
                self.applied = None

            def GetVisibility(self):
                return self._v

            def SetVisibility(self, v):
                self.applied = v

        ex_vert = FakeExtrNivel()
        self.eg._mostrar_corte_apenas_nivel_alto(ex_vert)
        self.assertFalse(ex_vert.applied.IsShownInTopBottom)
        self.assertTrue(ex_vert.applied.IsShownInPlanRCPCut)
        self.assertFalse(ex_vert.applied.IsShownInCoarse)
        self.assertFalse(ex_vert.applied.IsShownInMedium)
        self.assertTrue(ex_vert.applied.IsShownInFine)

        ex_sub_vert = FakeExtrNivel()
        self.eg._mostrar_planta_projecao_nivel_alto(ex_sub_vert)
        self.assertTrue(ex_sub_vert.applied.IsShownInTopBottom)
        self.assertTrue(ex_sub_vert.applied.IsShownInPlanRCPCut)
        self.assertFalse(ex_sub_vert.applied.IsShownInCoarse)
        self.assertFalse(ex_sub_vert.applied.IsShownInMedium)
        self.assertTrue(ex_sub_vert.applied.IsShownInFine)

        ex_topo = FakeExtrNivel()
        self.eg._ocultar_planta_apenas_nivel_alto(ex_topo)
        self.assertFalse(ex_topo.applied.IsShownInTopBottom)
        self.assertFalse(ex_topo.applied.IsShownInPlanRCPCut)
        self.assertFalse(ex_topo.applied.IsShownInCoarse)
        self.assertFalse(ex_topo.applied.IsShownInMedium)
        self.assertTrue(ex_topo.applied.IsShownInFine)

    def test_guarnicoes_marco_4cm_e_diferenciacao_largura_folha_vs_bruta(self):
        cm_per_ft = 30.48
        met4 = self.eg._calcular_metricas_porta_giro(0.80, 2.10, batente_cm=4.0, modelo="lisa")
        self.assertAlmostEqual(met4["w_bruto_ft"] * cm_per_ft, 88.00, places=4)
        self.assertAlmostEqual(met4["h_bruto_ft"] * cm_per_ft, 214.00, places=4)
        self.assertAlmostEqual(met4["guarn_ext_w_ft"] * cm_per_ft, 83.50, places=4)
        self.assertAlmostEqual(met4["guarn_int_w_ft"] * cm_per_ft, 85.50, places=4)

        class FakeParam(object):
            def __init__(self, pid, nome, ro=False):
                self.Id = pid
                self.IsReadOnly = ro
                self.Definition = types.SimpleNamespace(Name=nome)

        fp_w = FakeParam(1, "Largura")
        fp_h = FakeParam(2, "Altura")
        fp_rw = FakeParam(3, "Largura bruta")
        fp_rh = FakeParam(4, "Altura bruta")
        fp_orfao = FakeParam(5, "Largura da estrutura")

        class FakeDim(object):
            def __init__(self, lbl):
                self.FamilyLabel = lbl

        dim_w = FakeDim(fp_w)
        dim_h = FakeDim(fp_h)

        class FakeFM(object):
            def __init__(self):
                self.Parameters = [fp_w, fp_h, fp_rw, fp_rh, fp_orfao]
                self.values = {}
                self.formulas = {}
                self.removed = []

            def get_Parameter(self, bip):
                return {"W": fp_w, "H": fp_h, "RW": fp_rw, "RH": fp_rh}.get(bip)

            def SetFormula(self, fp, f):
                if f is None:
                    self.formulas.pop(fp.Id, None)
                else:
                    self.formulas[fp.Id] = f

            def Set(self, fp, val):
                self.values[fp.Id] = val

            def RemoveParameter(self, fp):
                self.removed.append(fp.Id)

        class FakeCollector(object):
            def __init__(self, d):
                pass

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return [dim_w, dim_h]

        self.eg.BuiltInParameter.DOOR_WIDTH = "W"
        self.eg.BuiltInParameter.DOOR_HEIGHT = "H"
        self.eg.BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM = "RW"
        self.eg.BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM = "RH"

        orig_coll = getattr(self.eg, "FilteredElementCollector", None)
        had_coll = hasattr(self.eg, "FilteredElementCollector")
        orig_dim_cls = getattr(self.eg, "Dimension", None)
        had_dim_cls = hasattr(self.eg, "Dimension")
        self.eg.FilteredElementCollector = FakeCollector
        self.eg.Dimension = FakeDim
        try:
            fm = FakeFM()
            fdoc = types.SimpleNamespace(FamilyManager=fm)
            w_bruto = 0.86 * self.eg.FT
            h_bruto = 2.13 * self.eg.FT
            w_livre = 0.80 * self.eg.FT
            h_livre = 2.10 * self.eg.FT
            info_ab = self.eg._configurar_abertura_parede_porta(fdoc, w_bruto, h_bruto, w_livre, h_livre)
            self.eg._aplicar_formulas_vao_bruto_porta(fdoc, info_ab)

            self.assertTrue(info_ab["revinculou_w"])
            self.assertTrue(info_ab["revinculou_h"])
            self.assertEqual(dim_w.FamilyLabel.Id, fp_rw.Id)
            self.assertEqual(dim_h.FamilyLabel.Id, fp_rh.Id)
            self.assertAlmostEqual(fm.values[fp_w.Id], w_livre, places=6)
            self.assertAlmostEqual(fm.values[fp_h.Id], h_livre, places=6)
            self.assertAlmostEqual(fm.values[fp_rw.Id], w_bruto, places=6)
            self.assertAlmostEqual(fm.values[fp_rh.Id], h_bruto, places=6)
            self.assertEqual(fm.formulas[fp_rw.Id], "Largura + (2 * Espessura do Marco)")
            self.assertEqual(fm.formulas[fp_rh.Id], "Altura + Espessura do Marco")
            self.assertEqual(fm.removed, [5])
        finally:
            if had_coll:
                self.eg.FilteredElementCollector = orig_coll
            elif hasattr(self.eg, "FilteredElementCollector"):
                delattr(self.eg, "FilteredElementCollector")
            if had_dim_cls:
                self.eg.Dimension = orig_dim_cls
            elif hasattr(self.eg, "Dimension"):
                delattr(self.eg, "Dimension")

    def test_guarnicao_chanfro_45_graus_encaixe_exato(self):
        gw = 4.0 * self.eg.CM
        ge = 1.0 * self.eg.CM
        vw = 83.5 * self.eg.CM
        vh = 211.75 * self.eg.CM
        pecas = self.eg._planejar_guarnicao_chanfro_45(vw, vh, gw_ft=gw, ge_ft=ge)
        self.assertEqual(len(pecas), 3)
        self.assertEqual([p["peca"] for p in pecas], ["vert", "vert", "topo"])
        for p in pecas:
            self.assertEqual(len(p["pts_xz"]), 4)
        self.assertEqual(pecas[0]["pts_xz"][3], pecas[2]["pts_xz"][3])
        self.assertEqual(pecas[0]["pts_xz"][2], pecas[2]["pts_xz"][0])
        dx = abs(pecas[0]["pts_xz"][2][0] - pecas[0]["pts_xz"][3][0])
        dz = abs(pecas[0]["pts_xz"][3][1] - pecas[0]["pts_xz"][2][1])
        self.assertAlmostEqual(dx, gw, places=6)
        self.assertAlmostEqual(dz, gw, places=6)

        dados = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="lisa")
        c45 = dados["guarnicoes_chanfro_45"]
        self.assertEqual(len(c45), 6)
        self.assertEqual(len([x for x in c45 if x["lado"] == "int"]), 3)
        self.assertEqual(len([x for x in c45 if x["lado"] == "ext"]), 3)

    def test_aplicar_subcat_curva_usa_graphics_style_em_symbolic_curve(self):
        class FakeGS(object):
            pass

        gs_obj = FakeGS()

        class FakeSubcat(object):
            def GetGraphicsStyle(self, gst):
                return gs_obj

        class FakeSymbolicCurve(object):
            def __init__(self):
                self._sub = None

            @property
            def Subcategory(self):
                return self._sub

            @Subcategory.setter
            def Subcategory(self, val):
                if not isinstance(val, FakeGS):
                    raise TypeError("Esperado GraphicsStyle")
                self._sub = val

        orig_gst = getattr(self.eg, "GraphicsStyleType", None)
        had_gst = hasattr(self.eg, "GraphicsStyleType")
        self.eg.GraphicsStyleType = types.SimpleNamespace(Projection="PROJ")
        try:
            sc = FakeSymbolicCurve()
            ok = self.eg._aplicar_subcat_curva(sc, FakeSubcat())
            self.assertTrue(ok)
            self.assertIs(sc.Subcategory, gs_obj)
            self.assertFalse(self.eg._aplicar_subcat_curva(sc, None))
        finally:
            if had_gst:
                self.eg.GraphicsStyleType = orig_gst
            elif hasattr(self.eg, "GraphicsStyleType"):
                delattr(self.eg, "GraphicsStyleType")

    def test_criar_extrusao_xz_com_furo_gera_dois_loops(self):
        class FakeXYZ(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        class FakeCurveArray(object):
            def __init__(self):
                self.curves = []

            def Append(self, c):
                self.curves.append(c)

        class FakeCurveArrArray(object):
            def __init__(self):
                self.arrays = []

            def Append(self, ca):
                self.arrays.append(ca)

        capturado = {}

        class FakeFamilyCreate(object):
            def NewExtrusion(self, solid, caa, sp, prof):
                capturado["solid"] = solid
                capturado["caa"] = caa
                capturado["prof"] = prof
                return types.SimpleNamespace(get_Parameter=lambda bip: None)

        fdoc = types.SimpleNamespace(FamilyCreate=FakeFamilyCreate())
        origs = {}
        mocks = {
            "XYZ": types.SimpleNamespace(
                __call__=lambda x, y, z: FakeXYZ(x, y, z),
                BasisY=FakeXYZ(0.0, 1.0, 0.0),
            ),
            "Line": types.SimpleNamespace(CreateBound=lambda a, b: (a, b)),
            "CurveArray": FakeCurveArray,
            "CurveArrArray": FakeCurveArrArray,
            "Plane": types.SimpleNamespace(CreateByNormalAndOrigin=lambda n, o: (n, o)),
            "SketchPlane": types.SimpleNamespace(Create=lambda doc, pl: pl),
        }
        # Preserve XYZ class constructor + BasisY attribute
        class FakeXYZCls(object):
            BasisY = FakeXYZ(0.0, 1.0, 0.0)

            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        mocks["XYZ"] = FakeXYZCls
        for k, v in mocks.items():
            origs[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            ex = self.eg._criar_extrusao_xz_com_furo(
                fdoc, -1.2, 1.2, 0.02, 6.8, -0.7, 0.7, 4.4, 6.2, -0.05, 0.05, ancorar_y_zero=False
            )
            self.assertIsNotNone(ex)
            self.assertTrue(capturado["solid"])
            self.assertEqual(len(capturado["caa"].arrays), 2)
            self.assertEqual(len(capturado["caa"].arrays[0].curves), 4)
            self.assertEqual(len(capturado["caa"].arrays[1].curves), 4)
        finally:
            for k, (had, val) in origs.items():
                if had:
                    setattr(self.eg, k, val)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

    def test_porta_correr_1f_trilho_bando_e_concha(self):
        dados = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="correr")
        cm_per_ft = 30.48
        self.assertAlmostEqual(dados["metricas"]["folha_w_ft"] * cm_per_ft, 85.0, places=3)
        folha_cx = dados["folha"][0]
        self.assertGreater(folha_cx[2], dados["by1"])
        self.assertAlmostEqual(dados["ferragem_rot_z"], math.pi, places=5)
        trilhos = dados["trilho_sistema"]
        self.assertGreaterEqual(len(trilhos), 5)
        trilho_principal = trilhos[0]["box"]
        self.assertAlmostEqual((trilho_principal[1] - trilho_principal[0]) * cm_per_ft, 170.0, places=2)
        self.assertEqual(len(self.eg.CONCHA_TIPOS), 2)
        con_q = self.eg._planejar_fechadura_concha_correr(0.0, -0.05, 0.05, 1.0, formato="quadrada")
        con_r = self.eg._planejar_fechadura_concha_correr(0.0, -0.05, 0.05, 1.0, formato="redonda")
        self.assertGreaterEqual(len(con_q), 8)
        self.assertGreaterEqual(len([x for x in con_r if x["tipo"] == "cilindro_y"]), 2)

    def test_porta_correr_2f_duas_folhas_moldura_vidro_e_transpasse(self):
        dados = self.eg._planejar_caixas_porta(1.60, 2.10, modelo="correr_2f")
        cm_per_ft = 30.48
        self.assertEqual(dados["metricas"]["n_folhas"], 2)
        self.assertAlmostEqual(dados["metricas"]["folha_w_ft"] * cm_per_ft, 83.5, places=3)
        self.assertEqual(len(dados["folhas_com_furo"]), 2)
        self.assertEqual(len(dados["vidro"]), 2)
        f1, f2 = dados["folhas_com_furo"][0], dados["folhas_com_furo"][1]
        self.assertGreater(f1[1], f2[0])
        self.assertAlmostEqual((f1[1] - f2[0]) * cm_per_ft, 7.0, places=2)
        v1, v2 = dados["vidro"][0], dados["vidro"][1]
        self.assertLess(v1[3], 0.0)
        self.assertGreater(v2[2], 0.0)
        self.assertEqual(len(dados["trilho_sistema"]), 1)
        self.assertEqual(dados["trilho_sistema"][0]["grupo_join"], "soleira")
        s2d = dados["simbologia_2d"]
        self.assertEqual(s2d["tipo"], "correr_2f")
        self.assertEqual(len(s2d["folhas_polys"]), 2)
        self.assertEqual(len(s2d["linhas_elevacao"]), 3)

    def test_portas_camarao_2f_e_4f_folhas_articuladas_e_chevron_2d(self):
        d2 = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="camarao_2f")
        self.assertEqual(len(d2["folha"]), 2)
        self.assertEqual(len(d2["trilho_sistema"]), 0)
        self.assertEqual(len(d2["simbologia_2d"]["folhas_polys"]), 2)
        self.assertEqual(len(d2["simbologia_2d"]["linhas_elevacao"]), 4)
        self.assertEqual(len(d2["simbologia_2d"]["linhas_elevacao_solidas"]), 6)
        self.assertEqual(len(d2["simbologia_2d"]["linhas_planta_tracejadas"]), 0)
        # Chevron a 45 graus sem invadir a forra (-w_livre/2)
        p1_cam, p2_cam = d2["simbologia_2d"]["folhas_polys"][0], d2["simbologia_2d"]["folhas_polys"][1]
        min_x_cam = min(pt[0] for poly in (p1_cam, p2_cam) for pt in poly)
        self.assertGreaterEqual(min_x_cam, -0.5 * d2["w_livre_ft"] - 1e-6)
        polys45, tr45 = self.eg._par_camarao_polys_2d(-1.0, 1.0, 1.0, 0.1, y_eixo=0.0, ang_graus=45.0)
        self.assertIsNone(tr45)
        self.assertAlmostEqual(polys45[0][1][1] - polys45[0][0][1], polys45[0][1][0] - polys45[0][0][0], places=6)
        # Encontro quina com quina na face traseira, sem cruzamento das quinas frontais
        self.assertAlmostEqual(polys45[0][1][0], polys45[1][0][0], places=6)
        self.assertAlmostEqual(polys45[0][1][1], polys45[1][0][1], places=6)
        self.assertLess(polys45[0][2][0], polys45[0][1][0])
        self.assertLess(polys45[0][1][0], polys45[1][3][0])
        # Fechamento reto a 0 grau lado a lado dentro do vao
        polys0, _ = self.eg._par_camarao_polys_2d(-1.0, 1.0, 1.0, 0.1, y_eixo=0.0, ang_graus=0.0)
        self.assertAlmostEqual(polys0[0][0][0], -1.0, places=6)
        self.assertAlmostEqual(polys0[0][1][0], 0.0, places=6)
        self.assertAlmostEqual(polys0[1][0][0], 0.0, places=6)
        self.assertAlmostEqual(polys0[1][1][0], 1.0, places=6)
        for pt_z in polys0[0] + polys0[1]:
            self.assertGreaterEqual(pt_z[1], -0.05 - 1e-6)
            self.assertLessEqual(pt_z[1], 0.05 + 1e-6)
        # Elevacao 2F: Folha 1 aponta para X=0 e Folha 2 para +w_livre/2
        ev2 = d2["simbologia_2d"]["linhas_elevacao"]
        self.assertAlmostEqual(ev2[0][1][0], 0.0, places=6)
        self.assertAlmostEqual(ev2[2][1][0], 0.5 * d2["w_livre_ft"], places=6)

        d4 = self.eg._planejar_caixas_porta(1.60, 2.10, modelo="camarao_4f")
        self.assertEqual(len(d4["folha"]), 4)
        self.assertEqual(len(d4["trilho_sistema"]), 0)
        self.assertEqual(len(d4["simbologia_2d"]["folhas_polys"]), 4)
        self.assertEqual(len(d4["simbologia_2d"]["linhas_elevacao"]), 8)
        self.assertEqual(len(d4["simbologia_2d"]["linhas_elevacao_solidas"]), 12)
        self.assertEqual(len(d4["simbologia_2d"]["linhas_planta_tracejadas"]), 0)
        ev4 = d4["simbologia_2d"]["linhas_elevacao"]
        self.assertAlmostEqual(ev4[0][1][0], -0.25 * d4["w_livre_ft"], places=6)
        self.assertAlmostEqual(ev4[2][1][0], 0.0, places=6)
        self.assertAlmostEqual(ev4[4][1][0], 0.0, places=6)
        self.assertAlmostEqual(ev4[6][1][0], 0.25 * d4["w_livre_ft"], places=6)

    def test_ui_unidades_todas_em_centimetros_e_migracao_prefs(self):
        self.assertNotIn("(m)", self.eg.XAML_ESQUADRIAS)
        self.assertIn("Largura (cm):", self.eg.XAML_ESQUADRIAS)
        self.assertIn("Altura (cm):", self.eg.XAML_ESQUADRIAS)
        self.assertIn("Peitoril (cm):", self.eg.XAML_ESQUADRIAS)
        self.assertIn("Folha × Alt. Maçaneta (cm):", self.eg.XAML_ESQUADRIAS)
        self.assertEqual(self.eg._migrar_para_cm_texto("1,10", "110"), "110")
        self.assertEqual(self.eg._migrar_para_cm_texto("0,80", "80"), "80")
        self.assertEqual(self.eg._migrar_para_cm_texto("110", "110"), "110")
        self.assertEqual(self.eg._migrar_para_cm_texto(None, "110"), "110")

    def test_nomes_familia_e_tipos_formato_print2(self):
        self.assertEqual(self.eg._nome_tipo_esquadria(0.80, 2.10), "80x210 cm")
        self.assertEqual(self.eg._slug_tipo_esquadria(0.80, 2.10), "80x210cm")
        for mod_k, _ in self.eg.PORTA_MODELOS:
            nf = self.eg._nome_familia_esquadria("porta", mod_k)
            self.assertTrue(nf.startswith("AutoBIM_"))
            self.assertNotIn("OC_", nf)
            self.assertNotIn("80x210", nf)
        for mod_j, _ in self.eg.JANELA_MODELOS:
            nf_j = self.eg._nome_familia_esquadria("janela", mod_j)
            self.assertTrue(nf_j.startswith("AutoBIM_"))
            self.assertNotIn("OC_", nf_j)

    def test_configurar_abertura_parede_porta_idempotente_multitipo(self):
        class FakeParam(object):
            def __init__(self, pid, nome, ro=False):
                self.Id = pid
                self.IsReadOnly = ro
                self.Definition = types.SimpleNamespace(Name=nome)

        fp_w = FakeParam(1, "Largura")
        fp_h = FakeParam(2, "Altura")
        fp_rw = FakeParam(3, "Largura bruta")
        fp_rh = FakeParam(4, "Altura bruta")

        class FakeDim(object):
            def __init__(self, lbl):
                self.FamilyLabel = lbl

        dim_w = FakeDim(fp_w)
        dim_h = FakeDim(fp_h)

        class FakeFM(object):
            def __init__(self):
                self.Parameters = [fp_w, fp_h, fp_rw, fp_rh]
                self.values = {}

            def get_Parameter(self, bip):
                return {"W": fp_w, "H": fp_h, "RW": fp_rw, "RH": fp_rh}.get(bip)

            def SetFormula(self, fp, f):
                pass

            def Set(self, fp, val):
                self.values[fp.Id] = val

        class FakeCollector(object):
            def __init__(self, d):
                pass

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return [dim_w, dim_h]

        self.eg.BuiltInParameter.DOOR_WIDTH = "W"
        self.eg.BuiltInParameter.DOOR_HEIGHT = "H"
        self.eg.BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM = "RW"
        self.eg.BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM = "RH"

        orig_coll = getattr(self.eg, "FilteredElementCollector", None)
        had_coll = hasattr(self.eg, "FilteredElementCollector")
        orig_dim_cls = getattr(self.eg, "Dimension", None)
        had_dim_cls = hasattr(self.eg, "Dimension")
        self.eg.FilteredElementCollector = FakeCollector
        self.eg.Dimension = FakeDim
        try:
            fm = FakeFM()
            fdoc = types.SimpleNamespace(FamilyManager=fm)
            for w_m in (0.70, 0.80, 0.90):
                met = self.eg._calcular_metricas_porta_giro(w_m, 2.10, modelo="lisa")
                self.eg._configurar_abertura_parede_porta(
                    fdoc, met["w_bruto_ft"], met["h_bruto_ft"], met["w_livre_ft"], met["h_livre_ft"]
                )
                self.assertEqual(dim_w.FamilyLabel.Id, fp_rw.Id)
                self.assertEqual(dim_h.FamilyLabel.Id, fp_rh.Id)
                self.assertAlmostEqual(fm.values[fp_w.Id], met["w_livre_ft"], places=6)
                self.assertAlmostEqual(fm.values[fp_h.Id], met["h_livre_ft"], places=6)
                self.assertAlmostEqual(fm.values[fp_rw.Id], met["w_bruto_ft"], places=6)
        finally:
            if had_coll:
                self.eg.FilteredElementCollector = orig_coll
            elif hasattr(self.eg, "FilteredElementCollector"):
                delattr(self.eg, "FilteredElementCollector")
            if had_dim_cls:
                self.eg.Dimension = orig_dim_cls
            elif hasattr(self.eg, "Dimension"):
                delattr(self.eg, "Dimension")

    def test_preparar_tipos_familia_cria_todos_tipos_e_remove_sobras_template(self):
        class FakeType(object):
            def __init__(self, nome):
                self.Name = nome

        class FakeFMTypes(object):
            def __init__(self):
                t0 = FakeType("Tipo 1")
                t_extra = FakeType("SobraTemplate")
                self.Types = [t0, t_extra]
                self.CurrentType = t0

            def RenameCurrentType(self, nm):
                self.CurrentType.Name = nm

            def NewType(self, nm):
                t_new = FakeType(nm)
                self.Types.append(t_new)
                self.CurrentType = t_new

            def DeleteCurrentType(self):
                self.Types.remove(self.CurrentType)
                self.CurrentType = self.Types[0] if self.Types else None

        fm = FakeFMTypes()
        nomes = ["70x210 cm", "80x210 cm", "90x210 cm"]
        mapa = self.eg._preparar_tipos_familia(fm, nomes)
        self.assertEqual([t.Name for t in fm.Types], nomes)
        self.assertEqual(sorted(mapa.keys()), sorted(nomes))

    def test_associar_param_e_material_usam_metodo_correto_revit_api(self):
        src_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_path, "r", encoding="utf-8") as f:
            codigo = f.read()
        self.assertNotIn("AssociateElementParameterToFamilyParam(", codigo)
        self.assertGreaterEqual(codigo.count("AssociateElementParameterToFamilyParameter("), 2)

        class FakeElemParam(object):
            def __init__(self, nome):
                self.Definition = types.SimpleNamespace(Name=nome)
                self.IsReadOnly = False
                self.val = None

            def Set(self, v):
                self.val = v

        class FakeFM(object):
            def __init__(self):
                self.Parameters = []
                self.associacoes = []

            def AddParameter(self, nome, grp, tipo, is_inst):
                p = types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))
                self.Parameters.append(p)
                return p

            def Set(self, fp, val):
                pass

            def SetFormula(self, fp, f):
                pass

            def CanElementParameterBeAssociated(self, p):
                return True

            def AssociateElementParameterToFamilyParameter(self, p, fam_p):
                self.associacoes.append((p.Definition.Name, fam_p.Definition.Name))

        p_vis_el = FakeElemParam("IS_VISIBLE_PARAM")
        p_ft_el = FakeElemParam("ELEM_FAMILY_AND_TYPE_PARAM")
        p_mat_el = FakeElemParam("MATERIAL_ID_PARAM")
        p_str_el = FakeElemParam("Folha_Y0")

        class FakeElem(object):
            def get_Parameter(self, bip):
                if bip == "BIP_VIS":
                    return p_vis_el
                if bip == "BIP_FAT":
                    return p_ft_el
                if bip == "BIP_MAT":
                    return p_mat_el
                return None

            def LookupParameter(self, nm):
                if nm == "Folha_Y0":
                    return p_str_el
                return None

        fm = FakeFM()
        fdoc = types.SimpleNamespace(FamilyManager=fm)
        elem = FakeElem()
        fam_vis = types.SimpleNamespace(Definition=types.SimpleNamespace(Name="Ativo_80x210cm"))
        fam_ft = types.SimpleNamespace(Definition=types.SimpleNamespace(Name="Tipo de Folha"))
        fam_mat = types.SimpleNamespace(Definition=types.SimpleNamespace(Name="Material do Painel"))
        fam_y0 = types.SimpleNamespace(Definition=types.SimpleNamespace(Name="Folha_Y0"))

        self.eg.BuiltInParameter.IS_VISIBLE_PARAM = "BIP_VIS"
        self.eg.BuiltInParameter.ELEM_FAMILY_AND_TYPE_PARAM = "BIP_FAT"
        self.eg.BuiltInParameter.ELEM_TYPE_PARAM = "BIP_TYPE"
        self.eg.BuiltInParameter.MATERIAL_ID_PARAM = "BIP_MAT"

        self.eg._associar_visibilidade(fdoc, elem, fam_vis)
        self.assertTrue(self.eg._associar_tipo_instancia_aninhada(fdoc, elem, fam_ft))
        self.assertTrue(self.eg._associar_param_elemento(fdoc, elem, "Folha_Y0", fam_y0))
        self.eg._aplicar_mat_e_subcat(fdoc, elem, fam_mat, types.SimpleNamespace(Id=99))

        self.assertIn(("IS_VISIBLE_PARAM", "Ativo_80x210cm"), fm.associacoes)
        self.assertIn(("ELEM_FAMILY_AND_TYPE_PARAM", "Tipo de Folha"), fm.associacoes)
        self.assertIn(("Folha_Y0", "Folha_Y0"), fm.associacoes)
        self.assertIn(("MATERIAL_ID_PARAM", "Material do Painel"), fm.associacoes)
        self.assertEqual(p_mat_el.val, 99)

        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.GroupTypeId = types.SimpleNamespace(
            Geometry="G", Construction="C", Graphics="GFX", Constraints="CN", Other="O"
        )
        self.eg.SpecTypeId = types.SimpleNamespace(
            Length="L", Angle="A", Int=types.SimpleNamespace(Integer="I")
        )
        try:
            fm_d = FakeFM()
            fdoc_d = types.SimpleNamespace(FamilyManager=fm_d)
            dados_d = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="lisa")
            p_dim = self.eg._criar_parametros_dimensao_porta(fdoc_d, "lisa", dados_d, {})
            defs_map = {fp.Definition.Name: val for fp, val in p_dim["_defaults"]}
            for req in (
                "Largura da Forra",
                "Espessura da Folha",
                "Altura da Maçaneta",
                "Espessura do Marco",
                "Largura da Guarnição",
                "Espessura da Guarnição",
            ):
                self.assertIn(req, defs_map)
                self.assertGreater(defs_map[req], 0.0)
        finally:
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            elif hasattr(self.eg, "GroupTypeId"):
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            elif hasattr(self.eg, "SpecTypeId"):
                delattr(self.eg, "SpecTypeId")

    def test_grupo_other_usa_forge_type_id_vazio(self):
        class FakeForgeTypeId(object):
            def __init__(self, val):
                self.TypeId = val

        orig_ft = getattr(self.eg, "ForgeTypeId", None)
        orig_grp = getattr(self.eg, "GroupTypeId", None)
        had_ft = hasattr(self.eg, "ForgeTypeId")
        had_grp = hasattr(self.eg, "GroupTypeId")
        self.eg.ForgeTypeId = FakeForgeTypeId
        self.eg.GroupTypeId = types.SimpleNamespace(
            Geometry="G_GEO", Construction="G_CONST", Graphics="G_GFX"
        )
        try:
            grp_other = self.eg._obter_grupo_forge("other")
            self.assertIsInstance(grp_other, FakeForgeTypeId)
            self.assertEqual(grp_other.TypeId, "")
            self.assertEqual(self.eg._obter_grupo_forge("geometry"), "G_GEO")
            self.assertEqual(self.eg._obter_grupo_forge("construction"), "G_CONST")
            self.assertEqual(self.eg._obter_grupo_forge("graphics"), "G_GFX")
        finally:
            if had_ft:
                self.eg.ForgeTypeId = orig_ft
            elif hasattr(self.eg, "ForgeTypeId"):
                delattr(self.eg, "ForgeTypeId")
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            elif hasattr(self.eg, "GroupTypeId"):
                delattr(self.eg, "GroupTypeId")

    def test_arquitetura_caminho_a_sem_flags_vis_ou_subfamilias_por_tamanho(self):
        src_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_path, "r", encoding="utf-8") as f:
            codigo = f.read()
        for obsoleto in (
            "VisAbert_",
            "VisFech_",
            "VisGInt_",
            "VisGExt_",
            "VisProj_",
            "Tipo de Abertura em Planta",
            "AutoBIM_Sub_Painel_{}_{}.rfa",
            "AutoBIM_Sub_GuarnicaoInt_{}_{}.rfa",
            "AutoBIM_Sub_GuarnicaoExt_{}_{}.rfa",
            "AutoBIM_Sub_AberturaPlanta_{}_{}.rfa",
        ):
            self.assertNotIn(obsoleto, codigo)
        self.assertIn("AutoBIM_Sub_Guarnicao.rfa", codigo)
        self.assertIn("AutoBIM_Sub_Painel_{}.rfa", codigo)
        self.assertIn("AutoBIM_Sub_AberturaPlanta_{}.rfa", codigo)

        class FakeFMRec(object):
            def __init__(self):
                self.Parameters = []
                self.grupos = {}
                self.formulas = {}

            def AddParameter(self, nome, grp, tipo, is_inst):
                p = types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))
                self.Parameters.append(p)
                self.grupos[nome] = grp
                return p

            def Set(self, fp, val):
                pass

            def SetFormula(self, fp, f):
                self.formulas[fp.Definition.Name] = f

        class FakeForgeTypeId(object):
            def __init__(self, val):
                self.TypeId = val

        orig_ft = getattr(self.eg, "ForgeTypeId", None)
        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_ft = hasattr(self.eg, "ForgeTypeId")
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.ForgeTypeId = FakeForgeTypeId
        self.eg.GroupTypeId = types.SimpleNamespace(Geometry="G", Construction="C", Graphics="GFX", Constraints="CN")
        self.eg.SpecTypeId = types.SimpleNamespace(Length="L", Angle="A", Int=types.SimpleNamespace(Integer="I"))
        try:
            for mod in (
                "lisa", "frisada", "visor", "pivotante", "correr", "correr_2f",
                "camarao_2f", "camarao_4f", "balcao_giro_2f", "balcao_correr_2f",
            ):
                fm = FakeFMRec()
                fdoc = types.SimpleNamespace(FamilyManager=fm)
                dados = self.eg._planejar_caixas_porta(0.90, 2.10, modelo=mod)
                self.eg._criar_parametros_dimensao_porta(fdoc, mod, dados, {})
                # Auxiliares internos devem ir para Outros (ForgeTypeId("")) e nao poluir Cotas ("G")
                for aux_nm in ("Folha_Largura", "Folha_Altura", "Forra_Meia_Pos", "Guarn_Int_Largura", "Guarn_Ext_Largura"):
                    self.assertIn(aux_nm, fm.formulas)
                    self.assertIsInstance(fm.grupos[aux_nm], FakeForgeTypeId)
                    self.assertEqual(fm.grupos[aux_nm].TypeId, "")
                # Formulas livres de literais de unidade e separadores decimais
                for nome_p, f_str in fm.formulas.items():
                    self.assertIsNone(re.search(r"\d+[.,]\d+", f_str), "Decimal em formula {}: {}".format(nome_p, f_str))
                    self.assertIsNone(re.search(r"\b\d+\s*(cm|mm|m)\b", f_str), "Unidade em formula {}: {}".format(nome_p, f_str))
        finally:
            if had_ft:
                self.eg.ForgeTypeId = orig_ft
            elif hasattr(self.eg, "ForgeTypeId"):
                delattr(self.eg, "ForgeTypeId")
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            elif hasattr(self.eg, "GroupTypeId"):
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            elif hasattr(self.eg, "SpecTypeId"):
                delattr(self.eg, "SpecTypeId")

    def test_criar_rp_x_y_z_regenera_antes_de_cotar_e_preserva_rp_em_erro_cota(self):
        class FakeVec(object):
            def __init__(self, x, y, z):
                self.X = float(x)
                self.Y = float(y)
                self.Z = float(z)

        class FakeXYZCls(object):
            BasisZ = FakeVec(0.0, 0.0, 1.0)
            BasisY = FakeVec(0.0, 1.0, 0.0)

            def __new__(cls, x, y, z):
                return FakeVec(x, y, z)

        class FakeLineCls(object):
            @staticmethod
            def CreateBound(p0, p1):
                return (p0, p1)

        class FakeRefArr(object):
            def __init__(self):
                self.items = []

            def Append(self, ref):
                self.items.append(ref)

        class FakeRP(object):
            def __init__(self, name):
                self.name = name

            def GetReference(self):
                return "REF:" + self.name

        class FakeDoc(object):
            def __init__(self, fail_dim=False):
                self.eventos = []
                self.fail_dim = fail_dim
                self.FamilyCreate = self

            def NewReferencePlane(self, p0, p1, cut, view):
                rp = FakeRP("rp_%d" % len(self.eventos))
                self.eventos.append(("rp", rp))
                return rp

            def Regenerate(self):
                self.eventos.append(("regen", None))

            def NewLinearDimension(self, view, line, ra):
                self.eventos.append(("dim", view))
                if self.fail_dim:
                    raise RuntimeError("falha simulada")
                return types.SimpleNamespace(FamilyLabel=None)

        attrs = ("XYZ", "Line", "ReferenceArray")
        saved = {k: (hasattr(self.eg, k), getattr(self.eg, k, None)) for k in attrs}
        self.eg.XYZ = FakeXYZCls
        self.eg.Line = FakeLineCls
        self.eg.ReferenceArray = FakeRefArr
        try:
            v_plan = types.SimpleNamespace(Name="Plan")
            v_elev = types.SimpleNamespace(Name="Front", ViewDirection=FakeVec(0.0, -1.0, 0.0))
            rp_cx = FakeRP("cx")
            rp_cy = FakeRP("cy")
            rp_cz = FakeRP("cz")
            fp = types.SimpleNamespace(Id=1)

            for fn, args in [
                (self.eg._criar_rp_x, (v_elev, v_plan, rp_cx, 1.5, fp, 0.0)),
                (self.eg._criar_rp_y, (v_plan, rp_cy, 0.25, fp, 0.0)),
                (self.eg._criar_rp_z, (v_elev, rp_cz, 6.8, fp, 0.0)),
            ]:
                doc_ok = FakeDoc(fail_dim=False)
                rp_out = fn(doc_ok, *args)
                self.assertIsNotNone(rp_out)
                self.assertEqual([ev[0] for ev in doc_ok.eventos], ["rp", "regen", "dim"])

                doc_err = FakeDoc(fail_dim=True)
                rp_keep = fn(doc_err, *args)
                self.assertIsNotNone(rp_keep)
                self.assertEqual([ev[0] for ev in doc_err.eventos], ["rp", "regen", "dim"])
        finally:
            for k, (had, val) in saved.items():
                if had:
                    setattr(self.eg, k, val)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

    def test_encontrar_planos_nativos_porta_identifica_left_right_top(self):
        class FakeRP(object):
            def __init__(self, nome, nx, ny, nz, bx, by, bz):
                self.nome = nome
                self.Normal = types.SimpleNamespace(X=nx, Y=ny, Z=nz)
                self.BubbleEnd = types.SimpleNamespace(X=bx, Y=by, Z=bz)

        xb = 1.41076
        hb = 7.0538
        rps = [
            FakeRP("CentroX", 1.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            FakeRP("CentroY", 0.0, 1.0, 0.0, 0.0, 0.0, 0.0),
            FakeRP("Left", 1.0, 0.0, 0.0, -xb, 0.0, 0.0),
            FakeRP("Right", 1.0, 0.0, 0.0, xb, 0.0, 0.0),
            FakeRP("Top", 0.0, 0.0, 1.0, 0.0, 0.0, hb),
        ]

        class FakeFEC(object):
            def __init__(self, doc):
                self.doc = doc

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return rps

        saved_fec = (hasattr(self.eg, "FilteredElementCollector"), getattr(self.eg, "FilteredElementCollector", None))
        saved_rp = (hasattr(self.eg, "ReferencePlane"), getattr(self.eg, "ReferencePlane", None))
        self.eg.FilteredElementCollector = FakeFEC
        self.eg.ReferencePlane = FakeRP
        try:
            rp_l, rp_r, rp_t = self.eg._encontrar_planos_nativos_porta(object(), xb, hb)
            self.assertEqual(rp_l.nome, "Left")
            self.assertEqual(rp_r.nome, "Right")
            self.assertEqual(rp_t.nome, "Top")
        finally:
            if saved_fec[0]:
                self.eg.FilteredElementCollector = saved_fec[1]
            elif hasattr(self.eg, "FilteredElementCollector"):
                delattr(self.eg, "FilteredElementCollector")
            if saved_rp[0]:
                self.eg.ReferencePlane = saved_rp[1]
            elif hasattr(self.eg, "ReferencePlane"):
                delattr(self.eg, "ReferencePlane")

    def test_travar_extrusao_xz_alinha_planar_faces_em_planta_e_elevacao(self):
        criados_opts = []

        class FakeOptions(object):
            def __init__(self):
                self.ComputeReferences = False
                self.IncludeNonVisibleObjects = False
                criados_opts.append(self)

        class FakeFace(object):
            def __init__(self, ref, nx, ny, nz, ox, oy, oz):
                self.Reference = ref
                self.FaceNormal = types.SimpleNamespace(X=nx, Y=ny, Z=nz)
                self.Origin = types.SimpleNamespace(X=ox, Y=oy, Z=oz)

        faces = [
            FakeFace("F_L", -1.0, 0.0, 0.0, -1.0, 0.0, 1.0),
            FakeFace("F_R", 1.0, 0.0, 0.0, 1.0, 0.0, 1.0),
            FakeFace("F_T", 0.0, 0.0, 1.0, 0.0, 0.0, 6.9),
            FakeFace("F_B", 0.0, 0.0, -1.0, 0.0, 0.0, 0.0),
        ]
        extr = types.SimpleNamespace(
            get_Geometry=lambda o: [types.SimpleNamespace(Faces=faces)],
            Sketch=types.SimpleNamespace(Profile=[]),
        )
        alinhamentos = []

        class FakeDoc(object):
            def __init__(self):
                self.FamilyCreate = self

            def NewAlignment(self, view, r_rp, r_face):
                alinhamentos.append((view.Name, r_rp, r_face))

        rp = lambda nome: types.SimpleNamespace(GetReference=lambda n=nome: "RP:" + n)
        v_plan = types.SimpleNamespace(Name="Planta")
        v_elev = types.SimpleNamespace(Name="Frontal")

        saved_opts = (hasattr(self.eg, "Options"), getattr(self.eg, "Options", None))
        self.eg.Options = FakeOptions
        try:
            qtd = self.eg._travar_extrusao_xz(
                FakeDoc(),
                v_plan,
                v_elev,
                extr,
                [(-1.0, rp("L")), (1.0, rp("R"))],
                [(0.0, rp("B")), (6.9, rp("T"))],
            )
            self.assertEqual(qtd, 4)
            self.assertTrue(criados_opts and criados_opts[0].ComputeReferences)
            self.assertIn(("Planta", "RP:L", "F_L"), alinhamentos)
            self.assertIn(("Planta", "RP:R", "F_R"), alinhamentos)
            self.assertIn(("Frontal", "RP:T", "F_T"), alinhamentos)
            self.assertIn(("Frontal", "RP:B", "F_B"), alinhamentos)
        finally:
            if saved_opts[0]:
                self.eg.Options = saved_opts[1]
            elif hasattr(self.eg, "Options"):
                delattr(self.eg, "Options")

    def test_marco_monolitico_xy_e_travar_extrusao_xyz(self):
        dados_lisa = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="lisa")
        self.assertEqual(len(dados_lisa["batente_montantes_xy"]), 2)
        for m in dados_lisa["batente_montantes_xy"]:
            self.assertEqual(len(m["pts_xy"]), 6)

        class FakeOptions(object):
            def __init__(self):
                self.ComputeReferences = False
                self.IncludeNonVisibleObjects = False

        class FakeFace(object):
            def __init__(self, ref, nx, ny, nz, ox, oy, oz):
                self.Reference = ref
                self.FaceNormal = types.SimpleNamespace(X=nx, Y=ny, Z=nz)
                self.Origin = types.SimpleNamespace(X=ox, Y=oy, Z=oz)

        faces = [
            FakeFace("FX", 1.0, 0.0, 0.0, -1.0, 0.0, 1.0),
            FakeFace("FY", 0.0, -1.0, 0.0, 0.0, 0.25, 1.0),
            FakeFace("FZ", 0.0, 0.0, 1.0, 0.0, 0.0, 7.0),
        ]
        extr = types.SimpleNamespace(get_Geometry=lambda o: [types.SimpleNamespace(Faces=faces)])
        alinhamentos = []

        class FakeDoc(object):
            def __init__(self):
                self.FamilyCreate = self

            def NewAlignment(self, view, r_rp, r_face):
                alinhamentos.append((view.Name, r_rp, r_face))

        rp = lambda nome: types.SimpleNamespace(GetReference=lambda n=nome: "RP:" + n)
        saved_opts = (hasattr(self.eg, "Options"), getattr(self.eg, "Options", None))
        self.eg.Options = FakeOptions
        try:
            qtd = self.eg._travar_extrusao_xyz(
                FakeDoc(),
                types.SimpleNamespace(Name="Planta"),
                types.SimpleNamespace(Name="Frontal"),
                extr,
                [(-1.0, rp("X"))],
                [(0.25, rp("Y"))],
                [(7.0, rp("Z"))],
            )
            self.assertEqual(qtd, 3)
            self.assertIn(("Planta", "RP:X", "FX"), alinhamentos)
            self.assertIn(("Planta", "RP:Y", "FY"), alinhamentos)
            self.assertIn(("Frontal", "RP:Z", "FZ"), alinhamentos)
        finally:
            if saved_opts[0]:
                self.eg.Options = saved_opts[1]
            elif hasattr(self.eg, "Options"):
                delattr(self.eg, "Options")

    def test_correr_1f_peca_lateral_e_correr_2f_rebaixo_e_planta_fechada(self):
        d1 = self.eg._planejar_caixas_porta(0.80, 2.10, modelo="correr")
        laterais = [x for x in d1["trilho_sistema"] if x.get("peca") == "lateral_correr"]
        self.assertEqual(len(laterais), 1)
        self.assertEqual(len(laterais[0]["pts_xy"]), 6)
        self.assertAlmostEqual(laterais[0]["z0"], 0.0, places=5)
        self.assertGreater(laterais[0]["z1"], d1["z_l1"])
        s1 = d1["simbologia_2d"]
        self.assertEqual(len(s1["linhas_planta_tracejadas"]), 2)
        self.assertGreater(s1["seta"][0][1], d1["by1"] + 5.0 * self.eg.CM)

        d2 = self.eg._planejar_caixas_porta(1.60, 2.10, modelo="correr_2f")
        self.assertGreater(d2["reb_2f_x"], 0.0)
        for m in d2["batente_montantes_xy"]:
            self.assertEqual(len(m["pts_xy"]), 6)
        s2 = d2["simbologia_2d"]
        self.assertEqual(s2["linhas_planta_tracejadas"], [])
        self.assertGreater(s2["folhas_polys"][0][1][0], s2["folhas_polys"][1][0][0])

    def test_portas_balcao_giro_2f_e_correr_2f_grid_e_simbologia(self):
        cm_per_ft = 30.48
        dg = self.eg._planejar_caixas_porta(
            1.60, 2.50, modelo="balcao_giro_2f", grid_cols=2, grid_rows=5, balcao_mold_cm=10.0, balcao_trav_cm=4.0
        )
        self.assertEqual(dg["metricas"]["n_folhas"], 2)
        self.assertEqual(dg["metricas"]["grid_cols"], 2)
        self.assertEqual(dg["metricas"]["grid_rows"], 5)
        self.assertEqual(len(dg["folhas_com_furo"]), 2)
        self.assertEqual(len(dg["vidro"]), 2)
        # Cada folha 2x5 possui 1 travessa vertical e 4 travessas horizontais => 10 travessas no total
        self.assertEqual(len(dg["travessas_grid"]), 10)
        for m in dg["batente_montantes_xy"]:
            self.assertEqual(len(m["pts_xy"]), 6)
        s2g = dg["simbologia_2d"]
        self.assertEqual(s2g["tipo"], "balcao_giro_2f")
        self.assertEqual(len(s2g["arcos"]), 2)
        self.assertEqual(len(s2g["folhas_polys"]), 2)
        self.assertEqual(len(s2g["linhas_elevacao"]), 4)

        dc = self.eg._planejar_caixas_porta(
            2.00, 2.50, modelo="balcao_correr_2f", grid_cols=2, grid_rows=5, balcao_mold_cm=10.0, balcao_trav_cm=4.0
        )
        self.assertEqual(dc["metricas"]["n_folhas"], 2)
        self.assertAlmostEqual(dc["metricas"]["folha_w_ft"] * cm_per_ft, 105.0, places=3)
        self.assertAlmostEqual(dc["metricas"]["transpasse_ft"], dc["metricas"]["mold_folha_ft"], places=6)
        self.assertGreater(dc["reb_2f_x"], 0.0)
        self.assertEqual(len(dc["folhas_com_furo"]), 2)
        f1_b, f2_b = dc["folhas_com_furo"][0], dc["folhas_com_furo"][1]
        self.assertAlmostEqual(f1_b[7], f2_b[0], places=6)
        self.assertAlmostEqual(f1_b[1], f2_b[6], places=6)
        self.assertIsNotNone(dc.get("ferragem_pos_esq"))
        self.assertEqual(len(dc["travessas_grid"]), 10)
        self.assertEqual(len(dc["trilho_sistema"]), 1)
        self.assertEqual(dc["trilho_sistema"][0]["grupo_join"], "soleira")
        s2c = dc["simbologia_2d"]
        self.assertEqual(s2c["tipo"], "balcao_correr_2f")
        self.assertEqual(s2c["linhas_planta_tracejadas"], [])
        self.assertEqual(len(s2c["folhas_polys"]), 2)

    def test_balcao_correr_fechadura_concha_transpasse_moldura_e_balcao_giro_2d_puro(self):
        chamadas = []

        class FakeTx(object):
            def __init__(self, doc, nome):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def Start(self):
                pass

            def Commit(self):
                pass

        class FakeSDoc(object):
            def __init__(self):
                self.FamilyManager = types.SimpleNamespace(CurrentType=None, NewType=lambda n: None)

            def Regenerate(self):
                pass

            def SaveAs(self, p, o):
                pass

            def Close(self, save):
                pass

        fake_app = types.SimpleNamespace(NewFamilyDocument=lambda p: FakeSDoc())
        origs = {}
        mocks = {
            "Transaction": FakeTx,
            "SaveAsOptions": lambda: types.SimpleNamespace(OverwriteExistingFile=False),
            "_limpar_geometria_nativa_rft": lambda d: None,
            "_garantir_nao_compartilhada": lambda d: None,
            "_obter_ou_criar_material": lambda *a, **kw: None,
            "_criar_param_material": lambda *a, **kw: None,
            "_construir_pecas_ferragem": lambda *a, **kw: chamadas.append(("build", len(a[1]))),
            "_planejar_fechadura_concha_correr": lambda *a, **kw: chamadas.append("concha") or [{"tipo": "box"}],
            "_planejar_ferragens_porta": lambda *a, **kw: chamadas.append("macaneta") or [{"tipo": "box"}],
        }
        for k, v in mocks.items():
            origs[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            self.eg._construir_subfamilia_fechadura_formato(
                fake_app, "fake.rft", "out.rfa", 0.12, "quadrada", u"Concha", modelo="balcao_correr_2f"
            )
            self.assertIn("concha", chamadas)
            self.assertNotIn("macaneta", chamadas)
        finally:
            for k, (had, val) in origs.items():
                if had:
                    setattr(self.eg, k, val)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

        class FakeFMTrans(object):
            def __init__(self):
                self.Parameters = []
                self.formulas = {}

            def AddParameter(self, nome, grp, tipo, is_inst):
                p = types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))
                self.Parameters.append(p)
                return p

            def Set(self, fp, val):
                pass

            def SetFormula(self, fp, f):
                self.formulas[fp.Definition.Name] = f

        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.GroupTypeId = types.SimpleNamespace(Geometry="G", Construction="C", Graphics="GFX", Constraints="CN")
        self.eg.SpecTypeId = types.SimpleNamespace(Length="L", Angle="A", Int=types.SimpleNamespace(Integer="I"))
        try:
            for mod in ("correr_2f", "balcao_correr_2f"):
                fm_t = FakeFMTrans()
                fdoc_t = types.SimpleNamespace(FamilyManager=fm_t)
                dados_t = self.eg._planejar_caixas_porta(2.00, 2.10, modelo=mod)
                self.eg._criar_parametros_dimensao_porta(fdoc_t, mod, dados_t, {})
                self.assertEqual(fm_t.formulas.get("Transpasse Central"), "Largura da Moldura da Folha")
        finally:
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            elif hasattr(self.eg, "GroupTypeId"):
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            elif hasattr(self.eg, "SpecTypeId"):
                delattr(self.eg, "SpecTypeId")

        src_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_path, "r", encoding="utf-8") as f:
            codigo = f.read()
        ini = codigo.index('elif modelo == "balcao_giro_2f":', codigo.index("def _construir_subfamilia_abertura_planta"))
        fim = codigo.index('elif modelo in ("camarao_2f", "camarao_4f"):', ini)
        bloco_bg = codigo[ini:fim]
        self.assertNotIn("_criar_solido_planta_2d", bloco_bg)
        self.assertNotIn("_criar_extrusao_poligono_xy", bloco_bg)
        self.assertIn("_desenhar_folha_giro_2d", bloco_bg)

    def test_extrusao_poligono_xy_garante_profundidade_minima_short_curve_tolerance(self):
        class FakeXYZ(object):
            BasisZ = None

            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = float(x), float(y), float(z)

            def DistanceTo(self, outro):
                return math.sqrt((self.X - outro.X) ** 2 + (self.Y - outro.Y) ** 2 + (self.Z - outro.Z) ** 2)

        FakeXYZ.BasisZ = FakeXYZ(0.0, 0.0, 1.0)

        class FakeCurveArray(object):
            def __init__(self):
                self.curves = []

            def Append(self, c):
                self.curves.append(c)

        class FakeCurveArrArray(object):
            def __init__(self):
                self.arrays = []

            def Append(self, ca):
                self.arrays.append(ca)

        capturado = []

        class FakeFamilyCreate(object):
            def NewExtrusion(self, solid, caa, sp, prof):
                capturado.append(prof)
                return types.SimpleNamespace(get_Parameter=lambda bip: None)

        fdoc = types.SimpleNamespace(FamilyCreate=FakeFamilyCreate())
        origs = {}
        mocks = {
            "XYZ": FakeXYZ,
            "Line": types.SimpleNamespace(CreateBound=lambda a, b: (a, b)),
            "CurveArray": FakeCurveArray,
            "CurveArrArray": FakeCurveArrArray,
            "Plane": types.SimpleNamespace(CreateByNormalAndOrigin=lambda n, o: (n, o)),
            "SketchPlane": types.SimpleNamespace(Create=lambda doc, pl: pl),
        }
        for k, v in mocks.items():
            origs[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            pts = [(0.0, 0.0), (1.0, 0.0), (1.0, 0.1), (0.0, 0.1)]
            ex = self.eg._criar_extrusao_poligono_xy(fdoc, pts, 0.0, 0.6 * self.eg.MM)
            self.assertIsNotNone(ex)
            self.assertEqual(len(capturado), 1)
            # ShortCurveTolerance do Revit (~1/32" = 0.00260417 ft): minimo 1.0 mm (~0.0032808 ft)
            self.assertGreaterEqual(capturado[0], 1.0 * self.eg.MM - 1e-9)
            self.assertGreater(capturado[0], 1.0 / (32.0 * 12.0))
        finally:
            for k, (had, val) in origs.items():
                if had:
                    setattr(self.eg, k, val)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

        src_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_path, "r", encoding="utf-8") as f:
            codigo = f.read()
        self.assertNotIn("0.6 * MM", codigo)

    def test_parametros_angulo_instancia_2d_3d_giro_balcao_e_camarao(self):
        class FakeFMAng(object):
            def __init__(self):
                self.Parameters = []
                self.grupos = {}
                self.instancias = {}
                self.tipos = {}
                self.formulas = {}
                self.valores = {}

            def AddParameter(self, nome, grp, tipo, is_inst):
                p = types.SimpleNamespace(Definition=types.SimpleNamespace(Name=nome))
                self.Parameters.append(p)
                self.grupos[nome] = grp
                self.instancias[nome] = bool(is_inst)
                self.tipos[nome] = tipo
                return p

            def Set(self, fp, val):
                self.valores[fp.Definition.Name] = val

            def SetFormula(self, fp, f):
                self.formulas[fp.Definition.Name] = f

        class FakeForgeTypeId(object):
            def __init__(self, val):
                self.TypeId = val

        orig_ft = getattr(self.eg, "ForgeTypeId", None)
        orig_grp = getattr(self.eg, "GroupTypeId", None)
        orig_spec = getattr(self.eg, "SpecTypeId", None)
        had_ft = hasattr(self.eg, "ForgeTypeId")
        had_grp = hasattr(self.eg, "GroupTypeId")
        had_spec = hasattr(self.eg, "SpecTypeId")
        self.eg.ForgeTypeId = FakeForgeTypeId
        self.eg.GroupTypeId = types.SimpleNamespace(Geometry="G", Construction="C", Graphics="GFX", Constraints="CN")
        self.eg.SpecTypeId = types.SimpleNamespace(Length="L", Angle="A", Int=types.SimpleNamespace(Integer="I"))
        try:
            for mod in ("lisa", "frisada", "visor", "pivotante", "balcao_giro_2f", "camarao_2f", "camarao_4f"):
                fm = FakeFMAng()
                fdoc = types.SimpleNamespace(FamilyManager=fm)
                dados = self.eg._planejar_caixas_porta(1.20 if "2f" in mod or "4f" in mod else 0.80, 2.10, modelo=mod)
                p_dim = self.eg._criar_parametros_dimensao_porta(fdoc, mod, dados, {})
                ext = p_dim["extras"]
                self.assertIn("ang_3d", ext)
                self.assertIn("ang_2d", ext)
                self.assertTrue(fm.instancias[u"Ângulo de Abertura 3D"])
                self.assertTrue(fm.instancias[u"Ângulo de Abertura 2D"])
                self.assertEqual(fm.grupos[u"Ângulo de Abertura 3D"], "CN")
                self.assertEqual(fm.grupos[u"Ângulo de Abertura 2D"], "GFX")
                self.assertEqual(fm.tipos[u"Ângulo de Abertura 3D"], "A")
                self.assertEqual(fm.tipos[u"Ângulo de Abertura 2D"], "A")
                self.assertAlmostEqual(fm.valores[u"Ângulo de Abertura 3D"], 0.0, places=6)
                esp_2d = math.radians(45.0) if mod in ("camarao_2f", "camarao_4f") else math.radians(90.0)
                self.assertAlmostEqual(fm.valores[u"Ângulo de Abertura 2D"], esp_2d, places=6)

                self.assertIn(u"Base_Off_Rot", fm.valores)
                aux_inst = [
                    u"Ang_Bruto_3D", u"Ang_3D_Efet", u"Rot3D_Tip_X", u"Rot3D_Tip_Y",
                ]
                if mod in ("balcao_giro_2f", "camarao_4f"):
                    aux_inst.append(u"Rot3D_Tip_X_Dir")
                if mod in ("camarao_2f", "camarao_4f"):
                    aux_inst.extend([u"Rot3D_Fim_X", u"Rot3D_Fim_Y"])
                if mod == "camarao_4f":
                    aux_inst.append(u"Rot3D_Fim_X_Dir")
                for nm_a in aux_inst:
                    self.assertTrue(fm.instancias[nm_a], u"{} deve ser instancia em {}".format(nm_a, mod))
                    if nm_a in fm.formulas:
                        self.assertNotRegex(fm.formulas[nm_a], r"\d+[.,]\d+")
                self.assertIn("cos(Ang_3D_Efet)", fm.formulas[u"Rot3D_Tip_X"])
                self.assertIn("sin(Ang_3D_Efet)", fm.formulas[u"Rot3D_Tip_Y"])
                self.assertIn("Base_Off_Rot", fm.formulas[u"Rot3D_Tip_X"])
                if mod == "pivotante":
                    self.assertIn("Raio_Pivo_Maior", fm.formulas[u"Rot3D_Tip_X"])
                    self.assertIn("Raio_Pivo_Maior", fm.formulas[u"Rot3D_Tip_Y"])
                if mod in ("camarao_2f", "camarao_4f"):
                    self.assertIn("Espessura da Folha", fm.formulas[u"Rot3D_Fim_X"])
                    self.assertIn("Espessura da Folha", fm.formulas[u"Rot3D_Fim_Y"])

            for mod_sem in ("correr", "correr_2f", "balcao_correr_2f"):
                fm = FakeFMAng()
                fdoc = types.SimpleNamespace(FamilyManager=fm)
                dados = self.eg._planejar_caixas_porta(1.60 if "2f" in mod_sem else 0.90, 2.10, modelo=mod_sem)
                self.eg._criar_parametros_dimensao_porta(fdoc, mod_sem, dados, {})
                self.assertNotIn(u"Ângulo de Abertura 3D", fm.instancias)
                self.assertNotIn(u"Ângulo de Abertura 2D", fm.instancias)

            src_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
            with open(src_path, "r", encoding="utf-8") as f:
                codigo = f.read()
            self.assertNotIn("IsReferenceLine = True", codigo)
            self.assertNotIn(u"1° / 10", codigo)
            self.assertIn("ChangeToReferenceLine()", codigo)
            self.assertIn("_configurar_silenciador_avisos", codigo)
            bloco_host = codigo[codigo.index("def _construir_familia_rfa_multitipo"):]
            self.assertNotIn("_criar_reference_line_xy", bloco_host)
            self.assertNotIn("_alinhar_instancia_reference_line", bloco_host)
            self.assertIn("AutoBIM_Sub_Concha_Camarao_Quadrada.rfa", bloco_host)
            ini_abert = codigo.index("def _construir_subfamilia_abertura_planta")
            fim_abert = codigo.index("def _configurar_abertura_parede_porta")
            bloco_abert = codigo[ini_abert:fim_abert]
            self.assertIn("Ang_2D_Arco", bloco_abert)
            self.assertIn("Vis_Arco_2D", bloco_abert)
            ini_cam = codigo.index('elif modelo in ("camarao_2f", "camarao_4f"):', ini_abert)
            fim_cam = codigo.index('elif modelo == "pivotante":', ini_cam)
            bloco_cam = codigo[ini_cam:fim_cam]
            self.assertIn("Base_Off_2D", bloco_cam)
            self.assertIn("_aplicar_formulas_diferidas(fm, formulas_cam_2d)", bloco_cam)
            self.assertIn("_desenhar_folha_giro_2d", bloco_cam)
            self.assertIn("Folha_Cam_2D_W", bloco_cam)
        finally:
            if had_ft:
                self.eg.ForgeTypeId = orig_ft
            elif hasattr(self.eg, "ForgeTypeId"):
                delattr(self.eg, "ForgeTypeId")
            if had_grp:
                self.eg.GroupTypeId = orig_grp
            elif hasattr(self.eg, "GroupTypeId"):
                delattr(self.eg, "GroupTypeId")
            if had_spec:
                self.eg.SpecTypeId = orig_spec
            elif hasattr(self.eg, "SpecTypeId"):
                delattr(self.eg, "SpecTypeId")

    def test_silenciador_avisos_e_lote_cotas_regenera_uma_vez(self):
        deletados = []
        msgs = [
            types.SimpleNamespace(GetSeverity=lambda: "WARN", id=1),
            types.SimpleNamespace(GetSeverity=lambda: "ERR", id=2),
            types.SimpleNamespace(GetSeverity=lambda: "WARN", id=3),
        ]
        accessor = types.SimpleNamespace(
            GetFailureMessages=lambda: msgs,
            DeleteWarning=lambda m: deletados.append(m.id),
        )
        orig_sev = getattr(self.eg, "FailureSeverity", None)
        orig_res = getattr(self.eg, "FailureProcessingResult", None)
        had_sev = hasattr(self.eg, "FailureSeverity")
        had_res = hasattr(self.eg, "FailureProcessingResult")
        self.eg.FailureSeverity = types.SimpleNamespace(Warning="WARN", Error="ERR")
        self.eg.FailureProcessingResult = types.SimpleNamespace(Continue=42)
        try:
            prep_holder = {}
            fho = types.SimpleNamespace(SetFailuresPreprocessor=lambda p: prep_holder.setdefault("p", p))
            tx = types.SimpleNamespace(
                GetFailureHandlingOptions=lambda: fho,
                SetFailureHandlingOptions=lambda opts: prep_holder.setdefault("applied", opts),
            )
            self.eg._configurar_silenciador_avisos(tx)
            self.assertIn("p", prep_holder)
            self.assertIn("applied", prep_holder)
            res = prep_holder["p"].PreprocessFailures(accessor)
            self.assertEqual(res, 42)
            self.assertEqual(deletados, [1, 3])
        finally:
            if had_sev:
                self.eg.FailureSeverity = orig_sev
            elif hasattr(self.eg, "FailureSeverity"):
                delattr(self.eg, "FailureSeverity")
            if had_res:
                self.eg.FailureProcessingResult = orig_res
            elif hasattr(self.eg, "FailureProcessingResult"):
                delattr(self.eg, "FailureProcessingResult")

        class FakeVecL(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = float(x), float(y), float(z)

        class FakeXYZL(object):
            BasisZ = FakeVecL(0.0, 0.0, 1.0)

            def __new__(cls, x, y, z):
                return FakeVecL(x, y, z)

        class FakeRefArrL(object):
            def __init__(self):
                self.items = []

            def Append(self, ref):
                self.items.append(ref)

        class FakeRPL(object):
            def __init__(self, nm):
                self.nm = nm

            def GetReference(self):
                return "REF:" + self.nm

        class FakeDocLote(object):
            def __init__(self):
                self.regens = 0
                self.dims = 0
                self.rps = 0
                self.FamilyCreate = self

            def NewReferencePlane(self, p0, p1, cut, view):
                self.rps += 1
                return FakeRPL("rp_%d" % self.rps)

            def NewLinearDimension(self, view, line, ra):
                self.dims += 1
                return types.SimpleNamespace(FamilyLabel=None)

            def Regenerate(self):
                self.regens += 1

        attrs = ("XYZ", "Line", "ReferenceArray")
        saved = {k: (hasattr(self.eg, k), getattr(self.eg, k, None)) for k in attrs}
        self.eg.XYZ = FakeXYZL
        self.eg.Line = types.SimpleNamespace(CreateBound=lambda a, b: (a, b))
        self.eg.ReferenceArray = FakeRefArrL
        try:
            doc_l = FakeDocLote()
            v_plan = types.SimpleNamespace(Name="Plan")
            rp0_x = FakeRPL("cx")
            rp0_y = FakeRPL("cy")
            fp = types.SimpleNamespace(Id=10)
            lote = []
            self.eg._criar_rp_x(doc_l, None, v_plan, rp0_x, 1.0, fp, 0.0, lote_cotas=lote)
            self.eg._criar_rp_x(doc_l, None, v_plan, rp0_x, 2.0, fp, 0.0, lote_cotas=lote)
            self.eg._criar_rp_y(doc_l, v_plan, rp0_y, 1.5, fp, 0.0, lote_cotas=lote)
            self.eg._criar_rp_y(doc_l, v_plan, rp0_y, 2.5, fp, 0.0, lote_cotas=lote)
            self.assertEqual(doc_l.regens, 0)
            self.assertEqual(doc_l.dims, 0)
            self.assertEqual(len(lote), 4)
            self.eg._finalizar_lote_cotas(doc_l, lote)
            self.assertEqual(doc_l.regens, 1)
            self.assertEqual(doc_l.dims, 4)
            self.assertEqual(len(lote), 0)
        finally:
            for k, (had, val) in saved.items():
                if had:
                    setattr(self.eg, k, val)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

    def test_compatibilidade_ironpython_e_xaml_nova_ui_esquadrias(self):
        import xml.etree.ElementTree as ET

        arquivos = [
            os.path.join(LIB_DIR, "Snippets", "_viewport3d_wpf.py"),
            os.path.join(LIB_DIR, "Snippets", "_esquadrias_preview.py"),
            os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py"),
        ]
        for p in arquivos:
            self.assertTrue(os.path.exists(p), "Arquivo ausente: " + p)
            with open(p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + p)
            texto = raw.decode("utf-8")
            tree = ast.parse(texto, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + p)
            self.assertNotIn("oficina criativa", texto.lower())
            self.assertIsNone(re.search(r"\bOC_", texto))

        xaml = self.eg.XAML_ESQUADRIAS
        root = ET.fromstring(xaml.encode("utf-8"))
        proibidos_tag = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proibidos_attr = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag_local = elem.tag.split("}")[-1]
            if tag_local in proibidos_tag:
                for attr in elem.attrib:
                    attr_local = attr.split("}")[-1]
                    self.assertNotIn(attr_local, proibidos_attr, "Atributo {} proibido em {}".format(attr_local, tag_local))

        for ctrl_id in (
            "Viewport3D", "sld_abertura", "btn_abrir_galeria",
            "btn_prev_elev", "btn_prev_planta", "btn_prev_3d", "lbl_resumo_familia",
            "Janelas (21)", "ck_pingadeira", "pnl_bandeira", "tb_bandeira_alt",
        ):
            self.assertIn(ctrl_id, xaml)

    def test_viewport3d_funcoes_puras_camera_e_malhas(self):
        import Snippets._viewport3d_wpf as vp3d

        pos, look, up = vp3d.calcular_camera_esferica((0.0, 0.0, 3.0), 0.1, 45.0, 120.0)
        self.assertAlmostEqual(math.hypot(look[0], look[1], look[2]), 1.0, places=5)
        self.assertGreater(pos[2], 3.0)
        # Pitch limitado a 85 graus e distancia minima 0.5
        dist_calc = math.hypot(pos[0], pos[1], pos[2] - 3.0)
        self.assertAlmostEqual(dist_calc, 0.5, places=5)
        self.assertAlmostEqual(math.hypot(up[0], up[1], up[2]), 1.0, places=5)

        p_box, i_box = vp3d.malha_caixa_3d(0.0, 1.0, 0.0, 2.0, 0.0, 3.0)
        self.assertEqual(len(p_box), 24)
        self.assertEqual(len(i_box), 36)

        pts_l = [(0.0, 0.0), (2.0, 0.0), (2.0, 0.5), (0.5, 0.5), (0.5, 2.0), (0.0, 2.0)]
        p_xy, i_xy = vp3d.malha_poligono_xy_3d(pts_l, 0.0, 5.0)
        self.assertGreaterEqual(len(p_xy), 12)
        self.assertGreater(len(i_xy), 12)
        self.assertTrue(all(0 <= idx < len(p_xy) for idx in i_xy))

        pts_xz = [(0.0, 0.0), (1.0, 0.0), (0.8, 0.2), (0.2, 0.2)]
        p_xz, i_xz = vp3d.malha_poligono_xz_3d(pts_xz, -0.1, 0.1)
        self.assertGreaterEqual(len(p_xz), 8)
        self.assertTrue(all(0 <= idx < len(p_xz) for idx in i_xz))

        rot = vp3d.rotacionar_malha_z([(1.0, 0.0, 2.0)], 0.0, 0.0, math.pi * 0.5)
        self.assertAlmostEqual(rot[0][0], 0.0, places=5)
        self.assertAlmostEqual(rot[0][1], 1.0, places=5)
        self.assertAlmostEqual(rot[0][2], 2.0, places=5)

        tr = vp3d.transladar_malha([(1.0, 2.0, 3.0)], 2.0, -1.0, 0.5)
        self.assertEqual(tr, [(3.0, 1.0, 3.5)])

    def test_esquadrias_preview_cenas_resumo_e_pngs(self):
        import Snippets._esquadrias_preview as prev

        self.assertEqual(len(prev.CATALOGO_ESQUADRIAS_GALERIA), 31)
        self.assertEqual(len([x for x in prev.CATALOGO_ESQUADRIAS_GALERIA if x[0] == "porta"]), 10)
        janelas_gal = [x[1] for x in prev.CATALOGO_ESQUADRIAS_GALERIA if x[0] == "janela"]
        self.assertEqual(len(janelas_gal), 21)
        self.assertEqual(janelas_gal, self.eg.ORDEM_MODELOS_JANELA)

        for cat_i, mod_i, _, _, _ in prev.CATALOGO_ESQUADRIAS_GALERIA:
            c0 = prev.coletar_cena_esquadria(cat_i, mod_i, {"guarnicao": True}, abertura_frac=0.0)
            c1 = prev.coletar_cena_esquadria(cat_i, mod_i, {"guarnicao": True}, abertura_frac=1.0)
            self.assertGreater(len(c0["solidos_3d"]), 2)
            self.assertGreater(len(c1["solidos_3d"]), 2)
            png_e = prev.renderizar_elevacao_png(c0, 180, 160)
            png_p = prev.renderizar_planta_2d_png(c0, 180, 160)
            png_m = prev.gerar_miniatura_modelo_png(cat_i, mod_i, tamanho_px=64)
            for png in (png_e, png_p, png_m):
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(png), 100)

        c_com_g = prev.coletar_cena_esquadria("porta", "lisa", {"guarnicao": True}, abertura_frac=0.0)
        c_sem_g = prev.coletar_cena_esquadria("porta", "lisa", {"guarnicao": False}, abertura_frac=0.0)
        self.assertGreater(len(c_com_g["solidos_3d"]), len(c_sem_g["solidos_3d"]))

        c_balc = prev.coletar_cena_esquadria(
            "porta", "balcao_giro_2f", {"grid_cols": 3, "grid_rows": 4}, abertura_frac=0.5
        )
        self.assertEqual(len(c_balc["plano"]["travessas_grid"]), 2 * (2 + 3))

        res = prev.montar_resumo_criacao("porta", "lisa", [(0.70, 2.10), (0.80, 2.10), (0.90, 2.10)], {})
        self.assertTrue(res["nome_familia"].endswith(".rfa"))
        self.assertEqual(res["qtd_tipos"], 3)
        self.assertIn("80x210 cm", res["tipos_texto"])

        res_j = prev.montar_resumo_criacao("janela", "correr_3f", None, {})
        self.assertEqual(res_j["qtd_tipos"], 3)
        self.assertIn("180x120 cm", res_j["tipos_texto"])
        self.assertIn("240x120 cm", res_j["tipos_texto"])
        self.assertIn("240x160 cm", res_j["tipos_texto"])
        self.assertIn("5 subfamílias aninhadas", res_j["arquitetura"])

        rot_j = prev.formatar_rotulo_catalogo_padrao("janela", "correr_3f")
        self.assertIn("180×120", rot_j)
        self.assertIn("240×160", rot_j)

        png_elev = prev.renderizar_elevacao_png(c_com_g, 240, 220)
        png_plan = prev.renderizar_planta_2d_png(c_com_g, 240, 220)
        png_mini = prev.gerar_miniatura_modelo_png("porta", "visor", tamanho_px=64)
        for png in (png_elev, png_plan, png_mini):
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(png), 100)

    def test_janelas_preview_opcoes_pingadeira_guarnicao_bandeira_e_animacao_3d(self):
        import Snippets._esquadrias_preview as prev

        c_base = prev.coletar_cena_esquadria(
            "janela", "correr_2f", {"guarnicao": False, "tem_pingadeira": False}, abertura_frac=0.0
        )
        c_g = prev.coletar_cena_esquadria(
            "janela", "correr_2f", {"guarnicao": True, "tem_pingadeira": False}, abertura_frac=0.0
        )
        c_gp = prev.coletar_cena_esquadria(
            "janela", "correr_2f", {"guarnicao": True, "tem_pingadeira": True}, abertura_frac=0.0
        )
        self.assertEqual(len(c_g["solidos_3d"]), len(c_base["solidos_3d"]) + 1)
        self.assertEqual(len(c_gp["solidos_3d"]), len(c_g["solidos_3d"]) + 1)
        # Alisar deve ficar estritamente fora da face interna (+Y) da parede (bd_w >= 12 cm -> by1 >= 6 cm)
        bd_w = max(float(c_g["plano"]["bd_ft"]), 12.0 * (1.0 / 30.48))
        by1_w = bd_w * 0.5
        alisar_solido = c_g["solidos_3d"][2]
        ys_alisar = [pt[1] for pt in alisar_solido["posicoes"]]
        self.assertGreaterEqual(min(ys_alisar), by1_w - 1e-5)

        for mod_b in ("giro_band_sup_3f", "maxim_ar_band_inf_1f"):
            c_30 = prev.coletar_cena_esquadria("janela", mod_b, {"bandeira_alt_cm": 30.0}, abertura_frac=0.0)
            c_50 = prev.coletar_cena_esquadria("janela", mod_b, {"bandeira_alt_cm": 50.0}, abertura_frac=0.0)
            tb30 = c_30["plano"]["travessa_bandeira"]
            tb50 = c_50["plano"]["travessa_bandeira"]
            self.assertIsNotNone(tb30)
            self.assertIsNotNone(tb50)
            self.assertNotAlmostEqual(tb30[4], tb50[4], places=3)

        modelos_moveis = (
            "correr_2f",
            "correr_3f",
            "correr_4f_veneziana_2vias",
            "maxim_ar_3f",
            "giro_band_sup_2f_veneziana",
            "guilhotina_2f",
            "pivotante_1f",
            "oscilobatente_1f",
            "basculante",
        )
        for mod_m in modelos_moveis:
            c0 = prev.coletar_cena_esquadria("janela", mod_m, {}, abertura_frac=0.0)
            c1 = prev.coletar_cena_esquadria("janela", mod_m, {}, abertura_frac=1.0)
            p0 = [tuple(round(v, 4) for v in pt) for s in c0["solidos_3d"] for pt in s["posicoes"]]
            p1 = [tuple(round(v, 4) for v in pt) for s in c1["solidos_3d"] for pt in s["posicoes"]]
            self.assertNotEqual(p0, p1, "Folha movel nao se moveu em {}".format(mod_m))

        cf0 = prev.coletar_cena_esquadria("janela", "fixa", {}, abertura_frac=0.0)
        cf1 = prev.coletar_cena_esquadria("janela", "fixa", {}, abertura_frac=1.0)
        self.assertEqual(cf0["rotulo_abertura"], u"Fixa")
        self.assertEqual(
            [s["posicoes"] for s in cf0["solidos_3d"]],
            [s["posicoes"] for s in cf1["solidos_3d"]],
        )

    def test_sd_pointf_array_envolve_em_array_dotnet_e_sem_listas_diretas(self):
        import Snippets._esquadrias_preview as prev

        class FakePointF(object):
            def __init__(self, x, y):
                self.X, self.Y = x, y

        class FakeArrayFactory(object):
            def __getitem__(self, item_type):
                def _builder(seq):
                    return ("DOTNET_ARRAY", item_type, list(seq))
                return _builder

        orig_sd = prev.SD
        orig_arr = prev.Array
        prev.SD = types.SimpleNamespace(PointF=FakePointF)
        prev.Array = FakeArrayFactory()
        try:
            res = prev._sd_pointf_array([(10, 20), (30, 40), (50, 60)])
            self.assertEqual(res[0], "DOTNET_ARRAY")
            self.assertIs(res[1], FakePointF)
            self.assertEqual(len(res[2]), 3)
            self.assertEqual((res[2][0].X, res[2][0].Y), (10.0, 20.0))
        finally:
            prev.SD = orig_sd
            prev.Array = orig_arr

        prev_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_preview.py")
        with open(prev_path, "r", encoding="utf-8") as f:
            codigo = f.read()
        self.assertIn("Array[SD.PointF]", codigo)
        self.assertEqual(codigo.count("SD.PointF("), 1)

    def test_catalogo_21_modelos_janela_nomes_e_especificacoes(self):
        esperados = [
            "correr_2f",
            "correr_2f_veneziana",
            "correr_3f",
            "correr_3f_2vias_lat",
            "correr_4f_2vias",
            "correr_4f_veneziana_2vias",
            "correr_5f",
            "maxim_ar",
            "maxim_ar_2f",
            "maxim_ar_3f",
            "maxim_ar_4f",
            "maxim_ar_band_inf_1f",
            "giro_2f",
            "giro_band_sup_2f_veneziana",
            "giro_band_sup_3f",
            "giro_band_sup_4f_veneziana",
            "fixa",
            "guilhotina_2f",
            "pivotante_1f",
            "oscilobatente_1f",
            "basculante",
        ]
        self.assertEqual(len(self.eg.ORDEM_MODELOS_JANELA), 21)
        self.assertEqual(len(self.eg.JANELA_MODELOS), 21)
        self.assertEqual(len(self.eg.ESPEC_JANELAS), 21)
        chaves = [m[0] for m in self.eg.JANELA_MODELOS]
        self.assertEqual(chaves, esperados)
        for k in esperados:
            espec = self.eg._obter_espec_janela(k)
            self.assertTrue(espec["nome"].startswith("AutoBIM_JANELA - "))
            self.assertNotIn("OC_", espec["nome"])
            self.assertIn(espec["painel"], ("vidro", "veneziana"))
            self.assertEqual(len(espec["trilhos"]), espec["n_folhas"])
            self.assertEqual(len(espec["moveis"]), espec["n_folhas"])
            self.assertEqual(len(espec["sentidos"]), espec["n_folhas"])
        self.assertEqual(self.eg._obter_espec_janela("inexistente")["nome"], self.eg.ESPEC_JANELAS["correr_2f"]["nome"])

    def test_metricas_janela_vao_luz_area_e_coeficientes_bim(self):
        cm_per_ft = 30.48
        for w_m, h_m, wl_cm, hl_cm, area_m2 in [
            (0.80, 1.60, 74.0, 154.0, 1.1396),
            (1.60, 1.60, 154.0, 154.0, 2.3716),
            (2.40, 1.60, 234.0, 154.0, 3.6036),
        ]:
            met = self.eg._calcular_metricas_janela(w_m, h_m, sill_m=1.00, modelo="correr_2f", perfil_cm=3.0)
            self.assertAlmostEqual(met["w_luz_ft"] * cm_per_ft, wl_cm, places=3)
            self.assertAlmostEqual(met["h_luz_ft"] * cm_per_ft, hl_cm, places=3)
            self.assertAlmostEqual(met["area_luz_m2"], area_m2, places=4)
            self.assertAlmostEqual(met["coef_ilum"], 0.90, places=3)
            self.assertAlmostEqual(met["coef_vent"], 0.50, places=3)

        met_fixa = self.eg._calcular_metricas_janela(1.20, 1.20, modelo="fixa")
        self.assertAlmostEqual(met_fixa["coef_vent"], 0.00, places=3)
        self.assertAlmostEqual(met_fixa["coef_ilum"], 0.90, places=3)

        met_ven = self.eg._calcular_metricas_janela(1.50, 1.20, modelo="correr_2f_veneziana")
        self.assertAlmostEqual(met_ven["coef_ilum"], 0.00, places=3)
        self.assertAlmostEqual(met_ven["coef_vent"], 0.50, places=3)

        met_3f = self.eg._calcular_metricas_janela(2.40, 1.60, modelo="correr_3f")
        self.assertEqual(met_3f["vias"], 3)
        self.assertGreater(met_3f["entre_eixos_ft"], met_3f["folha_esp_ft"])
        self.assertAlmostEqual(met_3f["coef_vent"], 0.67, places=2)

    def test_todos_21_modelos_janela_limites_veneziana_bandeira_pingadeira_e_simbologia(self):
        eps = 1e-6
        for modelo in self.eg.ORDEM_MODELOS_JANELA:
            espec = self.eg._obter_espec_janela(modelo)
            for w_m, h_m in ((0.80, 1.00), (1.60, 1.60), (2.40, 1.40)):
                dados = self.eg._planejar_caixas_janela(
                    w_m,
                    h_m,
                    sill_m=1.00,
                    modelo=modelo,
                    guarnicao=True,
                    tem_pingadeira=True,
                )
                W = dados["w_ft"]
                Z0 = dados["z0_ft"]
                Z1 = dados["z1_ft"]
                bd = dados["bd_ft"]

                for grupo in ("batente", "folha", "vidro"):
                    for cx in dados[grupo]:
                        x0, x1, y0, y1, z0, z1 = cx[:6]
                        self.assertGreater(x1, x0, "X invalido em {} {}".format(modelo, w_m))
                        self.assertGreater(y1, y0, "Y invalido em {} {}".format(modelo, w_m))
                        self.assertGreater(z1, z0, "Z invalido em {} {}".format(modelo, w_m))
                        self.assertGreaterEqual(x0, -W * 0.5 - eps, "Vazou esq em {}".format(modelo))
                        self.assertLessEqual(x1, W * 0.5 + eps, "Vazou dir em {}".format(modelo))
                        self.assertGreaterEqual(z0, Z0 - eps, "Vazou base em {}".format(modelo))
                        self.assertLessEqual(z1, Z1 + eps, "Vazou topo em {}".format(modelo))

                self.assertEqual(len(dados["guarnicoes"]), 4)
                self.assertEqual(len(dados["pingadeira"]), 1)
                self.assertLess(dados["pingadeira"][0][4], Z0)
                self.assertGreaterEqual(dados["guarnicoes"][0][2], bd * 0.5 - eps)

                dados_sem_ping = self.eg._planejar_caixas_janela(
                    w_m, h_m, sill_m=1.00, modelo=modelo, guarnicao=False, tem_pingadeira=False
                )
                self.assertEqual(len(dados_sem_ping["guarnicoes"]), 0)
                self.assertEqual(len(dados_sem_ping["pingadeira"]), 0)

                if espec["painel"] == "veneziana":
                    self.assertGreater(len(dados["aletas_veneziana"]), 0)
                    if espec.get("bandeira"):
                        self.assertEqual(len(dados["vidro"]), 1)
                    else:
                        self.assertEqual(len(dados["vidro"]), 0)
                else:
                    self.assertEqual(len(dados["aletas_veneziana"]), 0)
                    self.assertGreater(len(dados["vidro"]), 0)

                if espec.get("bandeira") in ("superior", "inferior"):
                    self.assertIsNotNone(dados["travessa_bandeira"])
                    self.assertTrue(any(f.get("eh_bandeira") for f in dados["folhas_espec"]))
                else:
                    self.assertIsNone(dados["travessa_bandeira"])

                simb = dados["simbologia"]
                self.assertEqual(len(simb["projecao_vao_bruto"]), 4)
                if modelo == "fixa":
                    self.assertEqual(len(dados["ferragem"]), 0)
                    self.assertEqual(len(simb["linhas_elevacao"]), 0)
                else:
                    self.assertGreater(len(dados["ferragem"]), 0)
                    self.assertGreater(len(simb["linhas_elevacao"]), 0)

    def test_helpers_parametros_bim_area_numero_e_texto_revit2021_2026(self):
        class FakeParam(object):
            def __init__(self, nome, grp, spec, is_inst):
                self.Definition = types.SimpleNamespace(Name=nome)
                self.grp = grp
                self.spec = spec
                self.is_inst = is_inst
                self.valor = None
                self.formula = None

        class FakeFM(object):
            def __init__(self, falhar_forge=False):
                self.Parameters = []
                self.falhar_forge = falhar_forge

            def AddParameter(self, nome, grp, spec, is_inst):
                if self.falhar_forge and isinstance(spec, str) and spec.startswith("FORGE_"):
                    raise RuntimeError("API legado")
                p = FakeParam(nome, grp, spec, is_inst)
                self.Parameters.append(p)
                return p

            def Set(self, p, val):
                p.valor = val

            def SetFormula(self, p, formula):
                p.formula = formula

        salvos = {}
        for k in ("SpecTypeId", "GroupTypeId", "ParameterType", "BuiltInParameterGroup"):
            salvos[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))

        self.eg.SpecTypeId = types.SimpleNamespace(
            Area="FORGE_AREA",
            Number="FORGE_NUMBER",
            String=types.SimpleNamespace(Text="FORGE_TEXT"),
        )
        self.eg.GroupTypeId = types.SimpleNamespace(
            Geometry="G_GEOM",
            Data="G_DATA",
            Text="G_TEXT",
            Construction="G_CONST",
            Constraints="G_CONS",
            Graphics="G_GFX",
            Visibility="G_VIS",
        )
        self.eg.ParameterType = types.SimpleNamespace(
            Area="PT_AREA",
            Number="PT_NUMBER",
            Text="PT_TEXT",
        )
        self.eg.BuiltInParameterGroup = types.SimpleNamespace(
            PG_GEOMETRY="PG_GEOM",
            PG_DATA="PG_DATA",
            PG_TEXT="PG_TEXT",
            PG_CONSTRUCTION="PG_CONST",
            PG_CONSTRAINTS="PG_CONS",
            PG_GRAPHICS="PG_GFX",
            PG_VISIBILITY="PG_VIS",
            INVALID="PG_INV",
        )
        try:
            # Caminho moderno (Revit 2022-2026+)
            fm1 = FakeFM(falhar_forge=False)
            d1 = types.SimpleNamespace(FamilyManager=fm1)
            pa = self.eg._criar_param_area(d1, u"Área do Vão Luz", 12.26, "geometry", False, u"Largura * Altura")
            pn = self.eg._criar_param_numero(d1, u"Coeficiente de Iluminação Natural", 0.90, "data", False)
            pt = self.eg._criar_param_texto(d1, u"Tipo de Abertura", u"Correr", "text", False)
            self.assertEqual(pa.spec, "FORGE_AREA")
            self.assertEqual(pa.grp, "G_GEOM")
            self.assertEqual(pa.formula, u"Largura * Altura")
            self.assertAlmostEqual(pa.valor, 12.26, places=2)
            self.assertEqual(pn.spec, "FORGE_NUMBER")
            self.assertEqual(pn.grp, "G_DATA")
            self.assertAlmostEqual(pn.valor, 0.90, places=2)
            self.assertEqual(pt.spec, "FORGE_TEXT")
            self.assertEqual(pt.grp, "G_TEXT")
            self.assertEqual(pt.valor, u"Correr")

            # Fallback legado (Revit 2021)
            fm2 = FakeFM(falhar_forge=True)
            d2 = types.SimpleNamespace(FamilyManager=fm2)
            pa2 = self.eg._criar_param_area(d2, u"Área do Vão Luz", 5.5, "geometry", False)
            pn2 = self.eg._criar_param_numero(d2, u"Coeficiente de Ventilação", 0.5, "data", False)
            pt2 = self.eg._criar_param_texto(d2, u"Tipo de Abertura", u"Maxim-ar", "text", False)
            self.assertEqual(pa2.spec, "PT_AREA")
            self.assertEqual(pn2.spec, "PT_NUMBER")
            self.assertEqual(pn2.grp, "PG_DATA")
            self.assertEqual(pt2.spec, "PT_TEXT")
            self.assertEqual(pt2.grp, "PG_TEXT")
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.eg, k, val_k)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

    def test_correcoes_visor_pivotante_correr_e_21_janelas(self):
        import Snippets._viewport3d_wpf as vp3d
        import Snippets._esquadrias_preview as prev

        # 1. Malha 3D monolitica com furo nao gera arestas internas verticais na face
        pos, idx = vp3d.malha_caixa_com_furo_xz_3d(-1.0, 1.0, -0.05, 0.05, 0.0, 6.0, -0.4, 0.4, 4.0, 5.2)
        arestas = vp3d.extrair_arestas_vinco_malha(pos, idx, angulo_vinco_deg=28.0)
        for ia, ib in arestas:
            p0, p1 = pos[ia], pos[ib]
            # Nenhuma aresta vertical na face deve atravessar de z=0 ate z=6 em x=-0.4 ou x=+0.4
            if abs(p0[0] - p1[0]) < 1e-4 and abs(abs(p0[0]) - 0.4) < 1e-4:
                self.assertGreaterEqual(min(p0[2], p1[2]), 3.99)
                self.assertLessEqual(max(p0[2], p1[2]), 5.21)

        # 2. Previa da porta visor usa malha unica para a folha (sem 4 caixas separadas)
        cena_vis = prev.coletar_cena_esquadria("porta", "visor", {"guarnicao": False}, abertura_frac=0.0)
        malhas_folha = [s for s in cena_vis["solidos_3d"] if s["rgb"] == cena_vis["cor_rgb"]]
        self.assertEqual(len(malhas_folha), 1)
        self.assertGreater(len(malhas_folha[0]["indices"]), 36)

        # 3. Porta e janela pivotante giram ate 90 graus na previa
        cena_pv = prev.coletar_cena_esquadria("porta", "pivotante", {}, abertura_frac=1.0)
        self.assertEqual(cena_pv["rotulo_abertura"], u"90°")
        cena_jpv = prev.coletar_cena_esquadria("janela", "pivotante_1f", {}, abertura_frac=1.0)
        self.assertEqual(cena_jpv["rotulo_abertura"], u"90°")

        # 4. Maxim-ar em elevacao aponta para baixo (xm, fz0) a partir dos cantos superiores (fx0, fz1) e (fx1, fz1)
        dj_max = self.eg._planejar_caixas_janela(0.80, 0.80, sill_m=1.20, modelo="maxim_ar")
        f_max = dj_max["folhas_espec"][0]
        linhas_max = dj_max["simbologia"]["linhas_elevacao"]
        self.assertEqual(len(linhas_max), 2)
        xm = 0.5 * (f_max["fx0"] + f_max["fx1"])
        for ax, az, bx, bz in linhas_max:
            self.assertAlmostEqual(az, f_max["fz1"], places=5)
            self.assertAlmostEqual(bx, xm, places=5)
            self.assertAlmostEqual(bz, f_max["fz0"], places=5)

        # 5. Trilhos separados nas janelas de correr (2F, 3F, 4F 2 vias)
        for mod_c, n_vias_esp in (("correr_2f", 2), ("correr_3f", 3), ("correr_4f_2vias", 2), ("correr_5f", 2)):
            dj_c = self.eg._planejar_caixas_janela(2.40, 1.20, sill_m=1.00, modelo=mod_c)
            ys_vias = set([round(0.5 * (f["fy0"] + f["fy1"]), 4) for f in dj_c["folhas_espec"]])
            self.assertEqual(len(ys_vias), n_vias_esp, "Trilhos Y incorretos em {}".format(mod_c))
            if mod_c == "correr_4f_2vias":
                f1, f2 = dj_c["folhas_espec"][1], dj_c["folhas_espec"][2]
                self.assertLessEqual(f1["fx1"], f2["fx0"] + 1e-5)

        # 6. Codigo fonte sem elif duplicado em correr_2f, sem Topo_Ext_H em janelas e usando NewSymbolicCurve
        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()
        ini_painel = cod.index("if eh_rot3d_painel:", cod.index("def _construir_subfamilia_painel"))
        fim_painel = cod.index("def _construir_subfamilia_folha_2d_camarao")
        bloco_painel = cod[ini_painel:fim_painel]
        self.assertEqual(bloco_painel.count('elif modelo in ("correr_2f", "balcao_correr_2f"):'), 1)
        self.assertIn('elif modelo == "pivotante":', bloco_painel)

        ini_jan = cod.index("def _construir_subfamilia_marco_janela")
        fim_jan = cod.index("def _construir_familia_rfa_multitipo")
        bloco_jan = cod[ini_jan:fim_jan]
        self.assertNotIn("Topo_Ext_H", bloco_jan)
        self.assertNotIn("NewModelCurve", bloco_jan)
        self.assertIn("NewSymbolicCurve", bloco_jan)
        self.assertIn("n_aletas = 16", bloco_jan)
        self.assertNotIn("SetViewRange", bloco_jan)

    def test_extrusao_y_negativo_e_janela_correr_sem_crash_revit2026(self):
        # 1. _criar_extrusao_xz com y0=-0.10, y1=-0.02, ancorar_y_zero=True passa profundidade > 0
        registrado = {}

        class FakeXYZ(object):
            BasisY = None

            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        FakeXYZ.BasisY = FakeXYZ(0.0, 1.0, 0.0)

        class FakeParam(object):
            def __init__(self, nome):
                self.nome = nome
                self.IsReadOnly = False
                self.valor = None

            def Set(self, v):
                self.valor = v

        class FakeExtrusion(object):
            def __init__(self):
                self.params = {
                    "START": FakeParam("START"),
                    "END": FakeParam("END"),
                }

            def get_Parameter(self, bip):
                return self.params.get(bip)

        class FakeFC(object):
            def NewExtrusion(self, is_solid, caa, sp, prof):
                registrado["prof"] = prof
                ex = FakeExtrusion()
                registrado["ex"] = ex
                return ex

        fdoc_fake = types.SimpleNamespace(FamilyCreate=FakeFC())
        salvos = {}
        mocks = {
            "XYZ": FakeXYZ,
            "Line": types.SimpleNamespace(CreateBound=lambda a, b: (a, b)),
            "CurveArray": lambda: types.SimpleNamespace(Append=lambda x: None),
            "CurveArrArray": lambda: types.SimpleNamespace(Append=lambda x: None),
            "Plane": types.SimpleNamespace(CreateByNormalAndOrigin=lambda n, o: (n, o)),
            "SketchPlane": types.SimpleNamespace(Create=lambda d, p: p),
            "BuiltInParameter": types.SimpleNamespace(
                EXTRUSION_START_PARAM="START",
                EXTRUSION_END_PARAM="END",
            ),
        }
        for k, v in mocks.items():
            salvos[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            ex = self.eg._criar_extrusao_xz(fdoc_fake, -1.0, 1.0, -0.10, -0.02, 0.0, 2.0, ancorar_y_zero=True)
            self.assertIsNotNone(ex)
            self.assertGreater(registrado["prof"], 0.0)
            self.assertAlmostEqual(registrado["ex"].params["START"].valor, -0.10, places=5)
            self.assertAlmostEqual(registrado["ex"].params["END"].valor, -0.02, places=5)
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.eg, k, val_k)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

        # 2. _construir_janela_hospedeira_multitipo usa planos nativos, folha simetrica e rp_via sem SetViewRange
        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()
        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]

        self.assertIn("_encontrar_planos_nativos_janela(", bloco_j)
        self.assertIn("Folha_Y0_Sim", bloco_j)
        self.assertIn("Folha_Y1_Sim", bloco_j)
        self.assertIn("_criar_rp_y(", bloco_j)
        self.assertIn("rp_via_uso", bloco_j)
        self.assertIn("fy0_sym_init = -f_esp_0 * 0.5", bloco_j)
        self.assertIn("fy1_sym_init = f_esp_0 * 0.5", bloco_j)
        self.assertNotIn("Via0_Y0", bloco_j)
        self.assertNotIn("SetViewRange", bloco_j)
        # Parametros auxiliares de altura do puxador criados antes de _preparar_tipos_familia
        self.assertLess(bloco_j.index("Z_Puxador_Mid"), bloco_j.index("_preparar_tipos_familia("))
        self.assertLess(bloco_j.index("Topo_Z_Host"), bloco_j.index("_preparar_tipos_familia("))
        self.assertLess(bloco_j.index("Meia_W_Host"), bloco_j.index("_preparar_tipos_familia("))

    def test_alisar_janela_face_interior_chanfro_45_e_setas_planta(self):
        # 1. _encontrar_face_interior_parede_janela prioriza ReferencePlane Interior (b.Y < -0.05)
        class FakeRP(object):
            def __init__(self, nome, ny, by):
                self.Name = nome
                self.Normal = types.SimpleNamespace(X=0.0, Y=ny, Z=0.0)
                self.BubbleEnd = types.SimpleNamespace(X=0.0, Y=by, Z=0.0)

            def GetReference(self):
                return u"REF:" + self.Name

        rp_ext = FakeRP(u"Exterior", 1.0, 0.25)
        rp_ctr = FakeRP(u"Center (Front/Back)", 1.0, 0.0)
        rp_int = FakeRP(u"Interior", 1.0, -0.25)
        rp_outro = FakeRP(u"PlanoQualquer", 1.0, -0.40)

        class FakeFEC(object):
            def __init__(self, doc):
                self._items = [rp_ext, rp_ctr, rp_outro, rp_int]

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return list(self._items)

        salvos = {}
        for k, v in (
            ("FilteredElementCollector", FakeFEC),
            ("ReferencePlane", object),
        ):
            salvos[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            ref_i, y_i, rp_i = self.eg._encontrar_face_interior_parede_janela(object(), 0.36)
            self.assertEqual(ref_i, u"REF:Interior")
            self.assertAlmostEqual(y_i, -0.25, places=5)
            self.assertIs(rp_i, rp_int)
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.eg, k, val_k)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

        # 2. _planejar_simbologia_janela retorna setas_planta (6 segmentos = 2 setas) no lado externo (+Y)
        dj_2f = self.eg._planejar_caixas_janela(1.20, 1.00, sill_m=1.10, modelo="correr_2f")
        met_2f = dj_2f["metricas"]
        setas_pl = dj_2f["simbologia"].get("setas_planta") or []
        self.assertEqual(len(setas_pl), 6)
        for ax, ay, bx, by in setas_pl:
            self.assertGreater(ay, 0.5 * met_2f["bd_ft"])

        # 3. Proporcao enxuta dos trilhos de 2 vias (folga <= 1 cm)
        self.assertGreater(met_2f["entre_eixos_ft"], met_2f["folha_esp_ft"])
        self.assertLessEqual(met_2f["entre_eixos_ft"] - met_2f["folha_esp_ft"], 1.0 * self.eg.CM + 1e-5)

        # 4. Inspecao de codigo: chanfro 45 graus para -Y, visibilidade em planta e alinhamento a face interior
        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_g = cod.index("def _construir_subfamilia_guarnicao_janela")
        fim_g = cod.index("def _construir_subfamilia_pingadeira_janela")
        bloco_g = cod[ini_g:fim_g]
        self.assertIn("Guarn_Y_Ini", bloco_g)
        self.assertIn("_criar_extrusao_poligono_xz", bloco_g)
        self.assertIn("_mostrar_visivel_em_planta_e_corte", bloco_g)
        self.assertIn("_ocultar_total_em_planta", bloco_g)
        self.assertNotIn("Guarn_Y_Fim", bloco_g)

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        self.assertIn("_encontrar_face_interior_parede_janela(", bloco_j)
        self.assertIn("rp_int_wall", bloco_j)
        self.assertIn("ref_int_wall", bloco_j)
        self.assertNotIn(u'_associar_param_elemento(fdoc, inst_g, u"Offset_Face_Y", p_guarn_y)', bloco_j)
        self.assertIn("sub_panel=sub_seta_uso", bloco_j)
        self.assertIn("py_int", bloco_j)

    def test_polimento_janela_moldura_sem_emenda_concha_e_seta_sutil(self):
        # 1. Setas sutis em correr_2f (<= 14 cm total, ponta <= 2.0 cm) em Elevacao e Planta
        dj_2f = self.eg._planejar_caixas_janela(1.20, 1.00, sill_m=1.10, modelo="correr_2f")
        for lista_setas in (dj_2f["simbologia"]["linhas_elevacao"], dj_2f["simbologia"]["setas_planta"]):
            self.assertEqual(len(lista_setas), 6)
            for idx_haste in (0, 3):
                ax, ay, bx, by = lista_setas[idx_haste]
                self.assertLessEqual(abs(bx - ax), 14.0 * self.eg.CM + 1e-5)
                px0, py0, px1, py1 = lista_setas[idx_haste + 1]
                self.assertLessEqual(abs(px1 - px0), 2.0 * self.eg.CM + 1e-5)

        # 2. Puxador concha_lat centralizado exatamente no montante lateral da folha
        ferr = dj_2f["ferragem"]
        self.assertEqual(len(ferr), 2)
        for item_fe in ferr:
            f_esp = [f for f in dj_2f["folhas_espec"] if f["idx"] == item_fe["folha_idx"]][0]
            px = item_fe["pos_xyz"][0]
            meia_m = f_esp["mold_ft"] * 0.5
            dist_esq = abs(px - (f_esp["fx0"] + meia_m))
            dist_dir = abs(px - (f_esp["fx1"] - meia_m))
            self.assertLess(min(dist_esq, dist_dir), 1e-5)

        # 3. Inspecao de codigo: molduras monoliticas, concha capsula, subcat solida fina e alinhamento rp_fe_x
        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_m = cod.index("def _construir_subfamilia_marco_janela")
        fim_m = cod.index("def _construir_subfamilia_folha_janela")
        bloco_m = cod[ini_m:fim_m]
        self.assertIn("_criar_extrusao_xz_com_furo(", bloco_m)
        self.assertIn("_ocultar_total_em_planta(ex)", bloco_m)
        self.assertIn("_marcar_familia_compartilhada(sdoc)", bloco_m)
        self.assertIn("exs_planta_vis.append(ex_quadro)", bloco_m)
        self.assertNotIn("exs_apenas_planta", bloco_m)
        self.assertIn("_unir_geometrias_lista(sdoc, exs_3d_unir)", bloco_m)

        ini_f = cod.index("def _construir_subfamilia_folha_janela")
        fim_f = cod.index("def _construir_subfamilia_guarnicao_janela")
        bloco_f = cod[ini_f:fim_f]
        self.assertIn("_criar_extrusao_xz_com_furo(", bloco_f)
        self.assertIn("_marcar_familia_compartilhada(sdoc)", bloco_f)
        self.assertIn("_mostrar_visivel_em_planta_e_corte(ex_moldura)", bloco_f)
        self.assertNotIn("exs_apenas_planta", bloco_f)

        ini_fe = cod.index("def _construir_subfamilia_ferragem_janela")
        fim_fe = cod.index("def _desenhar_projecao_elevacao_janela")
        self.assertIn("_criar_extrusao_capsula_xz(", cod[ini_fe:fim_fe])

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        self.assertIn("_garantir_subcategoria_seta_solida(", bloco_j)
        self.assertIn("_encontrar_face_exterior_parede_janela(", bloco_j)
        self.assertIn("y_seta_abs=y_seta_ext", bloco_j)
        self.assertIn("rp_fe_x", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_fe, rp_fe_x, rp_fe_y)", bloco_j)
        self.assertIn("rp_z_mid_h", bloco_j)

    def test_janela_recuo_interno_instancia_e_corte_planta_limpo(self):
        # Valida _encontrar_face_exterior_parede_janela
        class FakeRPExt(object):
            def __init__(self, nome, ny, by):
                self.Name = nome
                self.Normal = types.SimpleNamespace(X=0.0, Y=ny, Z=0.0)
                self.BubbleEnd = types.SimpleNamespace(X=0.0, Y=by, Z=0.0)

            def GetReference(self):
                return u"REF:" + self.Name

        rp_int = FakeRPExt(u"Interior", 1.0, -0.25)
        rp_ext = FakeRPExt(u"Exterior", 1.0, 0.25)
        rp_outro = FakeRPExt(u"PlanoExt", 1.0, 0.40)

        class FakeFECExt(object):
            def __init__(self, doc):
                self._items = [rp_int, rp_outro, rp_ext]

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return list(self._items)

        salvos = {}
        for k, v in (("FilteredElementCollector", FakeFECExt), ("ReferencePlane", object)):
            salvos[k] = (hasattr(self.eg, k), getattr(self.eg, k, None))
            setattr(self.eg, k, v)
        try:
            ref_e, y_e, rp_e = self.eg._encontrar_face_exterior_parede_janela(object(), 0.36)
            self.assertEqual(ref_e, u"REF:Exterior")
            self.assertAlmostEqual(y_e, 0.25, places=5)
            self.assertIs(rp_e, rp_ext)
        finally:
            for k, (had_k, val_k) in salvos.items():
                if had_k:
                    setattr(self.eg, k, val_k)
                elif hasattr(self.eg, k):
                    delattr(self.eg, k)

        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]

        self.assertIn(u'_criar_param_comprimento(fdoc, u"Recuo Interno", 0.0, "constraints", is_instance=True)', bloco_j)
        self.assertIn(u'u"Recuo Interno + (Marco e Contramarco_Profundidade / 2)"', bloco_j)
        self.assertIn("rp_eixo_jan_y = _criar_rp_y(fdoc, v_plan, rp_int_wall, y_eixo_0, p_eixo_y_jan, y_int_wall)", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_marco, rp_cx, rp_eixo_jan_y)", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_p, rp_cx, rp_eixo_jan_y)", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_g, rp_cx, rp_int_wall)", bloco_j)
        self.assertIn("y_seta_abs=y_seta_ext, pular_giro_estatico=usou_abert2d_param", bloco_j)

    def test_ajustes_veneziana_3f_trilhos_pingadeira_alisar_e_giro(self):
        # 1. Sobreposicao das venezianas == largura da moldura (8.0 cm)
        for mod_v in ("correr_2f_veneziana", "correr_4f_veneziana_2vias"):
            ev = self.eg._obter_espec_janela(mod_v)
            self.assertEqual(ev["sobreposicao_cm"], 8.0)
            self.assertEqual(ev["moldura_cm"], 8.0)

        # 2. Correr 3F: 3 folhas moveis (1, 2, -1), seta dupla (<->), folga enxuta e 6 linhas de trilho
        e3 = self.eg._obter_espec_janela("correr_3f")
        self.assertEqual(tuple(e3["sentidos"]), (1, 2, -1))
        self.assertEqual(tuple(e3["moveis"]), (True, True, True))
        dj_3f = self.eg._planejar_caixas_janela(2.40, 1.20, sill_m=1.00, modelo="correr_3f")
        met_3f = dj_3f["metricas"]
        self.assertLessEqual(met_3f["entre_eixos_ft"] - met_3f["folha_esp_ft"], 0.5 * self.eg.CM + 1e-5)
        self.assertEqual(len(dj_3f["simbologia"]["linhas_elevacao"]), 11)
        self.assertEqual(len(dj_3f["simbologia"]["setas_planta"]), 11)
        self.assertEqual(len(dj_3f["simbologia"]["linhas_trilho_planta"]), 6)

        # 3. Janela de giro 2F retorna folhas_abertas_planta (8 segmentos = 2 folhas abertas 2D)
        dj_g2 = self.eg._planejar_caixas_janela(1.20, 1.20, sill_m=1.00, modelo="giro_2f")
        self.assertEqual(len(dj_g2["simbologia"]["folhas_abertas_planta"]), 8)

        # 4. Inspecao de codigo: pingadeira +Y em rp_ext_wall e alisar sobreposto com deslocamento lateral
        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_p = cod.index("def _construir_subfamilia_pingadeira_janela")
        fim_p = cod.index("def _construir_subfamilia_ferragem_janela")
        bloco_p = cod[ini_p:fim_p]
        self.assertIn(u'formula_str=u"-Marco_Profundidade"', bloco_p)
        self.assertIn(u'formula_str=u"Pingadeira_Projecao"', bloco_p)

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        self.assertIn(u"Guarnição Interior_Deslocamento Lateral", bloco_j)
        self.assertIn(u"Guarn_Vao_W_Calc", bloco_j)
        self.assertIn(u"Guarn_Vao_H_Calc", bloco_j)
        self.assertIn(u"Z_Base_Guarnicao", bloco_j)
        self.assertIn("rp_ext_wall", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_p, rp_cx, rp_ext_wall)", bloco_j)

    def test_lote1_abertura_2d_3d_giro_pivotante_oscilobatente(self):
        lote1_modelos = (
            "giro_2f",
            "giro_band_sup_2f_veneziana",
            "giro_band_sup_3f",
            "giro_band_sup_4f_veneziana",
            "pivotante_1f",
            "oscilobatente_1f",
        )
        for mod in lote1_modelos:
            esp = self.eg._obter_espec_janela(mod)
            self.assertIn(esp["tipo_abertura"], ("giro", "pivotante", "oscilobatente"))

        self.assertTrue(callable(getattr(self.eg, "_construir_subfamilia_folha_janela_rot3d", None)))
        self.assertTrue(callable(getattr(self.eg, "_construir_subfamilia_abertura_planta_janela", None)))

        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_r = cod.index("def _construir_subfamilia_folha_janela_rot3d")
        fim_r = cod.index("def _construir_subfamilia_abertura_planta_janela")
        bloco_r = cod[ini_r:fim_r]
        self.assertIn(u"Ângulo de Abertura 3D", bloco_r)
        self.assertIn("Ang_3D_Efet", bloco_r)
        self.assertIn("_criar_extrusao_retangulo_rot_xy", bloco_r)
        self.assertIn("_finalizar_lote_alinhamentos_rot_xy(sdoc, v_plan, None, lote_alin)", bloco_r)
        self.assertNotIn("_finalizar_lote_alinhamentos(", bloco_r)
        self.assertNotIn("((- ", bloco_r)
        self.assertNotIn("u\"-Meia_FW + ", bloco_r)
        self.assertIn("n_aletas = 16", bloco_r)
        self.assertIn("Meia_Esp_Al", bloco_r)
        self.assertIn("ex_mold_sol", bloco_r)
        self.assertIn("ex_mold_void", bloco_r)
        self.assertIn("sdoc.CombineElements(cea)", bloco_r)
        self.assertIn("_ocultar_total_em_planta(ex_al)", bloco_r)
        self.assertIn("_mostrar_visivel_em_planta_e_corte(ex_mold_sol)", bloco_r)
        self.assertIn("_mostrar_visivel_em_planta_e_corte(ex_miolo)", bloco_r)

        for fn_sub in (
            "def _construir_subfamilia_guarnicao_janela",
            "def _construir_subfamilia_pingadeira_janela",
            "def _construir_subfamilia_ferragem_janela",
        ):
            i_s = cod.index(fn_sub)
            self.assertIn("_marcar_familia_compartilhada(sdoc)", cod[i_s:i_s + 700])

        ini_a = cod.index("def _construir_subfamilia_abertura_planta_janela")
        fim_a = cod.index("def _construir_subfamilia_guarnicao_janela")
        bloco_a = cod[ini_a:fim_a]
        self.assertIn(u"Ângulo de Abertura 2D", bloco_a)
        self.assertIn("Ang_2D_Arco", bloco_a)
        self.assertIn("Vis_Arco_2D", bloco_a)
        self.assertIn("NewSymbolicCurve", bloco_a)
        self.assertIn("n_seg_arco = 13", bloco_a)
        self.assertIn("range(0, n_seg_arco, 2)", bloco_a)
        self.assertIn("return (0.0, rp_cx)", bloco_a)
        self.assertIn("return (0.0, rp_cy)", bloco_a)
        self.assertNotIn(u"0\\u00b0", bloco_a)
        self.assertIn("_garantir_subcategoria_giro_tracejado_curto(sdoc)", bloco_a)
        self.assertIn(u'u"Ang_2D_Arco * {} / {}"', bloco_a)
        self.assertIn(u'va = (u"va", 0.0, None)', bloco_a)
        self.assertIn(u'vb = (u"vb", fe0, u"Folha_Espessura")', bloco_a)
        self.assertIn(u"if(Ang_2D_Efet < 12°, 12°, Ang_2D_Efet)", bloco_a)
        self.assertNotIn("_configurar_arco_radial_2d(", bloco_a)
        self.assertNotIn("Arc.Create(", bloco_a)

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        self.assertIn("eh_lote1_rot", bloco_j)
        self.assertIn(u"Vis_Puxador_Fechado", bloco_j)
        self.assertIn("sym_folha_rot", bloco_j)
        self.assertIn("sym_abert2d", bloco_j)
        self.assertIn("_set_offset_z(inst_a2, p_z1_h,", bloco_j)
        self.assertIn("pular_giro_estatico=usou_abert2d_param", bloco_j)
        self.assertIn(u"Meia_Marco_Prof_2D", bloco_j)
        self.assertIn("rp_face_int_marco", bloco_j)
        self.assertIn("_alinhar_instancia_xy(fdoc, v_plan, inst_a2, rp_hx_u, rp_y_a2)", bloco_j)

        dj = self.eg._planejar_caixas_janela(1.20, 1.20, sill_m=1.00, modelo="giro_2f")
        self.assertAlmostEqual(
            dj["simbologia"]["arcos_planta"][0]["cy"], dj["metricas"]["bd_ft"] * 0.5, places=6
        )

    def test_lote2_abertura_correr_e_guilhotina(self):
        esperados = {
            "correr_2f": (1, 0),
            "correr_2f_veneziana": (1, 0),
            "correr_3f": (2, 1, 0),
            "correr_3f_2vias_lat": (1, 0, -1),
            "correr_4f_2vias": (0, -1, 1, 0),
            "correr_4f_veneziana_2vias": (0, -1, 1, 0),
            "correr_5f": (0, -1, 0, 1, 0),
            "guilhotina_2f": (0, 1),
        }
        eps = 1e-5
        for mod, fat_esp in esperados.items():
            esp = self.eg._obter_espec_janela(mod)
            tipo_ab = esp["tipo_abertura"]
            self.assertIn(tipo_ab, ("correr", "guilhotina"))
            w_m = 2.40 if esp["n_folhas"] >= 4 else (1.80 if esp["n_folhas"] == 3 else 1.50)
            dj = self.eg._planejar_caixas_janela(w_m, 1.20, sill_m=1.00, modelo=mod)
            met = dj["metricas"]
            folhas = dj["folhas_espec"]
            fatores = tuple(
                self.eg._fator_deslocamento_folha_lote2(mod, tipo_ab, f["idx"], f, esp)
                for f in folhas
            )
            self.assertEqual(fatores, fat_esp, "Fatores incorretos em " + mod)

            fw0 = folhas[0]["fx1"] - folhas[0]["fx0"]
            fh0 = folhas[0]["fz1"] - folhas[0]["fz0"]
            if tipo_ab == "guilhotina":
                curso = max(0.0, fh0 - met["sobrep_ft"])
                for f, fat in zip(folhas, fatores):
                    z0 = f["fz0"] + fat * curso
                    z1 = f["fz1"] + fat * curso
                    self.assertGreaterEqual(z0, met["zf0"] - eps, "Guilhotina abaixo do vao")
                    self.assertLessEqual(z1, met["zf1"] + eps, "Guilhotina acima do vao")
            else:
                if mod == "correr_3f_2vias_lat":
                    curso = max(0.0, (met["w_luz_ft"] - 2.0 * fw0) * 0.5)
                else:
                    curso = max(0.0, fw0 - met["sobrep_ft"])
                lim_x = met["w_luz_ft"] * 0.5
                fxs = []
                for f, fat in zip(folhas, fatores):
                    x0 = f["fx0"] + fat * curso
                    x1 = f["fx1"] + fat * curso
                    fxs.append((x0, x1))
                    self.assertGreaterEqual(x0, -lim_x - eps, "Folha saiu a esquerda em " + mod)
                    self.assertLessEqual(x1, lim_x + eps, "Folha saiu a direita em " + mod)
                if mod == "correr_3f_2vias_lat":
                    self.assertLessEqual(fxs[0][1], fxs[2][0] + eps, "Folhas laterais colidiram em 3F 2 vias")

        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()
        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        for token in (
            "eh_lote2_slide",
            u"Porcentagem de Abertura",
            u"Abertura_Pct_Efet",
            u"Curso_Abertura_Max",
            u"Desl_Abertura",
            u"Z_Base_Folha_Movel",
            "folha_desliza",
            "fator_l2_por_idx",
        ):
            self.assertIn(token, bloco_j)

        ini_c = cod.index("def _configurar_corte_abertura_transparente")
        fim_c = cod.index("def _desenhar_planta_quadro_2d")
        bloco_c = cod[ini_c:fim_c]
        self.assertIn("IsTransparentIn3D = True", bloco_c)
        self.assertIn("IsTransparentInElevation = True", bloco_c)
        self.assertIn("_configurar_corte_abertura_transparente(fdoc)", cod)

        ini_pq = cod.index("def _desenhar_planta_quadro_2d")
        fim_pq = cod.index("def _construir_subfamilia_marco_janela")
        bloco_pq = cod[ini_pq:fim_pq]
        self.assertIn("NewSymbolicCurve", bloco_pq)
        self.assertIn("_alinhar_pontos_curva(", bloco_pq)
        self.assertNotIn("_criar_regiao_mascara_folha_2d", bloco_pq)
        self.assertNotIn("_travar_sketch_xy", bloco_pq)

    def test_lote3_abertura_maxim_ar_e_basculante(self):
        lote3_modelos = (
            "maxim_ar",
            "maxim_ar_2f",
            "maxim_ar_3f",
            "maxim_ar_4f",
            "maxim_ar_band_inf_1f",
            "basculante",
        )
        for mod in lote3_modelos:
            esp = self.eg._obter_espec_janela(mod)
            self.assertIn(esp["tipo_abertura"], ("maxim_ar", "basculante"))

        for fn_name in (
            "_encontrar_vista_lateral_x",
            "_criar_rp_z_formula_diferida",
            "_criar_extrusao_retangulo_rot_yz",
            "_finalizar_lote_alinhamentos_rot_yz",
            "_construir_subfamilia_folha_janela_tilt3d",
        ):
            self.assertTrue(callable(getattr(self.eg, fn_name, None)), "Ausente: " + fn_name)

        src_gen = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(src_gen, "r", encoding="utf-8") as f:
            cod = f.read()

        ini_t = cod.index("def _construir_subfamilia_folha_janela_tilt3d")
        fim_t = cod.index("def _construir_subfamilia_abertura_planta_janela")
        bloco_t = cod[ini_t:fim_t]
        for token in (
            u"Ângulo de Abertura 3D",
            "Ang_3D_Efet",
            "Ang_Proj_Tilt",
            "Vis_Proj_Tilt",
            "_marcar_familia_compartilhada(sdoc)",
            "_criar_rp_z(sdoc, v_elev,",
            "_criar_extrusao_retangulo_rot_yz",
            "_finalizar_lote_alinhamentos_rot_yz",
            "is_solid=False",
            "CombinableElementArray",
            "sdoc.CombineElements(cea)",
            "CutExistsBetweenElements",
            "SolidSolidCutUtils.AddCutBetweenSolids",
            "_ocultar_total_em_planta(ex_mold_sol)",
            "_ocultar_total_em_planta(ex_miolo)",
            "_definir_visibilidade_apenas_corte_yz",
            "rp_y_fe0",
            "rp_y_fe1",
            "rp_y_em0",
            "rp_y_em1",
            "Meia_Esp_M_Neg",
            "ex_vidro_planta",
            "rp_xe, rp_y_fe1, 0.0, proj_0, rp_cx, rp_y_proj_pos",
            "JT_AY_",
            "JT_AZ_",
            "Meia_Esp_F",
        ):
            self.assertIn(token, bloco_t)
        self.assertLess(bloco_t.index("ex_mold_void = "), bloco_t.index("ex_miolo = "))
        self.assertLess(
            bloco_t.index("_finalizar_lote_alinhamentos_rot_yz(sdoc, v_side, lote_alin)"),
            bloco_t.index("sdoc.CombineElements(cea)"),
        )
        self.assertNotIn("_criar_regiao_mascara_folha_2d", bloco_t)
        self.assertIn("source.Value = FamilySource.Family", cod)

        ini_j = cod.index("def _construir_janela_hospedeira_multitipo")
        fim_j = cod.index("def _construir_familia_rfa_multitipo")
        bloco_j = cod[ini_j:fim_j]
        for token in (
            "eh_lote3_tilt",
            "sym_folha_tilt",
            "(eh_lote1_rot or eh_lote3_tilt)",
            "rp_in_b_h",
            "rp_in_t_h",
            "Z_Topo_Folha",
            "rp_zf0_h",
            "rp_zf1_h",
            "PMX_",
            "mapa_x_win.append",
            "mapa_z_win.append",
        ):
            self.assertIn(token, bloco_j)


if __name__ == "__main__":
    unittest.main()

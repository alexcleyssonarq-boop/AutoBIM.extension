# -*- coding: utf-8 -*-
import os
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
TAB_DIR = os.path.join(ROOT_DIR, "AutoBIM.tab")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _paginacao_parede as pp

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class TestPaginacaoParede(unittest.TestCase):
    def test_nicho_raso_respeita_o_gerador_da_face_com_projecao_coincidente(self):
        class Vetor(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

            def __sub__(self, outro):
                return Vetor(self.X - outro.X, self.Y - outro.Y, self.Z - outro.Z)

            def DotProduct(self, outro):
                return self.X * outro.X + self.Y * outro.Y + self.Z * outro.Z

        parede = Mock(**{"FindInserts.return_value": []})
        documento = Mock()
        caixa = SimpleNamespace(Min=Vetor(3, -1, 2), Max=Vetor(5, 1, 4))
        elementos = {iid: Mock(**{"get_BoundingBox.return_value": caixa, "Category.Name": nome})
                     for iid, nome in ((42, "Nicho frente"), (43, "Nicho fundo"), (44, "Janela"))}
        documento.GetElement.side_effect = elementos.get
        api = Mock(**{"CanBeCutWithVoid.return_value": True, "GetCuttingVoidInstances.return_value": [42]})
        info = dict(face_ref="ref", face_origin=Vetor(0, 0, 0), u_vec=Vetor(1, 0, 0),
                    u_min=0, u_max=10, z_base=0, z_topo=8)
        face = parede.GetGeometryObjectFromReference.return_value
        borda = [Mock(name="aresta_da_parede")]
        recorte = [Mock(name="aresta_do_nicho")]
        face.EdgeLoops = [borda]
        parede.GetGeneratingElementIds.side_effect = lambda edge: [42] if edge in recorte else [1]
        with patch.object(pp, "XYZ", Vetor), patch.object(pp, "InstanceVoidCutUtils", api):
            self.assertEqual(pp.detectar_aberturas_na_face(documento, parede, info), [])
            face.EdgeLoops = [borda, recorte]
            aberturas = pp.detectar_aberturas_na_face(documento, parede, info)
            self.assertEqual(len(aberturas), 1)
            self.assertEqual((aberturas[0]["u_ini"], aberturas[0]["u_fim"]), (3, 5))

            # O outro nicho tem a mesma projeção, mas não gerou arestas nesta face.
            api.GetCuttingVoidInstances.return_value = [42, 43]
            aberturas = pp.detectar_aberturas_na_face(documento, parede, info)
            self.assertEqual([ab["rotulo"] for ab in aberturas], ["Nicho frente 1"])

            parede.FindInserts.return_value = [44]
            parede.GetGeneratingElementIds.side_effect = lambda edge: [44] if edge in recorte else [1]
            aberturas = pp.detectar_aberturas_na_face(documento, parede, info)
            self.assertEqual([ab["rotulo"] for ab in aberturas], ["Janela 1"])

    def test_validar_face_e_padrao(self):
        base = {
            "eh_planar": True,
            "normal_z": 0.0,
            "tem_material": True,
            "material_nome": u"Porcelanato",
            "pattern_target": u"model",
            "pattern_nome": u"60x60",
            "grid_count": 2,
        }
        ok, _ = pp.validar_face_e_padrao(base)
        self.assertTrue(ok)

        # Não planar
        ok, msg = pp.validar_face_e_padrao(dict(base, eh_planar=False))
        self.assertFalse(ok)
        self.assertIn(u"planar", msg.lower())

        # Face horizontal
        ok, _ = pp.validar_face_e_padrao(dict(base, normal_z=1.0))
        self.assertFalse(ok)

        # Sem material
        ok, msg = pp.validar_face_e_padrao(dict(base, tem_material=False))
        self.assertFalse(ok)
        self.assertIn(u"material", msg.lower())

        # Drafting pattern rejeitado com mensagem clara
        ok, msg = pp.validar_face_e_padrao(dict(base, pattern_target=u"drafting"))
        self.assertFalse(ok)
        self.assertIn(u"Drafting", msg)

        # Sem FillGrids
        ok, _ = pp.validar_face_e_padrao(dict(base, grid_count=0))
        self.assertFalse(ok)

    def test_calcular_ponto_origem_parede_todos_os_modos(self):
        # u in [0, 10], z_base=0, z_topo=9, z_piso=0.5
        u, z = pp.calcular_ponto_origem_parede(
            0.0, 10.0, 0.0, 9.0, 0.5, pp.MODO_HORIZ_ESQ, pp.MODO_VERT_PISO
        )
        self.assertEqual((u, z), (0.0, 0.5))

        u, z = pp.calcular_ponto_origem_parede(
            0.0, 10.0, 0.0, 9.0, 0.5, pp.MODO_HORIZ_CENTRO, pp.MODO_VERT_CENTRO, dx_ft=0.2, dz_ft=-0.1
        )
        self.assertAlmostEqual(u, 5.2, places=6)
        self.assertAlmostEqual(z, 4.4, places=6)

        u, z = pp.calcular_ponto_origem_parede(
            0.0, 10.0, 0.0, 9.0, None, pp.MODO_HORIZ_DIR, pp.MODO_VERT_PISO
        )
        self.assertEqual((u, z), (10.0, 0.0))

        u, z = pp.calcular_ponto_origem_parede(
            0.0, 10.0, 0.0, 9.0, 0.5, pp.MODO_HORIZ_ESQ, pp.MODO_VERT_TOPO
        )
        self.assertEqual((u, z), (0.0, 9.0))

    def test_calcular_deslocamento_eixo(self):
        self.assertEqual(pp.calcular_deslocamento_eixo(2.0, 1.0), ("aproximou", -2.0))
        self.assertEqual(pp.calcular_deslocamento_eixo(2.0, 3.0), ("afastou", 2.0))
        self.assertEqual(pp.calcular_deslocamento_eixo(2.0, 2.0), (None, 0.0))

    def test_grade_e_renderizacao_previa_2d(self):
        g = pp.calcular_grade_previa_2d(3.60, 2.70, 0.60, 0.90, 0.0, 0.0)
        self.assertEqual(g["pecas_h_inteiras"], 6)
        self.assertEqual(g["pecas_v_inteiras"], 3)
        self.assertFalse(g["tem_recorte_esq"])
        self.assertFalse(g["tem_recorte_base"])

        png, resumo = pp.renderizar_previa_parede_png({
            "larg_m": 3.60,
            "alt_m": 2.70,
            "mod_h_m": 0.60,
            "mod_v_m": 0.60,
            "z_piso_rel_m": 0.05,
            "modo_h": pp.MODO_HORIZ_CENTRO,
            "modo_v": pp.MODO_VERT_PISO,
            "dx_cm": 5.0,
            "dz_cm": 0.0,
            "aberturas": [{"rotulo": u"Nicho 1", "u_ini_m": 1.20, "u_fim_m": 1.80, "z_ini_m": 1.10, "z_fim_m": 1.45}],
        })
        self.assertTrue(png.startswith(PNG_SIG))
        self.assertIn(u"Eixo", resumo)
        self.assertIn(u"Piso acabado", resumo)
        self.assertIn(u"Recorte mín.", resumo)

    def test_continuidade_com_origem_alem_da_esquina(self):
        base = dict(u_min=0, u_max=10, z_base=0, z_topo=8, mod_h_ft=1)
        for primeira, modo, deslocamento in (
            (dict(base, p_ini_xy=(0, 0), p_fim_xy=(10, 0)), pp.MODO_HORIZ_DIR, 0.25),
            (dict(base, p_ini_xy=(10, 0), p_fim_xy=(0, 0)), pp.MODO_HORIZ_ESQ, -0.25),
        ):
            segunda = dict(base, p_ini_xy=(10, 0), p_fim_xy=(10, 10))
            dados = pp.planejar_cadeia_paredes([primeira, segunda], modo, pp.MODO_VERT_PISO, dx_ft=deslocamento)
            self.assertAlmostEqual(dados[1]["u_alvo"], 0.25)

    def test_previa_da_segunda_parede_mostra_abertura_e_usa_origem_do_plano(self):
        base = dict(u_min=0, u_max=10, z_base=0, z_topo=8, mod_h_ft=1)
        abertura = {"u_ini_m": 0.6, "u_fim_m": 1.2, "z_ini_m": 0.3, "z_fim_m": 1.2}
        faces = [dict(base, p_ini_xy=(0, 0), p_fim_xy=(10, 0)),
                 dict(base, p_ini_xy=(10, 0), p_fim_xy=(10, 10), aberturas=[abertura])]
        for modo, x in ((pp.MODO_ESQUINA_CONTINUAR, 0.25), (pp.MODO_ESQUINA_REINICIAR, 0.0)):
            plano = pp.planejar_cadeia_paredes(faces, pp.MODO_HORIZ_DIR, pp.MODO_VERT_BASE,
                                             dx_ft=0.25, modo_esquina=modo)
            previa = pp.preparar_previas_cadeia(faces, plano)[1]
            self.assertEqual(previa["aberturas"], [abertura])
            self.assertAlmostEqual(previa["origem_m"][0], x * 0.3048)
            self.assertIn(u"Parede 2 · 1 abertura(s)", pp.renderizar_previa_parede_png(previa)[1])

    def test_fase2_esquina_e_cadeia_em_u(self):
        # Módulo 0.60m, distância até esquina 1.40m => resto 0.20m => continuação 0.40m
        self.assertAlmostEqual(
            pp.calcular_origem_continuacao_esquina(1.40, 0.60, pp.MODO_ESQUINA_CONTINUAR),
            0.40,
            places=4,
        )
        # Esquina exata (múltiplo) => 0.0
        self.assertAlmostEqual(
            pp.calcular_origem_continuacao_esquina(1.20, 0.60, pp.MODO_ESQUINA_CONTINUAR),
            0.0,
            places=4,
        )
        # Reiniciar => sempre 0.0
        self.assertEqual(
            pp.calcular_origem_continuacao_esquina(1.40, 0.60, pp.MODO_ESQUINA_REINICIAR),
            0.0,
        )

        # 3 paredes em U + 1 isolada
        faces = [
            {
                "u_min": 0.0, "u_max": 5.0, "z_base": 0.0, "z_topo": 9.0, "z_piso": 0.5,
                "mod_h_ft": 2.0, "p_ini_xy": (0.0, 0.0), "p_fim_xy": (5.0, 0.0),
            },
            {
                "u_min": 0.0, "u_max": 4.0, "z_base": 0.0, "z_topo": 9.0, "z_piso": 0.8,
                "mod_h_ft": 2.0, "p_ini_xy": (5.0, 0.0), "p_fim_xy": (5.0, 4.0),
            },
            {
                "u_min": 0.0, "u_max": 5.0, "z_base": 0.0, "z_topo": 9.0, "z_piso": 0.2,
                "mod_h_ft": 2.0, "p_ini_xy": (5.0, 4.0), "p_fim_xy": (0.0, 4.0),
            },
            {
                "u_min": 0.0, "u_max": 6.0, "z_base": 0.0, "z_topo": 9.0, "z_piso": 0.1,
                "mod_h_ft": 2.0, "p_ini_xy": (20.0, 20.0), "p_fim_xy": (26.0, 20.0),
            },
        ]
        plano = pp.planejar_cadeia_paredes(
            faces, pp.MODO_HORIZ_ESQ, pp.MODO_VERT_PISO, modo_esquina=pp.MODO_ESQUINA_CONTINUAR
        )
        self.assertEqual(len(plano), 4)
        self.assertEqual(plano[0]["conexao"], "origem")
        self.assertEqual(plano[1]["conexao"], "esquina_continua")
        self.assertEqual(plano[2]["conexao"], "esquina_continua")
        self.assertEqual(plano[3]["conexao"], "isolada_mesmo_z")
        # Todas compartilham a cota vertical Z da parede 0 (0.5)
        for item in plano:
            self.assertAlmostEqual(item["z_alvo"], 0.5, places=6)
        # Parede 0: dist até esquina = 5.0, mod=2.0 => resto=1.0 => offset=1.0
        self.assertAlmostEqual(plano[1]["u_alvo"], 1.0, places=4)
        # Parede 1: dist até esquina = 4.0 - 1.0 = 3.0, mod=2.0 => resto=1.0 => offset=1.0
        self.assertAlmostEqual(plano[2]["u_alvo"], 1.0, places=4)

    def test_fase3_abertura_e_otimizador_anti_filete(self):
        ab = {"u_ini": 2.0, "u_fim": 4.0, "z_ini": 3.0, "z_fim": 5.0}
        self.assertEqual(
            pp.calcular_ponto_origem_parede(
                0.0, 10.0, 0.0, 9.0, 0.5, pp.MODO_HORIZ_AB_CENTRO, pp.MODO_VERT_AB_BASE, abertura_alvo=ab
            ),
            (3.0, 3.0),
        )
        # Sem abertura => fallback seguro
        self.assertEqual(
            pp.calcular_ponto_origem_parede(
                0.0, 10.0, 0.0, 9.0, 0.5, pp.MODO_HORIZ_AB_ESQ, pp.MODO_VERT_AB_TOPO, abertura_alvo=None
            ),
            (0.0, 0.0),
        )

        # Parede 2.45m com módulo 0.60m gera filete de 5cm a partir do canto esquerdo
        av_ruim = pp.avaliar_menor_recorte(2.45, 2.70, 0.60, 0.60, 0.0, 0.0)
        self.assertTrue(av_ruim["tem_filete_h"])
        self.assertLess(av_ruim["menor_recorte_h_m"], 0.12)

        sug = pp.sugerir_melhor_origem_sem_filetes(2.45, 2.70, 0.60, 0.60, z_piso_rel_m=0.0)
        self.assertFalse(sug["avaliacao"]["tem_filete_h"])
        self.assertGreater(sug["avaliacao"]["menor_recorte_h_m"], av_ruim["menor_recorte_h_m"])


class TestEstruturaModelagemEnxugada(unittest.TestCase):
    def test_modelagem_panel_com_7_itens_e_pulldown_paginacao(self):
        panel_dir = os.path.join(TAB_DIR, "Modelagem.panel")
        with open(os.path.join(panel_dir, "bundle.yaml"), "r", encoding="utf-8") as f:
            painel_txt = f.read()
        self.assertNotIn("&", painel_txt)
        itens = [ln.strip()[2:].strip() for ln in painel_txt.splitlines() if ln.strip().startswith("- ")]
        self.assertEqual(itens, [
            "ClonarAcabamentos",
            "PisoPorAmbiente",
            "GessoMolduras",
            "RevestimentoRodape",
            "Paginacao",
            "MadeiramentoTelhado",
            "AutoJoin",
        ])

        esperados = {
            "PisoPorAmbiente.pulldown": ["SemTratamento", "Soleira", "Continuo", "SoleirasPeitoris"],
            "GessoMolduras.pulldown": [
                "ForrosPorAmbiente",
                "LuminariasPorAmbiente",
                "Tabicas",
                "Cortineiros",
                "Sancas",
                "Rodameios",
            ],
            "Paginacao.pulldown": ["PaginacaoPiso", "PaginacaoParede"],
            "AutoJoin.pulldown": ["AlturaParedes", "UnirVista", "UnirSelecionados"],
        }
        for pasta, cmds in esperados.items():
            pdir = os.path.join(panel_dir, pasta)
            with open(os.path.join(pdir, "bundle.yaml"), "r", encoding="utf-8") as fb:
                btxt = fb.read()
            self.assertNotIn("&", btxt)
            layout = [ln.strip()[2:].strip() for ln in btxt.splitlines() if ln.strip().startswith("- ")]
            self.assertEqual(layout, cmds, pasta)
            for cmd in cmds:
                self.assertTrue(os.path.isfile(os.path.join(pdir, cmd + ".pushbutton", "script.py")))

        # Ícones 96x96 do novo pulldown e do novo comando
        for bdir in (
            os.path.join(panel_dir, "Paginacao.pulldown"),
            os.path.join(panel_dir, "Paginacao.pulldown", "PaginacaoParede.pushbutton"),
        ):
            for ic in ("icon.png", "icon.dark.png"):
                with open(os.path.join(bdir, ic), "rb") as fi:
                    hdr = fi.read(26)
                self.assertEqual(hdr[:8], PNG_SIG)
                w, h = struct.unpack(">II", hdr[16:24])
                self.assertEqual((w, h), (96, 96))

    def test_xaml_e_regras_estaticas_paginacao_parede(self):
        caminhos = [
            os.path.join(LIB_DIR, "Snippets", "_paginacao_parede.py"),
            os.path.join(
                TAB_DIR, "Modelagem.panel", "Paginacao.pulldown", "PaginacaoParede.pushbutton", "script.py"
            ),
        ]
        for p in caminhos:
            with open(p, "rb") as fb:
                raw = fb.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), p)
            txt = raw.decode("utf-8")
            self.assertIsNone(re.search(r"\bOC_", txt), p)
            self.assertNotIn(u"Oficina Criativa", txt, p)

        for ctrl in ("cb_modo_h", "cb_modo_v", "cb_abertura", "cb_esquina", "btn_otimizar", "tb_dx", "tb_dz"):
            self.assertIn('x:Name="{0}"'.format(ctrl), pp.XAML_PAGINACAO_PAREDE)

        root = ET.fromstring(pp.XAML_PAGINACAO_PAREDE.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in proib_tags:
                for attr in elem.attrib:
                    self.assertNotIn(attr, proib_attrs, u"{0} com {1}".format(tag, attr))


if __name__ == "__main__":
    unittest.main()

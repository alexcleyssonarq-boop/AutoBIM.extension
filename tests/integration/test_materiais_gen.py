# -*- coding: utf-8 -*-
"""Testes de integracao e unidade para o Criador de Materiais e Paginacoes PBR (_materiais_gen)."""

import ast
import builtins
import math
import os
import re
import shutil
import struct
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)


def _install_revit_stubs():
    if "clr" not in sys.modules:
        clr_mod = types.ModuleType("clr")
        clr_mod.AddReference = lambda *a, **kw: None
        clr_mod.GetClrType = lambda t: t
        sys.modules["clr"] = clr_mod

    builtins.unicode = str


class _FakeElementId(object):
    def __init__(self, val):
        self.IntegerValue = int(val)
        self.Value = int(val)


_FakeElementId.InvalidElementId = _FakeElementId(-1)


class _FakeColor(object):
    def __init__(self, r, g, b):
        self.Red = int(r)
        self.Green = int(g)
        self.Blue = int(b)


class _FakeUV(object):
    def __init__(self, u, v):
        self.U = float(u)
        self.V = float(v)


class _FakeFillGrid(object):
    def __init__(self):
        self.Angle = 0.0
        self.Origin = _FakeUV(0.0, 0.0)
        self.Offset = 0.0
        self.Shift = 0.0
        self._segments = []

    def SetSegments(self, segs):
        lista = [float(x) for x in segs]
        for s in lista:
            if s <= 0.0:
                raise ValueError("FillGrid.SetSegments exige valores estritamente positivos!")
        if len(lista) % 2 != 0:
            raise ValueError("FillGrid.SetSegments exige quantidade par de segmentos!")
        self._segments = lista

    def GetSegments(self):
        return list(self._segments)


class _FakeFillPattern(object):
    def __init__(self, name, target, orient):
        self.Name = name
        self.Target = target
        self.HostOrientation = orient
        self._grids = []

    def SetFillGrids(self, grids):
        self._grids = list(grids)

    def GetFillGrids(self):
        return list(self._grids)


class _FakeFillPatternElement(object):
    def __init__(self, eid, fp):
        self.Id = _FakeElementId(eid)
        self.Name = fp.Name
        self._fp = fp

    def GetFillPattern(self):
        return self._fp

    def SetFillPattern(self, fp):
        self._fp = fp
        self.Name = fp.Name

    @staticmethod
    def GetFillPatternElementByName(doc_alvo, target, name):
        for el in doc_alvo._fill_patterns:
            if el._fp.Target == target and el.Name.lower() == name.lower():
                return el
        return None

    @staticmethod
    def Create(doc_alvo, fp):
        novo = _FakeFillPatternElement(doc_alvo._next_id(), fp)
        doc_alvo._fill_patterns.append(novo)
        doc_alvo._by_id[novo.Id.Value] = novo
        return novo


class _FakeParam(object):
    def __init__(self):
        self.IsReadOnly = False
        self._val = ""

    def Set(self, v):
        self._val = v

    def AsString(self):
        return self._val


class _FakeMaterial(object):
    def __init__(self, eid, name, asset_id=100):
        self.Id = _FakeElementId(eid)
        self.Name = name
        self.MaterialClass = ""
        self.Color = None
        self.UseRenderAppearanceForShading = False
        self.Smoothness = 50
        self.Shininess = 64
        self.SurfaceForegroundPatternId = _FakeElementId.InvalidElementId
        self.SurfaceForegroundPatternColor = None
        self.AppearanceAssetId = _FakeElementId(asset_id)
        self._params = {}

    def get_Parameter(self, bip):
        if bip not in self._params:
            self._params[bip] = _FakeParam()
        return self._params[bip]

    @staticmethod
    def Create(doc_alvo, name):
        m = _FakeMaterial(doc_alvo._next_id(), name, asset_id=100)
        doc_alvo._materials.append(m)
        doc_alvo._by_id[m.Id.Value] = m
        return m.Id


class _FakeAssetProp(object):
    def __init__(self, name, value=None, unit_id="millimeters"):
        self.Name = name
        self.Value = value
        self._unit_id = unit_id
        self.connected = None
        self.doubles = None

    def GetUnitTypeId(self):
        return self._unit_id

    def SetValueAsDoubles(self, arr):
        self.doubles = list(arr)

    def GetSingleConnectedAsset(self):
        return self.connected

    def AddConnectedAsset(self, schema_name):
        self.connected = _FakeAsset(schema_name)

    @property
    def NumberOfConnectedProperties(self):
        return 1 if self.connected is not None else 0

    def RemoveConnectedAsset(self):
        self.connected = None


class _FakeAsset(object):
    def __init__(self, name="GenericSchema"):
        self.Name = name
        self.props = {
            "generic_diffuse": _FakeAssetProp("generic_diffuse"),
            "generic_glossiness": _FakeAssetProp("generic_glossiness", 0.5),
            "generic_is_metal": _FakeAssetProp("generic_is_metal", False),
            "generic_bump_map": _FakeAssetProp("generic_bump_map"),
            "generic_bump_amount": _FakeAssetProp("generic_bump_amount", 0.0),
            "texture_ScaleLock": _FakeAssetProp("texture_ScaleLock", True),
            "texture_Lock": _FakeAssetProp("texture_Lock", True),
            "unifiedbitmap_Bitmap": _FakeAssetProp("unifiedbitmap_Bitmap", ""),
            "texture_RealWorldScaleX": _FakeAssetProp("texture_RealWorldScaleX", 0.0, "millimeters"),
            "texture_RealWorldScaleY": _FakeAssetProp("texture_RealWorldScaleY", 0.0, "millimeters"),
            "texture_RealWorldOffsetX": _FakeAssetProp("texture_RealWorldOffsetX", 0.0, "millimeters"),
            "texture_RealWorldOffsetY": _FakeAssetProp("texture_RealWorldOffsetY", 0.0, "millimeters"),
            "texture_WAngle": _FakeAssetProp("texture_WAngle", 0.0),
            "texture_URepeat": _FakeAssetProp("texture_URepeat", True),
            "texture_VRepeat": _FakeAssetProp("texture_VRepeat", True),
            "texture_LinkTextureTransforms": _FakeAssetProp("texture_LinkTextureTransforms", False),
        }

    def FindByName(self, nm):
        return self.props.get(nm)


class _FakeAppearanceAssetElement(object):
    def __init__(self, doc_alvo, eid, name, asset=None):
        self._doc = doc_alvo
        self.Id = _FakeElementId(eid)
        self.Name = name
        self._asset = asset or _FakeAsset()

    def GetRenderingAsset(self):
        return self._asset

    def Duplicate(self, new_name):
        copia = _FakeAppearanceAssetElement(self._doc, self._doc._next_id(), new_name, _FakeAsset())
        self._doc._assets.append(copia)
        self._doc._by_id[copia.Id.Value] = copia
        return copia


class _FakeAppearanceEditScope(object):
    def __init__(self, doc_alvo):
        self.doc_alvo = doc_alvo
        self.committed = False

    def Start(self, asset_id):
        ael = self.doc_alvo.GetElement(asset_id)
        return ael.GetRenderingAsset()

    def Commit(self, refresh):
        self.committed = True

    def Cancel(self):
        self.committed = False


class _FakeLayer(object):
    def __init__(self, func_str, width_ft, mat_id):
        self.Function = func_str
        self.Width = width_ft
        self.MaterialId = _FakeElementId(mat_id)


class _FakeCompoundStructure(object):
    def __init__(self, layers):
        self._layers = [_FakeLayer(l.Function, l.Width, l.MaterialId.Value) for l in layers]

    def GetLayers(self):
        return list(self._layers)

    def SetMaterialId(self, idx, mat_id):
        val = mat_id.Value if hasattr(mat_id, "Value") else int(mat_id)
        self._layers[idx].MaterialId = _FakeElementId(val)


class _FakeFloorType(object):
    def __init__(self, doc_alvo, eid, name, layers):
        self._doc = doc_alvo
        self.Id = _FakeElementId(eid)
        self.Name = name
        self._cs = _FakeCompoundStructure(layers)

    def GetCompoundStructure(self):
        return _FakeCompoundStructure(self._cs.GetLayers())

    def SetCompoundStructure(self, cs):
        self._cs = _FakeCompoundStructure(cs.GetLayers())

    def Duplicate(self, new_name):
        novo = _FakeFloorType(self._doc, self._doc._next_id(), new_name, self._cs.GetLayers())
        self._doc._floor_types.append(novo)
        self._doc._by_id[novo.Id.Value] = novo
        return novo


class _FakeFloor(object):
    def __init__(self, eid, type_id):
        self.Id = _FakeElementId(eid)
        self._type_id = _FakeElementId(type_id)
        self.Category = types.SimpleNamespace(Name="Pisos")

    def GetTypeId(self):
        return self._type_id

    def ChangeTypeId(self, new_tid):
        self._type_id = new_tid


class _FakeCollector(object):
    def __init__(self, doc_alvo):
        self._doc = doc_alvo
        self._items = []

    def OfClass(self, cls):
        if cls is _FakeMaterial:
            self._items = list(self._doc._materials)
        elif cls is _FakeFillPatternElement:
            self._items = list(self._doc._fill_patterns)
        elif cls is _FakeAppearanceAssetElement:
            self._items = list(self._doc._assets)
        elif cls is _FakeFloorType:
            self._items = list(self._doc._floor_types)
        else:
            self._items = []
        return self

    def ToElements(self):
        return list(self._items)


class _FakeTransaction(object):
    def __init__(self, doc_alvo, title):
        self.doc_alvo = doc_alvo
        self.title = title

    def Start(self):
        self.doc_alvo.IsModifiable = True

    def GetFailureHandlingOptions(self):
        return types.SimpleNamespace(
            SetFailuresPreprocessor=lambda *a: None,
            SetClearAfterRollback=lambda *a: None,
        )

    def SetFailureHandlingOptions(self, opts):
        pass

    def Commit(self):
        self.doc_alvo.IsModifiable = False

    def RollBack(self):
        self.doc_alvo.IsModifiable = False


class _FakeDoc(object):
    def __init__(self):
        self._counter = 200
        self.IsModifiable = False
        self._materials = []
        self._fill_patterns = []
        self._assets = []
        self._floor_types = []
        self._by_id = {}
        base_asset = _FakeAppearanceAssetElement(self, 100, "Generic Padrao")
        self._assets.append(base_asset)
        self._by_id[100] = base_asset
        mat_existente = _FakeMaterial(101, "Concreto Base", asset_id=100)
        self._materials.append(mat_existente)
        self._by_id[101] = mat_existente

    def _next_id(self):
        self._counter += 1
        return self._counter

    def GetElement(self, eid):
        key = eid.Value if hasattr(eid, "Value") else int(eid)
        return self._by_id.get(key)


class TestMateriaisGen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_revit_stubs()
        import Snippets._materiais_gen as mg
        cls.mg = mg

    def test_compatibilidade_ironpython_sem_bom_fstring_xaml_valido_e_sem_marcas_externas(self):
        btn_dir = os.path.join(REPO_ROOT, "AutoBIM.tab", "Criação e Biblioteca.panel", "CriadorMateriais.pushbutton")
        arquivos_py = [
            os.path.join(btn_dir, "script.py"),
            os.path.join(LIB_DIR, "Snippets", "_materiais_gen.py"),
        ]
        padrao_proibido = re.compile(r"(\bOC_|\bMAPA\b|(?i:Oficina\s+Criativa))")

        for p in arquivos_py:
            self.assertTrue(os.path.isfile(p), "Arquivo ausente: " + p)
            with open(p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM proibido em IronPython: " + p)
            texto = raw.decode("utf-8")
            self.assertIsNone(
                padrao_proibido.search(texto),
                "Mencao externa proibida encontrada em: " + p,
            )
            tree = ast.parse(texto, filename=p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string Python 3 proibida em: " + p)
                if hasattr(ast, "AnnAssign"):
                    self.assertFalse(isinstance(node, ast.AnnAssign), "Type annotation Py3 proibida em: " + p)

        # Valida XAML bem-formado e nomes dos controles
        root = ET.fromstring(self.mg.XAML_CRIADOR_MATERIAIS.encode("utf-8"))
        ns_x = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
        nomes_xaml = set()
        paineis_sem_fonte = {"StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"}
        attrs_fonte_diretos = {"FontWeight", "FontSize", "Foreground", "FontFamily"}
        for el in root.iter():
            tag_limpa = el.tag.split("}")[-1]
            if tag_limpa in paineis_sem_fonte:
                proibidos_el = attrs_fonte_diretos.intersection(set(el.attrib.keys()))
                self.assertEqual(
                    proibidos_el, set(), "Atributo de fonte direto invalido em " + tag_limpa + ": " + str(proibidos_el)
                )
            nm = el.attrib.get(ns_x)
            if nm:
                nomes_xaml.add(nm)
        esperados = {
            "cmb_receita_existente", "cmb_familia", "cmb_acabamento", "txt_fabricante",
            "txt_modelo", "txt_cor_nome", "chk_nome_auto", "txt_nome_material",
            "btn_abrir_galeria", "img_padrao_atual", "lbl_padrao_atual", "btn_girar_90",
            "pnl_galeria_padroes", "btn_fechar_galeria", "txt_busca_padrao",
            "pnl_filtros_cat", "pnl_cards_galeria", "txt_larg_cm", "txt_alt_cm",
            "pnl_sub_solido_efeito", "cmb_efeito_parede", "txt_escala_parede_cm", "cmb_paleta_cimento",
            "pnl_banner_preset", "btn_voltar_peca", "btn_toggle_peca_real",
            "txt_junta_h_mm", "txt_junta_v_mm", "btn_travar_juntas", "exp_ajustes_finos",
            "txt_cor_rejunte", "cmb_borda", "txt_cor_1", "cmb_variacao_tom",
            "btn_fonte_cor_solida", "btn_fonte_imagens", "btn_fonte_pintar",
            "chk_misturar_cores", "pnl_pintar_mao", "pnl_amostras_pincel",
            "btn_add_cor_pincel", "cmb_bloco_pintura", "lbl_repeticao_pintura",
            "lbl_contagem_pintura", "btn_desfazer_pintura", "btn_limpar_pintura",
            "pnl_repeticao_peca", "lbl_repeticao_amostra", "pnl_cor_rejunte",
            "cmb_regra_mistura", "btn_selecionar_fotos", "txt_pasta_saida",
            "btn_linha_uma", "btn_linha_duas", "btn_gen_hachura", "btn_gen_desenho",
            "btn_gen_relevo", "btn_gen_cor", "btn_gen_normal", "btn_res_512",
            "btn_res_1024", "btn_res_2048", "btn_res_4096", "lbl_info_rejunte_px",
            "chk_aplicar_elemento", "cmb_camada_alvo", "txt_novo_nome_tipo",
            "lbl_resumo_mat", "lbl_resumo_hach", "lbl_badge_hach", "btn_copiar_resumo",
            "btn_prev_imagem", "btn_prev_hachura", "btn_prev_luz45", "btn_prev_luz15",
            "img_previa", "btn_importar_pat", "btn_exportar_pat",
            "btn_so_hachura_texturas", "btn_criar_material",
            "pnl_modal_pronto", "btn_pronto_fechar", "lbl_pronto_nome_mat",
            "lbl_pronto_subtitulo", "btn_pronto_aplicar_face",
            "btn_pronto_navegador", "btn_pronto_criar_outro",
        }
        self.assertTrue(esperados.issubset(nomes_xaml), "Controles ausentes no XAML: " + str(esperados - nomes_xaml))

        # Valida icones 96x96 e bundle.yaml
        for ic_nm in ("icon.png", "icon.dark.png"):
            ic_p = os.path.join(btn_dir, ic_nm)
            self.assertTrue(os.path.isfile(ic_p), "Icone ausente: " + ic_p)
            with open(ic_p, "rb") as f:
                hdr = f.read(24)
            self.assertEqual(hdr[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", hdr[16:24]), (96, 96))

        bundle_p = os.path.join(REPO_ROOT, "AutoBIM.tab", "Criação e Biblioteca.panel", "bundle.yaml")
        with open(bundle_p, "rb") as f:
            bundle_txt = f.read().decode("utf-8")
        self.assertIn("- CriadorMateriais", bundle_txt)

    def test_cores_pbr_clamp_50_240_variacao_tom_e_5_regras_mistura(self):
        mg = self.mg
        preto_cl, aj_p = mg.clamp_cor_pbr((0, 0, 0), ativar=True)
        self.assertEqual(preto_cl, (50, 50, 50))
        self.assertTrue(aj_p)

        branco_cl, aj_b = mg.clamp_cor_pbr((255, 255, 255), ativar=True)
        self.assertEqual(branco_cl, (240, 240, 240))
        self.assertTrue(aj_b)

        sem_cl, aj_off = mg.clamp_cor_pbr((0, 255, 128), ativar=False)
        self.assertEqual(sem_cl, (0, 255, 128))
        self.assertFalse(aj_off)

        pecas_4x4 = [{"row": r, "col": c} for r in range(4) for c in range(4)]

        # Xadrez
        cores_xad = mg.distribuir_cores_mistura(
            pecas_4x4, ["#C0B0A0", "#707580"], regra="xadrez", clamp_pbr=True, semente=10
        )
        self.assertEqual(cores_xad[0], (192, 176, 160))  # (0,0)
        self.assertEqual(cores_xad[1], (112, 117, 128))  # (0,1)
        self.assertEqual(cores_xad[4], (112, 117, 128))  # (1,0)

        # Listras
        cores_lis = mg.distribuir_cores_mistura(
            pecas_4x4, ["#C0B0A0", "#707580"], regra="listras", clamp_pbr=True
        )
        self.assertEqual(len(set(cores_lis[0:4])), 1)
        self.assertEqual(len(set(cores_lis[4:8])), 1)
        self.assertNotEqual(cores_lis[0], cores_lis[4])

        # Listelo a cada 3 fiadas
        cores_lst = mg.distribuir_cores_mistura(
            pecas_4x4, ["#C0B0A0", "#707580"], regra="listelo", listelo_passo=3, clamp_pbr=True
        )
        self.assertEqual(cores_lst[0], (192, 176, 160))   # row 0
        self.assertEqual(cores_lst[8], (112, 117, 128))   # row 2 (3a fiada -> listelo!)

        # Variacao de tom entre pecas
        cores_var = mg.distribuir_cores_mistura(
            pecas_4x4, ["#B4ACA0"], regra="percentual", variacao_tom_pct=12.0, clamp_pbr=True, semente=99
        )
        self.assertGreater(len(set(cores_var)), 3)
        for r, g, b in cores_var:
            self.assertTrue(50 <= r <= 240 and 50 <= g <= 240 and 50 <= b <= 240)

    def test_todas_34_paginacoes_celula_periodica_pecas_giro_90_e_juntas_separadas(self):
        mg = self.mg
        self.assertEqual(len(mg.CATALOGO_PAGINACOES), 34)

        for chave, _, _ in mg.CATALOGO_PAGINACOES:
            w_cm, h_cm, j_mm = mg.PRESETS_MEDIDA_PAGINACAO[chave]
            cel = mg.construir_paginacao(
                padrao=chave, largura_mm=w_cm * 10.0, altura_mm=h_cm * 10.0, junta_h_mm=j_mm, junta_v_mm=j_mm
            )
            self.assertTrue(cel["valido"], "Falha no padrao: " + chave)
            self.assertGreater(cel["cell_w_mm"], 10.0)
            self.assertGreater(cel["cell_h_mm"], 10.0)
            if chave == "solido":
                self.assertTrue(cel["sem_hachura"])
            else:
                self.assertGreater(len(cel["pecas"]), 0, "Sem pecas em: " + chave)
                self.assertGreater(len(cel["juntas_1linha"]), 0, "Sem juntas em: " + chave)
                # Verifica conversao .pat e FillGrid positivo em TODAS as 33 paginacoes com hachura!
                ln_pat = mg.converter_celula_para_linhas_pat(cel, duas_linhas=False)
                self.assertGreater(len(ln_pat), 0, "Sem linhas .pat em: " + chave)
                fg_specs = mg.converter_linhas_pat_para_fillgrids_spec(ln_pat)
                self.assertGreater(len(fg_specs), 0, "Sem FillGrid spec em: " + chave)
                for sp in fg_specs:
                    self.assertGreater(sp["offset_ft"], 0.0)
                    self.assertEqual(len(sp["segments_ft"]) % 2, 0)
                    self.assertTrue(all(s > 0.0 for s in sp["segments_ft"]))

        # Juntas H e V independentes + rotacao de 90 graus
        cel_hv = mg.construir_paginacao("alinhado", largura_mm=600.0, altura_mm=600.0, junta_h_mm=5.0, junta_v_mm=2.0)
        self.assertAlmostEqual(cel_hv["cell_w_mm"], 602.0, places=3)
        self.assertAlmostEqual(cel_hv["cell_h_mm"], 605.0, places=3)

        cel_rot = mg.construir_paginacao(
            "alinhado", largura_mm=600.0, altura_mm=600.0, junta_h_mm=5.0, junta_v_mm=2.0, giro_90_passos=1
        )
        self.assertAlmostEqual(cel_rot["cell_w_mm"], 605.0, places=3)
        self.assertAlmostEqual(cel_rot["cell_h_mm"], 602.0, places=3)

        # Florao 2x2 gira as 4 pecas em 0, 90, 180, 270
        cel_fl = mg.construir_paginacao("alinhado", 600.0, 600.0, repeticao_alinhado="florao")
        self.assertEqual(len(cel_fl["pecas"]), 4)
        self.assertEqual(sorted([int(p["rot_deg"]) for p in cel_fl["pecas"]]), [0, 90, 180, 270])

        # Validacao de medida que nao fecha na espinha de peixe + modo so_textura
        cel_nf = mg.construir_paginacao(
            "espinha_peixe", largura_mm=200.0, altura_mm=530.0, junta_h_mm=2.0, modo_nao_fecha="so_textura"
        )
        self.assertFalse(cel_nf["encaixa_hachura"])
        self.assertTrue(bool(cel_nf["aviso_encaixe"]))
        self.assertTrue(cel_nf["sem_hachura"])

        # Opus Romano / Padrao Frances: 13 pecas cobrindo 100% da celula 6M x 6M (junta 0 -> soma areas == cw*ch)
        cel_op = mg.construir_paginacao("opus_romano", largura_mm=600.0, altura_mm=400.0, junta_h_mm=0.0)
        self.assertEqual(len(cel_op["pecas"]), 13)
        area_pecas = 0.0
        for p in cel_op["pecas"]:
            xs = [pt[0] for pt in p["pts_mm"]]
            ys = [pt[1] for pt in p["pts_mm"]]
            area_pecas += (max(xs) - min(xs)) * (max(ys) - min(ys))
        self.assertAlmostEqual(area_pecas, cel_op["cell_w_mm"] * cel_op["cell_h_mm"], places=2)

    def test_motor_bezout_pat_alinhado_transpassado_espinha_chevron_hexagonal_e_2_linhas(self):
        mg = self.mg

        # Alinhado 1 linha (2 familias continuas) vs 2 linhas (4 familias continuas)
        cel_al = mg.construir_paginacao("alinhado", 600.0, 600.0, junta_h_mm=4.0, junta_v_mm=4.0)
        ln_1 = mg.converter_celula_para_linhas_pat(cel_al, duas_linhas=False)
        ln_2 = mg.converter_celula_para_linhas_pat(cel_al, duas_linhas=True)
        self.assertEqual(len(ln_1), 2)
        self.assertEqual(len(ln_2), 4)
        self.assertTrue(all(len(l["segments_mm"]) == 0 for l in ln_1))

        # Transpassado 1/2: 1 linha horizontal continua + 1 familia vertical tracejada
        cel_tr = mg.construir_paginacao("transpassado", 600.0, 300.0, junta_h_mm=2.0, fracao_h="1/2")
        ln_tr = mg.converter_celula_para_linhas_pat(cel_tr, duas_linhas=False)
        continuas = [l for l in ln_tr if not l["segments_mm"]]
        tracejadas = [l for l in ln_tr if l["segments_mm"]]
        self.assertEqual(len(continuas), 1)
        self.assertGreaterEqual(len(tracejadas), 1)

        # Hexagonal topo plano: exatamente angulos 0, 60 e 120 graus!
        cel_hx = mg.construir_paginacao("hexagonal", 200.0, 200.0, junta_h_mm=2.0, orientacao_hex="topo_plano")
        ln_hx = mg.converter_celula_para_linhas_pat(cel_hx, duas_linhas=False)
        angulos_hx = sorted(set(int(round(l["angle_deg"])) % 180 for l in ln_hx))
        self.assertEqual(angulos_hx, [0, 60, 120])

        # Espinha 45, Escama 90 e Chevron 45 geram familias validas com offset > 0
        for pad in ("espinha_peixe", "escama_peixe", "chevron"):
            cel_e = mg.construir_paginacao(pad, 150.0, 600.0, junta_h_mm=2.0)
            ln_e = mg.converter_celula_para_linhas_pat(cel_e, duas_linhas=False)
            self.assertGreater(len(ln_e), 0, "Sem linhas .pat em: " + pad)
            for l in ln_e:
                self.assertGreater(l["offset_mm"], 1.0)

    def test_exportar_importar_pat_multiplos_padroes_unidades_densidade_e_fillgrid_positivo(self):
        mg = self.mg
        tmpdir = tempfile.mkdtemp(prefix="autobim_pat_")
        try:
            cel = mg.construir_paginacao("transpassado", 600.0, 300.0, junta_h_mm=2.0, fracao_h="1/3")
            linhas = mg.converter_celula_para_linhas_pat(cel)
            p_mod, p_des = mg.exportar_arquivos_pat(tmpdir, "Porcelanato_Teste", "AutoBIM - Teste", linhas)
            self.assertTrue(os.path.isfile(p_mod))
            self.assertTrue(os.path.isfile(p_des))

            parsed_mod = mg.parse_texto_pat(mg.ler_arquivo_pat_disco(p_mod))
            self.assertEqual(parsed_mod["units"], "MM")
            self.assertEqual(len(parsed_mod["patterns"]), 1)
            self.assertEqual(parsed_mod["patterns"][0]["type"], "MODEL")

            parsed_des = mg.parse_texto_pat(mg.ler_arquivo_pat_disco(p_des))
            self.assertEqual(parsed_des["patterns"][0]["type"], "DRAFTING")

            # Teste de .pat externo com multiplos padroes, polegadas, linha iniciando em -gap, ponto 0 e alta densidade
            pat_ext = (
                ";Arquivo externo\r\n"
                "*Tijolo_Inch, Tijolo em polegadas\r\n"
                "0, 0, 0, 0, 4\r\n"
                "90, 0, 0, 4, 4, -2, 2, 0, -4\r\n"
                "*Micro_Denso, Padrao ultra denso\r\n"
                ";%TYPE=MODEL\r\n"
                "45, 0, 0, 0, 0.25\r\n"
            )
            pr = mg.parse_texto_pat(pat_ext)
            self.assertEqual(len(pr["patterns"]), 2)

            norm_inch = mg.normalizar_padrao_pat_para_mm(pr["patterns"][0], unidade_forcada="INCH", tipo_forcado="MODEL")
            self.assertAlmostEqual(norm_inch["lines_mm"][0]["offset_mm"], 4.0 * 25.4, places=3)
            self.assertFalse(norm_inch["muito_densa"])

            # FillGrid specs todos com offset > 0 e segmentos pares estritamente positivos
            specs = mg.converter_linhas_pat_para_fillgrids_spec(norm_inch["lines_mm"])
            self.assertEqual(len(specs), 2)
            self.assertEqual(specs[0]["segments_ft"], [])
            self.assertGreater(len(specs[1]["segments_ft"]), 0)
            self.assertEqual(len(specs[1]["segments_ft"]) % 2, 0)
            self.assertTrue(all(s > 0.0 for s in specs[1]["segments_ft"]))

            norm_denso = mg.normalizar_padrao_pat_para_mm(pr["patterns"][1], unidade_forcada="MM", tipo_forcado="MODEL")
            self.assertTrue(norm_denso["muito_densa"])
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_gerador_pbr_pngs_validos_continuidade_seamless_bordas_e_previa_luz(self):
        mg = self.mg
        tmpdir = tempfile.mkdtemp(prefix="autobim_pbr_")
        try:
            cel = mg.construir_paginacao("espinha_peixe", 150.0, 450.0, junta_h_mm=3.0)
            # Verifica continuidade seamless toroidal no rasterizador Python puro
            buf_c, buf_h = mg._rasterizar_pbr_python_puro(
                cel, [(190, 175, 155), (165, 150, 132)], (105, 102, 98), 96, 96, borda="bisotada"
            )
            self.assertEqual(len(buf_c), 96 * 96 * 3)
            self.assertGreater(len(set(buf_h)), 2)  # fundo rejunte + chanfro bisotado + topo peca

            res_45 = mg.gerar_mapas_pbr(
                celula=cel,
                pasta_saida=tmpdir,
                slug_base="Espinha_Teste",
                cores_hex_lista=["#C8B9A6", "#B0A08E"],
                regra_mistura="sorteio_vizinha",
                borda="bisotada",
                intensidade_relevo=0.6,
                resolucao_px=128,
                gerar_normal=True,
                ang_luz_previa_deg=45.0,
                gravar_arquivos=True,
            )
            for k_p in ("path_cor", "path_relevo", "path_normal"):
                self.assertTrue(os.path.isfile(res_45[k_p]), "Mapa ausente: " + k_p)
                with open(res_45[k_p], "rb") as f:
                    sig = f.read(8)
                self.assertEqual(sig, b"\x89PNG\r\n\x1a\n")

            res_15 = mg.gerar_mapas_pbr(
                celula=cel,
                cores_hex_lista=["#C8B9A6", "#B0A08E"],
                borda="bisotada",
                intensidade_relevo=0.6,
                resolucao_px=128,
                ang_luz_previa_deg=15.0,
                gravar_arquivos=False,
            )
            self.assertNotEqual(res_45["png_luz_bytes"], res_15["png_luz_bytes"])
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_integracao_revit_mock_material_pbr_receita_e_duplicacao_camada_acabamento(self):
        mg = self.mg
        tmpdir = tempfile.mkdtemp(prefix="autobim_revit_")
        saved = {}
        patches = {
            "ElementId": _FakeElementId,
            "Color": _FakeColor,
            "UV": _FakeUV,
            "FillGrid": _FakeFillGrid,
            "FillPattern": _FakeFillPattern,
            "FillPatternElement": _FakeFillPatternElement,
            "FillPatternTarget": types.SimpleNamespace(Model=1, Drafting=0),
            "FillPatternHostOrientation": types.SimpleNamespace(ToView=0),
            "Material": _FakeMaterial,
            "AppearanceAssetElement": _FakeAppearanceAssetElement,
            "AppearanceAssetEditScope": _FakeAppearanceEditScope,
            "FilteredElementCollector": _FakeCollector,
            "Transaction": _FakeTransaction,
            "UnitUtils": types.SimpleNamespace(
                ConvertFromInternalUnits=lambda ft, uid: ft / mg.MM if uid == "millimeters" else ft * 12.0
            ),
            "BuiltInParameter": types.SimpleNamespace(
                ALL_MODEL_MANUFACTURER="BIP_MANUF",
                ALL_MODEL_MODEL="BIP_MODEL",
                ALL_MODEL_DESCRIPTION="BIP_DESC",
                ALL_MODEL_INSTANCE_COMMENTS="BIP_COMM",
            ),
            "NetList": list,
        }
        for k, v in patches.items():
            saved[k] = (hasattr(mg, k), getattr(mg, k, None))
            setattr(mg, k, v)

        try:
            fdoc = _FakeDoc()
            cfg = {
                "familia": u"Porcelanato",
                "acabamento": u"Acetinado",
                "fabricante": u"Portobello",
                "modelo": u"Nord",
                "cor_nome": u"Cement",
                "padrao": "transpassado",
                "fracao_h": "1/3",
                "largura_mm": 1200.0,
                "altura_mm": 600.0,
                "junta_h_mm": 2.0,
                "junta_v_mm": 2.0,
                "cores_hex_lista": [u"#FFFFFF"],  # deve sofrer clamp PBR para #F0F0F0 (240,240,240)
                "cor_rejunte_hex": u"#808080",
                "borda": "bisotada",
                "clamp_pbr": True,
                "pasta_saida": tmpdir,
                "resolucao_px": 128,
                "intensidade_relevo": 0.5,
                "gerar_normal": True,
                "fonte_hachura": "gerar",
                "criar_hachura_desenho_1_50": True,
                "exportar_pat": True,
            }

            res = mg.criar_ou_atualizar_material_completo(fdoc, cfg)
            mat = res["material"]
            self.assertIn("AutoBIM - Porcelanato - Portobello - Nord - Cement - Acetinado - 120x60 cm", res["nome_material"])
            self.assertEqual((mat.Color.Red, mat.Color.Green, mat.Color.Blue), (240, 240, 240))
            self.assertGreater(mat.SurfaceForegroundPatternId.Value, 0)
            self.assertIsNotNone(res["fill_pattern_modelo"])
            self.assertIsNotNone(res["fill_pattern_desenho"])
            self.assertTrue(res["aparencia_pbr_aplicada"])

            # Confere que o AppearanceAsset foi duplicado (nao corrompeu o Concreto Base id=100) e recebeu escala 1:1
            self.assertNotEqual(mat.AppearanceAssetId.Value, 100)
            ael = fdoc.GetElement(mat.AppearanceAssetId)
            bmp_diff = ael.GetRenderingAsset().FindByName("generic_diffuse").GetSingleConnectedAsset()
            self.assertIsNotNone(bmp_diff)
            self.assertFalse(bmp_diff.FindByName("texture_ScaleLock").Value)
            self.assertAlmostEqual(
                bmp_diff.FindByName("texture_RealWorldScaleX").Value, res["celula"]["cell_w_mm"], places=2
            )
            self.assertAlmostEqual(
                bmp_diff.FindByName("texture_RealWorldScaleY").Value, res["celula"]["cell_h_mm"], places=2
            )

            # Confere round-trip da receita salva no Material
            rec_lida = mg.ler_receita_do_material(mat)
            self.assertIsNotNone(rec_lida)
            self.assertEqual(rec_lida["fabricante"], u"Portobello")
            self.assertEqual(rec_lida["fracao_h"], "1/3")
            self.assertEqual(len(mg.listar_materiais_com_receita(fdoc)), 1)

            # Testa duplicacao de tipo e troca apenas da camada de acabamento de um Piso
            camadas_orig = [
                _FakeLayer("Finish1", 10.0 * mg.MM, 101),
                _FakeLayer("Substrate", 25.0 * mg.MM, 101),
                _FakeLayer("Structure", 120.0 * mg.MM, 101),
            ]
            ft_orig = _FakeFloorType(fdoc, fdoc._next_id(), "Piso Ceramico Base", camadas_orig)
            fdoc._floor_types.append(ft_orig)
            fdoc._by_id[ft_orig.Id.Value] = ft_orig
            piso = _FakeFloor(fdoc._next_id(), ft_orig.Id.Value)

            res_ap = mg.aplicar_material_em_elemento(
                fdoc, piso, mat.Id, indice_camada=None, nome_novo_tipo=None, duplicar_tipo=True
            )
            novo_tipo = res_ap["tipo_aplicado"]
            self.assertNotEqual(novo_tipo.Id.Value, ft_orig.Id.Value)
            self.assertEqual(piso.GetTypeId().Value, novo_tipo.Id.Value)

            # Tipo original intacto; novo tipo com apenas a camada 0 alterada!
            self.assertEqual(ft_orig.GetCompoundStructure().GetLayers()[0].MaterialId.Value, 101)
            novas_camadas = novo_tipo.GetCompoundStructure().GetLayers()
            self.assertEqual(novas_camadas[0].MaterialId.Value, mat.Id.Value)
            self.assertEqual(novas_camadas[1].MaterialId.Value, 101)
            self.assertEqual(novas_camadas[2].MaterialId.Value, 101)

            # Testa "Criar hachura e exportar texturas" sem adicionar novo Material no doc
            qtd_mats_antes = len(fdoc._materials)
            cfg_so = dict(cfg)
            cfg_so["nome_material"] = u"AutoBIM - Somente Hachura"
            res_so = mg.criar_hachura_e_texturas_sem_material(fdoc, cfg_so)
            self.assertEqual(len(fdoc._materials), qtd_mats_antes)
            self.assertIsNotNone(res_so["fill_pattern_modelo"])
            self.assertTrue(os.path.isfile(res_so["texturas"]["path_cor"]))
        finally:
            for k, (tinha, val_ant) in saved.items():
                if tinha:
                    setattr(mg, k, val_ant)
                elif hasattr(mg, k):
                    delattr(mg, k)
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_presets_medida_peca_real_rejunte_px_e_miniaturas_galeria(self):
        mg = self.mg
        for chave, _, _ in mg.CATALOGO_PAGINACOES:
            self.assertIn(chave, mg.PRESETS_MEDIDA_PAGINACAO)
            self.assertIn(chave, mg.CATEGORIA_DE_PAGINACAO)
            # Todos os 17 presets de fabrica devem fechar hachura exata sem aviso
            w_cm, h_cm, j_mm = mg.PRESETS_MEDIDA_PAGINACAO[chave]
            cel_p = mg.construir_paginacao(chave, w_cm * 10.0, h_cm * 10.0, junta_h_mm=j_mm, junta_v_mm=j_mm)
            self.assertTrue(cel_p["encaixa_hachura"], "Preset nao fechou exato em: " + chave)

        # Dama 7x21 cm junta seca: celula 42x42 cm + linhas continuas fechando blocos em 0 e 90 graus
        cel_dama = mg.construir_paginacao("dama", 70.0, 210.0, junta_h_mm=0.0)
        self.assertAlmostEqual(cel_dama["cell_w_mm"], 420.0, places=2)
        ln_dama = mg.converter_celula_para_linhas_pat(cel_dama, duas_linhas=False)
        cont_dama = [l for l in ln_dama if not l["segments_mm"]]
        ang_cont = sorted(set(int(round(l["angle_deg"])) % 180 for l in cont_dama))
        self.assertEqual(ang_cont, [0, 90])

        # Escama de Peixe 7x42 cm junta seca: celula 84x84 cm e 100% da celula coberta (zero lacunas)
        cel_esc = mg.construir_paginacao("escama_peixe", 70.0, 420.0, junta_h_mm=0.0)
        self.assertAlmostEqual(cel_esc["cell_w_mm"], 840.0, places=2)
        buf_c, buf_h = mg._rasterizar_pbr_python_puro(cel_esc, [(220, 215, 208)], (0, 0, 0), 72, 72)
        self.assertTrue(all(h_v == 235 for h_v in buf_h), "Lacuna encontrada na celula de escama_peixe!")

        # Espinha de Peixe 45 graus 7x42 cm junta seca: celula 59.4x9.9 cm, 100% coberta sem triangulos faltando!
        cel_esp = mg.construir_paginacao("espinha_peixe", 70.0, 420.0, junta_h_mm=0.0)
        self.assertAlmostEqual(cel_esp["cell_w_mm"], 6.0 * 70.0 * math.sqrt(2.0), places=2)
        self.assertAlmostEqual(cel_esp["cell_h_mm"], 70.0 * math.sqrt(2.0), places=2)
        _, buf_h_esp = mg._rasterizar_pbr_python_puro(cel_esp, [(220, 215, 208)], (0, 0, 0), 120, 24)
        self.assertTrue(all(h_v == 235 for h_v in buf_h_esp), "Triangulo/lacuna encontrada em espinha_peixe!")

        # Medida nominal 20x10 cm com 2 mm de rejunte -> peca real 19,8 x 9,8 cm (198 x 98 mm)
        w_real, h_real = mg.calcular_medida_real_peca(20.0, 10.0, 2.0, 2.0, eh_medida_real=False)
        self.assertAlmostEqual(w_real, 198.0, places=3)
        self.assertAlmostEqual(h_real, 98.0, places=3)

        # Rejunte de 3 mm em celula 60,3x60,3 cm a 2048 px -> ~10,2 px
        cel_60 = mg.construir_paginacao("alinhado", 600.0, 600.0, junta_h_mm=3.0)
        rej_px = mg.calcular_rejunte_em_pixels(cel_60, 3.0, 2048)
        self.assertAlmostEqual(rej_px, 10.2, places=1)

        # Miniaturas PNG 64x64 validas e cacheadas
        for chave in ("alinhado", "transpassado", "dama", "espinha_peixe", "escama_peixe", "hexagonal", "cubo_3d", "irregular", "solido"):
            png1 = mg.gerar_miniatura_padrao_png(chave, tamanho_px=64)
            self.assertEqual(png1[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", png1[16:24]), (64, 64))
            png2 = mg.gerar_miniatura_padrao_png(chave, tamanho_px=64)
            self.assertIs(png1, png2)

    def test_fase2_mosaicos_pedras_4_bordas_e_10_texturas_procedurais(self):
        mg = self.mg

        # 1) Espinha dupla e tripla: cobertura 100% sem lacunas em junta seca
        for pad_e in ("espinha_dupla", "espinha_tripla"):
            cel_e = mg.construir_paginacao(pad_e, 70.0, 420.0, junta_h_mm=0.0)
            self.assertTrue(cel_e["encaixa_hachura"])
            _, bh_e = mg._rasterizar_pbr_python_puro(cel_e, [(210, 205, 195)], (0, 0, 0), 96, 48)
            self.assertTrue(all(v == 235 for v in bh_e), "Lacuna encontrada em: " + pad_e)

        # 2) Intertravado 16 faces: cada bloco possui exatamente 16 vertices
        cel_p16 = mg.construir_paginacao("intertravado_16", 220.0, 110.0, junta_h_mm=3.0)
        self.assertEqual(len(cel_p16["pecas"]), 2)
        self.assertEqual(len(cel_p16["pecas"][0]["pts_mm"]), 16)

        # 3) Octogono com tozinho: octogono (8 vertices) + tozinho (4 vertices)
        cel_oct = mg.construir_paginacao("octogono_tozinho", 200.0, 200.0, junta_h_mm=2.0)
        self.assertEqual([len(p["pts_mm"]) for p in cel_oct["pecas"]], [8, 4])

        # 4) Cubo 3D: 6 losangos (2 cubos completos) e sombreamento isometrico 3 tons automatico com 1 cor
        cel_cb = mg.construir_paginacao("cubo_3d", 200.0, 115.0, junta_h_mm=2.0)
        self.assertEqual(len(cel_cb["pecas"]), 6)
        cores_cb = mg.distribuir_cores_mistura(cel_cb["pecas"], ["#B8B2A8"], variacao_tom_pct=0.0)
        self.assertEqual(len(set(cores_cb)), 3)

        # 5) Amarelinha (5 grandes + 5 pequenos = 10 pecas cobrindo 100%) e Pedra Irregular (16 pedras)
        cel_am = mg.construir_paginacao("amarelinha", 400.0, 400.0, junta_h_mm=0.0)
        self.assertEqual(len(cel_am["pecas"]), 10)
        _, bh_am = mg._rasterizar_pbr_python_puro(cel_am, [(210, 205, 195)], (0, 0, 0), 75, 75)
        self.assertTrue(all(v == 235 for v in bh_am))

        cel_irr = mg.construir_paginacao("irregular", 400.0, 400.0, junta_h_mm=8.0)
        self.assertEqual(len(cel_irr["pecas"]), 16)

        # 6) 4 tipos de borda (reta, bisotada, quebrada, natural)
        self.assertEqual([b[0] for b in mg.BORDAS_PECA], ["reta", "bisotada", "quebrada", "natural"])
        cel_bd = mg.construir_paginacao("alinhado", 300.0, 300.0, junta_h_mm=6.0)
        mapas_borda = {}
        for cod_b, _ in mg.BORDAS_PECA:
            _, bh_b = mg._rasterizar_pbr_python_puro(cel_bd, [(200, 195, 185)], (90, 90, 90), 64, 64, borda=cod_b)
            mapas_borda[cod_b] = bytes(bh_b)
        self.assertEqual(len(set(mapas_borda.values())), 4)

        # 7) Todos os 10 efeitos procedurais de parede / piso monolitico + Paleta de 20 cores de microcimento
        self.assertEqual(len(mg.EFEITOS_TEXTURA_PAREDE), 10)
        self.assertEqual(len(mg.PALETA_CIMENTO_MONOLITICO), 21)  # Personalizada + 20 cores
        assinaturas_ef = set()
        for cod_ef, _, esc_cm in mg.EFEITOS_TEXTURA_PAREDE:
            self.assertGreaterEqual(esc_cm, 50.0)
            bc_ef, bh_ef = mg.sintetizar_textura_procedural_parede(
                cod_ef, (182, 181, 176), 64, 64, intensidade=0.6, semente=42
            )
            self.assertEqual(len(bc_ef), 64 * 64 * 3)
            self.assertEqual(len(bh_ef), 64 * 64)
            self.assertGreater(len(set(bh_ef)), 3, "Sem relevo no efeito: " + cod_ef)
            assinaturas_ef.add((cod_ef, bytes(bh_ef[:128])))
        self.assertEqual(len(assinaturas_ef), 10)

    def test_pintar_a_mao_supercelula_hit_test_arraste_receita_e_pos_criacao(self):
        mg = self.mg

        # 1) Expansao de supercelula 3x3 e 6x6 em padroes simples e complexos
        cel_al = mg.construir_paginacao("alinhado", 600.0, 600.0, junta_h_mm=3.0)
        sup_3 = mg.expandir_celula_bloco_pintura(cel_al, bloco=3)
        self.assertEqual(sup_3["bloco_pintura"], 3)
        self.assertEqual(len(sup_3["pecas"]), 9)
        self.assertAlmostEqual(sup_3["cell_w_mm"], 3.0 * cel_al["cell_w_mm"], places=2)
        self.assertAlmostEqual(sup_3["cell_h_mm"], 3.0 * cel_al["cell_h_mm"], places=2)

        sup_6 = mg.expandir_celula_bloco_pintura(cel_al, bloco=6)
        self.assertEqual(sup_6["bloco_pintura"], 6)
        self.assertEqual(len(sup_6["pecas"]), 36)

        for pad_cx in ("espinha_peixe", "hexagonal", "irregular"):
            cel_cx = mg.construir_paginacao(pad_cx, 150.0, 600.0, junta_h_mm=2.0)
            sup_cx = mg.expandir_celula_bloco_pintura(cel_cx, bloco=2)
            self.assertEqual(len(sup_cx["pecas"]), 4 * len(cel_cx["pecas"]), "Falha em: " + pad_cx)

        # 2) Hit-test toroidal exato (centro da peca 1,1 e wrap alem da borda da supercelula)
        pk_centro = mg.identificar_peca_pintura_em_mm(sup_3, 1.5 * cel_al["cell_w_mm"], 1.5 * cel_al["cell_h_mm"])
        self.assertEqual(pk_centro, u"1,1,0")
        pk_wrap = mg.identificar_peca_pintura_em_mm(
            sup_3, sup_3["cell_w_mm"] + 0.5 * cel_al["cell_w_mm"], 0.5 * cel_al["cell_h_mm"]
        )
        self.assertEqual(pk_wrap, u"0,0,0")

        # Hit-test tambem funciona em Espinha de Peixe inclinada
        cel_esp = mg.construir_paginacao("espinha_peixe", 70.0, 420.0, junta_h_mm=0.0)
        sup_esp = mg.expandir_celula_bloco_pintura(cel_esp, bloco=2)
        pk_esp = mg.identificar_peca_pintura_em_mm(sup_esp, 50.0, 25.0)
        self.assertIsNotNone(pk_esp)

        # 3) Clique para pintar, clique com mesma cor para apagar e arraste continuo
        mapa, acao1, mudou1 = mg.aplicar_pincelada_em_mapa({}, u"1,1,0", u"#A63D2A", modo_traco=None)
        self.assertEqual(acao1, "pintar")
        self.assertTrue(mudou1)
        self.assertEqual(mapa.get(u"1,1,0"), u"#A63D2A")

        # Arraste mantendo modo_traco='pintar' pinta a vizinha mesmo se repetir chamada na mesma peca
        mapa, _, mudou_drag = mg.aplicar_pincelada_em_mapa(mapa, u"1,2,0", u"#A63D2A", modo_traco=acao1)
        self.assertTrue(mudou_drag)
        self.assertEqual(mapa.get(u"1,2,0"), u"#A63D2A")

        # Segundo clique com a mesma cor apaga a peca clicada
        mapa, acao_apg, mudou_apg = mg.aplicar_pincelada_em_mapa(mapa, u"1,1,0", u"#A63D2A", modo_traco=None)
        self.assertEqual(acao_apg, "apagar")
        self.assertTrue(mudou_apg)
        self.assertNotIn(u"1,1,0", mapa)

        # 4) Rasterizacao PBR respeita exatamente as pecas pintadas vs pecas nao pintadas
        res_pint = mg.gerar_mapas_pbr(
            celula=sup_3,
            cores_hex_lista=[u"#DCD7CE"],
            cor_rejunte_hex=u"#808080",
            resolucao_px=96,
            clamp_pbr=True,
            gerar_normal=False,
            gerar_luz=False,
            gravar_arquivos=False,
            pintura_pecas={u"1,1,0": u"#A63D2A", u"0,2,0": u"#225C75"},
        )
        enq = mg.calcular_enquadramento_previa(sup_3, repetir_2x2=False, tamanho_quadro_px=380)
        self.assertAlmostEqual(enq["alvo_mm"], sup_3["cell_w_mm"], places=2)
        self.assertEqual(res_pint["png_cor_bytes"][:8], b"\x89PNG\r\n\x1a\n")
        cores_out = mg.distribuir_cores_mistura(
            sup_3["pecas"], [u"#DCD7CE"], clamp_pbr=True, pintura_pecas={u"1,1,0": u"#A63D2A"}
        )
        idx_c11 = [i for i, p in enumerate(sup_3["pecas"]) if p["pintura_key"] == u"1,1,0"][0]
        self.assertEqual(cores_out[idx_c11], (166, 61, 50))  # #A63D2A clamped 50..240 -> (166, 61, 50)

        # 5) Criacao no Revit Mock: hachura 2D leve na celula base (2 linhas) + textura/escala 3x3 + round-trip receita
        fdoc = _FakeDoc()
        tmpdir = tempfile.mkdtemp(prefix="autobim_pint_")
        saved = {}
        try:
            injetar = {
                "ElementId": _FakeElementId,
                "Color": _FakeColor,
                "UV": _FakeUV,
                "FillGrid": _FakeFillGrid,
                "FillPattern": _FakeFillPattern,
                "FillPatternElement": _FakeFillPatternElement,
                "FillPatternTarget": types.SimpleNamespace(Model=1, Drafting=0),
                "FillPatternHostOrientation": types.SimpleNamespace(ToView=0),
                "Material": _FakeMaterial,
                "AppearanceAssetElement": _FakeAppearanceAssetElement,
                "AppearanceAssetEditScope": _FakeAppearanceEditScope,
                "FilteredElementCollector": _FakeCollector,
                "Transaction": _FakeTransaction,
                "UnitUtils": types.SimpleNamespace(
                    ConvertFromInternalUnits=lambda ft, uid: ft / mg.MM if uid == "millimeters" else ft * 12.0
                ),
                "BuiltInParameter": types.SimpleNamespace(
                    ALL_MODEL_MANUFACTURER="BIP_MANUF",
                    ALL_MODEL_MODEL="BIP_MODEL",
                    ALL_MODEL_DESCRIPTION="BIP_DESC",
                    ALL_MODEL_INSTANCE_COMMENTS="BIP_COMM",
                ),
                "NetList": list,
                "RevitCommandId": types.SimpleNamespace(LookupPostableCommandId=lambda pc: ("CMD", pc)),
                "PostableCommand": types.SimpleNamespace(Paint="Paint", Materials="Materials"),
            }
            for k, v in injetar.items():
                saved[k] = (hasattr(mg, k), getattr(mg, k, None))
                setattr(mg, k, v)

            cfg_p = {
                "familia": u"Ladrilho Hidráulico",
                "acabamento": u"Fosco",
                "padrao": "alinhado",
                "largura_mm": 200.0,
                "altura_mm": 200.0,
                "junta_h_mm": 2.0,
                "junta_v_mm": 2.0,
                "modo_superficie": 3,
                "cores_hex_lista": [u"#E5E0D8"],
                "cor_rejunte_hex": u"#7A7874",
                "bloco_pintura": 3,
                "cores_pincel": [u"#A63D2A", u"#C9A227", u"#225C75", u"#333333"],
                "pintura_pecas": {u"1,1,0": u"#A63D2A", u"1,0,0": u"#C9A227"},
                "pasta_saida": tmpdir,
                "resolucao_px": 192,
                "gerar_normal": False,
            }
            res_rev = mg.criar_ou_atualizar_material_completo(fdoc, cfg_p)
            # Hachura 2D usa celula base (apenas 2 linhas ortogonais!), mas asset PBR usa supercelula 3x3 (606 x 606 mm)
            self.assertEqual(len(res_rev["linhas_pat"]), 2)
            self.assertAlmostEqual(res_rev["celula_base"]["cell_w_mm"], 202.0, places=2)
            self.assertAlmostEqual(res_rev["celula"]["cell_w_mm"], 606.0, places=2)

            ael = fdoc.GetElement(res_rev["material"].AppearanceAssetId)
            bmp_diff = ael.GetRenderingAsset().FindByName("generic_diffuse").GetSingleConnectedAsset()
            self.assertAlmostEqual(bmp_diff.FindByName("texture_RealWorldScaleX").Value, 606.0, places=2)
            self.assertAlmostEqual(bmp_diff.FindByName("texture_RealWorldScaleY").Value, 606.0, places=2)

            rec_pint = mg.ler_receita_do_material(res_rev["material"])
            self.assertEqual(rec_pint["modo_superficie"], 3)
            self.assertEqual(rec_pint["bloco_pintura"], 3)
            self.assertEqual(rec_pint["pintura_pecas"], {u"1,1,0": u"#A63D2A", u"1,0,0": u"#C9A227"})

            # 6) Pos-criacao Revit: PostableCommand.Paint e PostableCommand.Materials
            postados = []
            uiapp_mock = types.SimpleNamespace(
                CanPostCommand=lambda cid: True,
                PostCommand=lambda cid: postados.append(cid),
            )
            uidoc_mock = types.SimpleNamespace(Application=uiapp_mock)
            self.assertTrue(mg.disparar_comando_pos_criacao_revit(uidoc_mock, "aplicar_face"))
            self.assertTrue(mg.disparar_comando_pos_criacao_revit(uidoc_mock, "ver_navegador"))
            self.assertEqual(postados, [("CMD", "Paint"), ("CMD", "Materials")])
        finally:
            for k, (tinha, val_ant) in saved.items():
                if tinha:
                    setattr(mg, k, val_ant)
                elif hasattr(mg, k):
                    delattr(mg, k)
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_cacos_e_sem_expressao_geradora_em_sum_para_ironpython(self):
        mg = self.mg
        cel_cacos = mg.construir_paginacao("cacos", 300.0, 300.0, junta_h_mm=5.0)
        self.assertGreater(len(cel_cacos["pecas"]), 0)
        self.assertGreater(len(cel_cacos["juntas_1linha"]), 0)

        miniatura = mg.gerar_miniatura_padrao_png("cacos", tamanho_px=64)
        self.assertEqual(miniatura[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", miniatura[16:24]), (64, 64))

        # A regressao do IronPython nao se manifesta ao executar a soma em CPython.
        src_path = os.path.join(LIB_DIR, "Snippets", "_materiais_gen.py")
        with open(src_path, "r", encoding="utf-8") as f:
            arvore = ast.parse(f.read(), filename=src_path)
        funcoes = {no.name: no for no in arvore.body if isinstance(no, ast.FunctionDef)}
        for nome in ("construir_paginacao", "_fundir_intervalos_periodicos"):
            with self.subTest(funcao=nome):
                linhas = [
                    no.lineno for no in ast.walk(funcoes[nome])
                    if isinstance(no, ast.Call)
                    and isinstance(no.func, ast.Name) and no.func.id == "sum"
                    and any(isinstance(arg, ast.GeneratorExp) for arg in no.args)
                ]
                self.assertEqual(linhas, [], "sum() com expressao geradora em " + nome)


if __name__ == "__main__":
    unittest.main()

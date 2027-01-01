# -*- coding: utf-8 -*-
"""Conversor de Blocos 3D -> Familias .RFA limpas para Revit (AutoBIM - Fase 1).

Leitura local de .SKP, .OBJ/.MTL, .STL, .3DM e .GLB, previa 3D interativa
(Viewport3D WPF), silhueta vetorial 2D limpa em planta (com opcao tracejada
para pecas aereas) e ajuste PBR de cores (50-240).
"""

import codecs
import json
import math
import os
import re
import struct
import tempfile
import zlib

from Snippets import _ui_theme as tema
from Snippets._ui_guia import GuiaPassos

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("System.Drawing")
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
    clr.AddReference("WindowsBase")
    clr.AddReference("System.Windows.Forms")
except Exception:
    clr = None

try:
    from System import Byte, Array
    from System.Collections.Generic import List as NetList
except Exception:
    Byte = None
    Array = None
    NetList = None

try:
    import System.Drawing as SD
    import System.Drawing.Drawing2D as SD2D
    import System.Drawing.Imaging as SDI
    from System.IO import MemoryStream
    HAS_SYSTEM_DRAWING = True
except Exception:
    SD = None
    SD2D = None
    SDI = None
    MemoryStream = None
    HAS_SYSTEM_DRAWING = False

try:
    from System.Windows.Forms import (
        FolderBrowserDialog,
        OpenFileDialog,
        ColorDialog,
        DialogResult as WinFormsDialogResult,
    )
    from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
    from System.Windows.Media import Color as WpfColor, SolidColorBrush, Stretch as WpfStretch
    from System.Windows import (
        Visibility as WpfVisibility,
        Thickness as WpfThickness,
        CornerRadius as WpfCornerRadius,
        HorizontalAlignment as WpfHAlign,
        VerticalAlignment as WpfVAlign,
        TextWrapping as WpfTextWrap,
        FontWeights as WpfFontWeights,
        DragDropEffects as WpfDragDropEffects,
        DataFormats as WpfDataFormats,
    )
    from System.Windows.Controls import (
        Border as WpfBorder,
        CheckBox as WpfCheckBox,
        StackPanel as WpfStackPanel,
        TextBlock as WpfTextBlock,
        TextBox as WpfTextBox,
        Button as WpfButton,
        Grid as WpfGrid,
        ColumnDefinition as WpfColumnDefinition,
    )
    from System.Windows.Input import Cursors as WpfCursors
    HAS_WPF = True
except Exception:
    FolderBrowserDialog = None
    OpenFileDialog = None
    ColorDialog = None
    WinFormsDialogResult = None
    BitmapImage = None
    BitmapCacheOption = None
    WpfColor = None
    SolidColorBrush = None
    WpfStretch = None
    WpfVisibility = None
    WpfThickness = None
    WpfCornerRadius = None
    WpfHAlign = None
    WpfVAlign = None
    WpfTextWrap = None
    WpfFontWeights = None
    WpfDragDropEffects = None
    WpfDataFormats = None
    WpfBorder = None
    WpfCheckBox = None
    WpfStackPanel = None
    WpfTextBlock = None
    WpfTextBox = None
    WpfButton = None
    WpfGrid = None
    WpfColumnDefinition = None
    WpfCursors = None
    HAS_WPF = False

try:
    from Autodesk.Revit.DB import *
    from Autodesk.Revit.UI.Selection import ObjectType
    from pyrevit import forms, script
except Exception:
    ObjectType = None
    forms = None
    script = None


doc = None
uidoc = None

FT = 1.0 / 0.3048
CM = 1.0 / 30.48
MM = 1.0 / 304.8
EXT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_OUT_DIR = os.path.join(EXT_ROOT, "generated_families", "Blocos")
DEFAULT_TEX_DIR = os.path.join(EXT_ROOT, "generated_families", "Texturas")
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_conversor_blocos_settings.json")

SUBCAT_AEREO_NOME = u"AutoBIM_Aereo_Tracejado"
LINEPAT_AEREO_NOME = u"AutoBIM_Tracejado_Aereo"

CATEGORIAS_FAMILIA_BLOCOS = [
    ("mobiliario", u"Mobiliário", "OST_Furniture", ("mobiliario", "furniture", "movel")),
    ("gabinetes", u"Gabinetes / Marcenaria", "OST_Casework", ("gabinete", "casework")),
    ("equip_especial", u"Equipamento Especial", "OST_SpecialityEquipment", ("especial", "speciality", "specialty")),
    ("hidro", u"Peças Hidrossanitárias", "OST_PlumbingFixtures", ("hidro", "plumbing")),
    ("luminarias", u"Luminárias", "OST_LightingFixtures", ("lumin", "lighting")),
    ("mecanico", u"Equipamento Mecânico", "OST_MechanicalEquipment", ("mecanico", "mechanical")),
    ("eletrico", u"Equipamento Elétrico", "OST_ElectricalFixtures", ("eletrico", "electrical")),
    ("generico", u"Modelo Genérico", "OST_GenericModel", ("generico", "generic")),
]

UNIDADES_ESCALA_FT = [
    ("auto", u"Automática (detectar)", None),
    ("ft", u"Pés (ft / nativo Revit)", 1.0),
    ("m", u"Metros (m)", FT),
    ("cm", u"Centímetros (cm)", CM),
    ("mm", u"Milímetros (mm)", MM),
    ("in", u"Polegadas (in)", 1.0 / 12.0),
]

NIVEIS_DETALHE_MALHA = [
    ("alto", u"Alto (100% — Original)"),
    ("medio", u"Médio (redução moderada)"),
    ("leve", u"Leve (malha otimizada)"),
]

MODOS_PORTAS_2D = [
    ("nenhuma", u"Nenhuma"),
    ("1_esq", u"1 Porta (abre à esquerda)"),
    ("1_dir", u"1 Porta (abre à direita)"),
    ("2_side", u"2 Portas / Side by Side"),
]

MODOS_CONECTORES_HIDRO = [
    ("nenhum", u"Nenhum"),
    ("af", u"Água Fria (Ø 20 mm)"),
    ("af_aq", u"Água Fria + Quente (Ø 20 mm)"),
    ("esg_af", u"Esgoto (Ø 40 mm) + Água Fria (Ø 20 mm)"),
]

FORMATOS_SUPORTADOS = (".skp", ".obj", ".stl", ".3dm", ".glb")

CATALOGO_TIPOS_PRODUTO = [
    (u"Automático (pelo nome do arquivo)", "generico", False),
    (u"AMBIENTAÇÃO / DECORAÇÃO", "mobiliario", False),
    (u"AQUECEDOR", "equip_especial", True),
    (u"AR-CONDICIONADO (HI-WALL / CASSETE)", "mecanico", True),
    (u"ARMÁRIO / MARCENARIA", "gabinetes", False),
    (u"BACIA SANITÁRIA", "hidro", False),
    (u"BANCADA / PIA", "gabinetes", False),
    (u"BANHEIRA", "hidro", False),
    (u"CADEIRA / POLTRONA", "mobiliario", False),
    (u"CHUVEIRO / DUCHA", "hidro", True),
    (u"COIFA / EXAUSTOR", "mecanico", True),
    (u"COOKTOP / FOGÃO", "equip_especial", False),
    (u"CUBA DE EMBUTIR / SOBREPOR", "hidro", False),
    (u"ELETRODOMÉSTICO", "equip_especial", False),
    (u"FORNO / MICRO-ONDAS", "equip_especial", False),
    (u"GELADEIRA / REFRIGERADOR", "equip_especial", False),
    (u"LUMINÁRIA / PENDENTE", "luminarias", True),
    (u"MESA / APARADOR", "mobiliario", False),
    (u"SOFÁ", "mobiliario", False),
    (u"TORNEIRA / MISTURADOR", "hidro", False),
    (u"TV / ELETRÔNICO", "eletrico", False),
]

MODOS_INSERCAO_BLOCO = [
    ("livre", u"Livre", u"Livre: a peça fica solta, apoiada no piso ou num móvel, sem furar nada."),
    ("tampo", u"No piso ou tampo", u"No piso ou tampo: ideal para cubas e cooktops que recortam a bancada/tampo."),
    ("forro", u"No forro", u"No forro: peças suspensas ou de teto (coifas, pendentes, luminárias) em tracejado."),
    ("parede", u"Na parede", u"Na parede: peças fixadas na parede como duchas, hi-wall, TVs e arandelas."),
    ("face", u"Na face", u"Na face: a peça se fixa em qualquer superfície plana (parede, tampo, móvel ou laje inclinada)."),
]


def resolver_categoria_por_tipo_produto(tipo_produto):
    """Retorna (cat_key, aereo_sugerido) para um tipo de produto informado pelo usuario."""
    t_low = unicode(tipo_produto or u"").strip().lower()
    if not t_low or t_low.startswith(u"autom"):
        return ("generico", False)
    for rot, cat_key, aereo in CATALOGO_TIPOS_PRODUTO:
        if t_low == rot.lower():
            return (cat_key, bool(aereo))
    regras = [
        ((u"chuveir", u"ducha", u"torneira", u"misturador", u"cuba", u"bacia", u"vaso", u"banheira", u"hidro", u"registro"), "hidro", False),
        ((u"coifa", u"exaustor", u"ar-condicionado", u"hi-wall", u"cassete", u"split"), "mecanico", True),
        ((u"lumin", u"pendente", u"arandela", u"plafon", u"spot", u"abajur"), "luminarias", True),
        ((u"geladeira", u"refrigerador", u"fog", u"cooktop", u"forno", u"micro", u"lava", u"aquecedor", u"eletro"), "equip_especial", False),
        ((u"arm", u"gabinete", u"marcenaria", u"bancada", u"pia", u"nich"), "gabinetes", False),
        ((u"tv", u"telev", u"tomada", u"interruptor", u"eletr"), "eletrico", False),
        ((u"sofa", u"sofá", u"cadeira", u"poltrona", u"mesa", u"aparador", u"cama", u"ambienta", u"decor"), "mobiliario", False),
    ]
    for termos, cat_key, aereo in regras:
        for termo in termos:
            if termo in t_low:
                return (cat_key, bool(aereo or u"chuveir" in t_low or u"ducha" in t_low or u"aquecedor" in t_low))
    return ("generico", False)


def montar_nome_familia_produto(tipo_produto, fabricante, modelo, descricao, nome_arquivo_base=u""):
    """Monta nome padrao AutoBIM da familia a partir do produto/fabricante/modelo/descricao."""
    tp = unicode(tipo_produto or u"").strip()
    if tp.lower().startswith(u"autom"):
        tp = u""
    partes = []
    for val in (tp, fabricante, modelo, descricao):
        txt = unicode(val or u"").strip()
        if txt:
            partes.append(txt.upper() if val is tp else txt)
    if partes:
        bruto = u"_".join(partes)
        return u"AutoBIM_{}".format(_sanitizar_nome_arquivo(bruto))
    arq_txt = unicode(nome_arquivo_base or u"").strip()
    if arq_txt:
        return u"AutoBIM_{}".format(_sanitizar_nome_arquivo(arq_txt))
    return u""


def calcular_escala_por_medida_real(dim_base_ft, eixo, medida_valor, unidade_medida="cm"):
    """Calcula porcentagem de escala (ex: 100.0) para que o eixo escolhido atinja medida_valor."""
    try:
        val = float(medida_valor)
    except Exception:
        return 100.0
    if val <= 0.0:
        return 100.0
    if not dim_base_ft or len(dim_base_ft) < 3:
        return 100.0

    eixo_l = unicode(eixo or "altura").lower()
    if eixo_l.startswith("larg"):
        base_ft = float(dim_base_ft[0])
    elif eixo_l.startswith("prof"):
        base_ft = float(dim_base_ft[1])
    else:
        base_ft = float(dim_base_ft[2])
    if base_ft <= 1e-6:
        return 100.0

    uni_l = unicode(unidade_medida or "cm").lower()
    if uni_l == "mm":
        alvo_ft = val * MM
    elif uni_l == "m":
        alvo_ft = val * FT
    else:
        alvo_ft = val * CM
    return max(0.01, (alvo_ft / base_ft) * 100.0)


def formatar_cotas_lpa(dim_cm, modo="auto"):
    """Formata cotas L x P x A em mm (< 100 cm) ou cm no padrao decimal brasileiro."""
    if not dim_cm or len(dim_cm) < 3:
        return u"-"
    lx, py, az = float(dim_cm[0]), float(dim_cm[1]), float(dim_cm[2])
    modo_l = unicode(modo or "auto").lower()
    usar_mm = (modo_l == "mm") or (modo_l == "auto" and max(lx, py, az) < 100.0)

    def _fmt_num(v):
        s = u"{:.1f}".format(v)
        if s.endswith(u".0"):
            s = s[:-2]
        return s.replace(u".", u",")

    if usar_mm:
        return u"{} x {} x {} mm".format(_fmt_num(lx * 10.0), _fmt_num(py * 10.0), _fmt_num(az * 10.0))
    return u"{} x {} x {} cm".format(_fmt_num(lx), _fmt_num(py), _fmt_num(az))


def _init_ctx():
    global doc, uidoc
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document


def _carregar_prefs():
    try:
        if os.path.exists(SETTINGS_PATH):
            with codecs.open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _salvar_prefs(dados):
    try:
        atual = _carregar_prefs()
        atual.update(dados)
        with codecs.open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _parse_float_br(texto, default=0.0):
    s = unicode(texto or u"").strip().replace(u",", u".")
    try:
        return float(s)
    except Exception:
        return float(default)


def _sanitizar_nome_arquivo(texto, fallback=u"AutoBIM_Bloco"):
    limpo = re.sub(r'[\\/:*?"<>|]+', u"_", unicode(texto or u"").strip())
    limpo = re.sub(r"\s+", u" ", limpo).strip(" .")
    return limpo or fallback


# ==============================================================================
# LEITORES 3D (.OBJ/.MTL, .STL, .GLB, EXTRACAO DE TEXTURAS .SKP, REVIT API)
# ==============================================================================

def _cor_padrao_por_nome(nome):
    """Gera cor deterministica suave caso a malha nao traga material."""
    h = 0
    for ch in unicode(nome or u"bloco"):
        h = (h * 131 + ord(ch)) & 0xFFFFFF
    r = 120 + (h % 95)
    g = 120 + ((h >> 8) % 95)
    b = 120 + ((h >> 16) % 95)
    return (r, g, b)


def ler_mtl(caminho_mtl):
    """Le arquivo .mtl retornando mapa nome_material -> {'rgb', 'alpha', 'textura'}."""
    mats = {}
    if not caminho_mtl or not os.path.exists(caminho_mtl):
        return mats
    pasta = os.path.dirname(caminho_mtl)
    atual = None
    try:
        with codecs.open(caminho_mtl, "r", encoding="utf-8", errors="replace") as f:
            for raw_line in f:
                linha = raw_line.strip()
                if not linha or linha.startswith("#"):
                    continue
                partes = linha.split()
                chave = partes[0].lower()
                if chave == "newmtl" and len(partes) >= 2:
                    atual = linha[len(partes[0]):].strip()
                    mats[atual] = {"rgb": (190, 190, 190), "alpha": 255, "textura": None}
                elif atual is not None:
                    if chave == "kd" and len(partes) >= 4:
                        try:
                            r = int(round(max(0.0, min(1.0, float(partes[1]))) * 255.0))
                            g = int(round(max(0.0, min(1.0, float(partes[2]))) * 255.0))
                            b = int(round(max(0.0, min(1.0, float(partes[3]))) * 255.0))
                            mats[atual]["rgb"] = (r, g, b)
                        except Exception:
                            pass
                    elif chave == "d" and len(partes) >= 2:
                        try:
                            mats[atual]["alpha"] = int(round(max(0.0, min(1.0, float(partes[1]))) * 255.0))
                        except Exception:
                            pass
                    elif chave == "tr" and len(partes) >= 2:
                        try:
                            mats[atual]["alpha"] = int(round(max(0.0, min(1.0, 1.0 - float(partes[1]))) * 255.0))
                        except Exception:
                            pass
                    elif chave == "map_kd" and len(partes) >= 2:
                        tex_rel = linha[len(partes[0]):].strip().strip('"')
                        tex_abs = tex_rel if os.path.isabs(tex_rel) else os.path.join(pasta, tex_rel)
                        mats[atual]["textura"] = tex_abs
    except Exception:
        pass
    return mats


def ler_obj(caminho):
    """Le arquivo .obj (+ .mtl) e retorna lista de partes agrupadas por objeto/material."""
    pasta = os.path.dirname(caminho)
    verts_globais = []
    mats = {}
    grupos_faces = {}
    ordem_grupos = []
    obj_atual = u"Bloco"
    mat_atual = u"Material_Padrao"

    with codecs.open(caminho, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            linha = raw_line.strip()
            if not linha or linha.startswith("#"):
                continue
            partes = linha.split()
            cmd = partes[0].lower()
            if cmd == "mtllib" and len(partes) >= 2:
                mtl_rel = linha[len(partes[0]):].strip()
                mtl_path = mtl_rel if os.path.isabs(mtl_rel) else os.path.join(pasta, mtl_rel)
                mats.update(ler_mtl(mtl_path))
            elif cmd == "v" and len(partes) >= 4:
                try:
                    verts_globais.append((float(partes[1]), float(partes[2]), float(partes[3])))
                except Exception:
                    pass
            elif cmd in ("o", "g") and len(partes) >= 2:
                obj_atual = linha[len(partes[0]):].strip() or u"Bloco"
            elif cmd == "usemtl" and len(partes) >= 2:
                mat_atual = linha[len(partes[0]):].strip() or u"Material_Padrao"
            elif cmd == "f" and len(partes) >= 4:
                idxs = []
                n_v = len(verts_globais)
                for tok in partes[1:]:
                    v_str = tok.split("/")[0]
                    try:
                        vi = int(v_str)
                        vi = (vi - 1) if vi > 0 else (n_v + vi)
                        if 0 <= vi < n_v:
                            idxs.append(vi)
                    except Exception:
                        pass
                if len(idxs) < 3:
                    continue
                chave_g = (obj_atual, mat_atual)
                if chave_g not in grupos_faces:
                    grupos_faces[chave_g] = []
                    ordem_grupos.append(chave_g)
                for k in range(1, len(idxs) - 1):
                    grupos_faces[chave_g].append((idxs[0], idxs[k], idxs[k + 1]))

    partes_out = []
    for obj_nm, mat_nm in ordem_grupos:
        faces = grupos_faces[(obj_nm, mat_nm)]
        if not faces:
            continue
        remap = {}
        v_loc = []
        t_loc = []
        for a, b, c in faces:
            tri_loc = []
            for gi in (a, b, c):
                if gi not in remap:
                    remap[gi] = len(v_loc)
                    v_loc.append(verts_globais[gi])
                tri_loc.append(remap[gi])
            t_loc.append((tri_loc[0], tri_loc[1], tri_loc[2]))
        info_m = mats.get(mat_nm) or {}
        rgb = info_m.get("rgb") or _cor_padrao_por_nome(mat_nm)
        alpha = int(info_m.get("alpha", 255))
        nome_p = obj_nm if mat_nm == u"Material_Padrao" else u"{} ({})".format(obj_nm, mat_nm)
        partes_out.append({
            "nome": nome_p,
            "material": mat_nm,
            "rgb": tuple(rgb),
            "alpha": alpha,
            "textura": info_m.get("textura"),
            "vertices": v_loc,
            "triangulos": t_loc,
            "visivel": True,
        })
    return partes_out


def ler_stl(caminho):
    """Le arquivo .stl (binario ou ASCII) com deduplicacao de vertices."""
    with open(caminho, "rb") as f:
        raw = f.read()

    verts = []
    tris = []
    mapa_v = {}

    def _add_v(vx, vy, vz):
        chave = (round(float(vx), 5), round(float(vy), 5), round(float(vz), 5))
        idx = mapa_v.get(chave)
        if idx is None:
            idx = len(verts)
            verts.append((float(vx), float(vy), float(vz)))
            mapa_v[chave] = idx
        return idx

    eh_binario = False
    if len(raw) >= 84:
        n_tris = struct.unpack("<I", raw[80:84])[0]
        if 84 + n_tris * 50 == len(raw):
            eh_binario = True
            off = 84
            for _ in range(n_tris):
                vals = struct.unpack("<12fH", raw[off:off + 50])
                off += 50
                i0 = _add_v(vals[3], vals[4], vals[5])
                i1 = _add_v(vals[6], vals[7], vals[8])
                i2 = _add_v(vals[9], vals[10], vals[11])
                if i0 != i1 and i1 != i2 and i0 != i2:
                    tris.append((i0, i1, i2))

    if not eh_binario:
        texto = raw.decode("utf-8", errors="replace")
        atuais = []
        for linha in texto.splitlines():
            p = linha.strip().split()
            if len(p) >= 4 and p[0].lower() == "vertex":
                try:
                    atuais.append(_add_v(float(p[1]), float(p[2]), float(p[3])))
                except Exception:
                    pass
                if len(atuais) == 3:
                    if atuais[0] != atuais[1] and atuais[1] != atuais[2] and atuais[0] != atuais[2]:
                        tris.append((atuais[0], atuais[1], atuais[2]))
                    atuais = []

    if not tris:
        return []
    nome_base = os.path.splitext(os.path.basename(caminho))[0]
    return [{
        "nome": nome_base or u"Malha STL",
        "material": u"STL_Padrao",
        "rgb": (188, 194, 202),
        "alpha": 255,
        "textura": None,
        "vertices": verts,
        "triangulos": tris,
        "visivel": True,
    }]


def _mat4_ident():
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a, b):
    out = [[0.0, 0.0, 0.0, 0.0] for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j]
    return out


def _mat4_de_node_gltf(node):
    if "matrix" in node and len(node["matrix"]) == 16:
        m = node["matrix"]
        # glTF armazena em column-major
        return [
            [float(m[0]), float(m[4]), float(m[8]), float(m[12])],
            [float(m[1]), float(m[5]), float(m[9]), float(m[13])],
            [float(m[2]), float(m[6]), float(m[10]), float(m[14])],
            [float(m[3]), float(m[7]), float(m[11]), float(m[15])],
        ]
    tx, ty, tz = [float(v) for v in node.get("translation", [0.0, 0.0, 0.0])]
    qx, qy, qz, qw = [float(v) for v in node.get("rotation", [0.0, 0.0, 0.0, 1.0])]
    sx, sy, sz = [float(v) for v in node.get("scale", [1.0, 1.0, 1.0])]

    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz

    return [
        [(1.0 - 2.0 * (yy + zz)) * sx, 2.0 * (xy - wz) * sy, 2.0 * (xz + wy) * sz, tx],
        [2.0 * (xy + wz) * sx, (1.0 - 2.0 * (xx + zz)) * sy, 2.0 * (yz - wx) * sz, ty],
        [2.0 * (xz - wy) * sx, 2.0 * (yz + wx) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _aplicar_mat4_pt(m, x, y, z):
    nx = m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3]
    ny = m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3]
    nz = m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3]
    # Conversao glTF (Y-up) -> Revit (Z-up): (x, -z, y)
    return (nx, -nz, ny)


def _ler_accessor_gltf(gltf_json, bin_bytes, acc_idx):
    acc = gltf_json["accessors"][acc_idx]
    bv = gltf_json["bufferViews"][acc["bufferView"]]
    base_off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    count = int(acc["count"])
    comp_t = int(acc["componentType"])
    acc_t = acc["type"]

    comp_map = {
        5120: ("b", 1),
        5121: ("B", 1),
        5122: ("h", 2),
        5123: ("H", 2),
        5125: ("I", 4),
        5126: ("f", 4),
    }
    n_comp_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    fmt_c, size_c = comp_map[comp_t]
    n_comp = n_comp_map[acc_t]
    stride = int(bv.get("byteStride") or (size_c * n_comp))

    out = []
    for i in range(count):
        off = base_off + i * stride
        vals = struct.unpack("<" + fmt_c * n_comp, bin_bytes[off:off + size_c * n_comp])
        out.append(vals[0] if n_comp == 1 else vals)
    return out


def ler_glb(caminho):
    """Le arquivo .glb (glTF 2.0 binario) e converte para Z-up em partes."""
    with open(caminho, "rb") as f:
        raw = f.read()
    if len(raw) < 20:
        raise ValueError(u"Arquivo GLB muito pequeno ou inválido.")
    magic, version, total_len = struct.unpack("<4sII", raw[:12])
    if magic != b"glTF" or version != 2:
        raise ValueError(u"Cabeçalho GLB inválido (esperado glTF v2).")

    pos = 12
    gltf_json = None
    bin_bytes = b""
    while pos + 8 <= len(raw) and pos < total_len:
        chunk_len, chunk_type = struct.unpack("<II", raw[pos:pos + 8])
        pos += 8
        chunk_data = raw[pos:pos + chunk_len]
        pos += chunk_len
        if chunk_type == 0x4E4F534A:
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:
            bin_bytes = chunk_data

    if gltf_json is None:
        raise ValueError(u"Chunk JSON ausente no arquivo GLB.")

    nodes = gltf_json.get("nodes", [])
    meshes = gltf_json.get("meshes", [])
    materials = gltf_json.get("materials", [])
    scenes = gltf_json.get("scenes", [])
    scene_idx = int(gltf_json.get("scene", 0))
    raizes = scenes[scene_idx].get("nodes", []) if scenes else list(range(len(nodes)))

    partes_out = []

    def _visitar_node(idx_n, m_pai):
        node = nodes[idx_n]
        m_loc = _mat4_mul(m_pai, _mat4_de_node_gltf(node))
        if "mesh" in node:
            mesh_d = meshes[int(node["mesh"])]
            mesh_nm = unicode(node.get("name") or mesh_d.get("name") or u"Malha_{}".format(idx_n))
            for p_idx, prim in enumerate(mesh_d.get("primitives", [])):
                modo_p = int(prim.get("mode", 4))
                if modo_p != 4:
                    continue
                attrs = prim.get("attributes", {})
                if "POSITION" not in attrs:
                    continue
                pos_raw = _ler_accessor_gltf(gltf_json, bin_bytes, int(attrs["POSITION"]))
                verts_t = [_aplicar_mat4_pt(m_loc, px, py, pz) for (px, py, pz) in pos_raw]
                if "indices" in prim:
                    idxs = _ler_accessor_gltf(gltf_json, bin_bytes, int(prim["indices"]))
                else:
                    idxs = list(range(len(verts_t)))
                tris = []
                for k in range(0, len(idxs) - 2, 3):
                    a, b, c = int(idxs[k]), int(idxs[k + 1]), int(idxs[k + 2])
                    if a != b and b != c and a != c:
                        tris.append((a, b, c))
                if not tris:
                    continue
                mat_nm = u"Material_GLB"
                rgb = (188, 194, 202)
                alpha = 255
                if "material" in prim:
                    m_info = materials[int(prim["material"])]
                    mat_nm = unicode(m_info.get("name") or u"Material_{}".format(prim["material"]))
                    pbr = m_info.get("pbrMetallicRoughness", {})
                    bcf = pbr.get("baseColorFactor")
                    if bcf and len(bcf) >= 3:
                        rgb = (
                            int(round(max(0.0, min(1.0, float(bcf[0]))) * 255.0)),
                            int(round(max(0.0, min(1.0, float(bcf[1]))) * 255.0)),
                            int(round(max(0.0, min(1.0, float(bcf[2]))) * 255.0)),
                        )
                        if len(bcf) >= 4:
                            alpha = int(round(max(0.0, min(1.0, float(bcf[3]))) * 255.0))
                    else:
                        rgb = _cor_padrao_por_nome(mat_nm)
                nome_parte = mesh_nm if len(mesh_d.get("primitives", [])) == 1 else u"{}_{}".format(mesh_nm, p_idx + 1)
                partes_out.append({
                    "nome": nome_parte,
                    "material": mat_nm,
                    "rgb": rgb,
                    "alpha": alpha,
                    "textura": None,
                    "vertices": verts_t,
                    "triangulos": tris,
                    "visivel": True,
                })
        for child_idx in node.get("children", []):
            _visitar_node(int(child_idx), m_loc)

    m_ident = _mat4_ident()
    if nodes:
        for r_idx in raizes:
            _visitar_node(int(r_idx), m_ident)
    elif meshes:
        # Fallback caso o GLB nao declare nodes
        for m_idx, mesh_d in enumerate(meshes):
            nodes.append({"mesh": m_idx, "name": mesh_d.get("name") or u"Malha_{}".format(m_idx)})
            _visitar_node(len(nodes) - 1, m_ident)

    return partes_out


def extrair_texturas_embutidas_skp(caminho_skp, pasta_saida):
    """Varre bytes do .skp e salva texturas PNG/JPG embutidas (>= 2048 bytes)."""
    if not caminho_skp or not os.path.exists(caminho_skp):
        return []
    if not os.path.isdir(pasta_saida):
        os.makedirs(pasta_saida)

    with open(caminho_skp, "rb") as f:
        raw = f.read()

    base = _sanitizar_nome_arquivo(os.path.splitext(os.path.basename(caminho_skp))[0])
    salvos = []
    vistos = set()

    # PNGs embutidos
    sig_png = b"\x89PNG\r\n\x1a\n"
    sig_iend = b"IEND"
    pos = 0
    idx_tex = 1
    while True:
        ini = raw.find(sig_png, pos)
        if ini < 0:
            break
        iend = raw.find(sig_iend, ini + 8)
        if iend < 0:
            break
        fim = iend + 8
        bloco = raw[ini:fim]
        if len(bloco) >= 2048 and len(bloco) <= 25 * 1024 * 1024:
            chave = (len(bloco), bloco[:32])
            if chave not in vistos:
                vistos.add(chave)
                out_p = os.path.join(pasta_saida, u"{}_tex_{:02d}.png".format(base, idx_tex))
                with open(out_p, "wb") as fout:
                    fout.write(bloco)
                salvos.append(out_p)
                idx_tex += 1
        pos = fim

    # JPEGs embutidos
    pos = 0
    while True:
        ini = raw.find(b"\xff\xd8\xff", pos)
        if ini < 0:
            break
        eoi = raw.find(b"\xff\xd9", ini + 4)
        if eoi < 0:
            break
        fim = eoi + 2
        bloco = raw[ini:fim]
        if len(bloco) >= 2048 and len(bloco) <= 25 * 1024 * 1024:
            chave = (len(bloco), bloco[:32])
            if chave not in vistos:
                vistos.add(chave)
                out_p = os.path.join(pasta_saida, u"{}_tex_{:02d}.jpg".format(base, idx_tex))
                with open(out_p, "wb") as fout:
                    fout.write(bloco)
                salvos.append(out_p)
                idx_tex += 1
        pos = fim

    return salvos


def _extrair_geometria_revit_para_partes(doc_ref, elementos):
    """Extrai Mesh/Solid de elementos Revit importados para a lista padrao de partes."""
    opts = Options()
    opts.DetailLevel = ViewDetailLevel.Fine
    opts.IncludeNonVisibleObjects = False

    por_mat = {}
    ordem = []

    def _registrar_mesh(mesh_obj, mat_id):
        if mesh_obj is None or mesh_obj.NumTriangles <= 0:
            return
        mat_el = doc_ref.GetElement(mat_id) if (mat_id is not None and mat_id != ElementId.InvalidElementId) else None
        if mat_el is not None:
            mat_nm = unicode(mat_el.Name)
            cor = getattr(mat_el, "Color", None)
            rgb = (int(cor.Red), int(cor.Green), int(cor.Blue)) if cor is not None else _cor_padrao_por_nome(mat_nm)
            alpha = int(round(max(0.0, min(100.0, 100.0 - float(getattr(mat_el, "Transparency", 0)))) * 2.55))
        else:
            mat_nm = u"Material_Importado"
            rgb = (188, 194, 202)
            alpha = 255

        if mat_nm not in por_mat:
            por_mat[mat_nm] = {
                "nome": mat_nm,
                "material": mat_nm,
                "rgb": rgb,
                "alpha": alpha,
                "textura": None,
                "vertices": [],
                "triangulos": [],
                "visivel": True,
            }
            ordem.append(mat_nm)

        alvo = por_mat[mat_nm]
        base_v = len(alvo["vertices"])
        for v in mesh_obj.Vertices:
            alvo["vertices"].append((float(v.X), float(v.Y), float(v.Z)))
        for k in range(mesh_obj.NumTriangles):
            tri = mesh_obj.get_Triangle(k)
            alvo["triangulos"].append((base_v + int(tri.get_Index(0)), base_v + int(tri.get_Index(1)), base_v + int(tri.get_Index(2))))

    def _percorrer_geom(geom_el):
        if geom_el is None:
            return
        for g_obj in geom_el:
            if isinstance(g_obj, GeometryInstance):
                _percorrer_geom(g_obj.GetInstanceGeometry())
            elif isinstance(g_obj, Mesh):
                _registrar_mesh(g_obj, getattr(g_obj, "MaterialElementId", None))
            elif isinstance(g_obj, Solid):
                if g_obj.Volume <= 1e-9 and g_obj.Faces.Size == 0:
                    continue
                for face in g_obj.Faces:
                    try:
                        m_f = face.Triangulate()
                        _registrar_mesh(m_f, getattr(face, "MaterialElementId", None))
                    except Exception:
                        pass

    for el in elementos:
        if el is None:
            continue
        try:
            _percorrer_geom(el.get_Geometry(opts))
        except Exception:
            pass

    return [por_mat[k] for k in ordem if por_mat[k]["triangulos"]]


def ler_via_revit_importer(app, caminho):
    """Le .skp ou .3dm usando motor nativo do Revit em familia temporaria descartavel."""
    if app is None:
        raise RuntimeError(u"Leitura de .SKP / .3DM requer o Revit ativo.")
    ext = os.path.splitext(caminho)[1].lower()
    rft_gen = _encontrar_rft_categoria(app, "generico")
    if not rft_gen:
        raise RuntimeError(u"Template .rft genérico não encontrado para importar '{}'.".format(ext))

    fdoc = app.NewFamilyDocument(rft_gen)
    try:
        v_3d = None
        for v in FilteredElementCollector(fdoc).OfClass(View3D).ToElements():
            if not v.IsTemplate:
                v_3d = v
                break
        if v_3d is None:
            for v in FilteredElementCollector(fdoc).OfClass(View).ToElements():
                if not v.IsTemplate:
                    v_3d = v
                    break

        with Transaction(fdoc, u"AutoBIM - Leitura Temporaria 3D") as t:
            t.Start()
            antes = set([el.Id for el in FilteredElementCollector(fdoc).WhereElementIsNotElementType().ToElements()])
            ok_imp = False
            el_imp_id = None
            if ext == ".skp":
                imp_opts = SKPImportOptions()
                try:
                    imp_opts.Placement = ImportPlacement.Origin
                except Exception:
                    pass
                try:
                    imp_opts.Unit = ImportUnit.Default
                except Exception:
                    pass
                try:
                    imp_opts.ImportUnit = ImportUnit.Default
                except Exception:
                    pass
                try:
                    el_imp_id = fdoc.Import(caminho, imp_opts, v_3d)
                    if el_imp_id is not None and el_imp_id != ElementId.InvalidElementId:
                        ok_imp = True
                except Exception:
                    ok_imp = False
                if not ok_imp:
                    try:
                        si = ShapeImporter()
                        geoms = si.Convert(fdoc, caminho)
                        ds = DirectShape.CreateElement(fdoc, ElementId(BuiltInCategory.OST_GenericModel))
                        ds.SetShape(geoms)
                        ok_imp = True
                    except Exception:
                        ok_imp = False
            else:
                # .3dm via ThreeDMImportOptions (3 args) ou fallback ShapeImporter
                opts_3dm_cls = globals().get("ThreeDMImportOptions")
                if opts_3dm_cls is not None:
                    try:
                        imp_3dm = opts_3dm_cls()
                        el_imp_id = fdoc.Import(caminho, imp_3dm, v_3d)
                        if el_imp_id is not None and el_imp_id != ElementId.InvalidElementId:
                            ok_imp = True
                    except Exception:
                        ok_imp = False
                if not ok_imp:
                    try:
                        si = ShapeImporter()
                        geoms = si.Convert(fdoc, caminho)
                        ds = DirectShape.CreateElement(fdoc, ElementId(BuiltInCategory.OST_GenericModel))
                        ds.SetShape(geoms)
                        ok_imp = True
                    except Exception:
                        ok_imp = False
            t.Commit()

        novos = [
            el for el in FilteredElementCollector(fdoc).WhereElementIsNotElementType().ToElements()
            if el.Id not in antes
        ]
        if el_imp_id is not None and el_imp_id != ElementId.InvalidElementId:
            el_direto = fdoc.GetElement(el_imp_id)
            if el_direto is not None and all(e.Id != el_direto.Id for e in novos):
                novos.append(el_direto)
        if not ok_imp and not novos:
            raise RuntimeError(u"O motor do Revit não conseguiu ler o arquivo '{}'.".format(os.path.basename(caminho)))
        return _extrair_geometria_revit_para_partes(fdoc, novos)
    finally:
        try:
            fdoc.Close(False)
        except Exception:
            pass


def carregar_arquivo_3d(caminho, app=None, pasta_texturas=None):
    """Despacha leitura pela extensao e retorna {'partes', 'texturas_extraidas', 'ext'}."""
    if not caminho or not os.path.exists(caminho):
        raise IOError(u"Arquivo não encontrado: {}".format(caminho))
    ext = os.path.splitext(caminho)[1].lower()
    texturas_extraidas = []
    if ext == ".obj":
        partes = ler_obj(caminho)
    elif ext == ".stl":
        partes = ler_stl(caminho)
    elif ext == ".glb":
        partes = ler_glb(caminho)
    elif ext in (".skp", ".3dm"):
        if ext == ".skp" and pasta_texturas:
            try:
                texturas_extraidas = extrair_texturas_embutidas_skp(caminho, pasta_texturas)
            except Exception:
                texturas_extraidas = []
        partes = ler_via_revit_importer(app, caminho)
    else:
        raise ValueError(u"Formato não suportado: {}. Use .skp, .obj, .stl, .3dm ou .glb.".format(ext))
    return {
        "partes": partes,
        "texturas_extraidas": texturas_extraidas,
        "ext": ext,
        "unidade_nativa_ft": (ext in (".skp", ".3dm")),
    }


# ==============================================================================
# PROCESSAMENTO GEOMETRICO PURO (TESTAVEL EM CPYTHON)
# ==============================================================================

def clamping_cor_pbr(rgb, minimo=50, maximo=240):
    """Restringe RGB para a faixa fisica PBR recomendada (50-240)."""
    lo = int(minimo)
    hi = int(maximo)
    return (
        max(lo, min(hi, int(rgb[0]))),
        max(lo, min(hi, int(rgb[1]))),
        max(lo, min(hi, int(rgb[2]))),
    )


def _bbox_bruto_partes(partes):
    xs, ys, zs = [], [], []
    for p in partes:
        for vx, vy, vz in p.get("vertices", []):
            xs.append(vx)
            ys.append(vy)
            zs.append(vz)
    if not xs:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def estimar_fator_unidade_auto(partes):
    """Infere fator para pes (FT) a partir do maior lado do bounding box bruto."""
    x0, x1, y0, y1, z0, z1 = _bbox_bruto_partes(partes)
    maior = max(x1 - x0, y1 - y0, z1 - z0)
    if maior <= 1e-6:
        return FT
    if maior > 500.0:
        return MM
    if maior > 15.0:
        return CM
    return FT


def transformar_partes(
    partes,
    escala=1.0,
    rot_x_deg=0.0,
    rot_y_deg=0.0,
    rot_z_deg=0.0,
    centralizar_xy=True,
    apoiar_z0=True,
):
    """Aplica escala, rotacoes Euler e alinhamento (centro XY=0, base Z=0) em pes."""
    esc = max(1e-5, float(escala))
    rx = math.radians(float(rot_x_deg))
    ry = math.radians(float(rot_y_deg))
    rz = math.radians(float(rot_z_deg))
    cx_r, sx_r = math.cos(rx), math.sin(rx)
    cy_r, sy_r = math.cos(ry), math.sin(ry)
    cz_r, sz_r = math.cos(rz), math.sin(rz)

    partes_trans = []
    xs_vis, ys_vis, zs_vis = [], [], []
    total_verts = 0
    total_tris = 0

    for p in partes:
        verts_novos = []
        for vx, vy, vz in p.get("vertices", []):
            x = float(vx) * esc
            y = float(vy) * esc
            z = float(vz) * esc
            if abs(rx) > 1e-8:
                y, z = y * cx_r - z * sx_r, y * sx_r + z * cx_r
            if abs(ry) > 1e-8:
                x, z = x * cy_r + z * sy_r, -x * sy_r + z * cy_r
            if abs(rz) > 1e-8:
                x, y = x * cz_r - y * sz_r, x * sz_r + y * cz_r
            verts_novos.append((x, y, z))
            if p.get("visivel", True):
                xs_vis.append(x)
                ys_vis.append(y)
                zs_vis.append(z)
        copia = dict(p)
        copia["vertices"] = verts_novos
        partes_trans.append(copia)
        if p.get("visivel", True):
            total_verts += len(verts_novos)
            total_tris += len(p.get("triangulos", []))

    if not xs_vis:
        return {
            "partes": partes_trans,
            "bbox": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            "dim_cm": (0.0, 0.0, 0.0),
            "total_verts": 0,
            "total_tris": 0,
        }

    x0, x1 = min(xs_vis), max(xs_vis)
    y0, y1 = min(ys_vis), max(ys_vis)
    z0, z1 = min(zs_vis), max(zs_vis)

    dx = -0.5 * (x0 + x1) if centralizar_xy else 0.0
    dy = -0.5 * (y0 + y1) if centralizar_xy else 0.0
    dz = -z0 if apoiar_z0 else 0.0

    if abs(dx) > 1e-8 or abs(dy) > 1e-8 or abs(dz) > 1e-8:
        for p in partes_trans:
            p["vertices"] = [(x + dx, y + dy, z + dz) for (x, y, z) in p["vertices"]]
        x0, x1 = x0 + dx, x1 + dx
        y0, y1 = y0 + dy, y1 + dy
        z0, z1 = z0 + dz, z1 + dz

    dim_cm = ((x1 - x0) / CM, (y1 - y0) / CM, (z1 - z0) / CM)
    return {
        "partes": partes_trans,
        "bbox": (x0, x1, y0, y1, z0, z1),
        "dim_cm": dim_cm,
        "total_verts": total_verts,
        "total_tris": total_tris,
    }


def _convex_hull_2d(pontos):
    pts = sorted(set([(round(float(x), 5), round(float(y), 5)) for (x, y) in pontos]))
    if len(pts) <= 2:
        return pts

    def _cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _dist_pt_segmento_2d(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _simplificar_douglas_peucker_loop(pts, tol):
    if len(pts) <= 4 or tol <= 1e-6:
        return list(pts)
    # Quebra o loop fechado no ponto mais distante do indice 0
    max_d0 = -1.0
    idx_far = 1
    p0 = pts[0]
    for i in range(1, len(pts)):
        d = math.hypot(pts[i][0] - p0[0], pts[i][1] - p0[1])
        if d > max_d0:
            max_d0 = d
            idx_far = i

    def _dp(seg):
        if len(seg) <= 2:
            return list(seg)
        dmax = -1.0
        idx = 0
        for i in range(1, len(seg) - 1):
            d = _dist_pt_segmento_2d(seg[i], seg[0], seg[-1])
            if d > dmax:
                dmax = d
                idx = i
        if dmax > tol:
            r1 = _dp(seg[:idx + 1])
            r2 = _dp(seg[idx:])
            return r1[:-1] + r2
        return [seg[0], seg[-1]]

    s1 = _dp(pts[:idx_far + 1])
    s2 = _dp(pts[idx_far:] + [pts[0]])
    res = s1[:-1] + s2[:-1]
    return res if len(res) >= 3 else list(pts)


def calcular_silhueta_planta_2d(partes_visiveis, grade_res=160, tolerancia_simplif=None):
    """Extrai contorno(s) 2D limpos da projecao XY via rasterizacao + Marching Squares."""
    xs, ys = [], []
    tris_2d = []
    for p in partes_visiveis:
        if not p.get("visivel", True):
            continue
        verts = p.get("vertices", [])
        for vx, vy, _ in verts:
            xs.append(vx)
            ys.append(vy)
        for a, b, c in p.get("triangulos", []):
            ax, ay, _ = verts[a]
            bx, by, _ = verts[b]
            cx, cy, _ = verts[c]
            tris_2d.append((ax, ay, bx, by, cx, cy))

    if not xs or not tris_2d:
        return []

    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    span_x = x1 - x0
    span_y = y1 - y0
    if span_x <= 1e-4 or span_y <= 1e-4:
        hull = _convex_hull_2d(list(zip(xs, ys)))
        return [hull] if len(hull) >= 3 else []

    maior = max(span_x, span_y)
    tol_uso = float(tolerancia_simplif) if tolerancia_simplif is not None else max(0.002, maior * 0.005)
    cell = maior / float(max(24, int(grade_res)))
    ox = x0 - 2.0 * cell
    oy = y0 - 2.0 * cell
    nx = int(math.ceil(span_x / cell)) + 4
    ny = int(math.ceil(span_y / cell)) + 4

    grade = [[0] * nx for _ in range(ny)]

    for ax, ay, bx, by, cx, cy in tris_2d:
        area2 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(area2) <= 1e-12:
            continue
        tx0 = max(0, int(math.floor((min(ax, bx, cx) - ox) / cell)))
        tx1 = min(nx - 1, int(math.ceil((max(ax, bx, cx) - ox) / cell)))
        ty0 = max(0, int(math.floor((min(ay, by, cy) - oy) / cell)))
        ty1 = min(ny - 1, int(math.ceil((max(ay, by, cy) - oy) / cell)))

        for iy in range(ty0, ty1 + 1):
            py = oy + (iy + 0.5) * cell
            row = grade[iy]
            for ix in range(tx0, tx1 + 1):
                if row[ix]:
                    continue
                px = ox + (ix + 0.5) * cell
                c1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                c2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
                c3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
                if (c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9) or (c1 <= 1e-9 and c2 <= 1e-9 and c3 <= 1e-9):
                    row[ix] = 1

    # Marching Squares sobre os centros das celulas (grade de nx x ny)
    # Arestas: 0=baixo, 1=dir, 2=cima, 3=esq
    ms_tabela = {
        1: [(3, 0)],
        2: [(0, 1)],
        3: [(3, 1)],
        4: [(1, 2)],
        5: [(3, 0), (1, 2)],
        6: [(0, 2)],
        7: [(3, 2)],
        8: [(2, 3)],
        9: [(2, 0)],
        10: [(0, 1), (2, 3)],
        11: [(2, 1)],
        12: [(1, 3)],
        13: [(1, 0)],
        14: [(0, 3)],
    }

    def _key_aresta(ix, iy, lado):
        if lado == 0:
            return ("h", ix, iy)
        if lado == 2:
            return ("h", ix, iy + 1)
        if lado == 3:
            return ("v", ix, iy)
        return ("v", ix + 1, iy)

    def _coord_aresta(ix, iy, lado):
        cx_c = ox + (ix + 0.5) * cell
        cy_c = oy + (iy + 0.5) * cell
        if lado == 0:
            return (cx_c + 0.5 * cell, cy_c)
        if lado == 1:
            return (cx_c + cell, cy_c + 0.5 * cell)
        if lado == 2:
            return (cx_c + 0.5 * cell, cy_c + cell)
        return (cx_c, cy_c + 0.5 * cell)

    adj = {}
    coords = {}
    for iy in range(ny - 1):
        r0 = grade[iy]
        r1 = grade[iy + 1]
        for ix in range(nx - 1):
            mask = (1 if r0[ix] else 0) | (2 if r0[ix + 1] else 0) | (4 if r1[ix + 1] else 0) | (8 if r1[ix] else 0)
            pares = ms_tabela.get(mask)
            if not pares:
                continue
            for l_a, l_b in pares:
                ka = _key_aresta(ix, iy, l_a)
                kb = _key_aresta(ix, iy, l_b)
                if ka not in coords:
                    coords[ka] = _coord_aresta(ix, iy, l_a)
                if kb not in coords:
                    coords[kb] = _coord_aresta(ix, iy, l_b)
                adj.setdefault(ka, []).append(kb)
                adj.setdefault(kb, []).append(ka)

    visitados = set()
    loops = []
    for k_ini in list(adj.keys()):
        if k_ini in visitados:
            continue
        loop_keys = [k_ini]
        visitados.add(k_ini)
        atual = k_ini
        anterior = None
        while True:
            prox = None
            for cand in adj.get(atual, []):
                if cand != anterior and cand not in visitados:
                    prox = cand
                    break
            if prox is None:
                break
            loop_keys.append(prox)
            visitados.add(prox)
            anterior = atual
            atual = prox
        if len(loop_keys) >= 4:
            pts_loop = [coords[k] for k in loop_keys]
            simpl = _simplificar_douglas_peucker_loop(pts_loop, max(tol_uso, cell * 0.45))
            if len(simpl) >= 3:
                loops.append(simpl)

    if not loops:
        hull = _convex_hull_2d(list(zip(xs, ys)))
        if len(hull) >= 3:
            loops.append(hull)
    return loops


def simplificar_malha_partes(partes, nivel="alto"):
    """Reduz triangulos por agrupamento espacial (vertex clustering) preservando partes pequenas."""
    nivel_l = unicode(nivel or "alto").lower()
    if nivel_l == "alto" or not partes:
        return [dict(p) for p in (partes or [])]

    fator = 0.015 if nivel_l == "medio" else 0.035
    x0, x1, y0, y1, z0, z1 = _bbox_bruto_partes(partes)
    maior = max(x1 - x0, y1 - y0, z1 - z0)
    passo = max(1e-4, maior * fator)

    out = []
    for p in partes:
        verts = p.get("vertices", [])
        tris = p.get("triangulos", [])
        if len(tris) <= 24 or not verts:
            out.append(dict(p))
            continue

        clusters = {}
        ordem_keys = []
        v_map = {}
        for vi, (vx, vy, vz) in enumerate(verts):
            key = (int(round(vx / passo)), int(round(vy / passo)), int(round(vz / passo)))
            if key not in clusters:
                clusters[key] = [0.0, 0.0, 0.0, 0, len(ordem_keys)]
                ordem_keys.append(key)
            c_acc = clusters[key]
            c_acc[0] += float(vx)
            c_acc[1] += float(vy)
            c_acc[2] += float(vz)
            c_acc[3] += 1
            v_map[vi] = c_acc[4]

        verts_novos = []
        for key in ordem_keys:
            sx, sy, sz, cnt, _ = clusters[key]
            verts_novos.append((sx / float(cnt), sy / float(cnt), sz / float(cnt)))

        tris_novos = []
        vistos = set()
        for a, b, c in tris:
            na, nb, nc = v_map[a], v_map[b], v_map[c]
            if na == nb or nb == nc or na == nc:
                continue
            chave_t = tuple(sorted((na, nb, nc)))
            if chave_t in vistos:
                continue
            vistos.add(chave_t)
            tris_novos.append((na, nb, nc))

        if not tris_novos:
            out.append(dict(p))
        else:
            copia = dict(p)
            copia["vertices"] = verts_novos
            copia["triangulos"] = tris_novos
            out.append(copia)
    return out


def planejar_vazio_corte_bancada(bbox, recuo_cm=2.0, prof_cm=30.0):
    """Calcula perfil XY e profundidade do vazio de corte (Void) para cubas/cooktops."""
    x0, x1, y0, y1, z0_b, _ = bbox
    lx = max(0.05, float(x1 - x0))
    ly = max(0.05, float(y1 - y0))
    rec_x = min(max(0.0, float(recuo_cm)) * CM, lx * 0.35)
    rec_y = min(max(0.0, float(recuo_cm)) * CM, ly * 0.35)
    vx0, vx1 = x0 + rec_x, x1 - rec_x
    vy0, vy1 = y0 + rec_y, y1 - rec_y
    prof_ft = max(5.0 * CM, float(prof_cm) * CM)
    z0_v = min(float(z0_b), 0.0) - prof_ft
    z1_v = max(float(z0_b), 0.0) + 5.0 * CM
    return {
        "pts_xy": [(vx0, vy0), (vx1, vy0), (vx1, vy1), (vx0, vy1)],
        "z0": z0_v,
        "z1": z1_v,
        "larg_cm": (vx1 - vx0) / CM,
        "prof_cm": (vy1 - vy0) / CM,
    }


def planejar_arcos_portas_bloco_2d(bbox, modo_portas="nenhuma"):
    """Calcula linhas de folha e arcos 90° em planta para armarios/geladeiras."""
    modo = unicode(modo_portas or "nenhuma")
    if modo == "nenhuma":
        return {"folhas": [], "arcos": []}

    x0, x1, y0, _, _, _ = bbox
    yf = float(y0)
    w = max(0.2, float(x1 - x0))
    folhas = []
    arcos = []

    def _amostrar_arco(cx, cy, r, ang_ini, ang_fim, steps=20):
        pts = []
        for k in range(steps + 1):
            t = float(k) / float(steps)
            ang = ang_ini + (ang_fim - ang_ini) * t
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        return pts

    if modo == "1_esq":
        folhas.append(((x0, yf), (x0, yf - w)))
        arcos.append(_amostrar_arco(x0, yf, w, 0.0, -0.5 * math.pi))
    elif modo == "1_dir":
        folhas.append(((x1, yf), (x1, yf - w)))
        arcos.append(_amostrar_arco(x1, yf, w, math.pi, 1.5 * math.pi))
    elif modo == "2_side":
        hw = 0.5 * w
        folhas.append(((x0, yf), (x0, yf - hw)))
        arcos.append(_amostrar_arco(x0, yf, hw, 0.0, -0.5 * math.pi))
        folhas.append(((x1, yf), (x1, yf - hw)))
        arcos.append(_amostrar_arco(x1, yf, hw, math.pi, 1.5 * math.pi))

    return {"folhas": folhas, "arcos": arcos}


def planejar_conectores_hidro(bbox, modo_conectores="nenhum"):
    """Retorna especificacao de conectores hidrossanitarios na base do bloco."""
    modo = unicode(modo_conectores or "nenhum")
    if modo == "nenhum":
        return []
    x0, x1, y0, y1, z0, _ = bbox
    cx = 0.5 * (float(x0) + float(x1))
    cy = 0.5 * (float(y0) + float(y1))
    zb = float(z0)
    if modo == "af":
        return [{"tipo": "af", "pos_xyz": (cx, cy, zb), "diam_mm": 20.0, "sistema": "DomesticColdWater"}]
    if modo == "af_aq":
        off = min(7.5 * CM, max(2.0 * CM, (x1 - x0) * 0.18))
        return [
            {"tipo": "af", "pos_xyz": (cx + off, cy, zb), "diam_mm": 20.0, "sistema": "DomesticColdWater"},
            {"tipo": "aq", "pos_xyz": (cx - off, cy, zb), "diam_mm": 20.0, "sistema": "DomesticHotWater"},
        ]
    if modo == "esg_af":
        off = min(10.0 * CM, max(2.5 * CM, (y1 - y0) * 0.22))
        return [
            {"tipo": "esg", "pos_xyz": (cx, cy, zb), "diam_mm": 40.0, "sistema": "Sanitary"},
            {"tipo": "af", "pos_xyz": (cx, cy + off, zb), "diam_mm": 20.0, "sistema": "DomesticColdWater"},
        ]
    return []


def converter_lote_arquivos(caminhos, op_base, app=None, construtor_fn=None):
    """Converte uma lista de arquivos 3D em familias .RFA individuais."""
    op_b = dict(op_base or {})
    out_dir = unicode(op_b.get("out_dir") or DEFAULT_OUT_DIR)
    fn_build = construtor_fn if construtor_fn is not None else construir_familia_bloco_rfa
    sucesso = []
    erros = []

    for arq in (caminhos or []):
        try:
            res = carregar_arquivo_3d(arq, app=app, pasta_texturas=DEFAULT_TEX_DIR)
            partes = res.get("partes") or []
            if not partes:
                raise RuntimeError(u"Sem geometria 3D válida.")
            det = op_b.get("detalhe_malha", "alto")
            partes_s = simplificar_malha_partes(partes, nivel=det)

            uni_key = op_b.get("uni_key", "auto")
            fator_u = None
            for uk, _, uf in UNIDADES_ESCALA_FT:
                if uk == uni_key:
                    fator_u = uf
                    break
            if fator_u is None:
                fator_u = 1.0 if res.get("unidade_nativa_ft") else estimar_fator_unidade_auto(partes_s)
            esc = fator_u * max(0.01, float(op_b.get("mult_escala", 1.0)))

            tr = transformar_partes(
                partes_s,
                escala=esc,
                rot_x_deg=float(op_b.get("rot_x_deg", 0.0)),
                rot_y_deg=float(op_b.get("rot_y_deg", 0.0)),
                rot_z_deg=float(op_b.get("rot_z_deg", 0.0)),
                centralizar_xy=bool(op_b.get("centralizar_xy", True)),
                apoiar_z0=bool(op_b.get("apoiar_z0", True)),
            )
            nome_base = _sanitizar_nome_arquivo(os.path.splitext(os.path.basename(arq))[0])
            nome_fam = u"AutoBIM_{}".format(nome_base)
            out_rfa = os.path.join(out_dir, nome_fam + u".rfa")
            op_item = dict(op_b)
            op_item["nome_fam"] = nome_fam
            op_item["out_rfa"] = out_rfa
            fn_build(app, out_rfa, tr["partes"], op_item)
            sucesso.append(out_rfa)
        except Exception as err:
            erros.append((arq, unicode(err)))

    return {"sucesso": sucesso, "erros": erros}


def montar_solidos_viewport3d(partes_visiveis, modo="cores", aplicar_pbr=True):
    """Converte partes visiveis para lista de solidos aceita por ControladorViewport3D."""
    solidos = []
    for p in partes_visiveis:
        if not p.get("visivel", True):
            continue
        verts = p.get("vertices", [])
        tris = p.get("triangulos", [])
        if not verts or not tris:
            continue
        indices = []
        for a, b, c in tris:
            indices.extend([int(a), int(b), int(c)])
        if modo == "sombreado":
            rgb = (195, 202, 212)
            alpha = 255
        else:
            rgb = clamping_cor_pbr(p.get("rgb", (188, 194, 202))) if aplicar_pbr else tuple(p.get("rgb", (188, 194, 202)))
            alpha = int(p.get("alpha", 255))
        solido = {
            "posicoes": verts,
            "indices": indices,
            "rgb": rgb,
            "alpha": alpha,
            "especular": (alpha < 245),
        }
        if p.get("caminho_textura"):
            solido["caminho_textura"] = p.get("caminho_textura")
        if p.get("uvs"):
            solido["uvs"] = p.get("uvs")
        solidos.append(solido)
    return solidos


def montar_solido_hospedeiro_preview(bbox, modo_insercao):
    """Cria solido translucido de referencia (parede/forro/piso) para a previa 3D."""
    modo_l = unicode(modo_insercao or "livre").lower()
    if modo_l == "livre" or not bbox or len(bbox) < 6:
        return None

    from Snippets._viewport3d_wpf import malha_caixa_3d
    x0, x1, y0, y1, z0, z1 = [float(v) for v in bbox[:6]]
    dx = max(0.05, x1 - x0)
    dy = max(0.05, y1 - y0)
    dz = max(0.05, z1 - z0)
    span = max(0.35, dx, dy, dz)
    marg = max(0.25, span * 0.35)
    esp = max(0.08, min(0.5, span * 0.14))

    if modo_l == "parede":
        pos, idx = malha_caixa_3d(x0 - marg, x1 + marg, y1, y1 + esp, z0 - marg * 0.5, z1 + marg * 0.5)
    elif modo_l == "forro":
        pos, idx = malha_caixa_3d(x0 - marg, x1 + marg, y0 - marg, y1 + marg, z1, z1 + esp)
    elif modo_l in ("tampo", "face"):
        pos, idx = malha_caixa_3d(x0 - marg, x1 + marg, y0 - marg, y1 + marg, z0 - esp, z0)
    else:
        return None

    return {
        "posicoes": pos,
        "indices": idx,
        "rgb": (148, 163, 184),
        "alpha": 105,
        "especular": False,
        "eh_hospedeiro": True,
    }


def _codificar_png_rgb(largura, altura, buf_rgb):
    raw_rows = bytearray()
    stride = largura * 3
    for y in range(altura):
        raw_rows.append(0)
        ini = y * stride
        raw_rows.extend(buf_rgb[ini:ini + stride])
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)

    def _chunk(tag, dados):
        return struct.pack(">I", len(dados)) + tag + dados + struct.pack(">I", zlib.crc32(tag + dados) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _sd_pointf_array(pts_px):
    pts = [SD.PointF(float(x), float(y)) for (x, y) in pts_px]
    if Array is not None:
        return Array[SD.PointF](pts)
    return pts


def renderizar_silhueta_2d_png(
    loops_2d,
    bbox,
    aereo_tracejado=False,
    largura_px=420,
    altura_px=380,
    portas_2d=None,
    vazio_corte=None,
):
    """Renderiza a silhueta 2D limpa em planta em PNG com cotas L x P, portas e vazio."""
    w_px = max(120, int(largura_px))
    h_px = max(120, int(altura_px))
    x0, x1, y0, y1, _, _ = bbox
    y0_env = float(y0)
    if portas_2d:
        for (_, ya), (_, yb) in portas_2d.get("folhas", []):
            y0_env = min(y0_env, float(ya), float(yb))
        for arc in portas_2d.get("arcos", []):
            for _, py in arc:
                y0_env = min(y0_env, float(py))

    span_x = max(0.1, float(x1 - x0))
    span_y_bbox = max(0.1, float(y1 - y0))
    span_y = max(0.1, float(y1 - y0_env))
    pad = 42.0
    esc = min((w_px - 2.0 * pad) / span_x, (h_px - 2.0 * pad) / span_y)
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0_env + y1)

    def to_px(x, y):
        return (w_px * 0.5 + (float(x) - cx) * esc, h_px * 0.5 - (float(y) - cy) * esc)

    if not HAS_SYSTEM_DRAWING:
        buf = bytearray([248, 250, 252] * (w_px * h_px))
        pa = to_px(x0, y1)
        pb = to_px(x1, y0)
        xa = max(0, min(w_px - 1, int(round(pa[0]))))
        xb = max(0, min(w_px - 1, int(round(pb[0]))))
        ya = max(0, min(h_px - 1, int(round(pa[1]))))
        yb = max(0, min(h_px - 1, int(round(pb[1]))))
        for py in range(ya, yb + 1):
            row_off = py * w_px * 3
            for px in range(xa, xb + 1):
                idx = row_off + px * 3
                buf[idx] = 226
                buf[idx + 1] = 232
                buf[idx + 2] = 240
        return _codificar_png_rgb(w_px, h_px, buf)

    bmp = SD.Bitmap(w_px, h_px)
    try:
        g = SD.Graphics.FromImage(bmp)
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        p_grid = SD.Pen(SD.Color.FromArgb(226, 232, 240), 1.0)
        b_fill = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        p_cont = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.7)
        if aereo_tracejado:
            p_cont.DashStyle = SD2D.DashStyle.Dash
        p_vazio = SD.Pen(SD.Color.FromArgb(234, 88, 12), 1.5)
        p_vazio.DashStyle = SD2D.DashStyle.Dash
        p_folha_p = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.5)
        p_arc_p = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.3)
        p_arc_p.DashStyle = SD2D.DashStyle.Dash
        p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.1)
        b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        try:
            from Snippets._ui_theme import criar_fonte_sd
            fnt = criar_fonte_sd(8.5, SD.FontStyle.Bold)
        except Exception:
            fnt = SD.Font("Segoe UI", 8.5, SD.FontStyle.Bold)

        try:
            # Eixos de referencia suaves na origem (0, 0)
            p_o_x0 = to_px(x0 - span_x * 0.25, 0.0)
            p_o_x1 = to_px(x1 + span_x * 0.25, 0.0)
            p_o_y0 = to_px(0.0, y0_env - span_y * 0.20)
            p_o_y1 = to_px(0.0, y1 + span_y * 0.20)
            g.DrawLine(p_grid, float(p_o_x0[0]), float(p_o_x0[1]), float(p_o_x1[0]), float(p_o_x1[1]))
            g.DrawLine(p_grid, float(p_o_y0[0]), float(p_o_y0[1]), float(p_o_y1[0]), float(p_o_y1[1]))

            for loop in (loops_2d or []):
                if len(loop) < 3:
                    continue
                pts_sd = _sd_pointf_array([to_px(px, py) for (px, py) in loop])
                if not aereo_tracejado:
                    g.FillPolygon(b_fill, pts_sd)
                g.DrawPolygon(p_cont, pts_sd)

            if vazio_corte and vazio_corte.get("pts_xy"):
                pts_v = _sd_pointf_array([to_px(px, py) for (px, py) in vazio_corte["pts_xy"]])
                g.DrawPolygon(p_vazio, pts_v)

            if portas_2d:
                for (fx0, fy0), (fx1, fy1) in portas_2d.get("folhas", []):
                    pa, pb = to_px(fx0, fy0), to_px(fx1, fy1)
                    g.DrawLine(p_folha_p, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                for arc in portas_2d.get("arcos", []):
                    if len(arc) >= 2:
                        pts_a = _sd_pointf_array([to_px(px, py) for (px, py) in arc])
                        g.DrawLines(p_arc_p, pts_a)

            # Cotas externas L x P
            l_cm = span_x / CM
            p_cm = span_y_bbox / CM
            cw0 = to_px(x0, y0_env)
            cw1 = to_px(x1, y0_env)
            y_c = max(cw0[1], cw1[1]) + 18.0
            g.DrawLine(p_cota, float(cw0[0]), float(y_c), float(cw1[0]), float(y_c))
            lbl_w = u"{:.1f} cm".format(l_cm)
            sz_w = g.MeasureString(lbl_w, fnt)
            g.DrawString(lbl_w, fnt, b_cota, float(0.5 * (cw0[0] + cw1[0]) - sz_w.Width * 0.5), float(y_c + 3.0))

            ch0 = to_px(x1, y0)
            ch1 = to_px(x1, y1)
            x_c = max(ch0[0], ch1[0]) + 16.0
            g.DrawLine(p_cota, float(x_c), float(ch0[1]), float(x_c), float(ch1[1]))
            lbl_p = u"{:.1f} cm".format(p_cm)
            g.DrawString(lbl_p, fnt, b_cota, float(x_c + 4.0), float(0.5 * (ch0[1] + ch1[1]) - 7.0))
        finally:
            p_grid.Dispose()
            b_fill.Dispose()
            p_cont.Dispose()
            p_vazio.Dispose()
            p_folha_p.Dispose()
            p_arc_p.Dispose()
            p_cota.Dispose()
            b_cota.Dispose()
            fnt.Dispose()
            g.Dispose()

        ms = MemoryStream()
        try:
            bmp.Save(ms, SDI.ImageFormat.Png)
            return bytes(bytearray(ms.ToArray()))
        finally:
            ms.Dispose()
    finally:
        bmp.Dispose()


def montar_resumo_bloco(nome_fam, cat_rotulo, dim_cm, qtd_partes_vis, total_tris, aereo_tracejado, out_dir):
    """Monta strings do card 'Vai ser criado' do Conversor de Blocos."""
    nm = _sanitizar_nome_arquivo(nome_fam)
    return {
        "familia": nm + u".rfa",
        "categoria": unicode(cat_rotulo or u"Mobiliário"),
        "dimensoes": u"{:.1f} × {:.1f} × {:.1f} cm".format(dim_cm[0], dim_cm[1], dim_cm[2]),
        "malha": u"{} parte(s) · {:,} triângulos".format(int(qtd_partes_vis), int(total_tris)).replace(",", "."),
        "planta": u"Silhueta tracejada (peça aérea)" if aereo_tracejado else u"Silhueta vetorial limpa + máscara",
        "pasta": unicode(out_dir or DEFAULT_OUT_DIR),
    }


# ==============================================================================
# GERACAO DA FAMILIA .RFA (REVIT API)
# ==============================================================================

def _norm_ascii_lower(texto):
    """Normaliza string para ASCII minusculo sem acentos, sem depender do Revit."""
    import unicodedata
    txt = unicode(texto or u"")
    decomposed = unicodedata.normalize("NFKD", txt)
    ascii_chars = [c for c in decomposed if not unicodedata.combining(c)]
    return u"".join(ascii_chars).lower()


def selecionar_rft_por_insercao(arquivos_rft, cat_key="mobiliario", modo_insercao="livre"):
    """Escolhe o melhor .rft entre arquivos disponíveis conforme o modo de inserção e categoria."""
    ignorados = (
        "porta", "door", "janela", "window", "cortina", "curtain",
        "perfil", "profile", "linha", "line based", "line-based",
        "telhado", "roof", "padrao", "pattern", "2 niveis", "two level",
        "anotacao", "annotation", "tag", "identificador", "detalhe", "detail",
        "massa", "mass", "coluna", "column", "viga", "beam",
        "trelica", "truss", "vergalhao", "rebar", "rampa", "escada", "stair",
    )

    def _classificar_host(nm_low):
        eh_hosp = (
            ("basead" in nm_low)
            or ("com base" in nm_low)
            or ("base na " in nm_low)
            or ("base no " in nm_low)
            or ("base em " in nm_low)
            or ("based" in nm_low)
        )
        if not eh_hosp:
            return "livre"
        if "parede" in nm_low or "wall" in nm_low:
            return "parede"
        if "forro" in nm_low or "ceiling" in nm_low:
            return "forro"
        if "face" in nm_low:
            return "face"
        if "piso" in nm_low or "floor" in nm_low:
            return "piso"
        return "outro_host"

    termos_cat = ()
    for k, _, _, t_l in CATEGORIAS_FAMILIA_BLOCOS:
        if k == cat_key:
            termos_cat = tuple(_norm_ascii_lower(t) for t in t_l)
            break

    candidatos_por_host = {}
    for arq in (arquivos_rft or []):
        if not arq:
            continue
        base_nm = _norm_ascii_lower(os.path.basename(unicode(arq)))
        if not base_nm.endswith(".rft"):
            continue
        if any(term in base_nm for term in ignorados):
            continue
        host_t = _classificar_host(base_nm)
        if host_t == "outro_host":
            continue

        # Prioridade interna: categoria alvo (0) > modelo generico (1) > outros (2)
        if termos_cat and any(t in base_nm for t in termos_cat):
            cat_prio = 0
        elif "modelo generico" in base_nm or "generic model" in base_nm:
            cat_prio = 1
        else:
            cat_prio = 2

        # Preferir metrico antes de imperial
        metrico_prio = 0 if ("metric" in base_nm) else 1
        candidatos_por_host.setdefault(host_t, []).append((cat_prio, metrico_prio, len(base_nm), arq))

    modo_l = unicode(modo_insercao or "livre").lower()
    if modo_l == "parede":
        ordem = ["parede", "face", "livre"]
    elif modo_l == "forro":
        ordem = ["forro", "face", "livre"]
    elif modo_l == "tampo":
        ordem = ["face", "piso", "livre"]
    elif modo_l == "face":
        ordem = ["face", "livre"]
    else:
        ordem = ["livre"]

    for host_t in ordem:
        lista = candidatos_por_host.get(host_t)
        if lista:
            lista.sort(key=lambda item: (item[0], item[1], item[2]))
            escolhido = lista[0][3]
            if host_t == "face" and modo_l == "parede":
                return (escolhido, "face_vertical")
            if host_t == "face" and modo_l == "forro":
                return (escolhido, "face_forro")
            return (escolhido, host_t)

    return (None, "livre")


def ajustar_partes_para_hospedeiro(partes, tipo_hospedeiro="livre", host_coord=None):
    """Alinha os vertices das partes ao plano de colocacao do template hospedeiro."""
    if not partes:
        return []
    tipo_l = unicode(tipo_hospedeiro or "livre").lower()
    x0, x1, y0, y1, z0, z1 = _bbox_bruto_partes(partes)

    out = []
    for p in partes:
        pc = dict(p)
        verts = p.get("vertices", [])
        if tipo_l == "parede":
            y_face = -0.25 if host_coord is None else float(host_coord)
            dy = y_face - y1
            dz = -z0
            pc["vertices"] = [(float(vx), float(vy) + dy, float(vz) + dz) for (vx, vy, vz) in verts]
        elif tipo_l == "forro":
            z_forro = 0.0 if host_coord is None else float(host_coord)
            dz = z_forro - z1
            pc["vertices"] = [(float(vx), float(vy), float(vz) + dz) for (vx, vy, vz) in verts]
        elif tipo_l == "face_vertical":
            z_face = 0.0 if host_coord is None else float(host_coord)
            cx = 0.5 * (x0 + x1)
            cz = 0.5 * (z0 + z1)
            pc["vertices"] = [
                (float(vx) - cx, float(vz) - cz, z_face + (y1 - float(vy)))
                for (vx, vy, vz) in verts
            ]
        elif tipo_l == "face_forro":
            z_face = 0.0 if host_coord is None else float(host_coord)
            pc["vertices"] = [
                (float(vx), -float(vy), z_face + (z1 - float(vz)))
                for (vx, vy, vz) in verts
            ]
        else:
            z_piso = 0.0 if host_coord is None else float(host_coord)
            dz = z_piso - z0
            if abs(dz) > 1e-7:
                pc["vertices"] = [(float(vx), float(vy), float(vz) + dz) for (vx, vy, vz) in verts]
            else:
                pc["vertices"] = list(verts)
        out.append(pc)
    return out


def _coletar_arquivos_rft(app, rft_fb):
    """Coleta todos os arquivos .rft visiveis nas pastas de templates do Revit."""
    raizes = []
    visto_dir = set()

    def _add_dir(d):
        if not d:
            return
        try:
            nd = os.path.normcase(os.path.abspath(unicode(d)))
        except Exception:
            return
        if nd not in visto_dir and os.path.isdir(d):
            visto_dir.add(nd)
            raizes.append(d)

    if rft_fb:
        _add_dir(os.path.dirname(rft_fb))
    if app is not None:
        try:
            ftp = getattr(app, "FamilyTemplatePath", None)
            if ftp:
                _add_dir(unicode(ftp))
        except Exception:
            pass

    arqs = []
    visto_arq = set()
    for r in raizes:
        try:
            for root_dir, _, files in os.walk(r):
                for fn in files:
                    if fn.lower().endswith(".rft"):
                        fp = os.path.join(root_dir, fn)
                        np_arq = os.path.normcase(os.path.abspath(fp))
                        if np_arq not in visto_arq:
                            visto_arq.add(np_arq)
                            arqs.append(fp)
        except Exception:
            pass
    if rft_fb:
        np_fb = os.path.normcase(os.path.abspath(rft_fb))
        if np_fb not in visto_arq:
            arqs.append(rft_fb)
    return arqs


def _encontrar_rft_hospedeiro(app, cat_key="mobiliario", modo_insercao="livre"):
    """Localiza o .rft adequado ao modo de insercao e retorna (caminho_rft, tipo_hospedeiro)."""
    from Snippets import _esquadrias_gen as _eg
    rft_fb = _eg._encontrar_rft("generico", app=app)
    arqs = _coletar_arquivos_rft(app, rft_fb)
    escolhido, tipo_hosp = selecionar_rft_por_insercao(arqs, cat_key=cat_key, modo_insercao=modo_insercao)
    if escolhido:
        return (escolhido, tipo_hosp)
    return (rft_fb, "livre")


def _encontrar_rft_categoria(app, cat_key="mobiliario", modo_insercao="livre"):
    """Localiza .rft adequado nos diretorios de templates do Revit."""
    rft_path, _ = _encontrar_rft_hospedeiro(app, cat_key=cat_key, modo_insercao=modo_insercao)
    return rft_path


def _garantir_subcategoria_aerea_tracejada(fdoc):
    from Snippets import _esquadrias_gen as _eg
    cat_pai = fdoc.OwnerFamily.FamilyCategory
    return _eg._garantir_subcategoria_tracejada(
        fdoc, SUBCAT_AEREO_NOME, LINEPAT_AEREO_NOME, cor_rgb=(45, 55, 72), cat_pai=cat_pai
    )


def reparar_buracos_malha_partes(partes, max_arestas_loop=64):
    """Detecta e fecha pequenos buracos (bordas abertas) mantendo cascas principais intactas."""
    out = []
    total_buracos = 0
    for p in (partes or []):
        pc = dict(p)
        verts = list(p.get("vertices") or [])
        tris = list(p.get("triangulos") or [])
        if not p.get("visivel", True) or len(verts) < 3 or not tris:
            pc["vertices"] = verts
            pc["triangulos"] = tris
            out.append(pc)
            continue

        xs = [float(v[0]) for v in verts]
        ys = [float(v[1]) for v in verts]
        zs = [float(v[2]) for v in verts]
        span_parte = max(1e-6, max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

        def _kpt(idx):
            vx, vy, vz = verts[idx]
            return (round(float(vx), 4), round(float(vy), 4), round(float(vz), 4))

        dir_edges = {}
        for a, b, c in tris:
            if a == b or b == c or a == c:
                continue
            for u, v in ((a, b), (b, c), (c, a)):
                ku, kv = _kpt(u), _kpt(v)
                if ku == kv:
                    continue
                dir_edges.setdefault((ku, kv), []).append((u, v))

        adj_open = {}
        for (ku, kv), lst in dir_edges.items():
            if (kv, ku) not in dir_edges:
                adj_open.setdefault(ku, []).append((kv, lst[0][0], lst[0][1]))

        usadas = set()
        for k_ini in list(adj_open.keys()):
            for item_ini in adj_open.get(k_ini, []):
                kv_ini, u0, v0 = item_ini
                if (k_ini, kv_ini) in usadas:
                    continue
                loop_edges = [(u0, v0)]
                loop_keys = [k_ini, kv_ini]
                usadas.add((k_ini, kv_ini))
                atual = kv_ini
                fechou = False
                for _ in range(int(max_arestas_loop) + 2):
                    if atual == k_ini:
                        fechou = True
                        break
                    prox = None
                    for cand in adj_open.get(atual, []):
                        if (atual, cand[0]) not in usadas:
                            prox = cand
                            break
                    if prox is None:
                        break
                    usadas.add((atual, prox[0]))
                    loop_edges.append((prox[1], prox[2]))
                    atual = prox[0]
                    loop_keys.append(atual)
                    if len(loop_edges) > int(max_arestas_loop):
                        break

                if not fechou or len(loop_edges) < 3 or len(loop_edges) > int(max_arestas_loop):
                    continue

                l_xs = [float(verts[u][0]) for u, _ in loop_edges]
                l_ys = [float(verts[u][1]) for u, _ in loop_edges]
                l_zs = [float(verts[u][2]) for u, _ in loop_edges]
                span_loop = max(max(l_xs) - min(l_xs), max(l_ys) - min(l_ys), max(l_zs) - min(l_zs))
                if len(loop_edges) > 24 and span_loop > span_parte * 0.75:
                    continue

                n_l = float(len(loop_edges))
                cx_l = sum(l_xs) / n_l
                cy_l = sum(l_ys) / n_l
                cz_l = sum(l_zs) / n_l
                idx_c = len(verts)
                verts.append((cx_l, cy_l, cz_l))
                for u_l, v_l in loop_edges:
                    tris.append((idx_c, v_l, u_l))
                total_buracos += 1

        pc["vertices"] = verts
        pc["triangulos"] = tris
        out.append(pc)

    return (out, total_buracos)


def exportar_grupo_para_obj_suave(
    grupo_partes,
    caminho_obj,
    nome_mat=u"AutoBIM_Mat",
    rgb=(200, 200, 200),
    alpha=255,
    angulo_suave_deg=50.0,
    escala=1.0,
    modo_eixos="xyz",
    textura_path=None,
):
    """Exporta grupo de partes para .OBJ + .MTL com vertices soldados e clusters transitivos de normais."""
    verts_tot = []
    tris_tot = []
    vert_idx_map = {}
    esc = float(escala or 1.0)
    eh_yup = (unicode(modo_eixos or "xyz").lower() == "yup")

    def _kpos(pt):
        return (round(pt[0], 4), round(pt[1], 4), round(pt[2], 4))

    for p in (grupo_partes or []):
        vs = p.get("vertices") or []
        ts = p.get("triangulos") or []
        if not vs or not ts:
            continue
        local_to_global = []
        for vx, vy, vz in vs:
            if eh_yup:
                pt = (float(vx) * esc, float(vz) * esc, -float(vy) * esc)
            else:
                pt = (float(vx) * esc, float(vy) * esc, float(vz) * esc)
            kv = _kpos(pt)
            g_idx = vert_idx_map.get(kv)
            if g_idx is None:
                g_idx = len(verts_tot)
                verts_tot.append(pt)
                vert_idx_map[kv] = g_idx
            local_to_global.append(g_idx)
        n_vs = len(local_to_global)
        for a, b, c in ts:
            ia, ib, ic = int(a), int(b), int(c)
            if 0 <= ia < n_vs and 0 <= ib < n_vs and 0 <= ic < n_vs:
                ga, gb, gc = local_to_global[ia], local_to_global[ib], local_to_global[ic]
                if ga != gb and gb != gc and ga != gc:
                    tris_tot.append((ga, gb, gc))

    if not verts_tot or not tris_tot:
        return (None, None, 0)

    normais_face = []
    faces_por_v = {}
    for fi, (a, b, c) in enumerate(tris_tot):
        pa, pb, pc = verts_tot[a], verts_tot[b], verts_tot[c]
        ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nl <= 1e-12:
            fn = (0.0, 0.0, 1.0)
        else:
            fn = (nx / nl, ny / nl, nz / nl)
        normais_face.append(fn)
        for idx_v in (a, b, c):
            faces_por_v.setdefault(idx_v, []).append(fi)

    cos_lim = math.cos(math.radians(float(angulo_suave_deg)))
    normais_unicas = []
    norm_idx_map = {}

    def _reg_norm(vn):
        k = (round(vn[0], 4), round(vn[1], 4), round(vn[2], 4))
        idx_n = norm_idx_map.get(k)
        if idx_n is None:
            normais_unicas.append(vn)
            idx_n = len(normais_unicas)
            norm_idx_map[k] = idx_n
        return idx_n

    # Agrupa faces incidentes por vertice soldado em componentes conexos (BFS) pelo limiar angular
    face_vert_norm = {}
    for v_idx, f_list in faces_por_v.items():
        visitadas = set()
        for f_seed in f_list:
            if f_seed in visitadas:
                continue
            comp = [f_seed]
            visitadas.add(f_seed)
            fila = [f_seed]
            while fila:
                f_cur = fila.pop()
                n_cur = normais_face[f_cur]
                for f_viz in f_list:
                    if f_viz in visitadas:
                        continue
                    n_viz = normais_face[f_viz]
                    dot = n_cur[0] * n_viz[0] + n_cur[1] * n_viz[1] + n_cur[2] * n_viz[2]
                    if dot >= cos_lim:
                        visitadas.add(f_viz)
                        fila.append(f_viz)
                        comp.append(f_viz)
            sx, sy, sz = 0.0, 0.0, 0.0
            for fc in comp:
                nf = normais_face[fc]
                sx += nf[0]
                sy += nf[1]
                sz += nf[2]
            sl = math.sqrt(sx * sx + sy * sy + sz * sz)
            if sl <= 1e-12:
                vn = normais_face[comp[0]]
            else:
                vn = (sx / sl, sy / sl, sz / sl)
            n_idx = _reg_norm(vn)
            for fc in comp:
                face_vert_norm[(fc, v_idx)] = n_idx

    faces_obj = []
    for fi, (a, b, c) in enumerate(tris_tot):
        na = face_vert_norm[(fi, a)]
        nb = face_vert_norm[(fi, b)]
        nc = face_vert_norm[(fi, c)]
        faces_obj.append((a + 1, na, b + 1, nb, c + 1, nc))

    pasta = os.path.dirname(caminho_obj)
    if pasta and not os.path.isdir(pasta):
        os.makedirs(pasta)

    caminho_mtl = os.path.splitext(caminho_obj)[0] + u".mtl"
    mat_id = re.sub(r"[^A-Za-z0-9_]+", "_", unicode(nome_mat or u"AutoBIM_Mat")).strip("_") or u"AutoBIM_Mat"
    rr = max(0.0, min(1.0, float(rgb[0]) / 255.0))
    rg = max(0.0, min(1.0, float(rgb[1]) / 255.0))
    rb = max(0.0, min(1.0, float(rgb[2]) / 255.0))
    opac = max(0.05, min(1.0, float(alpha) / 255.0))
    ka_r, ka_g, ka_b = rr * 0.35, rg * 0.35, rb * 0.35

    tex_nome_mtl = None
    if textura_path and os.path.isfile(textura_path):
        try:
            tex_base = os.path.basename(textura_path)
            tex_dst = os.path.join(pasta, tex_base) if pasta else tex_base
            if os.path.abspath(textura_path) != os.path.abspath(tex_dst):
                with open(textura_path, "rb") as f_src:
                    dados_tex = f_src.read()
                with open(tex_dst, "wb") as f_dst:
                    f_dst.write(dados_tex)
            tex_nome_mtl = tex_base
        except Exception:
            tex_nome_mtl = None

    with codecs.open(caminho_mtl, "w", encoding="utf-8") as fm:
        fm.write(u"newmtl {}\n".format(mat_id))
        fm.write(u"Ka {:.4f} {:.4f} {:.4f}\n".format(ka_r, ka_g, ka_b))
        fm.write(u"Kd {:.4f} {:.4f} {:.4f}\n".format(rr, rg, rb))
        fm.write(u"Ks 0.1500 0.1500 0.1500\n")
        fm.write(u"Ns 32.0\n")
        fm.write(u"d {:.4f}\n".format(opac))
        fm.write(u"illum 2\n")
        if tex_nome_mtl:
            fm.write(u"map_Kd {}\n".format(tex_nome_mtl))

    with codecs.open(caminho_obj, "w", encoding="utf-8") as fo:
        fo.write(u"mtllib {}\n".format(os.path.basename(caminho_mtl)))
        fo.write(u"usemtl {}\n".format(mat_id))
        fo.write(u"s 1\n")
        for vx, vy, vz in verts_tot:
            fo.write(u"v {:.6f} {:.6f} {:.6f}\n".format(vx, vy, vz))
        for nx, ny, nz in normais_unicas:
            fo.write(u"vn {:.5f} {:.5f} {:.5f}\n".format(nx, ny, nz))
        for va, na, vb, nb, vc, nc in faces_obj:
            fo.write(u"f {}//{} {}//{} {}//{}\n".format(va, na, vb, nb, vc, nc))

    return (caminho_obj, caminho_mtl, len(faces_obj))


def _bbox_geoms_revit(geoms):
    """Extrai bbox (x0, x1, y0, y1, z0, z1) das geometrias retornadas por ShapeImporter."""
    x0 = y0 = z0 = 1e18
    x1 = y1 = z1 = -1e18
    achou = False

    def _add_pt(pt):
        nonlocal_fix = None
        return (float(pt.X), float(pt.Y), float(pt.Z))

    pts = []
    for g in (geoms or []):
        try:
            if hasattr(g, "Vertices"):
                for pt in g.Vertices:
                    pts.append((float(pt.X), float(pt.Y), float(pt.Z)))
                continue
        except Exception:
            pass
        try:
            if hasattr(g, "Edges"):
                for ed in g.Edges:
                    for pt in ed.Tessellate():
                        pts.append((float(pt.X), float(pt.Y), float(pt.Z)))
                continue
        except Exception:
            pass
        try:
            bb = g.GetBoundingBox()
            if bb is not None:
                pts.append((float(bb.Min.X), float(bb.Min.Y), float(bb.Min.Z)))
                pts.append((float(bb.Max.X), float(bb.Max.Y), float(bb.Max.Z)))
        except Exception:
            pass

    for px, py, pz in pts:
        achou = True
        if px < x0:
            x0 = px
        if px > x1:
            x1 = px
        if py < y0:
            y0 = py
        if py > y1:
            y1 = py
        if pz < z0:
            z0 = pz
        if pz > z1:
            z1 = pz
    return (x0, x1, y0, y1, z0, z1) if achou else None


def _obter_vista_importacao_fdoc(fdoc, view_pref=None):
    """Retorna View nao-template valida em fdoc para Document.Import (prioriza View3D)."""
    try:
        for v in FilteredElementCollector(fdoc).OfClass(View3D).ToElements():
            if not v.IsTemplate:
                return v
    except Exception:
        pass
    if view_pref is not None:
        return view_pref
    try:
        for cls_v in (ViewPlan, View):
            for v in FilteredElementCollector(fdoc).OfClass(cls_v).ToElements():
                if not v.IsTemplate:
                    return v
    except Exception:
        pass
    return None


def _aplicar_cor_e_aparencia_material(doc_alvo, mat, nome_base, rgb, alpha=255, textura_path=None):
    """Aplica cor sombreada, transparencia e AppearanceAsset PBR (Realista/Texturas) em um Material."""
    if mat is None:
        return False
    r_c = max(0, min(255, int(rgb[0])))
    g_c = max(0, min(255, int(rgb[1])))
    b_c = max(0, min(255, int(rgb[2])))
    a_c = max(0, min(255, int(alpha)))
    transp = int(round((255.0 - float(a_c)) * 100.0 / 255.0))

    color_cls = globals().get("Color")
    if color_cls is not None:
        try:
            mat.Color = color_cls(r_c, g_c, b_c)
        except Exception:
            pass
    try:
        mat.Transparency = max(0, min(100, transp))
    except Exception:
        pass
    try:
        mat.Smoothness = 60
    except Exception:
        pass

    tex_val = textura_path if (textura_path and os.path.isfile(textura_path)) else None
    ok_asset = False
    try:
        from Snippets import _materiais_gen as _mg
        ok_asset = bool(_mg.configurar_aparencia_pbr_material(
            doc_alvo,
            mat,
            nome_base or u"Bloco",
            tex_val,
            None,
            500.0,
            500.0,
            (r_c, g_c, b_c),
            intensidade_relevo=0.0,
            rugosidade=0.35,
        ))
        if ok_asset:
            aid = getattr(mat, "AppearanceAssetId", None)
            scope_cls = getattr(_mg, "AppearanceAssetEditScope", None)
            if scope_cls is not None and aid is not None and _mg._eid_int(aid) > 0:
                if tex_val is None or a_c < 255:
                    sc = scope_cls(doc_alvo)
                    try:
                        editable = sc.Start(aid)
                        if tex_val is None:
                            p_diff = _mg._buscar_prop_asset(editable, "generic_diffuse")
                            if p_diff is not None and getattr(p_diff, "NumberOfConnectedProperties", 0) > 0:
                                try:
                                    p_diff.RemoveConnectedAsset()
                                except Exception:
                                    pass
                        if a_c < 255:
                            p_tr = _mg._buscar_prop_asset(editable, "generic_transparency")
                            if p_tr is not None:
                                try:
                                    p_tr.Value = float(max(0.0, min(1.0, (255.0 - float(a_c)) / 255.0)))
                                except Exception:
                                    pass
                        sc.Commit(True)
                    except Exception:
                        try:
                            sc.Cancel()
                        except Exception:
                            pass
    except Exception:
        ok_asset = False

    if not ok_asset:
        try:
            if hasattr(mat, "UseRenderAppearanceForShading"):
                mat.UseRenderAppearanceForShading = False
        except Exception:
            pass
    return ok_asset


def _tentar_importar_obj_suave_revit(
    fdoc,
    grupo_partes,
    nome_mat_revit,
    rgb,
    alpha,
    view_imp=None,
    diag_log=None,
    textura_path=None,
    mats_efetivos_out=None,
):
    """Tenta importar grupo com normais suaves via fdoc.Import(OBJ, OBJImportOptions, view)."""
    def _log(msg):
        if diag_log is not None:
            try:
                diag_log.append(unicode(msg))
            except Exception:
                pass

    obj_opts_cls = globals().get("OBJImportOptions")
    if obj_opts_cls is None:
        _log(u"[{}] OBJImportOptions indisponivel".format(nome_mat_revit))
        return None
    view_uso = _obter_vista_importacao_fdoc(fdoc, view_pref=view_imp)
    if view_uso is None:
        _log(u"[{}] sem vista valida para Import".format(nome_mat_revit))
        return None

    bx0, bx1, by0, by1, bz0, bz1 = _bbox_bruto_partes(grupo_partes)
    edx = max(1e-4, bx1 - bx0)
    edy = max(1e-4, by1 - by0)
    edz = max(1e-4, bz1 - bz0)
    span_exp = max(edx, edy, edz)

    def _criar_obj_opts():
        opts = obj_opts_cls()
        iu_cls = globals().get("ImportUnit")
        if iu_cls is not None:
            for attr_u in ("Unit", "ImportUnit"):
                try:
                    setattr(opts, attr_u, iu_cls.Foot)
                except Exception:
                    pass
        ip_cls = globals().get("ImportPlacement")
        if ip_cls is not None:
            try:
                opts.Placement = ip_cls.Origin
            except Exception:
                pass
        try:
            opts.OrientToView = False
        except Exception:
            pass
        ic_cls = globals().get("ImportColorMode")
        if ic_cls is not None:
            try:
                opts.ColorMode = ic_cls.Preserved
            except Exception:
                pass
        return opts

    def _executar_import(caminho_o, opcoes):
        try:
            res_i = fdoc.Import(caminho_o, opcoes, view_uso)
            if isinstance(res_i, tuple):
                return res_i[1] if (len(res_i) >= 2 and res_i[0]) else None
            return res_i
        except TypeError:
            clr_mod = globals().get("clr")
            el_id_cls = globals().get("ElementId")
            if clr_mod is not None and el_id_cls is not None:
                eid_ref = clr_mod.Reference[el_id_cls]()
                ok_i = fdoc.Import(caminho_o, opcoes, view_uso, eid_ref)
                return eid_ref.Value if ok_i else None
            raise

    def _medir_imp(el_id):
        if el_id is None:
            return (None, None)
        inv_id = getattr(globals().get("ElementId"), "InvalidElementId", None)
        if inv_id is not None and el_id == inv_id:
            return (None, None)
        el = fdoc.GetElement(el_id)
        if el is None:
            return (None, None)
        try:
            fdoc.Regenerate()
        except Exception:
            pass
        bb = el.get_BoundingBox(None)
        if bb is None and view_uso is not None:
            bb = el.get_BoundingBox(view_uso)
        if bb is None:
            return (el, None)
        return (el, (
            float(bb.Min.X), float(bb.Max.X),
            float(bb.Min.Y), float(bb.Max.Y),
            float(bb.Min.Z), float(bb.Max.Z),
        ))

    def _apagar_el(el, el_id):
        try:
            if el is not None and hasattr(el, "Pinned"):
                el.Pinned = False
        except Exception:
            pass
        try:
            fdoc.Delete(el_id)
        except Exception:
            pass

    tmp_dir = tempfile.mkdtemp(prefix="autobim_obj_")
    mat_slug = re.sub(r"[^A-Za-z0-9_]+", "_", unicode(nome_mat_revit or u"AutoBIM_Malha")).strip("_") or u"AutoBIM_Malha"
    obj_p = os.path.join(tmp_dir, mat_slug + u".obj")
    try:
        res_exp = exportar_grupo_para_obj_suave(
            grupo_partes,
            obj_p,
            nome_mat=nome_mat_revit,
            rgb=rgb,
            alpha=alpha,
            escala=1.0,
            modo_eixos="xyz",
            textura_path=textura_path,
        )
        if not res_exp[0]:
            _log(u"[{}] exportar_grupo_para_obj_suave retornou False".format(nome_mat_revit))
            return None

        imp_id = _executar_import(obj_p, _criar_obj_opts())
        imp_el, bb_imp = _medir_imp(imp_id)
        if imp_el is None or bb_imp is None:
            _log(u"[{}] Import inicial sem elemento/bbox (id={})".format(nome_mat_revit, unicode(imp_id)))
            if imp_el is not None:
                _apagar_el(imp_el, imp_id)
            return None

        idx = max(1e-5, bb_imp[1] - bb_imp[0])
        idy = max(1e-5, bb_imp[3] - bb_imp[2])
        idz = max(1e-5, bb_imp[5] - bb_imp[4])
        span_imp = max(idx, idy, idz)
        ratio = span_exp / span_imp

        precisa_yup = (abs(edy - edz) > span_exp * 0.08) and (
            abs((idy * ratio) - edz) < abs((idy * ratio) - edy)
        )
        precisa_esc = (ratio < 0.92 or ratio > 1.08)
        if precisa_yup or precisa_esc:
            _apagar_el(imp_el, imp_id)
            exportar_grupo_para_obj_suave(
                grupo_partes,
                obj_p,
                nome_mat=nome_mat_revit,
                rgb=rgb,
                alpha=alpha,
                escala=ratio,
                modo_eixos=("yup" if precisa_yup else "xyz"),
                textura_path=textura_path,
            )
            imp_id = _executar_import(obj_p, _criar_obj_opts())
            imp_el, bb_imp = _medir_imp(imp_id)
            if imp_el is None or bb_imp is None:
                _log(u"[{}] Re-import calibrado sem elemento/bbox (ratio={:.4f}, yup={})".format(nome_mat_revit, ratio, precisa_yup))
                if imp_el is not None:
                    _apagar_el(imp_el, imp_id)
                return None
            idx = max(1e-5, bb_imp[1] - bb_imp[0])
            idy = max(1e-5, bb_imp[3] - bb_imp[2])
            idz = max(1e-5, bb_imp[5] - bb_imp[4])

        # Valida extensoes e alinha centro caso o Import tenha centralizado submalha
        tol = max(0.02, span_exp * 0.08)
        cx_e, cy_e, cz_e = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1), 0.5 * (bz0 + bz1)
        cx_i, cy_i, cz_i = 0.5 * (bb_imp[0] + bb_imp[1]), 0.5 * (bb_imp[2] + bb_imp[3]), 0.5 * (bb_imp[4] + bb_imp[5])
        ok_dims = (abs(idx - edx) <= tol and abs(idy - edy) <= tol and abs(idz - edz) <= tol)
        if not ok_dims:
            _log(u"[{}] dims_mismatch exp=({:.3f},{:.3f},{:.3f}) imp=({:.3f},{:.3f},{:.3f})".format(
                nome_mat_revit, edx, edy, edz, idx, idy, idz
            ))
            _apagar_el(imp_el, imp_id)
            return None
        ok_centro = (abs(cx_i - cx_e) <= tol and abs(cy_i - cy_e) <= tol and abs(cz_i - cz_e) <= tol)
        if not ok_centro:
            dx_m, dy_m, dz_m = cx_e - cx_i, cy_e - cy_i, cz_e - cz_i
            moveu = False
            try:
                if hasattr(imp_el, "Pinned"):
                    imp_el.Pinned = False
                etu_cls = globals().get("ElementTransformUtils")
                xyz_cls = globals().get("XYZ")
                if etu_cls is not None and xyz_cls is not None:
                    el_id_move = getattr(imp_el, "Id", imp_id)
                    etu_cls.MoveElement(fdoc, el_id_move, xyz_cls(float(dx_m), float(dy_m), float(dz_m)))
                    imp_el2, bb2 = _medir_imp(el_id_move)
                    if bb2 is not None:
                        imp_el = imp_el2 or imp_el
                        cx_i2 = 0.5 * (bb2[0] + bb2[1])
                        cy_i2 = 0.5 * (bb2[2] + bb2[3])
                        cz_i2 = 0.5 * (bb2[4] + bb2[5])
                        moveu = (abs(cx_i2 - cx_e) <= tol and abs(cy_i2 - cy_e) <= tol and abs(cz_i2 - cz_e) <= tol)
                    else:
                        moveu = True
            except Exception as ex_mv:
                _log(u"[{}] erro MoveElement: {}".format(nome_mat_revit, unicode(ex_mv)))
            if not moveu:
                _log(u"[{}] centro_mismatch exp=({:.3f},{:.3f},{:.3f}) imp=({:.3f},{:.3f},{:.3f})".format(
                    nome_mat_revit, cx_e, cy_e, cz_e, cx_i, cy_i, cz_i
                ))
                _apagar_el(imp_el, imp_id)
                return None
            _log(u"[{}] obj_moved_ok d=({:.3f},{:.3f},{:.3f})".format(nome_mat_revit, dx_m, dy_m, dz_m))
        else:
            _log(u"[{}] obj_import_ok".format(nome_mat_revit))

        # Promove Mesh/Solid do ImportInstance para DirectShape limpo (sem gs_id de CAD)
        n_verts = 0
        n_tris = 0
        ds_criado = None
        try:
            opts_cls = globals().get("Options")
            ds_cls = globals().get("DirectShape")
            mesh_cls = globals().get("Mesh")
            solid_cls = globals().get("Solid")
            gi_cls = globals().get("GeometryInstance")
            color_cls = globals().get("Color")
            net_list_cls = globals().get("NetList")
            geom_obj_cls = globals().get("GeometryObject")
            if opts_cls is not None and hasattr(imp_el, "get_Geometry"):
                g_opts = opts_cls()
                vd_cls = globals().get("ViewDetailLevel")
                if vd_cls is not None:
                    try:
                        g_opts.DetailLevel = vd_cls.Fine
                    except Exception:
                        pass
                geoms_ext = []

                def _coletar_geoms(g_set, depth=0):
                    if g_set is None or depth > 4:
                        return
                    for g in g_set:
                        if gi_cls is not None and isinstance(g, gi_cls):
                            try:
                                _coletar_geoms(g.GetInstanceGeometry(), depth + 1)
                            except Exception:
                                pass
                        elif mesh_cls is not None and isinstance(g, mesh_cls):
                            geoms_ext.append(g)
                        elif solid_cls is not None and isinstance(g, solid_cls):
                            try:
                                if getattr(g, "Faces", None) is not None and g.Faces.Size > 0:
                                    geoms_ext.append(g)
                            except Exception:
                                geoms_ext.append(g)

                _coletar_geoms(imp_el.get_Geometry(g_opts))

                mats_vistos = set()
                for g in geoms_ext:
                    if mesh_cls is not None and isinstance(g, mesh_cls):
                        try:
                            n_tris += int(getattr(g, "NumTriangles", 0) or 0)
                            vs_g = getattr(g, "Vertices", None)
                            n_verts += int(vs_g.Count if hasattr(vs_g, "Count") else len(vs_g or ()))
                        except Exception:
                            pass
                    mid = getattr(g, "MaterialElementId", None)
                    if mid is not None and mid not in mats_vistos:
                        mats_vistos.add(mid)
                        try:
                            m_el = fdoc.GetElement(mid)
                            if m_el is not None:
                                r_v, g_v, b_v = (rgb if rgb is not None else (188, 194, 202))
                                ok_ast = _aplicar_cor_e_aparencia_material(
                                    fdoc,
                                    m_el,
                                    nome_mat_revit,
                                    (r_v, g_v, b_v),
                                    alpha=alpha,
                                    textura_path=textura_path,
                                )
                                if mats_efetivos_out is not None and all(getattr(x, "Id", x) != getattr(m_el, "Id", m_el) for x in mats_efetivos_out):
                                    mats_efetivos_out.append(m_el)
                                _log(u"[{}] mat_ok nome={} rgb=({},{},{}) asset={}".format(
                                    nome_mat_revit,
                                    unicode(getattr(m_el, "Name", nome_mat_revit)),
                                    int(r_v), int(g_v), int(b_v),
                                    ok_ast,
                                ))
                        except Exception:
                            pass

                if geoms_ext and ds_cls is not None:
                    cat_id = fdoc.OwnerFamily.FamilyCategory.Id
                    ds_cand = ds_cls.CreateElement(fdoc, cat_id)
                    if net_list_cls is not None and geom_obj_cls is not None:
                        try:
                            shape_arg = net_list_cls[geom_obj_cls]()
                            for g in geoms_ext:
                                shape_arg.Add(g)
                        except Exception:
                            shape_arg = geoms_ext
                    else:
                        shape_arg = geoms_ext
                    ds_cand.SetShape(shape_arg)
                    ds_criado = ds_cand
        except Exception as ex_ds:
            _log(u"[{}] erro promover DirectShape: {}".format(nome_mat_revit, unicode(ex_ds)))
            ds_criado = None

        if ds_criado is not None:
            _apagar_el(imp_el, imp_id)
            _log(u"[{}] obj_directshape_ok verts={} tris={}".format(nome_mat_revit, n_verts, n_tris))
            return ds_criado

        if n_verts or n_tris:
            _log(u"[{}] obj_import_el verts={} tris={}".format(nome_mat_revit, n_verts, n_tris))
        return imp_el
    except Exception as ex_imp:
        _log(u"[{}] erro import OBJ: {}".format(nome_mat_revit, unicode(ex_imp)))
        return None
    finally:
        try:
            for fn in os.listdir(tmp_dir):
                os.remove(os.path.join(tmp_dir, fn))
            os.rmdir(tmp_dir)
        except Exception:
            pass


def _construir_solido_tessellated(fdoc, grupo_partes, mat_obj, p_mat, nome_mat_revit=None, rgb=None, alpha=255, view_imp=None, diag_log=None, textura_path=None, mats_efetivos_out=None):
    """Cria geometria 3D suave por material (OBJImportOptions com fallback TessellatedShapeBuilder) e oculta em Planta."""
    from Snippets import _esquadrias_gen as _eg

    if nome_mat_revit is not None:
        imp_el = _tentar_importar_obj_suave_revit(
            fdoc,
            grupo_partes,
            nome_mat_revit,
            rgb if rgb is not None else (188, 194, 202),
            alpha,
            view_imp=view_imp,
            diag_log=diag_log,
            textura_path=textura_path,
            mats_efetivos_out=mats_efetivos_out,
        )
        if imp_el is not None:
            _eg._ocultar_total_em_planta(imp_el)
            return imp_el

    def _montar_geoms_tsb(eh_fechado):
        builder = TessellatedShapeBuilder()
        builder.Target = TessellatedShapeBuilderTarget.AnyGeometry
        builder.Fallback = TessellatedShapeBuilderFallback.Mesh
        builder.OpenConnectedFaceSet(bool(eh_fechado))
        adicionou = 0
        for p in grupo_partes:
            verts = p.get("vertices", [])
            pts_xyz = [XYZ(float(vx), float(vy), float(vz)) for (vx, vy, vz) in verts]
            for a, b, c in p.get("triangulos", []):
                pa, pb, pc = pts_xyz[a], pts_xyz[b], pts_xyz[c]
                if pa.DistanceTo(pb) <= 1e-4 or pb.DistanceTo(pc) <= 1e-4 or pc.DistanceTo(pa) <= 1e-4:
                    continue
                arr = NetList[XYZ]()
                arr.Add(pa)
                arr.Add(pb)
                arr.Add(pc)
                try:
                    builder.AddFace(TessellatedFace(arr, mat_obj.Id if mat_obj is not None else ElementId.InvalidElementId))
                    adicionou += 1
                except Exception:
                    pass
        if adicionou == 0:
            return (0, None)
        builder.CloseConnectedFaceSet()
        builder.Build()
        res = builder.GetBuildResult()
        return (adicionou, res.GetGeometricalObjects())

    geoms = None
    for fechado_try in (True, False):
        try:
            adicionou, g_try = _montar_geoms_tsb(fechado_try)
            if adicionou == 0:
                return None
            if g_try is not None and g_try.Count > 0:
                geoms = g_try
                if diag_log is not None:
                    diag_log.append(u"[{}] fallback_tsb fechado={} count={}".format(
                        nome_mat_revit or u"Mat", fechado_try, g_try.Count
                    ))
                break
        except Exception as ex_tsb:
            if diag_log is not None:
                diag_log.append(u"[{}] fallback_tsb fechado={} erro={}".format(
                    nome_mat_revit or u"Mat", fechado_try, unicode(ex_tsb)
                ))
    if geoms is None or geoms.Count == 0:
        return None

    elem_criado = None
    for g_obj in geoms:
        if isinstance(g_obj, Solid):
            try:
                elem_criado = FreeFormElement.Create(fdoc, g_obj)
                break
            except Exception:
                elem_criado = None

    if elem_criado is None:
        cat_id = fdoc.OwnerFamily.FamilyCategory.Id
        ds = DirectShape.CreateElement(fdoc, cat_id)
        ds.SetShape(geoms)
        elem_criado = ds

    if elem_criado is not None:
        _eg._ocultar_total_em_planta(elem_criado)
        if p_mat is not None:
            _eg._associar_param_elemento(fdoc, elem_criado, BuiltInParameter.MATERIAL_ID_PARAM, p_mat)
        elif mat_obj is not None:
            try:
                pm = elem_criado.get_Parameter(BuiltInParameter.MATERIAL_ID_PARAM)
                if pm is not None and not pm.IsReadOnly:
                    pm.Set(mat_obj.Id)
            except Exception:
                pass
    return elem_criado


def _detectar_coord_hospedeiro_rft(fdoc, tipo_hosp):
    """Mede a coordenada real da face do hospedeiro (Wall ou Ceiling) no .rft aberto."""
    try:
        if tipo_hosp == "parede":
            parede = FilteredElementCollector(fdoc).OfClass(Wall).FirstElement()
            if parede is not None:
                bb = parede.get_BoundingBox(None)
                if bb is not None:
                    return float(bb.Min.Y)
                try:
                    return -0.5 * float(parede.Width)
                except Exception:
                    pass
            return -0.25
        if tipo_hosp == "forro":
            forro = FilteredElementCollector(fdoc).OfClass(Ceiling).FirstElement()
            if forro is not None:
                bb = forro.get_BoundingBox(None)
                if bb is not None:
                    return float(bb.Min.Z)
            return 0.0
    except Exception:
        pass
    if tipo_hosp == "parede":
        return -0.25
    return 0.0


def construir_familia_bloco_rfa(app, out_rfa, partes_transf, op):
    """Gera o arquivo .rfa do bloco com 3D por material e planta 2D limpa."""
    from Snippets import _esquadrias_gen as _eg

    cat_key = op.get("cat_key", "mobiliario")
    modo_insercao = op.get("modo_insercao", "livre")
    rft_path, tipo_hosp = _encontrar_rft_hospedeiro(app, cat_key=cat_key, modo_insercao=modo_insercao)
    if not rft_path or not os.path.exists(rft_path):
        raise RuntimeError(u"Template .rft não encontrado nos diretórios do Revit.")

    bip_nome = "OST_Furniture"
    for k, _, bn, _ in CATEGORIAS_FAMILIA_BLOCOS:
        if k == cat_key:
            bip_nome = bn
            break

    fdoc = app.NewFamilyDocument(rft_path)
    try:
        with Transaction(fdoc, u"AutoBIM - Gerar Bloco 3D") as t:
            _eg._configurar_silenciador_avisos(t)
            t.Start()

            # Ajusta categoria alvo da familia
            try:
                bip_val = getattr(BuiltInCategory, bip_nome, BuiltInCategory.OST_Furniture)
                cat_alvo = fdoc.Settings.Categories.get_Item(bip_val)
                if cat_alvo is not None:
                    fdoc.OwnerFamily.FamilyCategory = cat_alvo
            except Exception:
                pass

            tipo_alinh = tipo_hosp
            # Fallback caso nao haja .rft hospedeiro instalado: habilita Work Plane Based
            if tipo_hosp == "livre" and modo_insercao in ("parede", "forro", "tampo", "face"):
                try:
                    p_wp = fdoc.OwnerFamily.get_Parameter(BuiltInParameter.FAMILY_WORK_PLANE_BASED)
                    if p_wp is not None and not p_wp.IsReadOnly:
                        p_wp.Set(1)
                    p_av = fdoc.OwnerFamily.get_Parameter(BuiltInParameter.FAMILY_ALWAYS_VERTICAL)
                    if p_av is not None and not p_av.IsReadOnly:
                        p_av.Set(0)
                except Exception:
                    pass
                if modo_insercao == "parede":
                    tipo_alinh = "face_vertical"
                elif modo_insercao == "forro":
                    tipo_alinh = "face_forro"
                else:
                    tipo_alinh = "face"

            # Agrupa partes visiveis por material, repara buracos e alinha ao plano do hospedeiro
            visiveis = [p for p in partes_transf if p.get("visivel", True) and p.get("triangulos")]
            if visiveis:
                visiveis, _ = reparar_buracos_malha_partes(visiveis)
            if visiveis and not bool(op.get("manter_origem", False)):
                host_coord = _detectar_coord_hospedeiro_rft(fdoc, tipo_alinh)
                visiveis = ajustar_partes_para_hospedeiro(visiveis, tipo_hospedeiro=tipo_alinh, host_coord=host_coord)
            grupos_mat = {}
            ordem_mats = []
            for p in visiveis:
                mnm = unicode(p.get("material") or u"Material_Bloco")
                if mnm not in grupos_mat:
                    grupos_mat[mnm] = []
                    ordem_mats.append(mnm)
                grupos_mat[mnm].append(p)

            aplicar_pbr = bool(op.get("pbr_clamp", True))
            v_plan_imp, _ = _eg._encontrar_vistas_alinhamento(fdoc)
            diag_log = []
            mats_sync_projeto = []
            manter_tex = bool(op.get("manter_texturas", True))
            nome_fam_mat = _sanitizar_nome_arquivo(
                op.get("nome_fam") or os.path.splitext(os.path.basename(out_rfa))[0],
                u"Bloco",
            )
            for idx_m, mnm in enumerate(ordem_mats):
                grp = grupos_mat[mnm]
                rgb = clamping_cor_pbr(grp[0].get("rgb", (188, 194, 202))) if aplicar_pbr else tuple(grp[0].get("rgb", (188, 194, 202)))
                alpha = int(grp[0].get("alpha", 255))
                transp = int(round((255.0 - max(0, min(255, alpha))) * 100.0 / 255.0))
                tex_cand = grp[0].get("textura") or grp[0].get("caminho_textura")
                tex_p = tex_cand if (manter_tex and tex_cand and os.path.isfile(tex_cand)) else None
                nome_mat_revit = u"AutoBIM - {} - {}".format(nome_fam_mat, _sanitizar_nome_arquivo(mnm, u"Mat_{}".format(idx_m + 1)))
                mat_obj = _eg._obter_ou_criar_material(fdoc, nome_mat_revit, rgb, transp=transp, smooth=50)
                _aplicar_cor_e_aparencia_material(fdoc, mat_obj, nome_mat_revit, rgb, alpha=alpha, textura_path=tex_p)
                p_mat = _eg._criar_param_material(fdoc, u"Material - {}".format(_sanitizar_nome_arquivo(mnm, u"Parte_{}".format(idx_m + 1))), mat_default=mat_obj, is_instance=False)
                mats_efetivos = []
                _construir_solido_tessellated(
                    fdoc,
                    grp,
                    mat_obj,
                    p_mat,
                    nome_mat_revit=nome_mat_revit,
                    rgb=rgb,
                    alpha=alpha,
                    view_imp=v_plan_imp,
                    diag_log=diag_log,
                    textura_path=tex_p,
                    mats_efetivos_out=mats_efetivos,
                )
                if mats_efetivos:
                    m_real = mats_efetivos[0]
                    if p_mat is not None and mat_obj is not None and m_real.Id != mat_obj.Id:
                        try:
                            fdoc.FamilyManager.Set(p_mat, m_real.Id)
                        except Exception:
                            pass
                    nm_real = unicode(getattr(m_real, "Name", nome_mat_revit) or nome_mat_revit)
                    mats_sync_projeto.append((nm_real, rgb, alpha, tex_p))
                else:
                    mats_sync_projeto.append((nome_mat_revit, rgb, alpha, tex_p))

            # Planta 2D limpa (NewSymbolicCurve + MaskingRegion opcional) + Portas em planta
            bbox_vis = _bbox_bruto_partes(visiveis)
            if bool(op.get("planta_limpa", True)) and visiveis:
                v_plan, _ = _eg._encontrar_vistas_alinhamento(fdoc)
                if v_plan is not None:
                    sp_plan = _eg._obter_sketch_plane_planta(fdoc, v_plan)
                    loops_2d = calcular_silhueta_planta_2d(visiveis)
                    eh_aereo = bool(op.get("aereo_tracejado", False))
                    subcat_uso = _garantir_subcategoria_aerea_tracejada(fdoc) if eh_aereo else None
                    for loop in loops_2d:
                        if len(loop) < 3:
                            continue
                        if not eh_aereo and sp_plan is not None:
                            _eg._criar_regiao_mascara_poligono_2d(fdoc, sp_plan, v_plan, loop, sub_panel=None)
                        n_pt = len(loop)
                        for i in range(n_pt):
                            ax, ay = loop[i]
                            bx, by = loop[(i + 1) % n_pt]
                            pa = XYZ(float(ax), float(ay), 0.0)
                            pb = XYZ(float(bx), float(by), 0.0)
                            if pa.DistanceTo(pb) > 1e-4:
                                try:
                                    sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa, pb), sp_plan)
                                    if subcat_uso is not None:
                                        _eg._aplicar_subcat_curva(sc, subcat_uso)
                                except Exception:
                                    pass

                    modo_p2d = op.get("modo_portas_2d", "nenhuma")
                    if modo_p2d and modo_p2d != "nenhuma" and sp_plan is not None:
                        p2d = planejar_arcos_portas_bloco_2d(bbox_vis, modo_p2d)
                        for (fx0, fy0), (fx1, fy1) in p2d.get("folhas", []):
                            pa = XYZ(float(fx0), float(fy0), 0.0)
                            pb = XYZ(float(fx1), float(fy1), 0.0)
                            if pa.DistanceTo(pb) > 1e-4:
                                try:
                                    fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa, pb), sp_plan)
                                except Exception:
                                    pass
                        sub_arc = _garantir_subcategoria_aerea_tracejada(fdoc)
                        for arc_pts in p2d.get("arcos", []):
                            if len(arc_pts) >= 3:
                                p_ini = XYZ(float(arc_pts[0][0]), float(arc_pts[0][1]), 0.0)
                                p_mid = XYZ(float(arc_pts[len(arc_pts) // 2][0]), float(arc_pts[len(arc_pts) // 2][1]), 0.0)
                                p_fim = XYZ(float(arc_pts[-1][0]), float(arc_pts[-1][1]), 0.0)
                                try:
                                    crv_arc = Arc.Create(p_ini, p_fim, p_mid)
                                    sc_a = fdoc.FamilyCreate.NewSymbolicCurve(crv_arc, sp_plan)
                                    if sub_arc is not None:
                                        _eg._aplicar_subcat_curva(sc_a, sub_arc)
                                except Exception:
                                    pass

            # Vazio de corte (Void) para cubas, pias e cooktops
            if bool(op.get("vazio_corte", False)) and visiveis:
                try:
                    p_cut = fdoc.OwnerFamily.get_Parameter(BuiltInParameter.FAMILY_ALLOW_CUT_WITH_VOIDS)
                    if p_cut is not None and not p_cut.IsReadOnly:
                        p_cut.Set(1)
                except Exception:
                    pass
                try:
                    spec_v = planejar_vazio_corte_bancada(
                        bbox_vis,
                        recuo_cm=op.get("recuo_vazio_cm", 2.0),
                        prof_cm=op.get("prof_vazio_cm", 30.0),
                    )
                    pts_v = spec_v["pts_xy"]
                    zv0 = float(spec_v["z0"])
                    zv1 = float(spec_v["z1"])
                    ca_v = CurveArray()
                    for idx_v in range(len(pts_v)):
                        xa, ya = pts_v[idx_v]
                        xb, yb = pts_v[(idx_v + 1) % len(pts_v)]
                        pa = XYZ(float(xa), float(ya), zv0)
                        pb = XYZ(float(xb), float(yb), zv0)
                        if pa.DistanceTo(pb) > 1e-4:
                            ca_v.Append(Line.CreateBound(pa, pb))
                    caa_v = CurveArrArray()
                    caa_v.Append(ca_v)
                    sp_v = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0.0, 0.0, zv0)))
                    fdoc.FamilyCreate.NewExtrusion(False, caa_v, sp_v, zv1 - zv0)
                except Exception:
                    pass

            # Conectores hidraulicos (Agua Fria / Quente / Esgoto)
            modo_con = op.get("modo_conectores", "nenhum")
            if modo_con and modo_con != "nenhum" and visiveis:
                specs_c = planejar_conectores_hidro(bbox_vis, modo_con)
                for spec in specs_c:
                    try:
                        cx_c, cy_c, cz_c = spec["pos_xyz"]
                        meio_b = 1.5 * CM
                        ca_c = CurveArray()
                        pts_c = [
                            (cx_c - meio_b, cy_c - meio_b),
                            (cx_c + meio_b, cy_c - meio_b),
                            (cx_c + meio_b, cy_c + meio_b),
                            (cx_c - meio_b, cy_c + meio_b),
                        ]
                        for ic in range(4):
                            xa, ya = pts_c[ic]
                            xb, yb = pts_c[(ic + 1) % 4]
                            ca_c.Append(Line.CreateBound(XYZ(xa, ya, cz_c), XYZ(xb, yb, cz_c)))
                        caa_c = CurveArrArray()
                        caa_c.Append(ca_c)
                        sp_c = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0.0, 0.0, cz_c)))
                        ex_c = fdoc.FamilyCreate.NewExtrusion(True, caa_c, sp_c, 2.0 * CM)
                        _eg._ocultar_total_em_planta(ex_c)
                        fdoc.Regenerate()
                        opts_c = Options()
                        opts_c.ComputeReferences = True
                        opts_c.DetailLevel = ViewDetailLevel.Fine
                        face_alvo = None
                        for g_o in ex_c.get_Geometry(opts_c):
                            if isinstance(g_o, Solid):
                                for f_o in g_o.Faces:
                                    if isinstance(f_o, PlanarFace) and f_o.FaceNormal.Z < -0.9:
                                        face_alvo = f_o
                                        break
                            if face_alvo is not None:
                                break
                        if face_alvo is not None and face_alvo.Reference is not None:
                            pst_enum = getattr(Plumbing, "PipeSystemType", None) if "Plumbing" in dir() else None
                            if pst_enum is None:
                                from Autodesk.Revit.DB.Plumbing import PipeSystemType as pst_enum
                            pst_val = getattr(pst_enum, spec["sistema"])
                            con_el = ConnectorElement.CreatePipeConnector(fdoc, pst_val, face_alvo.Reference)
                            if con_el is not None:
                                p_diam = con_el.get_Parameter(BuiltInParameter.CONNECTOR_DIAMETER)
                                if p_diam is not None and not p_diam.IsReadOnly:
                                    p_diam.Set(float(spec["diam_mm"]) * MM)
                    except Exception:
                        pass

            fdoc.Regenerate()
            t.Commit()

        try:
            log_dir = os.path.dirname(DEFAULT_OUT_DIR)
            if log_dir and not os.path.isdir(log_dir):
                os.makedirs(log_dir)
            log_path = os.path.join(log_dir, u"_last_convert_log.txt")
            with codecs.open(log_path, "w", encoding="utf-8") as lf:
                lf.write(u"\n".join(diag_log))
        except Exception:
            pass

        pasta_out = os.path.dirname(out_rfa)
        if pasta_out and not os.path.isdir(pasta_out):
            os.makedirs(pasta_out)
        opts_save = SaveAsOptions()
        opts_save.OverwriteExistingFile = True
        fdoc.SaveAs(out_rfa, opts_save)
        return mats_sync_projeto
    finally:
        try:
            fdoc.Close(False)
        except Exception:
            pass


def aplicar_furo_void_revit(doc_alvo, bloco_inst, alvos):
    """Aplica InstanceVoidCutUtils.AddInstanceVoidCut entre o bloco cortante e os alvos."""
    cortados = 0
    ja_cortados = 0
    ignorados = 0
    for alvo in (alvos or []):
        if alvo is None or alvo.Id == bloco_inst.Id:
            ignorados += 1
            continue
        try:
            if not InstanceVoidCutUtils.CanBeCutWithVoid(alvo):
                ignorados += 1
                continue
            if InstanceVoidCutUtils.InstanceVoidCutExists(alvo, bloco_inst):
                ja_cortados += 1
                continue
            InstanceVoidCutUtils.AddInstanceVoidCut(doc_alvo, alvo, bloco_inst)
            cortados += 1
        except Exception:
            ignorados += 1
    return {"cortados": cortados, "ja_cortados": ja_cortados, "ignorados": ignorados}


def run_furar_com_bloco():
    """Comando Furar: seleciona bloco com Void (cuba/cooktop) e fura tampo/piso/parede."""
    _init_ctx()
    sel = uidoc.Selection
    sel_ids = list(sel.GetElementIds())
    bloco_inst = None
    alvos = []

    if len(sel_ids) >= 2:
        for eid in sel_ids:
            el = doc.GetElement(eid)
            if el is None:
                continue
            if bloco_inst is None and isinstance(el, FamilyInstance):
                bloco_inst = el
            else:
                alvos.append(el)

    if bloco_inst is None:
        if ObjectType is None:
            return
        try:
            ref_b = sel.PickObject(ObjectType.Element, u"1/2: Selecione a peça com vazio de corte (ex.: cuba ou cooktop)")
            bloco_inst = doc.GetElement(ref_b.ElementId)
        except Exception:
            return

    if not alvos:
        if ObjectType is None:
            return
        try:
            refs_a = sel.PickObjects(ObjectType.Element, u"2/2: Selecione a bancada, piso, parede ou gabinete a furar (Concluir no topo)")
            for r_a in refs_a:
                el_a = doc.GetElement(r_a.ElementId)
                if el_a is not None:
                    alvos.append(el_a)
        except Exception:
            return

    if bloco_inst is None or not alvos:
        return

    with Transaction(doc, u"AutoBIM - Furar com Bloco") as t:
        t.Start()
        res = aplicar_furo_void_revit(doc, bloco_inst, alvos)
        t.Commit()

    if forms is not None:
        forms.alert(
            u"Furo aplicado!\n\n• Elementos furados: {}\n• Já furados anteriormente: {}\n• Não compatíveis com corte: {}".format(
                res["cortados"], res["ja_cortados"], res["ignorados"]
            ),
            title=u"Furar com Bloco",
            warn_icon=False,
        )


# ==============================================================================
# INTERFACE WPF AUTOBIM (2 TELAS: PRINCIPAL + OVERLAY AJUSTAR ANTES DE CRIAR)
# ==============================================================================

def _texto_partes(total):
    return u"1 parte" if total == 1 else u"{} partes".format(total)


PASSOS_CONVERSOR = (
    ("guia_arquivo", "btn_lote", u"Escolha o modelo 3D",
     u"Arraste um arquivo SKP, OBJ, STL, 3DM ou GLB para a janela ou clique em Escolher arquivo. "
     u"Para converter várias peças, use Converter uma pasta inteira."),
    ("guia_produto", "cb_categoria", u"Identifique a peça",
     u"Escolha ou digite o tipo de produto. Fabricante, modelo e descrição ajudam a compor o nome da família. "
     u"Confira a categoria sugerida ou escolha outra na lista."),
    ("guia_escala", "guia_medida", u"Acerte o tamanho da peça",
     u"Selecione altura, largura ou profundidade, informe a medida real e escolha a unidade. "
     u"O Conversor calcula a escala. Se preferir, ajuste a porcentagem diretamente."),
    ("guia_destino", "tb_nome_fam", u"Defina o destino",
     u"Confira o nome do arquivo RFA e a pasta. Você pode carregar a família no projeto, "
     u"guardá-la no catálogo ou marcar as duas opções."),
    ("guia_insercao", None, u"Escolha onde inserir",
     u"Use Livre para peças soltas ou escolha uma superfície de apoio. "
     u"Para cubas e outras peças embutidas, confira a opção de recorte disponível para o apoio escolhido."),
    ("guia_geometria", None, u"Revise a geometria",
     u"Escolha o nível de detalhe da malha. Confira a representação em planta e, se necessário, "
     u"configure o giro de portas ou os conectores hidráulicos."),
    ("guia_previa", None, u"Confira a prévia",
     u"Após carregar o arquivo, arraste para girar a peça e use a roda do mouse para aproximar. "
     u"Clique em Ampliar para editar partes e materiais. A tela de ajustes tem seu próprio guia."),
    ("btn_ok", None, u"Crie a família",
     u"Depois de carregar a peça e revisar as medidas, clique em Criar família. "
     u"Concluir fecha apenas este guia e mantém os dados preenchidos."),
)

PASSOS_AJUSTES = (
    ("guia_vistas", "pnl_viewport_3d_adj", u"Examine a peça",
     u"Alterne entre 3D, Planta e Frente. Use Enquadrar para voltar à visualização inicial."),
    ("guia_giro", "lbl_adj_giro_status", u"Corrija a orientação",
     u"Gire em torno de Z ou tombe a peça em X ou Y. Confira a posição na vista Frente e as medidas abaixo da prévia."),
    ("guia_texturas", "btn_adj_tex_cores", u"Escolha o acabamento",
     u"Mantenha as imagens do modelo ou use Só as cores para trabalhar sem os arquivos de textura."),
    ("guia_partes", "pnl_partes", u"Edite as partes",
     u"Agrupe por material ou por parte. Na lista abaixo, clique na cor para alterá-la. "
     u"O olho oculta a parte na prévia e o × a remove da família."),
    ("btn_voltar_dados", "btn_ok", u"Confira o resultado",
     u"Volte aos dados para revisar o cadastro ou use Criar família quando estiver pronto. "
     u"O arquivo 3D original permanece intacto."),
)


ICONE_CONVERSOR = os.path.join(
    EXT_ROOT, "AutoBIM.tab", u"Criação e Biblioteca.panel",
    "ConversaoBlocos.pulldown", "ConversorBlocos.pushbutton", "icon.png",
)

XAML_CONVERSOR_BLOCOS = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM - Conversor de Blocos 3D"
        Width="1120" Height="820" MinWidth="960" MinHeight="680"
        AllowDrop="True"
        WindowStartupLocation="CenterScreen" Background="#F8FAFC">
    <Window.Resources>
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,4,0,8"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="VerticalAlignment" Value="Center"/>
        </Style>
        <Style x:Key="HintText" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
""" + tema.XAML_OPCAO_C + u"""
        <Style x:Key="LinkBtn" TargetType="Button">
            <Setter Property="Background" Value="Transparent"/>
            <Setter Property="Foreground" Value="#0284C7"/>
            <Setter Property="BorderThickness" Value="0"/>
            <Setter Property="Padding" Value="2,1"/>
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <ContentPresenter HorizontalAlignment="Left" VerticalAlignment="Center"/>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="CardActionBtn" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="BorderBrush" Value="#CBD5E1"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="12,10"/>
            <Setter Property="HorizontalContentAlignment" Value="Stretch"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}"
                                CornerRadius="6" Padding="{TemplateBinding Padding}">
                            <ContentPresenter/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
    </Window.Resources>

    <Grid Background="#F8FAFC">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" x:Name="brd_cabecalho" Style="{StaticResource CabecalhoClaro}">
            <DockPanel>
                <Image x:Name="img_comando" Width="36" Height="36" Stretch="Uniform"
                       VerticalAlignment="Center" Margin="0,0,14,0"/>
                <Button x:Name="btn_como_usar" DockPanel.Dock="Right" Content="Como usar" Foreground="#FFFFFF"
                        Style="{StaticResource PrimaryCta}" VerticalAlignment="Center" Margin="12,0,0,0"/>
                <StackPanel VerticalAlignment="Center">
                    <TextBlock Text="Conversor de Blocos 3D" TextWrapping="NoWrap" Style="{StaticResource TituloCabecalhoClaro}"/>
                    <TextBlock x:Name="lbl_subtitulo_header" Text="Crie uma família Revit a partir de um modelo 3D."
                               Style="{StaticResource DescricaoCabecalhoClaro}"/>
                </StackPanel>
            </DockPanel>
        </Border>

        <!-- TELA 1: PRINCIPAL (2 COLUNAS) -->
        <Grid x:Name="pnl_tela_principal" Grid.Row="1" Margin="16,12,16,8">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="1.28*"/>
                <ColumnDefinition Width="16"/>
                <ColumnDefinition Width="1*"/>
            </Grid.ColumnDefinitions>

            <!-- COLUNA ESQUERDA: O MINIMO PARA CRIAR + INSERCAO + GEOMETRIA -->
            <ScrollViewer Grid.Column="0" VerticalScrollBarVisibility="Auto" Padding="0,0,8,0">
                <StackPanel>

                    <!-- Card 1: O MINIMO PARA CRIAR -->
                    <Border x:Name="brd_drop_zone" AllowDrop="True" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="18,16" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="DADOS DA FAMÍLIA" Style="{StaticResource SecTitle}" Margin="0,0,0,2"/>
                            <TextBlock Text="* Campos obrigatórios" Style="{StaticResource HintText}" Margin="0,0,0,10"/>

                            <!-- Arquivo ou link * -->
                            <Grid x:Name="guia_arquivo" Margin="0,0,0,6">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Arquivo *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                <TextBox x:Name="tb_arquivo_caminho" Grid.Column="1" Height="32" VerticalContentAlignment="Center" Padding="8,0" Margin="0,0,8,0" ToolTip="Cole o caminho ou arraste um arquivo 3D para esta janela"/>
                                <Button x:Name="btn_escolher_arquivo" Grid.Column="2" Content="Escolher arquivo" Style="{StaticResource SecondaryCta}" Padding="12,4"/>
                            </Grid>

                            <!-- Mini card do arquivo carregado -->
                            <Border x:Name="brd_arquivo_carregado" Visibility="Collapsed" Background="#F8FAFC" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="5" Padding="10,7" Margin="120,0,0,6">
                                <Grid>
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="Auto"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <Border Grid.Column="0" Background="#E0F2FE" CornerRadius="4" Padding="7,4" Margin="0,0,10,0" VerticalAlignment="Center">
                                        <TextBlock x:Name="lbl_arquivo_ext" Text="3D" FontSize="11" FontWeight="Bold" Foreground="#0284C7"/>
                                    </Border>
                                    <StackPanel Grid.Column="1" VerticalAlignment="Center">
                                        <TextBlock x:Name="lbl_arquivo_nome" Text="Nenhum arquivo carregado" FontSize="12" FontWeight="SemiBold" Foreground="#0F172A" TextTrimming="CharacterEllipsis"/>
                                        <TextBlock x:Name="lbl_arquivo_info" Text="Arraste um modelo (.skp, .obj, .stl, .3dm, .glb) para esta janela" FontSize="10.5" Foreground="#64748B" TextTrimming="CharacterEllipsis"/>
                                    </StackPanel>
                                </Grid>
                            </Border>

                            <StackPanel Margin="120,0,0,10">
                                <Button x:Name="btn_lote" Content="Converter uma pasta inteira…" HorizontalAlignment="Left" Style="{StaticResource LinkBtn}"/>
                            </StackPanel>

                            <Border Height="1" Background="#F1F5F9" Margin="0,0,0,10"/>

                            <!-- Tipo do produto * -->
                            <Grid x:Name="guia_produto" Margin="0,0,0,4">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Tipo do produto *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                <ComboBox x:Name="cb_tipo_produto" Grid.Column="1" IsEditable="True" Height="32" VerticalContentAlignment="Center"/>
                            </Grid>
                            <TextBlock Text="Escolha na lista ou digite um tipo de produto." Style="{StaticResource HintText}" Margin="120,0,0,10"/>

                            <!-- Fabricante -->
                            <Grid Margin="0,0,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Fabricante" Style="{StaticResource FieldLabel}"/>
                                <TextBox x:Name="tb_fabricante" Grid.Column="1" Height="32" VerticalContentAlignment="Center" Padding="8,0"/>
                            </Grid>

                            <!-- Modelo -->
                            <Grid Margin="0,0,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Modelo" Style="{StaticResource FieldLabel}"/>
                                <TextBox x:Name="tb_modelo" Grid.Column="1" Height="32" VerticalContentAlignment="Center" Padding="8,0"/>
                            </Grid>

                            <!-- Descricao curta * -->
                            <Grid Margin="0,0,0,10">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Descrição curta *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                <TextBox x:Name="tb_descricao" Grid.Column="1" Height="32" VerticalContentAlignment="Center" Padding="8,0"/>
                            </Grid>

                            <!-- Categoria * -->
                            <Grid Margin="0,0,0,10">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Categoria *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                <ComboBox x:Name="cb_categoria" Grid.Column="1" Height="32" VerticalContentAlignment="Center"/>
                            </Grid>

                            <!-- Escala * e Unidade -->
                            <Grid x:Name="guia_escala" Margin="0,0,0,4">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="82"/>
                                    <ColumnDefinition Width="26"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Escala *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                <TextBox x:Name="tb_escala" Grid.Column="1" Text="100" Height="32" VerticalContentAlignment="Center" Padding="8,0"/>
                                <TextBlock Grid.Column="2" Text="%" Style="{StaticResource FieldLabel}" HorizontalAlignment="Center"/>
                                <ComboBox x:Name="cb_unidade" Grid.Column="3" Height="32" VerticalContentAlignment="Center" Margin="8,0,0,0" ToolTip="Unidade original do arquivo importado"/>
                            </Grid>
                            <TextBlock Text="Informe a medida real para calcular a escala automaticamente." Style="{StaticResource HintText}" Margin="120,0,0,10"/>

                            <!-- Medida real -->
                            <Grid x:Name="guia_medida" Margin="0,0,0,6">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Medida real" Style="{StaticResource FieldLabel}" VerticalAlignment="Top" Margin="0,5,0,0"/>
                                <StackPanel Grid.Column="1">
                                    <WrapPanel Margin="0,0,0,6">
                                        <Button x:Name="btn_eixo_altura" Content="Altura" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_eixo_largura" Content="Largura" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_eixo_prof" Content="Profundidade" Style="{StaticResource PillBtn}"/>
                                    </WrapPanel>
                                    <WrapPanel>
                                        <TextBox x:Name="tb_medida_real" Width="88" Height="32" VerticalContentAlignment="Center" Padding="8,0" Margin="0,0,8,4"/>
                                        <Button x:Name="btn_un_mm" Content="mm" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_un_cm" Content="cm" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_un_m" Content="m" Style="{StaticResource PillBtn}"/>
                                    </WrapPanel>
                                </StackPanel>
                            </Grid>
                            <TextBlock Text="Use a dimensão indicada na ficha técnica do produto." Style="{StaticResource HintText}" Margin="120,0,0,10"/>

                            <Border Height="1" Background="#F1F5F9" Margin="0,0,0,10"/>

                            <!-- Pasta do catalogo * -->
                            <Grid x:Name="guia_destino" Margin="0,0,0,6">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Catálogo *" Style="{StaticResource FieldLabel}" FontWeight="SemiBold" VerticalAlignment="Top" Margin="0,3,0,0"/>
                                <StackPanel Grid.Column="1" Margin="0,0,8,0">
                                    <TextBlock x:Name="lbl_pasta_nome" Text="Blocos" FontSize="12" FontWeight="SemiBold" Foreground="#0F172A"/>
                                    <TextBlock x:Name="lbl_pasta_caminho" Text="-" FontSize="10.5" Foreground="#64748B" TextTrimming="CharacterEllipsis" Margin="0,1,0,6"/>
                                    <WrapPanel>
                                        <Button x:Name="btn_carregar_projeto" Content="✓ Carregar no projeto" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_guardar_catalogo" Content="✓ Guardar no catálogo" Style="{StaticResource PillBtn}"/>
                                    </WrapPanel>
                                </StackPanel>
                                <Button x:Name="btn_dir" Grid.Column="2" Content="Alterar" Style="{StaticResource SecondaryCta}" VerticalAlignment="Top"/>
                            </Grid>

                            <Grid Margin="0,4,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Nome final (.rfa)" Style="{StaticResource FieldLabel}"/>
                                <TextBox x:Name="tb_nome_fam" Grid.Column="1" Text="AutoBIM_Bloco" Height="30" VerticalContentAlignment="Center" Padding="8,0"/>
                            </Grid>
                        </StackPanel>
                    </Border>

                    <!-- Card 2: INSERCAO -->
                    <Border x:Name="guia_insercao" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="18,16" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="INSERÇÃO" Style="{StaticResource SecTitle}" Margin="0,0,0,8"/>
                            <Grid Margin="0,0,0,4">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Onde fica" Style="{StaticResource FieldLabel}" VerticalAlignment="Top" Margin="0,5,0,0"/>
                                <WrapPanel Grid.Column="1">
                                    <Button x:Name="btn_ins_livre" Content="Livre" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_ins_tampo" Content="No piso ou tampo" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_ins_forro" Content="No forro" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_ins_parede" Content="Na parede" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_ins_face" Content="Na face" Style="{StaticResource PillBtn}"/>
                                </WrapPanel>
                            </Grid>
                            <Border Height="1" Background="#F1F5F9" Margin="0,4,0,8"/>
                            <TextBlock x:Name="lbl_insercao_desc" Text="Livre: a peça fica solta, apoiada no piso ou num móvel, sem furar nada." Style="{StaticResource HintText}"/>

                            <StackPanel x:Name="pnl_vazio_corte" Visibility="Collapsed" Margin="0,10,0,0">
                                <CheckBox Style="{StaticResource OpcaoPill}" x:Name="ck_vazio_corte" Content="Gerar vazio de corte automático (recorte em bancada / comando Furar)" Margin="0,0,0,6" FontSize="11.5"/>
                                <WrapPanel Margin="18,0,0,0">
                                    <StackPanel Orientation="Horizontal" Margin="0,0,12,2">
                                        <TextBlock Text="Recuo (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,5,0"/>
                                        <TextBox x:Name="tb_recuo_vazio" Text="2,0" Width="50" Height="24" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                    <StackPanel Orientation="Horizontal" Margin="0,0,0,2">
                                        <TextBlock Text="Prof. (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,5,0"/>
                                        <TextBox x:Name="tb_prof_vazio" Text="30" Width="50" Height="24" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </WrapPanel>
                            </StackPanel>
                        </StackPanel>
                    </Border>

                    <!-- Card 3: GEOMETRIA (OPCIONAL) -->
                    <Border x:Name="guia_geometria" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="18,16" Margin="0,0,0,4">
                        <StackPanel>
                            <TextBlock Text="GEOMETRIA (OPCIONAL)" Style="{StaticResource SecTitle}" Margin="0,0,0,8"/>
                            <Grid Margin="0,0,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Detalhe" Style="{StaticResource FieldLabel}" VerticalAlignment="Top" Margin="0,5,0,0"/>
                                <StackPanel Grid.Column="1">
                                    <WrapPanel Margin="0,0,0,6">
                                        <Button x:Name="btn_det_alto" Content="Alto" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_det_medio" Content="Médio" Style="{StaticResource PillBtn}"/>
                                        <Button x:Name="btn_det_leve" Content="Leve" Style="{StaticResource PillBtn}"/>
                                    </WrapPanel>
                                    <CheckBox Style="{StaticResource OpcaoPill}" x:Name="ck_manter_origem" Content="Manter a origem do arquivo" Margin="0,2,0,4" FontSize="11.5"/>
                                    <CheckBox Style="{StaticResource OpcaoPill}" x:Name="ck_planta_limpa" Content="Planta 2D vetorial limpa (oculta triângulos em planta)" IsChecked="True" Margin="0,0,0,4" FontSize="11.5"/>
                                    <CheckBox Style="{StaticResource OpcaoPill}" x:Name="ck_aereo_tracejado" Content="Contorno tracejado em planta (peça aérea / forro)" Margin="0,0,0,4" FontSize="11.5"/>
                                    <CheckBox Style="{StaticResource OpcaoPill}" x:Name="ck_pbr_clamp" Content="Ajustar cores automaticamente para faixa PBR (50–240)" IsChecked="True" Margin="0,0,0,4" FontSize="11.5"/>
                                </StackPanel>
                            </Grid>

                            <Grid Margin="0,2,0,6">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Portas em planta:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox x:Name="cb_portas_2d" Grid.Column="1" Height="30"/>
                            </Grid>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="120"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Conectores hidro:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox x:Name="cb_conectores" Grid.Column="1" Height="30"/>
                            </Grid>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>

            <!-- COLUNA DIREITA: PREVIA INTERATIVA + VAI SER CRIADO + CARD AJUSTAR ANTES DE CRIAR -->
            <ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto">
                <StackPanel>

                    <!-- Area de Previa Clicavel -->
                    <Border x:Name="guia_previa" Background="#EEF2F6" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Height="282" ClipToBounds="True" Margin="0,0,0,10">
                        <Grid>
                            <StackPanel x:Name="pnl_sem_arquivo" VerticalAlignment="Center" HorizontalAlignment="Center">
                                <Path Data="M24,2 L45,13 45,36 24,47 3,36 3,13 Z M3,13 L24,24 45,13 M24,24 V47"
                                      Stroke="#0284C7" StrokeThickness="2" StrokeLineJoin="Round" HorizontalAlignment="Center"/>
                                <TextBlock Text="Arraste o modelo 3D para cá" HorizontalAlignment="Center" FontWeight="SemiBold"
                                           Foreground="#334155" FontSize="14" Margin="0,14,0,5"/>
                                <TextBlock Text="SKP   ·   OBJ   ·   STL   ·   3DM   ·   GLB" FontSize="11" Foreground="#64748B" HorizontalAlignment="Center"/>
                            </StackPanel>
                            <Grid x:Name="pnl_viewport_3d" Background="Transparent" Cursor="Hand" ToolTip="Arraste para girar ou clique para ampliar e ajustar partes">
                                <Viewport3D x:Name="vp_3d" Margin="8,30,8,46"/>
                            </Grid>

                            <!-- Indicador Frente ▼ visivel em Planta -->
                            <Border x:Name="lbl_frente_badge" Visibility="Collapsed" IsHitTestVisible="False"
                                    HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,40">
                                <TextBlock Text="Frente ▼" FontSize="11" FontWeight="SemiBold" Foreground="#475569"/>
                            </Border>

                            <!-- Botao Ampliar no canto superior direito -->
                            <Button x:Name="btn_ampliar_3d" Content="⤢ Ampliar" Style="{StaticResource FloatPillBtn}"
                                    HorizontalAlignment="Right" VerticalAlignment="Top" Margin="0,8,8,0"/>

                            <!-- Pilulas flutuantes de estilo visual -->
                            <Border x:Name="pnl_estilos" Background="#E6FFFFFF" CornerRadius="7" Padding="4,3" BorderBrush="#CBD5E1" BorderThickness="1"
                                    HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,8">
                                <StackPanel Orientation="Horizontal">
                                    <Button x:Name="btn_est_sombreado" Content="Sombreado" Style="{StaticResource FloatPillBtn}"/>
                                    <Button x:Name="btn_est_cores" Content="Cores consistentes" Style="{StaticResource FloatPillBtn}"/>
                                    <Button x:Name="btn_est_texturas" Content="Texturas" Style="{StaticResource FloatPillBtn}"/>
                                    <Button x:Name="btn_est_arestas" Content="Arestas" Style="{StaticResource FloatPillBtn}" Margin="2,0,0,0"/>
                                </StackPanel>
                            </Border>
                        </Grid>
                    </Border>

                    <Grid x:Name="pnl_vistas" Margin="0,0,0,12">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="Auto"/>
                        </Grid.ColumnDefinitions>
                        <StackPanel Grid.Column="0" Orientation="Horizontal">
                            <Button x:Name="btn_vista_3d" Content="3D" Style="{StaticResource PillBtn}"/>
                            <Button x:Name="btn_vista_planta" Content="Planta" Style="{StaticResource PillBtn}"/>
                        </StackPanel>
                        <Button x:Name="btn_reset_3d" Grid.Column="1" Content="Enquadrar" Style="{StaticResource LinkBtn}"/>
                    </Grid>

                    <Border Background="White" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="18,16">
                    <StackPanel>
                    <TextBlock Text="VAI SER CRIADO" Style="{StaticResource SecTitle}" Margin="0,0,0,4"/>
                    <TextBlock x:Name="lbl_resumo_fam" Text="Informe o produto ou escolha um arquivo 3D" FontSize="12.5" FontWeight="SemiBold" Foreground="#0F172A" TextWrapping="Wrap" Margin="0,0,0,6"/>
                    <Border Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="4" Padding="9,3" HorizontalAlignment="Left" Margin="0,0,0,12">
                        <TextBlock x:Name="lbl_resumo_cat" Text="Modelo Genérico" FontSize="11" Foreground="#334155"/>
                    </Border>

                    <StackPanel x:Name="pnl_detalhes_modelo">
                    <DockPanel Margin="0,0,0,12">
                        <StackPanel DockPanel.Dock="Right" Margin="16,0,0,0">
                            <TextBlock Text="ORIGEM" Style="{StaticResource SecTitle}" Margin="0,0,0,2"/>
                            <TextBlock x:Name="lbl_resumo_origem" FontSize="13" FontWeight="SemiBold" Foreground="#0F172A"/>
                        </StackPanel>
                        <StackPanel>
                            <TextBlock Text="COTAS (L × P × A)" Style="{StaticResource SecTitle}" Margin="0,0,0,2"/>
                            <TextBlock x:Name="lbl_resumo_dims" FontSize="15" FontWeight="Bold" Foreground="#0F172A" TextWrapping="Wrap"/>
                        </StackPanel>
                    </DockPanel>
                    <!-- Card clicavel Ajustar antes de criar -->
                    <Button x:Name="btn_abrir_ajustar" Style="{StaticResource CardActionBtn}" Margin="0,0,0,14">
                        <Grid>
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="Auto"/>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <Border Grid.Column="0" Background="#F1F5F9" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="5" Width="34" Height="34" Margin="0,0,10,0">
                                <TextBlock Text="✎" FontSize="15" Foreground="#0284C7" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                            </Border>
                            <StackPanel Grid.Column="1" VerticalAlignment="Center">
                                <TextBlock Text="Ajustar antes de criar" FontSize="12.5" FontWeight="SemiBold" Foreground="#0F172A"/>
                                <TextBlock Text="Gire a peça, edite materiais ou remova partes." FontSize="10.5" Foreground="#64748B" TextWrapping="Wrap"/>
                            </StackPanel>
                            <TextBlock Grid.Column="2" Text="›" FontSize="18" Foreground="#64748B" VerticalAlignment="Center" Margin="8,0,0,0"/>
                        </Grid>
                    </Button>

                    <DockPanel Margin="0,0,0,6">
                        <TextBlock Text="Giro" Width="64" Style="{StaticResource FieldLabel}"/>
                        <TextBlock x:Name="lbl_resumo_giro" FontSize="11.5" Foreground="#475569" TextWrapping="Wrap"/>
                    </DockPanel>
                    <DockPanel Margin="0,0,0,6">
                        <TextBlock Text="Malha" Width="64" Style="{StaticResource FieldLabel}"/>
                        <TextBlock x:Name="lbl_resumo_malha" FontSize="11.5" Foreground="#475569" TextWrapping="Wrap"/>
                    </DockPanel>
                    </StackPanel>
                    <DockPanel>
                        <TextBlock Text="Pasta" Width="64" Style="{StaticResource FieldLabel}"/>
                        <TextBlock x:Name="lbl_resumo_pasta" FontSize="11" Foreground="#475569" TextWrapping="Wrap"/>
                    </DockPanel>
                    </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>
        </Grid>

        <!-- TELA 2 OVERLAY: AJUSTAR ANTES DE CRIAR -->
        <Grid x:Name="pnl_tela_ajustar" Grid.Row="1" Margin="16,12,16,8" Visibility="Collapsed">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="1.55*"/>
                <ColumnDefinition Width="18"/>
                <ColumnDefinition Width="1*"/>
            </Grid.ColumnDefinitions>

            <!-- Esquerda: Vista da Peca Ampliada (3D / Planta / Frente) -->
            <Grid Grid.Column="0">
                <Grid.RowDefinitions>
                    <RowDefinition Height="Auto"/>
                    <RowDefinition Height="Auto"/>
                    <RowDefinition Height="*"/>
                    <RowDefinition Height="Auto"/>
                </Grid.RowDefinitions>

                <TextBlock Grid.Row="0" Text="VISTA DA PEÇA" Style="{StaticResource SecTitle}" Margin="0,0,0,6"/>

                <Grid Grid.Row="1" x:Name="guia_vistas" Margin="0,0,0,8">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="Auto"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0" Orientation="Horizontal">
                        <Button x:Name="btn_adj_3d" Content="3D" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_planta" Content="Planta" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_frente" Content="Frente" Style="{StaticResource PillBtn}"/>
                    </StackPanel>
                    <Button x:Name="btn_adj_enquadrar" Grid.Column="1" Content="Enquadrar" Style="{StaticResource LinkBtn}"/>
                </Grid>

                <Border Grid.Row="2" Background="#EEF2F6" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" ClipToBounds="True">
                    <Grid>
                        <Grid x:Name="pnl_viewport_3d_adj" Background="#EEF2F6">
                            <Viewport3D x:Name="vp_3d_adj" Margin="8,8,8,46"/>
                        </Grid>

                        <Border x:Name="lbl_adj_frente_badge" Visibility="Collapsed" IsHitTestVisible="False"
                                HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,46">
                            <TextBlock Text="Frente ▼" FontSize="11.5" FontWeight="SemiBold" Foreground="#475569"/>
                        </Border>

                        <Border Background="#E6FFFFFF" CornerRadius="7" Padding="4,3" BorderBrush="#CBD5E1" BorderThickness="1"
                                HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,10">
                            <StackPanel Orientation="Horizontal">
                                <Button x:Name="btn_adj_est_sombreado" Content="Sombreado" Style="{StaticResource FloatPillBtn}"/>
                                <Button x:Name="btn_adj_est_cores" Content="Cores consistentes" Style="{StaticResource FloatPillBtn}"/>
                                <Button x:Name="btn_adj_est_texturas" Content="Texturas" Style="{StaticResource FloatPillBtn}"/>
                                <Button x:Name="btn_adj_est_arestas" Content="Arestas" Style="{StaticResource FloatPillBtn}" Margin="2,0,0,0"/>
                            </StackPanel>
                        </Border>
                    </Grid>
                </Border>

                <StackPanel Grid.Row="3" Margin="0,10,0,0">
                    <TextBlock Text="COTAS (L × P × A)" Style="{StaticResource SecTitle}" Margin="0,0,0,2"/>
                    <TextBlock x:Name="lbl_adj_dims" Text="-" FontSize="15" FontWeight="Bold" Foreground="#0F172A" Margin="0,0,0,4"/>
                    <TextBlock Text="Arraste para girar, com o botão do meio (ou direito) para mover e a roda do mouse para aproximar. Clique na cor para pintar, edite o nome, clique no olho para esconder só aqui na vista ou no × para remover da família."
                               Style="{StaticResource HintText}"/>
                </StackPanel>
            </Grid>

            <!-- Direita: Giro, Texturas e Partes -->
            <Border Grid.Column="2" Background="White" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="14">
            <ScrollViewer VerticalScrollBarVisibility="Auto" Padding="0,0,6,0">
                <StackPanel>
                    <TextBlock x:Name="guia_giro" Text="GIRO" Style="{StaticResource SecTitle}" Margin="0,0,0,6"/>
                    <WrapPanel Margin="0,0,0,4">
                        <Button x:Name="btn_adj_alinhar" Content="✓ Alinhar aos eixos" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_rot_z90" Content="Girar Z 90°" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_rot_x90" Content="Tombar X 90°" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_rot_y90" Content="Tombar Y 90°" Style="{StaticResource PillBtn}"/>
                    </WrapPanel>
                    <TextBlock x:Name="lbl_adj_giro_status" Text="Alinhada aos eixos." Style="{StaticResource HintText}" Margin="0,0,0,14"/>

                    <TextBlock x:Name="guia_texturas" Text="TEXTURAS" Style="{StaticResource SecTitle}" Margin="0,0,0,6"/>
                    <WrapPanel Margin="0,0,0,4">
                        <Button x:Name="btn_adj_tex_manter" Content="Manter as texturas" Style="{StaticResource PillBtn}"/>
                        <Button x:Name="btn_adj_tex_cores" Content="Só as cores" Style="{StaticResource PillBtn}"/>
                    </WrapPanel>
                    <TextBlock Text="As imagens vêm do arquivo 3D. Só as cores: cada material fica com sua cor uniforme, e a família não depende da pasta de texturas."
                               Style="{StaticResource HintText}" Margin="0,0,0,14"/>

                    <Grid Margin="0,0,0,6">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="Auto"/>
                        </Grid.ColumnDefinitions>
                        <TextBlock x:Name="guia_partes" Grid.Column="0" Text="PARTES" Style="{StaticResource SecTitle}" Margin="0"/>
                        <TextBlock x:Name="lbl_adj_qtd_partes" Grid.Column="1" Text="0" FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                    </Grid>

                    <Grid Margin="0,0,0,8">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="Auto"/>
                        </Grid.ColumnDefinitions>
                        <StackPanel Grid.Column="0" Orientation="Horizontal">
                            <Button x:Name="btn_adj_por_material" Content="Por material" Style="{StaticResource PillBtn}"/>
                            <Button x:Name="btn_adj_por_parte" Content="Por parte" Style="{StaticResource PillBtn}"/>
                        </StackPanel>
                        <Button x:Name="btn_marcar_todas" Grid.Column="1" Content="Restaurar todas" Style="{StaticResource LinkBtn}"/>
                    </Grid>

                    <StackPanel x:Name="pnl_partes">
                        <TextBlock Text="Nenhum arquivo 3D carregado ainda." Style="{StaticResource HintText}"/>
                    </StackPanel>
                </StackPanel>
            </ScrollViewer>
            </Border>
        </Grid>

        <!-- Barra Inferior Compartilhada -->
        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock x:Name="lbl_footer_status" Grid.Column="0" Text="Escolha ou arraste um modelo 3D para começar." TextTrimming="CharacterEllipsis" FontSize="11.5" Foreground="#475569" VerticalAlignment="Center"/>
                <StackPanel Grid.Column="1" Orientation="Horizontal">
                    <Button x:Name="btn_cancel" Content="Cancelar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_voltar_dados" Content="Voltar aos dados" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0" Visibility="Collapsed"/>
                    <Button x:Name="btn_ok" IsEnabled="False" Content="Criar família" Foreground="#FFFFFF" Style="{StaticResource PrimaryCta}"/>
                </StackPanel>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


_BaseWPFWindowBlocos = forms.WPFWindow if (forms is not None and hasattr(forms, "WPFWindow")) else object


class ConversorBlocosWindow(_BaseWPFWindowBlocos):
    def __init__(self, app, prefs, arquivo_inicial=None):
        forms.WPFWindow.__init__(self, XAML_CONVERSOR_BLOCOS, literal_string=True)
        try:
            tema.aplicar_cabecalho(self, ICONE_CONVERSOR)
        except Exception:
            pass
        self.app = app
        self.confirmado = False
        self.resultado = None
        self._caminho_atual = u""
        self._partes_brutas = []
        self._unidade_nativa_ft = False
        self._transf_cache = None
        self._rot_x_deg = 0.0
        self._rot_y_deg = 0.0
        self._rot_z_deg = 0.0
        self._nome_editado_manual = False
        self._atualizando_medida = False

        # Estado visual e controles em pilula
        self._tela_ajustar_aberta = False
        self._modo_vista = "3d"  # "3d" | "planta" | "frente"
        self._estilo_visual = "sombreado"  # "sombreado" | "cores_consistentes" | "texturas"
        self._mostrar_arestas = True
        self._modo_insercao = unicode(prefs.get("cb_insercao") or "livre")
        self._detalhe_malha = "alto"  # "alto" | "medio" | "leve"
        self._eixo_medida = "altura"  # "altura" | "largura" | "profundidade"
        self._unidade_medida = "cm"  # "mm" | "cm" | "m"
        self._carregar_no_projeto = bool(prefs.get("cb_carregar_proj", True))
        self._guardar_catalogo = bool(prefs.get("cb_guardar_cat", True))
        self._manter_texturas = bool(prefs.get("cb_manter_tex", True))
        self._modo_lista_partes = "material"  # "material" | "parte"

        self._vp3d_main = None
        self._vp3d_adj = None
        self._suspend = True

        for rot_tp, _, _ in CATALOGO_TIPOS_PRODUTO:
            self.cb_tipo_produto.Items.Add(rot_tp)
        self.cb_tipo_produto.SelectedIndex = 0

        self.cb_categoria.Items.Add(u"Pelo tipo do produto")
        for _, rot, _, _ in CATEGORIAS_FAMILIA_BLOCOS:
            self.cb_categoria.Items.Add(rot)
        self.cb_categoria.SelectedIndex = max(0, min(len(CATEGORIAS_FAMILIA_BLOCOS), int(prefs.get("cb_cat_ui", 0) or 0)))

        for _, rot_u, _ in UNIDADES_ESCALA_FT:
            self.cb_unidade.Items.Add(rot_u)
        self.cb_unidade.SelectedIndex = max(0, min(len(UNIDADES_ESCALA_FT) - 1, int(prefs.get("cb_uni", 0) or 0)))

        det_idx = max(0, min(len(NIVEIS_DETALHE_MALHA) - 1, int(prefs.get("cb_det", 0) or 0)))
        self._detalhe_malha = NIVEIS_DETALHE_MALHA[det_idx][0]

        for _, rot_p in MODOS_PORTAS_2D:
            self.cb_portas_2d.Items.Add(rot_p)
        self.cb_portas_2d.SelectedIndex = 0

        for _, rot_h in MODOS_CONECTORES_HIDRO:
            self.cb_conectores.Items.Add(rot_h)
        self.cb_conectores.SelectedIndex = 0

        pasta_ini = unicode(prefs.get("cb_dir") or DEFAULT_OUT_DIR)
        self._definir_pasta_catalogo(pasta_ini)
        self.ck_manter_origem.IsChecked = bool(prefs.get("cb_manter_origem", False))
        self.ck_planta_limpa.IsChecked = bool(prefs.get("cb_planta_limpa", True))
        self.ck_aereo_tracejado.IsChecked = bool(prefs.get("cb_aereo", False))
        self.ck_pbr_clamp.IsChecked = bool(prefs.get("cb_pbr", True))
        self.ck_vazio_corte.IsChecked = False
        self.tb_recuo_vazio.Text = unicode(prefs.get("cb_recuo_vazio", u"2,0"))
        self.tb_prof_vazio.Text = unicode(prefs.get("cb_prof_vazio", u"30"))

        try:
            from Snippets._viewport3d_wpf import ControladorViewport3D
            self._vp3d_main = ControladorViewport3D(self.vp_3d, host_element=self.pnl_viewport_3d, ajustar_bloco=True, suavizar=True)
            self._vp3d_adj = ControladorViewport3D(self.vp_3d_adj, host_element=self.pnl_viewport_3d_adj, ajustar_bloco=True, suavizar=True)
            for ctrl in (self._vp3d_main, self._vp3d_adj):
                ctrl.definir_estilo_visual(self._estilo_visual, mostrar_arestas=self._mostrar_arestas)
                ctrl.definir_modo_vista("3d")
        except Exception:
            self._vp3d_main = None
            self._vp3d_adj = None

        self._conectar_eventos()
        self._suspend = False
        if prefs.get("cb_tipo_prod"):
            self.cb_tipo_produto.Text = unicode(prefs.get("cb_tipo_prod"))
        if prefs.get("cb_fabricante"):
            self.tb_fabricante.Text = unicode(prefs.get("cb_fabricante"))
        if prefs.get("cb_modelo"):
            self.tb_modelo.Text = unicode(prefs.get("cb_modelo"))
        if prefs.get("cb_descricao"):
            self.tb_descricao.Text = unicode(prefs.get("cb_descricao"))
        self._atualizar_estilos_pilulas()
        if arquivo_inicial and os.path.isfile(arquivo_inicial):
            self._carregar_arquivo(arquivo_inicial)
            if any(k in prefs for k in ("cb_rot_x", "cb_rot_y", "cb_rot_z", "cb_escala", "cb_nome_fam")):
                self._suspend = True
                try:
                    self._rot_x_deg = float(prefs.get("cb_rot_x", 0.0) or 0.0)
                    self._rot_y_deg = float(prefs.get("cb_rot_y", 0.0) or 0.0)
                    self._rot_z_deg = float(prefs.get("cb_rot_z", 0.0) or 0.0)
                    if prefs.get("cb_escala"):
                        self.tb_escala.Text = unicode(prefs.get("cb_escala"))
                    if prefs.get("cb_nome_fam"):
                        self.tb_nome_fam.Text = unicode(prefs.get("cb_nome_fam"))
                        self._nome_editado_manual = True
                finally:
                    self._suspend = False
                self._atualizar_previa(recalcular_geom=True, resetar_cam=True)
        else:
            self._atualizar_previa(recalcular_geom=False)

    def _conectar_eventos(self):
        self.DragOver += self._on_drag_over
        self.Drop += self._on_drop
        self.brd_drop_zone.DragOver += self._on_drag_over
        self.brd_drop_zone.Drop += self._on_drop

        self._guia = GuiaPassos(self)
        self.btn_como_usar.Click += self._on_como_usar
        self.btn_escolher_arquivo.Click += self._on_escolher_arquivo
        self.btn_lote.Click += self._on_converter_lote
        self.btn_dir.Click += self._on_dir
        self.tb_arquivo_caminho.KeyDown += self._on_caminho_keydown

        self.btn_carregar_projeto.Click += lambda s, e: self._toggle_destino_saida("projeto")
        self.btn_guardar_catalogo.Click += lambda s, e: self._toggle_destino_saida("catalogo")

        self.btn_eixo_altura.Click += lambda s, e: self._definir_eixo_medida("altura")
        self.btn_eixo_largura.Click += lambda s, e: self._definir_eixo_medida("largura")
        self.btn_eixo_prof.Click += lambda s, e: self._definir_eixo_medida("profundidade")
        self.btn_un_mm.Click += lambda s, e: self._definir_unidade_medida("mm")
        self.btn_un_cm.Click += lambda s, e: self._definir_unidade_medida("cm")
        self.btn_un_m.Click += lambda s, e: self._definir_unidade_medida("m")
        self.tb_medida_real.TextChanged += self._on_medida_real_changed

        self.btn_ins_livre.Click += lambda s, e: self._definir_modo_insercao("livre")
        self.btn_ins_tampo.Click += lambda s, e: self._definir_modo_insercao("tampo")
        self.btn_ins_forro.Click += lambda s, e: self._definir_modo_insercao("forro")
        self.btn_ins_parede.Click += lambda s, e: self._definir_modo_insercao("parede")
        self.btn_ins_face.Click += lambda s, e: self._definir_modo_insercao("face")

        self.btn_det_alto.Click += lambda s, e: self._definir_detalhe_malha("alto")
        self.btn_det_medio.Click += lambda s, e: self._definir_detalhe_malha("medio")
        self.btn_det_leve.Click += lambda s, e: self._definir_detalhe_malha("leve")

        # Controles de previa na Tela 1
        self.pnl_viewport_3d.MouseLeftButtonUp += self._on_click_previa_ampliar
        self.btn_ampliar_3d.Click += lambda s, e: self._alternar_tela_ajustar(True)
        self.btn_abrir_ajustar.Click += lambda s, e: self._alternar_tela_ajustar(True)
        self.btn_vista_3d.Click += lambda s, e: self._definir_modo_vista("3d")
        self.btn_vista_planta.Click += lambda s, e: self._definir_modo_vista("planta")
        self.btn_reset_3d.Click += self._on_enquadrar

        self.btn_est_sombreado.Click += lambda s, e: self._definir_estilo_visual("sombreado")
        self.btn_est_cores.Click += lambda s, e: self._definir_estilo_visual("cores_consistentes")
        self.btn_est_texturas.Click += lambda s, e: self._definir_estilo_visual("texturas")
        self.btn_est_arestas.Click += self._on_toggle_arestas

        # Controles do Overlay Tela 2 (Ajustar antes de criar)
        self.btn_adj_3d.Click += lambda s, e: self._definir_modo_vista("3d")
        self.btn_adj_planta.Click += lambda s, e: self._definir_modo_vista("planta")
        self.btn_adj_frente.Click += lambda s, e: self._definir_modo_vista("frente")
        self.btn_adj_enquadrar.Click += self._on_enquadrar
        self.btn_adj_est_sombreado.Click += lambda s, e: self._definir_estilo_visual("sombreado")
        self.btn_adj_est_cores.Click += lambda s, e: self._definir_estilo_visual("cores_consistentes")
        self.btn_adj_est_texturas.Click += lambda s, e: self._definir_estilo_visual("texturas")
        self.btn_adj_est_arestas.Click += self._on_toggle_arestas

        self.btn_adj_alinhar.Click += lambda s, e: self._resetar_giro()
        self.btn_adj_rot_z90.Click += lambda s, e: self._girar(dz=90.0)
        self.btn_adj_rot_x90.Click += lambda s, e: self._girar(dx=90.0)
        self.btn_adj_rot_y90.Click += lambda s, e: self._girar(dy=90.0)
        self.btn_adj_tex_manter.Click += lambda s, e: self._definir_manter_texturas(True)
        self.btn_adj_tex_cores.Click += lambda s, e: self._definir_manter_texturas(False)
        self.btn_adj_por_material.Click += lambda s, e: self._definir_modo_lista_partes("material")
        self.btn_adj_por_parte.Click += lambda s, e: self._definir_modo_lista_partes("parte")
        self.btn_marcar_todas.Click += self._on_marcar_todas

        # Mudancas de campos principais
        self.cb_tipo_produto.SelectionChanged += lambda s, e: self._on_tipo_produto_mudou()
        self.cb_tipo_produto.LostFocus += lambda s, e: self._on_tipo_produto_mudou()
        self.tb_fabricante.TextChanged += lambda s, e: self._on_metadado_produto_changed()
        self.tb_modelo.TextChanged += lambda s, e: self._on_metadado_produto_changed()
        self.tb_descricao.TextChanged += lambda s, e: self._on_metadado_produto_changed()
        self.tb_nome_fam.TextChanged += self._on_nome_fam_changed
        self.cb_categoria.SelectionChanged += lambda s, e: self._atualizar_previa(recalcular_geom=False)
        self.cb_unidade.SelectionChanged += lambda s, e: self._atualizar_previa()
        self.tb_escala.TextChanged += self._on_escala_changed
        self.cb_portas_2d.SelectionChanged += lambda s, e: self._atualizar_previa(recalcular_geom=False)
        self.cb_conectores.SelectionChanged += lambda s, e: self._atualizar_previa(recalcular_geom=False)
        self.tb_recuo_vazio.TextChanged += lambda s, e: self._atualizar_previa(recalcular_geom=False)
        self.tb_prof_vazio.TextChanged += lambda s, e: self._atualizar_previa(recalcular_geom=False)

        for ck in (self.ck_manter_origem, self.ck_planta_limpa, self.ck_aereo_tracejado, self.ck_pbr_clamp, self.ck_vazio_corte):
            ck.Checked += lambda s, e: self._atualizar_previa()
            ck.Unchecked += lambda s, e: self._atualizar_previa()

        self.btn_cancel.Click += lambda s, e: self.Close()
        self.btn_voltar_dados.Click += lambda s, e: self._alternar_tela_ajustar(False)
        self.btn_ok.Click += self._on_ok

    def handle_input_key(self, sender, args):
        guia = getattr(self, "_guia", None)
        if guia is not None and guia.tecla(args):
            return
        forms.WPFWindow.handle_input_key(self, sender, args)

    def _on_como_usar(self, s, e):
        self._guia.abrir(PASSOS_AJUSTES if self._tela_ajustar_aberta else PASSOS_CONVERSOR)

    def _on_drag_over(self, s, e):
        try:
            if WpfDataFormats is not None and e.Data.GetDataPresent(WpfDataFormats.FileDrop):
                e.Effects = WpfDragDropEffects.Copy
            else:
                e.Effects = getattr(WpfDragDropEffects, "None", WpfDragDropEffects.Copy)
            e.Handled = True
        except Exception:
            pass

    def _on_drop(self, s, e):
        try:
            if WpfDataFormats is not None and e.Data.GetDataPresent(WpfDataFormats.FileDrop):
                arqs = e.Data.GetData(WpfDataFormats.FileDrop)
                if arqs and len(arqs) > 0:
                    self._carregar_arquivo(unicode(arqs[0]))
                    e.Handled = True
        except Exception as err:
            if forms is not None:
                forms.alert(u"Não foi possível abrir o arquivo:\n{}".format(unicode(err)), title=u"Conversor de Blocos")

    def _on_caminho_keydown(self, s, e):
        try:
            if unicode(getattr(e, "Key", u"")) == u"Return":
                cand = unicode(self.tb_arquivo_caminho.Text or u"").strip().strip(u'"')
                if cand and os.path.isfile(cand):
                    self._carregar_arquivo(cand)
        except Exception:
            pass

    def _on_escolher_arquivo(self, s, e):
        if OpenFileDialog is None:
            return
        dlg = OpenFileDialog()
        dlg.Filter = u"Modelos 3D (*.skp;*.obj;*.stl;*.3dm;*.glb)|*.skp;*.obj;*.stl;*.3dm;*.glb|Todos (*.*)|*.*"
        dlg.Title = u"Selecionar Bloco 3D"
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            self._carregar_arquivo(unicode(dlg.FileName))

    def _carregar_arquivo(self, caminho):
        ext = os.path.splitext(caminho)[1].lower()
        if ext not in FORMATOS_SUPORTADOS:
            if forms is not None:
                forms.alert(u"Formato '{}' não suportado. Use .SKP, .OBJ, .STL, .3DM ou .GLB.".format(ext), title=u"Conversor de Blocos")
            return
        try:
            res = carregar_arquivo_3d(caminho, app=self.app, pasta_texturas=DEFAULT_TEX_DIR)
        except Exception as err:
            if forms is not None:
                forms.alert(u"Erro ao ler '{}':\n{}".format(os.path.basename(caminho), unicode(err)), title=u"Conversor de Blocos")
            return

        if not res["partes"]:
            if forms is not None:
                forms.alert(u"Nenhuma malha 3D válida encontrada em '{}'.".format(os.path.basename(caminho)), title=u"Conversor de Blocos")
            return

        self._caminho_atual = caminho
        self._partes_brutas = []
        for p in res["partes"]:
            pc = dict(p)
            pc["visivel"] = bool(pc.get("visivel", True))
            pc["visivel_vista"] = True
            self._partes_brutas.append(pc)
        self._unidade_nativa_ft = bool(res.get("unidade_nativa_ft", False))
        self._rot_x_deg = 0.0
        self._rot_y_deg = 0.0
        self._rot_z_deg = 0.0
        self._nome_editado_manual = False

        nome_base = os.path.splitext(os.path.basename(caminho))[0]
        tris_tot = sum(len(p.get("triangulos", [])) for p in self._partes_brutas)
        self._suspend = True
        try:
            self.tb_arquivo_caminho.Text = caminho
            self.tb_arquivo_caminho.CaretIndex = len(caminho)
            self.lbl_arquivo_ext.Text = ext.replace(".", "").upper() or u"3D"
            self.lbl_arquivo_nome.Text = os.path.basename(caminho)
            extra_tex = u" · {} tex".format(len(res["texturas_extraidas"])) if res["texturas_extraidas"] else u""
            self.lbl_arquivo_info.Text = u"{} polígonos · {}{}".format(
                u"{:,}".format(tris_tot).replace(u",", u"."),
                _texto_partes(len(self._partes_brutas)),
                extra_tex,
            )
            self.tb_escala.Text = u"100"
            self.tb_medida_real.Text = u""
            self._atualizar_nome_familia_auto(nome_base)
        finally:
            self._suspend = False

        self._popular_lista_partes()
        self._atualizar_previa(recalcular_geom=True, resetar_cam=True)

    def _on_click_previa_ampliar(self, s, e):
        if self._vp3d_main is not None and getattr(self._vp3d_main, "_arrastou", False):
            return
        self._alternar_tela_ajustar(True)

    def _alternar_tela_ajustar(self, abrir):
        self._tela_ajustar_aberta = bool(abrir)
        if WpfVisibility is not None:
            self.pnl_tela_principal.Visibility = WpfVisibility.Collapsed if self._tela_ajustar_aberta else WpfVisibility.Visible
            self.pnl_tela_ajustar.Visibility = WpfVisibility.Visible if self._tela_ajustar_aberta else WpfVisibility.Collapsed
            self.btn_cancel.Visibility = WpfVisibility.Collapsed if self._tela_ajustar_aberta else WpfVisibility.Visible
            self.btn_voltar_dados.Visibility = WpfVisibility.Visible if self._tela_ajustar_aberta else WpfVisibility.Collapsed

        if self._tela_ajustar_aberta:
            self.lbl_subtitulo_header.Text = u"Ajuste a orientação, as partes e os materiais da família."
            self._popular_lista_partes()
            self._sincronizar_viewports(resetar_cam=True)
        else:
            self.lbl_subtitulo_header.Text = u"Crie uma família Revit a partir de um modelo 3D."
            if self._modo_vista == "frente":
                self._definir_modo_vista("3d")
            self._atualizar_estilos_pilulas()
            self._sincronizar_viewports(resetar_cam=True)

    def _definir_pasta_catalogo(self, pasta):
        p_limpo = unicode(pasta or u"").strip() or DEFAULT_OUT_DIR
        self._pasta_catalogo = p_limpo
        if hasattr(self, "lbl_pasta_nome"):
            self.lbl_pasta_nome.Text = os.path.basename(p_limpo.rstrip("\\/")) or p_limpo
            self.lbl_pasta_caminho.Text = p_limpo

    def _toggle_destino_saida(self, alvo):
        if alvo == "projeto":
            self._carregar_no_projeto = not self._carregar_no_projeto
            if not self._carregar_no_projeto and not self._guardar_catalogo:
                self._guardar_catalogo = True
        else:
            self._guardar_catalogo = not self._guardar_catalogo
            if not self._carregar_no_projeto and not self._guardar_catalogo:
                self._carregar_no_projeto = True
        self._atualizar_estilos_pilulas()

    def _definir_eixo_medida(self, eixo):
        self._eixo_medida = eixo
        self._atualizar_estilos_pilulas()
        self._recalcular_escala_por_medida_real()

    def _definir_unidade_medida(self, uni):
        self._unidade_medida = uni
        self._atualizar_estilos_pilulas()
        self._recalcular_escala_por_medida_real()

    def _on_medida_real_changed(self, s, e):
        if self._suspend or self._atualizando_medida:
            return
        self._recalcular_escala_por_medida_real()

    def _recalcular_escala_por_medida_real(self):
        if not self._partes_brutas:
            return
        txt = unicode(self.tb_medida_real.Text or u"").strip()
        if not txt:
            return
        val = _parse_float_br(txt, 0.0)
        if val <= 0.0:
            return
        x0, x1, y0, y1, z0, z1 = _bbox_bruto_partes(self._partes_brutas)
        fator_u = self._fator_unidade_base()
        dim_base = ((x1 - x0) * fator_u, (y1 - y0) * fator_u, (z1 - z0) * fator_u)
        pct = calcular_escala_por_medida_real(dim_base, self._eixo_medida, val, self._unidade_medida)
        self._atualizando_medida = True
        try:
            self.tb_escala.Text = u"{:.2f}".format(pct).rstrip("0").rstrip(".").replace(u".", u",")
        finally:
            self._atualizando_medida = False
        self._atualizar_previa()

    def _on_escala_changed(self, s, e):
        if self._suspend:
            return
        self._atualizar_previa()

    def _definir_modo_insercao(self, modo):
        self._modo_insercao = modo
        if modo == "forro":
            self.ck_aereo_tracejado.IsChecked = True
            self.ck_vazio_corte.IsChecked = False
        elif modo in ("tampo", "face"):
            self.ck_aereo_tracejado.IsChecked = False
        else:
            self.ck_vazio_corte.IsChecked = False
            if modo == "livre":
                self.ck_aereo_tracejado.IsChecked = False
        self._atualizar_estilos_pilulas()
        self._atualizar_previa(recalcular_geom=False)

    def _definir_detalhe_malha(self, nivel):
        self._detalhe_malha = nivel
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _definir_modo_vista(self, modo):
        self._modo_vista = modo
        for ctrl in (self._vp3d_main, self._vp3d_adj):
            if ctrl is not None:
                ctrl.definir_modo_vista(modo)
        self._atualizar_estilos_pilulas()

    def _definir_estilo_visual(self, estilo):
        self._estilo_visual = estilo
        for ctrl in (self._vp3d_main, self._vp3d_adj):
            if ctrl is not None:
                ctrl.definir_estilo_visual(self._estilo_visual, mostrar_arestas=self._mostrar_arestas)
        self._atualizar_estilos_pilulas()

    def _on_toggle_arestas(self, s, e):
        self._mostrar_arestas = not self._mostrar_arestas
        for ctrl in (self._vp3d_main, self._vp3d_adj):
            if ctrl is not None:
                ctrl.definir_estilo_visual(self._estilo_visual, mostrar_arestas=self._mostrar_arestas)
        self._atualizar_estilos_pilulas()

    def _on_enquadrar(self, s, e):
        for ctrl in (self._vp3d_main, self._vp3d_adj):
            if ctrl is not None:
                ctrl.enquadrar()

    def _definir_manter_texturas(self, manter):
        self._manter_texturas = bool(manter)
        if not self._manter_texturas and self._estilo_visual == "texturas":
            self._estilo_visual = "cores_consistentes"
            for ctrl in (self._vp3d_main, self._vp3d_adj):
                if ctrl is not None:
                    ctrl.definir_estilo_visual(self._estilo_visual, mostrar_arestas=self._mostrar_arestas)
        self._atualizar_estilos_pilulas()
        self._atualizar_previa(recalcular_geom=False)

    def _definir_modo_lista_partes(self, modo):
        self._modo_lista_partes = modo
        self._atualizar_estilos_pilulas()
        self._popular_lista_partes()

    def _on_tipo_produto_mudou(self):
        if self._suspend:
            return
        tp = unicode(self.cb_tipo_produto.Text or u"").strip()
        _, aereo_sug = resolver_categoria_por_tipo_produto(tp)
        if aereo_sug and self._modo_insercao == "livre":
            self.ck_aereo_tracejado.IsChecked = True
        self._on_metadado_produto_changed()

    def _on_metadado_produto_changed(self):
        if self._suspend:
            return
        if not self._nome_editado_manual:
            nome_base = os.path.splitext(os.path.basename(self._caminho_atual))[0] if self._caminho_atual else u""
            self._atualizando_medida = True
            try:
                self._atualizar_nome_familia_auto(nome_base)
            finally:
                self._atualizando_medida = False
        self._atualizar_previa(recalcular_geom=False)

    def _on_nome_fam_changed(self, s, e):
        if self._suspend or self._atualizando_medida:
            return
        self._nome_editado_manual = True
        self._atualizar_previa(recalcular_geom=False)

    def _atualizar_nome_familia_auto(self, nome_arquivo_base=u""):
        nm = montar_nome_familia_produto(
            self.cb_tipo_produto.Text,
            self.tb_fabricante.Text,
            self.tb_modelo.Text,
            self.tb_descricao.Text,
            nome_arquivo_base=nome_arquivo_base,
        )
        if nm:
            self.tb_nome_fam.Text = nm
        elif not unicode(self.tb_nome_fam.Text or u"").strip():
            self.tb_nome_fam.Text = u"AutoBIM_Bloco"

    def _categoria_resolvida(self):
        idx = int(self.cb_categoria.SelectedIndex)
        if idx <= 0:
            cat_key, _ = resolver_categoria_por_tipo_produto(self.cb_tipo_produto.Text)
            for k, rot, _, _ in CATEGORIAS_FAMILIA_BLOCOS:
                if k == cat_key:
                    return (k, rot)
            return ("generico", u"Modelo Genérico")
        c_idx = max(0, min(len(CATEGORIAS_FAMILIA_BLOCOS) - 1, idx - 1))
        return (CATEGORIAS_FAMILIA_BLOCOS[c_idx][0], CATEGORIAS_FAMILIA_BLOCOS[c_idx][1])

    def _grupos_partes_para_lista(self):
        if not self._partes_brutas:
            return []
        if self._modo_lista_partes == "parte":
            grupos = []
            for idx, p in enumerate(self._partes_brutas):
                if not p.get("visivel", True):
                    continue
                grupos.append({
                    "titulo": unicode(p.get("nome") or p.get("material") or u"Parte {}".format(idx + 1)),
                    "indices": [idx],
                    "rgb": p.get("rgb", (188, 194, 202)),
                    "visivel_vista": bool(p.get("visivel_vista", True)),
                })
            return grupos

        mapa = {}
        ordem = []
        for idx, p in enumerate(self._partes_brutas):
            if not p.get("visivel", True):
                continue
            mat = unicode(p.get("material") or u"Sem material")
            if mat not in mapa:
                mapa[mat] = []
                ordem.append(mat)
            mapa[mat].append(idx)
        grupos = []
        for mat in ordem:
            idxs = mapa[mat]
            p0 = self._partes_brutas[idxs[0]]
            grupos.append({
                "titulo": mat,
                "indices": idxs,
                "rgb": p0.get("rgb", (188, 194, 202)),
                "visivel_vista": any(self._partes_brutas[i].get("visivel_vista", True) for i in idxs),
            })
        return grupos

    def _popular_lista_partes(self):
        if WpfBorder is None or WpfStackPanel is None:
            return
        self.pnl_partes.Children.Clear()
        grupos = self._grupos_partes_para_lista()
        if hasattr(self, "lbl_adj_qtd_partes"):
            self.lbl_adj_qtd_partes.Text = unicode(len(grupos))

        if not grupos:
            tb_vazio = WpfTextBlock()
            tb_vazio.Text = u"Nenhuma parte ativa. Clique em 'Restaurar todas' ou carregue um modelo 3D."
            tb_vazio.FontSize = 11.5
            tb_vazio.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
            tb_vazio.TextWrapping = WpfTextWrap.Wrap
            self.pnl_partes.Children.Add(tb_vazio)
            return

        fator = self._fator_escala_atual()
        for g in grupos:
            idxs = g["indices"]
            sub_partes = [self._partes_brutas[i] for i in idxs]
            tris_g = sum(len(p.get("triangulos", [])) for p in sub_partes)
            x0, x1, y0, y1, z0, z1 = _bbox_bruto_partes(sub_partes)
            lx_cm = (x1 - x0) * fator / CM
            py_cm = (y1 - y0) * fator / CM
            az_cm = (z1 - z0) * fator / CM

            card = WpfBorder()
            card.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            card.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            card.BorderThickness = WpfThickness(1)
            card.CornerRadius = WpfCornerRadius(6)
            card.Padding = WpfThickness(8, 6, 8, 6)
            card.Margin = WpfThickness(0, 0, 0, 6)
            card.Opacity = 1.0 if g["visivel_vista"] else 0.52

            row = WpfGrid()
            for w_mode in ("auto", "star", "auto", "auto"):
                cd = WpfColumnDefinition()
                cd.Width = self._grid_len_star() if w_mode == "star" else self._grid_len_auto()
                row.ColumnDefinitions.Add(cd)

            rgb = g["rgb"]
            btn_cor = WpfButton()
            btn_cor.Width = 22
            btn_cor.Height = 22
            btn_cor.Margin = WpfThickness(0, 0, 8, 0)
            btn_cor.Padding = WpfThickness(0)
            btn_cor.Cursor = WpfCursors.Hand
            btn_cor.ToolTip = u"Trocar cor da parte/material"
            btn_cor.Background = SolidColorBrush(WpfColor.FromRgb(Byte(rgb[0]), Byte(rgb[1]), Byte(rgb[2])))
            btn_cor.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
            btn_cor.BorderThickness = WpfThickness(1)
            btn_cor.Tag = idxs
            btn_cor.Click += self._on_editar_cor_grupo
            WpfGrid.SetColumn(btn_cor, 0)
            row.Children.Add(btn_cor)

            st_info = WpfStackPanel()
            st_info.Margin = WpfThickness(0, 0, 6, 0)
            tb_nome = WpfTextBox()
            tb_nome.Text = g["titulo"]
            tb_nome.Height = 22
            tb_nome.FontSize = 11.5
            tb_nome.FontWeight = WpfFontWeights.SemiBold
            tb_nome.Padding = WpfThickness(4, 0, 4, 0)
            tb_nome.BorderThickness = WpfThickness(0, 0, 0, 1)
            tb_nome.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            tb_nome.Tag = idxs
            tb_nome.TextChanged += self._on_renomear_grupo
            st_info.Children.Add(tb_nome)

            lbl_sub = WpfTextBlock()
            lbl_sub.Text = u"{} polígonos · {:.0f} x {:.0f} x {:.0f} cm".format(
                u"{:,}".format(tris_g).replace(u",", u"."),
                lx_cm, py_cm, az_cm,
            )
            lbl_sub.FontSize = 10
            lbl_sub.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
            lbl_sub.Margin = WpfThickness(4, 2, 0, 0)
            st_info.Children.Add(lbl_sub)
            WpfGrid.SetColumn(st_info, 1)
            row.Children.Add(st_info)

            btn_olho = WpfButton()
            btn_olho.Content = u"👁" if g["visivel_vista"] else u"◌"
            btn_olho.Width = 26
            btn_olho.Height = 26
            btn_olho.FontSize = 12
            btn_olho.Background = SolidColorBrush(WpfColor.FromRgb(Byte(248), Byte(250), Byte(252)))
            btn_olho.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
            btn_olho.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            btn_olho.BorderThickness = WpfThickness(1)
            btn_olho.Margin = WpfThickness(0, 0, 4, 0)
            btn_olho.Cursor = WpfCursors.Hand
            btn_olho.ToolTip = u"Esconder ou mostrar só aqui na vista"
            btn_olho.Tag = idxs
            btn_olho.Click += self._on_toggle_olho_grupo
            WpfGrid.SetColumn(btn_olho, 2)
            row.Children.Add(btn_olho)

            btn_rem = WpfButton()
            btn_rem.Content = u"×"
            btn_rem.Width = 26
            btn_rem.Height = 26
            btn_rem.FontSize = 13
            btn_rem.FontWeight = WpfFontWeights.Bold
            btn_rem.Background = SolidColorBrush(WpfColor.FromRgb(Byte(254), Byte(242), Byte(242)))
            btn_rem.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(185), Byte(28), Byte(28)))
            btn_rem.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(254), Byte(202), Byte(202)))
            btn_rem.BorderThickness = WpfThickness(1)
            btn_rem.Cursor = WpfCursors.Hand
            btn_rem.ToolTip = u"Remover parte da família"
            btn_rem.Tag = idxs
            btn_rem.Click += self._on_remover_grupo
            WpfGrid.SetColumn(btn_rem, 3)
            row.Children.Add(btn_rem)

            card.Child = row
            self.pnl_partes.Children.Add(card)

    def _grid_len_auto(self):
        from System.Windows import GridLength
        return GridLength.Auto

    def _grid_len_star(self):
        from System.Windows import GridLength, GridUnitType
        return GridLength(1.0, GridUnitType.Star)

    def _sincronizar_metadados_cache(self):
        if not self._transf_cache:
            return
        cache_partes = self._transf_cache.get("partes")
        if not cache_partes or len(cache_partes) != len(self._partes_brutas):
            self._transf_cache = None
            return
        campos = ("rgb", "alpha", "material", "nome", "visivel", "visivel_vista")
        for src, dst in zip(self._partes_brutas, cache_partes):
            for k in campos:
                if k in src:
                    dst[k] = src[k]

    def _on_toggle_olho_grupo(self, sender, e):
        try:
            idxs = list(sender.Tag)
            atual = any(self._partes_brutas[i].get("visivel_vista", True) for i in idxs)
            novo = not atual
            for i in idxs:
                self._partes_brutas[i]["visivel_vista"] = novo
            self._sincronizar_metadados_cache()
            self._popular_lista_partes()
            self._atualizar_previa(recalcular_geom=False)
        except Exception:
            pass

    def _on_remover_grupo(self, sender, e):
        try:
            idxs = list(sender.Tag)
            for i in idxs:
                self._partes_brutas[i]["visivel"] = False
            self._popular_lista_partes()
            self._atualizar_previa()
        except Exception:
            pass

    def _on_editar_cor_grupo(self, sender, e):
        if ColorDialog is None:
            return
        try:
            idxs = list(sender.Tag)
            if not idxs:
                return
            r, g, b = self._partes_brutas[idxs[0]].get("rgb", (188, 194, 202))
            dlg = ColorDialog()
            dlg.FullOpen = True
            dlg.Color = SD.Color.FromArgb(int(r), int(g), int(b))
            if dlg.ShowDialog() == WinFormsDialogResult.OK:
                nova = (int(dlg.Color.R), int(dlg.Color.G), int(dlg.Color.B))
                for i in idxs:
                    self._partes_brutas[i]["rgb"] = nova
                sender.Background = SolidColorBrush(WpfColor.FromRgb(Byte(nova[0]), Byte(nova[1]), Byte(nova[2])))
                self._sincronizar_metadados_cache()
                self._atualizar_previa(recalcular_geom=False)
        except Exception:
            pass

    def _on_renomear_grupo(self, sender, e):
        try:
            idxs = list(sender.Tag)
            novo_nome = unicode(sender.Text or u"").strip()
            if not novo_nome:
                return
            for i in idxs:
                if self._modo_lista_partes == "parte":
                    self._partes_brutas[i]["nome"] = novo_nome
                else:
                    self._partes_brutas[i]["material"] = novo_nome
            self._sincronizar_metadados_cache()
        except Exception:
            pass

    def _on_marcar_todas(self, s, e):
        for p in self._partes_brutas:
            p["visivel"] = True
            p["visivel_vista"] = True
        self._popular_lista_partes()
        self._atualizar_previa()

    def _resetar_giro(self):
        self._rot_x_deg = 0.0
        self._rot_y_deg = 0.0
        self._rot_z_deg = 0.0
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _girar(self, dx=0.0, dy=0.0, dz=0.0):
        self._rot_x_deg = (self._rot_x_deg + dx) % 360.0
        self._rot_y_deg = (self._rot_y_deg + dy) % 360.0
        self._rot_z_deg = (self._rot_z_deg + dz) % 360.0
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _aplicar_estilo_pilula(self, btn, ativo):
        if btn is None or WpfColor is None or SolidColorBrush is None:
            return
        if ativo:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
        else:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))

    def _atualizar_estilos_pilulas(self):
        self._aplicar_estilo_pilula(self.btn_vista_3d, self._modo_vista == "3d")
        self._aplicar_estilo_pilula(self.btn_vista_planta, self._modo_vista == "planta")
        self._aplicar_estilo_pilula(self.btn_adj_3d, self._modo_vista == "3d")
        self._aplicar_estilo_pilula(self.btn_adj_planta, self._modo_vista == "planta")
        self._aplicar_estilo_pilula(self.btn_adj_frente, self._modo_vista == "frente")

        for btn_s, chave_s in (
            (self.btn_est_sombreado, "sombreado"),
            (self.btn_est_cores, "cores_consistentes"),
            (self.btn_est_texturas, "texturas"),
            (self.btn_adj_est_sombreado, "sombreado"),
            (self.btn_adj_est_cores, "cores_consistentes"),
            (self.btn_adj_est_texturas, "texturas"),
        ):
            self._aplicar_estilo_pilula(btn_s, self._estilo_visual == chave_s)

        self._aplicar_estilo_pilula(self.btn_est_arestas, self._mostrar_arestas)
        self._aplicar_estilo_pilula(self.btn_adj_est_arestas, self._mostrar_arestas)

        self._aplicar_estilo_pilula(self.btn_eixo_altura, self._eixo_medida == "altura")
        self._aplicar_estilo_pilula(self.btn_eixo_largura, self._eixo_medida == "largura")
        self._aplicar_estilo_pilula(self.btn_eixo_prof, self._eixo_medida == "profundidade")
        self._aplicar_estilo_pilula(self.btn_un_mm, self._unidade_medida == "mm")
        self._aplicar_estilo_pilula(self.btn_un_cm, self._unidade_medida == "cm")
        self._aplicar_estilo_pilula(self.btn_un_m, self._unidade_medida == "m")

        self._aplicar_estilo_pilula(self.btn_carregar_projeto, self._carregar_no_projeto)
        self._aplicar_estilo_pilula(self.btn_guardar_catalogo, self._guardar_catalogo)
        self.btn_carregar_projeto.Content = u"✓ Carregar no projeto" if self._carregar_no_projeto else u"Carregar no projeto"
        self.btn_guardar_catalogo.Content = u"✓ Guardar no catálogo" if self._guardar_catalogo else u"Guardar no catálogo"

        self._aplicar_estilo_pilula(self.btn_ins_livre, self._modo_insercao == "livre")
        self._aplicar_estilo_pilula(self.btn_ins_tampo, self._modo_insercao == "tampo")
        self._aplicar_estilo_pilula(self.btn_ins_forro, self._modo_insercao == "forro")
        self._aplicar_estilo_pilula(self.btn_ins_parede, self._modo_insercao == "parede")
        self._aplicar_estilo_pilula(self.btn_ins_face, self._modo_insercao == "face")
        for m_id, _, desc_m in MODOS_INSERCAO_BLOCO:
            if m_id == self._modo_insercao:
                self.lbl_insercao_desc.Text = desc_m
                break

        self._aplicar_estilo_pilula(self.btn_det_alto, self._detalhe_malha == "alto")
        self._aplicar_estilo_pilula(self.btn_det_medio, self._detalhe_malha == "medio")
        self._aplicar_estilo_pilula(self.btn_det_leve, self._detalhe_malha == "leve")

        alinhada = (abs(self._rot_x_deg) < 0.1 and abs(self._rot_y_deg) < 0.1 and abs(self._rot_z_deg) < 0.1)
        self._aplicar_estilo_pilula(self.btn_adj_alinhar, alinhada)
        self._aplicar_estilo_pilula(self.btn_adj_rot_z90, abs(self._rot_z_deg) > 0.1)
        self._aplicar_estilo_pilula(self.btn_adj_rot_x90, abs(self._rot_x_deg) > 0.1)
        self._aplicar_estilo_pilula(self.btn_adj_rot_y90, abs(self._rot_y_deg) > 0.1)

        self._aplicar_estilo_pilula(self.btn_adj_tex_manter, self._manter_texturas)
        self._aplicar_estilo_pilula(self.btn_adj_tex_cores, not self._manter_texturas)
        self._aplicar_estilo_pilula(self.btn_adj_por_material, self._modo_lista_partes == "material")
        self._aplicar_estilo_pilula(self.btn_adj_por_parte, self._modo_lista_partes == "parte")

        if WpfVisibility is not None:
            vis_frente = WpfVisibility.Visible if self._modo_vista == "planta" else WpfVisibility.Collapsed
            self.lbl_frente_badge.Visibility = vis_frente
            self.lbl_adj_frente_badge.Visibility = vis_frente
            mostrar_vazio = (self._modo_insercao in ("tampo", "face")) or bool(self.ck_vazio_corte.IsChecked)
            self.pnl_vazio_corte.Visibility = WpfVisibility.Visible if mostrar_vazio else WpfVisibility.Collapsed

    def _fator_unidade_base(self):
        idx_u = max(0, min(len(UNIDADES_ESCALA_FT) - 1, int(self.cb_unidade.SelectedIndex)))
        fator_u = UNIDADES_ESCALA_FT[idx_u][2]
        if fator_u is None:
            fator_u = 1.0 if self._unidade_nativa_ft else estimar_fator_unidade_auto(self._partes_brutas)
        return fator_u

    def _fator_escala_atual(self):
        fator_u = self._fator_unidade_base()
        pct = max(0.01, _parse_float_br(self.tb_escala.Text, 100.0))
        return fator_u * (pct / 100.0)

    def _modo_portas_atual(self):
        idx_p = max(0, min(len(MODOS_PORTAS_2D) - 1, int(self.cb_portas_2d.SelectedIndex)))
        return MODOS_PORTAS_2D[idx_p][0]

    def _modo_conectores_atual(self):
        idx_h = max(0, min(len(MODOS_CONECTORES_HIDRO) - 1, int(self.cb_conectores.SelectedIndex)))
        return MODOS_CONECTORES_HIDRO[idx_h][0]

    def _on_converter_lote(self, s, e):
        caminhos = []
        if FolderBrowserDialog is not None:
            dlg_dir = FolderBrowserDialog()
            dlg_dir.Description = u"Escolha a pasta contendo modelos 3D (.skp, .obj, .stl, .3dm, .glb)"
            if dlg_dir.ShowDialog() == WinFormsDialogResult.OK:
                pasta = unicode(dlg_dir.SelectedPath)
                for nome_arq in sorted(os.listdir(pasta)):
                    if os.path.splitext(nome_arq)[1].lower() in FORMATOS_SUPORTADOS:
                        caminhos.append(os.path.join(pasta, nome_arq))
        elif OpenFileDialog is not None:
            dlg = OpenFileDialog()
            dlg.Multiselect = True
            dlg.Filter = u"Modelos 3D (*.skp;*.obj;*.stl;*.3dm;*.glb)|*.skp;*.obj;*.stl;*.3dm;*.glb|Todos (*.*)|*.*"
            if dlg.ShowDialog() == WinFormsDialogResult.OK:
                caminhos = [unicode(p) for p in dlg.FileNames]

        if not caminhos:
            if forms is not None:
                forms.alert(u"Nenhum arquivo 3D compatível encontrado na pasta selecionada.", title=u"Conversor de Blocos - Lote")
            return

        cat_key, _ = self._categoria_resolvida()
        idx_u = max(0, min(len(UNIDADES_ESCALA_FT) - 1, int(self.cb_unidade.SelectedIndex)))
        manter_ori = bool(self.ck_manter_origem.IsChecked)
        op_base = {
            "cat_key": cat_key,
            "uni_key": UNIDADES_ESCALA_FT[idx_u][0],
            "mult_escala": max(0.01, _parse_float_br(self.tb_escala.Text, 100.0)) / 100.0,
            "rot_x_deg": self._rot_x_deg,
            "rot_y_deg": self._rot_y_deg,
            "rot_z_deg": self._rot_z_deg,
            "centralizar_xy": not manter_ori,
            "apoiar_z0": not manter_ori,
            "planta_limpa": bool(self.ck_planta_limpa.IsChecked),
            "aereo_tracejado": bool(self.ck_aereo_tracejado.IsChecked),
            "pbr_clamp": bool(self.ck_pbr_clamp.IsChecked),
            "detalhe_malha": self._detalhe_malha,
            "modo_portas_2d": self._modo_portas_atual(),
            "modo_conectores": self._modo_conectores_atual(),
            "modo_insercao": self._modo_insercao,
            "vazio_corte": bool(self.ck_vazio_corte.IsChecked),
            "recuo_vazio_cm": max(0.0, _parse_float_br(self.tb_recuo_vazio.Text, 2.0)),
            "prof_vazio_cm": max(5.0, _parse_float_br(self.tb_prof_vazio.Text, 30.0)),
            "out_dir": self._pasta_catalogo,
        }
        res_lote = converter_lote_arquivos(caminhos, op_base, app=self.app)
        if forms is not None:
            msg = u"Conversão em lote concluída!\n\n• Famílias geradas: {}\n• Erros: {}".format(
                len(res_lote["sucesso"]), len(res_lote["erros"])
            )
            if res_lote["erros"]:
                msg += u"\n\nDetalhes dos erros:\n" + u"\n".join([u"- {}: {}".format(os.path.basename(a), m) for a, m in res_lote["erros"][:5]])
            forms.alert(msg, title=u"Conversor de Blocos - Lote", warn_icon=False)

    def _sincronizar_viewports(self, resetar_cam=False):
        if not self._transf_cache:
            return
        tr = self._transf_cache
        vis_vista = [
            p for p in tr["partes"]
            if p.get("visivel", True) and p.get("visivel_vista", True) and p.get("triangulos")
        ]
        solidos = montar_solidos_viewport3d(
            vis_vista,
            modo="cores",
            aplicar_pbr=bool(self.ck_pbr_clamp.IsChecked),
        )
        sol_hosp = montar_solido_hospedeiro_preview(tr["bbox"], self._modo_insercao)
        if sol_hosp is not None:
            solidos.append(sol_hosp)
        x0, x1, y0, y1, z0, z1 = tr["bbox"]
        centro = (0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))
        dist = max(0.35, max(x1 - x0, y1 - y0, z1 - z0) * 1.9)

        if self._vp3d_main is not None:
            self._vp3d_main.definir_cena(solidos, centro_alvo=centro, distancia_padrao=dist, bbox_cena=tr["bbox"])
            if resetar_cam:
                self._vp3d_main.enquadrar()
        if self._vp3d_adj is not None and self._tela_ajustar_aberta:
            self._vp3d_adj.definir_cena(solidos, centro_alvo=centro, distancia_padrao=dist, bbox_cena=tr["bbox"])
            if resetar_cam:
                self._vp3d_adj.enquadrar()

    def _atualizar_previa(self, recalcular_geom=True, resetar_cam=False):
        if self._suspend:
            return
        self._atualizar_estilos_pilulas()

        carregado = bool(self._partes_brutas)
        self.btn_ok.IsEnabled = carregado
        self.pnl_viewport_3d.IsHitTestVisible = carregado
        self.pnl_sem_arquivo.Visibility = WpfVisibility.Collapsed if carregado else WpfVisibility.Visible
        for ctrl in (self.brd_arquivo_carregado, self.btn_ampliar_3d, self.pnl_estilos,
                     self.pnl_vistas, self.pnl_detalhes_modelo):
            ctrl.Visibility = WpfVisibility.Visible if carregado else WpfVisibility.Collapsed

        _, cat_rot = self._categoria_resolvida()
        nome_fam_txt = _sanitizar_nome_arquivo(self.tb_nome_fam.Text or u"AutoBIM_Bloco")
        self.lbl_resumo_fam.Text = nome_fam_txt + u".rfa"
        self.lbl_resumo_cat.Text = cat_rot
        self.lbl_resumo_pasta.Text = self._pasta_catalogo

        ext_txt = os.path.splitext(self._caminho_atual)[1].replace(".", "").upper() if self._caminho_atual else u"-"
        self.lbl_resumo_origem.Text = ext_txt

        alinhada = (abs(self._rot_x_deg) < 0.1 and abs(self._rot_y_deg) < 0.1 and abs(self._rot_z_deg) < 0.1)
        giro_txt = u"Alinhada aos eixos." if alinhada else u"Giro aplicado: Z {:+.0f}° · X {:+.0f}° · Y {:+.0f}°.".format(self._rot_z_deg, self._rot_x_deg, self._rot_y_deg)
        self.lbl_resumo_giro.Text = giro_txt
        if hasattr(self, "lbl_adj_giro_status"):
            self.lbl_adj_giro_status.Text = giro_txt

        if not self._partes_brutas:
            self.lbl_resumo_dims.Text = u"-"
            self.lbl_adj_dims.Text = u"-"
            self.lbl_resumo_malha.Text = u"-"
            self.lbl_footer_status.Text = u"Escolha ou arraste um modelo 3D para começar."
            return

        manter_ori = bool(self.ck_manter_origem.IsChecked)
        if recalcular_geom or self._transf_cache is None:
            partes_det = simplificar_malha_partes(self._partes_brutas, nivel=self._detalhe_malha)
            self._transf_cache = transformar_partes(
                partes_det,
                escala=self._fator_escala_atual(),
                rot_x_deg=self._rot_x_deg,
                rot_y_deg=self._rot_y_deg,
                rot_z_deg=self._rot_z_deg,
                centralizar_xy=not manter_ori,
                apoiar_z0=not manter_ori,
            )

        tr = self._transf_cache
        ativas = [p for p in tr["partes"] if p.get("visivel", True) and p.get("triangulos")]
        tris_bruto = sum(len(p.get("triangulos", [])) for p in self._partes_brutas if p.get("visivel", True))
        tris_atual = sum(len(p.get("triangulos", [])) for p in ativas)

        cotas_fmt = formatar_cotas_lpa(tr["dim_cm"])
        self.lbl_resumo_dims.Text = cotas_fmt
        self.lbl_adj_dims.Text = cotas_fmt

        if tris_bruto != tris_atual:
            malha_fmt = u"{} → {} polígonos · {}".format(
                u"{:,}".format(tris_bruto).replace(u",", u"."),
                u"{:,}".format(tris_atual).replace(u",", u"."),
                _texto_partes(len(ativas)),
            )
        else:
            malha_fmt = u"{} polígonos · {}".format(
                u"{:,}".format(tris_atual).replace(u",", u"."),
                _texto_partes(len(ativas)),
            )
        self.lbl_resumo_malha.Text = malha_fmt
        rot_ins = u"Livre"
        for m_id, m_rot, _ in MODOS_INSERCAO_BLOCO:
            if m_id == self._modo_insercao:
                rot_ins = m_rot
                break
        self.lbl_footer_status.Text = u"Pronto para criar '{}' em {} ({}).".format(nome_fam_txt + u".rfa", cat_rot, rot_ins)

        self._sincronizar_viewports(resetar_cam=resetar_cam)

    def _on_dir(self, s, e):
        if FolderBrowserDialog is None:
            return
        dlg = FolderBrowserDialog()
        if os.path.isdir(self._pasta_catalogo):
            dlg.SelectedPath = self._pasta_catalogo
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            self._definir_pasta_catalogo(dlg.SelectedPath)
            self._atualizar_previa(recalcular_geom=False)

    def _on_ok(self, s, e):
        if not self._partes_brutas or self._transf_cache is None:
            if forms is not None:
                forms.alert(u"Selecione ou arraste um arquivo 3D antes de criar a família.", title=u"Conversor de Blocos")
            return
        visiveis = [p for p in self._transf_cache["partes"] if p.get("visivel", True) and p.get("triangulos")]
        if not visiveis:
            if forms is not None:
                forms.alert(u"Pelo menos uma parte da peça deve permanecer na família.", title=u"Conversor de Blocos")
            return

        cat_key, cat_rot = self._categoria_resolvida()
        idx_u = max(0, min(len(UNIDADES_ESCALA_FT) - 1, int(self.cb_unidade.SelectedIndex)))
        out_dir = self._pasta_catalogo or DEFAULT_OUT_DIR
        nome_fam = _sanitizar_nome_arquivo(self.tb_nome_fam.Text)

        det_idx = 0
        for i_d, (k_d, _) in enumerate(NIVEIS_DETALHE_MALHA):
            if k_d == self._detalhe_malha:
                det_idx = i_d
                break

        self.resultado = {
            "cat_idx": max(0, int(self.cb_categoria.SelectedIndex)),
            "cat_key": cat_key,
            "cat_rot": cat_rot,
            "uni_idx": idx_u,
            "det_idx": det_idx,
            "detalhe_malha": self._detalhe_malha,
            "modo_portas_2d": self._modo_portas_atual(),
            "modo_conectores": self._modo_conectores_atual(),
            "modo_insercao": self._modo_insercao,
            "vazio_corte": bool(self.ck_vazio_corte.IsChecked),
            "recuo_vazio_cm": max(0.0, _parse_float_br(self.tb_recuo_vazio.Text, 2.0)),
            "prof_vazio_cm": max(5.0, _parse_float_br(self.tb_prof_vazio.Text, 30.0)),
            "nome_fam": nome_fam,
            "tipo_produto": unicode(self.cb_tipo_produto.Text or u"").strip(),
            "fabricante": unicode(self.tb_fabricante.Text or u"").strip(),
            "modelo": unicode(self.tb_modelo.Text or u"").strip(),
            "descricao": unicode(self.tb_descricao.Text or u"").strip(),
            "escala_pct": unicode(self.tb_escala.Text or u"100"),
            "rot_x_deg": self._rot_x_deg,
            "rot_y_deg": self._rot_y_deg,
            "rot_z_deg": self._rot_z_deg,
            "arquivo_origem": self._caminho_atual,
            "dim_cm": tuple(self._transf_cache.get("dim_cm", (0.0, 0.0, 0.0))) if self._transf_cache else (0.0, 0.0, 0.0),
            "out_dir": out_dir,
            "out_rfa": os.path.join(out_dir, nome_fam + u".rfa"),
            "planta_limpa": bool(self.ck_planta_limpa.IsChecked),
            "aereo_tracejado": bool(self.ck_aereo_tracejado.IsChecked),
            "pbr_clamp": bool(self.ck_pbr_clamp.IsChecked),
            "manter_texturas": self._manter_texturas,
            "manter_origem": bool(self.ck_manter_origem.IsChecked),
            "inserir": self._carregar_no_projeto,
            "guardar_catalogo": self._guardar_catalogo,
            "partes_transf": self._transf_cache["partes"],
        }
        self.confirmado = True
        self.Close()


class _FamLoadOptsBloco(IFamilyLoadOptions if "IFamilyLoadOptions" in dir() else object):
    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True


def run_conversor_blocos(arquivo_inicial=None, prefs_override=None):
    _init_ctx()
    app = doc.Application
    prefs = _carregar_prefs()
    if isinstance(prefs_override, dict):
        prefs.update(prefs_override)
    win = ConversorBlocosWindow(app, prefs, arquivo_inicial=arquivo_inicial)
    win.ShowDialog()
    if not win.confirmado:
        return

    op = win.resultado
    _salvar_prefs({
        "cb_cat_ui": op["cat_idx"],
        "cb_uni": op["uni_idx"],
        "cb_det": op.get("det_idx", 0),
        "cb_dir": op["out_dir"],
        "cb_planta_limpa": op["planta_limpa"],
        "cb_aereo": op["aereo_tracejado"],
        "cb_pbr": op["pbr_clamp"],
        "cb_manter_tex": op.get("manter_texturas", True),
        "cb_manter_origem": op.get("manter_origem", False),
        "cb_carregar_proj": op.get("inserir", True),
        "cb_guardar_cat": op.get("guardar_catalogo", True),
        "cb_recuo_vazio": u"{:.1f}".format(op.get("recuo_vazio_cm", 2.0)).replace(u".", u","),
        "cb_prof_vazio": unicode(int(round(op.get("prof_vazio_cm", 30.0)))),
    })

    out_rfa = op["out_rfa"]
    usar_temp = not op.get("guardar_catalogo", True)
    if usar_temp:
        out_rfa = os.path.join(tempfile.gettempdir(), op["nome_fam"] + u".rfa")

    try:
        mats_sync = construir_familia_bloco_rfa(app, out_rfa, op["partes_transf"], op) or []

        if not usar_temp:
            try:
                from Snippets._biblioteca_autobim import (
                    registrar_familia_catalogo,
                    renderizar_miniatura_bloco_png,
                    salvar_thumb_png,
                )
                png_thumb = renderizar_miniatura_bloco_png(op["partes_transf"])
                thumb_p = salvar_thumb_png(out_rfa, png_thumb)
                receita_b = {
                    "arquivo_origem": op.get("arquivo_origem") or u"",
                    "cb_cat_ui": op["cat_idx"],
                    "cb_uni": op["uni_idx"],
                    "cb_det": op.get("det_idx", 0),
                    "cb_dir": op["out_dir"],
                    "cb_insercao": op.get("modo_insercao", "livre"),
                    "cb_tipo_prod": op.get("tipo_produto") or u"",
                    "cb_fabricante": op.get("fabricante") or u"",
                    "cb_modelo": op.get("modelo") or u"",
                    "cb_descricao": op.get("descricao") or u"",
                    "cb_escala": op.get("escala_pct") or u"100",
                    "cb_rot_x": op.get("rot_x_deg", 0.0),
                    "cb_rot_y": op.get("rot_y_deg", 0.0),
                    "cb_rot_z": op.get("rot_z_deg", 0.0),
                    "cb_nome_fam": op.get("nome_fam") or u"",
                    "cb_planta_limpa": op["planta_limpa"],
                    "cb_aereo": op["aereo_tracejado"],
                    "cb_pbr": op["pbr_clamp"],
                    "cb_manter_tex": op.get("manter_texturas", True),
                    "cb_manter_origem": op.get("manter_origem", False),
                }
                registrar_familia_catalogo(
                    out_rfa,
                    origem="blocos",
                    categoria=op.get("cat_rot") or u"Mobiliário",
                    tipo_produto=op.get("tipo_produto") or u"",
                    fabricante=op.get("fabricante") or u"",
                    modelo=op.get("modelo") or u"",
                    dimensoes=formatar_cotas_lpa(op.get("dim_cm")),
                    receita=receita_b,
                    thumb_path=thumb_p,
                    titulo=op.get("nome_fam") or u"",
                )
            except Exception:
                pass

        loaded_sym = None
        if op.get("inserir", True):
            with Transaction(doc, u"AutoBIM - Carregar Bloco 3D") as t:
                t.Start()
                fam_ref = clr.Reference[Family]()
                # False = bloco ja carregado e .rfa inalterado; vale a
                # familia presente apos a chamada, nao o retorno.
                from Snippets._biblioteca_autobim import (
                    carregar_e_resolver_familia,
                )
                fam = carregar_e_resolver_familia(
                    doc, out_rfa, _FamLoadOptsBloco(), fam_ref)
                if fam is not None:
                    for sid in fam.GetFamilySymbolIds():
                        sym = doc.GetElement(sid)
                        if sym is not None:
                            try:
                                if not sym.IsActive:
                                    sym.Activate()
                            except Exception:
                                pass
                            if loaded_sym is None:
                                loaded_sym = sym
                if mats_sync:
                    try:
                        mapa_mats_proj = {}
                        for mp in FilteredElementCollector(doc).OfClass(Material).ToElements():
                            mapa_mats_proj[unicode(getattr(mp, "Name", u"") or u"").strip().lower()] = mp
                        for nm_sync, rgb_sync, alpha_sync, tex_sync in mats_sync:
                            mp = mapa_mats_proj.get(unicode(nm_sync or u"").strip().lower())
                            if mp is not None:
                                _aplicar_cor_e_aparencia_material(
                                    doc, mp, nm_sync, rgb_sync, alpha=alpha_sync, textura_path=tex_sync
                                )
                    except Exception:
                        pass
                t.Commit()

        if op.get("inserir", True) and loaded_sym is not None:
            try:
                uidoc.PromptForFamilyInstancePlacement(loaded_sym)
            except Exception:
                pass
    finally:
        if usar_temp and os.path.exists(out_rfa):
            try:
                os.remove(out_rfa)
            except Exception:
                pass


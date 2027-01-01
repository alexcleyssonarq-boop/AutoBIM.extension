# -*- coding: utf-8 -*-
"""Criador Parametrico de Materiais, Paginacoes, Hachuras (.pat) e Texturas PBR - AutoBIM (Fase 1).

Motores integrados:
1. Motor Geometrico Toroidal de 17 Paginacoes (pecas poligonais periodicas + validacao de encaixe):
   Alinhado (direta, florao 2x2, aleatorio, linhas alternadas), Horizontal, Vertical,
   Paginacao Transpassada (1/2, 1/3, 2/3, 1/4, 3/4, H/V separados), Diagonal 45,
   Espinha de Peixe 45, Escama de Peixe 90, Chevron (corte 15 a 75 graus),
   Dama, Cesto com Miolo, Hexagonal em Colmeia (topo plano e topo vertice),
   Tabua Corrida, Reguas Mistas, Deck sobre Barrotes, Padrao Frances, Opus Romano e Solido.
2. Motor Algebrico Universal de Hachuras (.pat e FillGrid) via Lema de Bezout na malha periodica:
   1 linha central ou 2 linhas de junta, modelo (1:1) e desenho (1:50), exportar e importar .pat.
3. Gerador Procedural de Texturas PBR Seamless (512 a 4096 px):
   Mapa de Cor (cor solida com clamp fisico 50-240, variacao de tom, mistura de 2-6 cores ou ate 12 fotos),
   borda reta ou bisotada, Mapa de Relevo (Bump), Normal Map e Previa com Luz (45 graus e rasante 15 graus).
4. Integracao Revit API (2021-2027):
   Material + FillPatternElement + AppearanceAssetEditScope (UnifiedBitmap em escala fisica exata),
   receita JSON reeditavel em ExtensibleStorage e aplicacao direta na camada de acabamento (Piso/Parede/Forro/Telhado).
"""

import codecs
import json
import math
import os
import random
import re
import struct
import zlib

from Snippets._ui_theme import XAML_OPCAO_C

try:
    import Snippets._ui_search as uis
except Exception:
    uis = None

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
    from System import Guid, Byte, Array
    from System.Collections.Generic import List as NetList
except Exception:
    Guid = None
    Byte = None
    Array = None
    NetList = None

try:
    import System.Drawing as SD
    import System.Drawing.Drawing2D as SD2D
    import System.Drawing.Imaging as SDI
    from System.Runtime.InteropServices import Marshal
    HAS_SYSTEM_DRAWING = True
except Exception:
    SD = None
    SD2D = None
    SDI = None
    Marshal = None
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
        TextAlignment as WpfTextAlign,
        TextWrapping as WpfTextWrap,
        FontWeights as WpfFontWeights,
        Clipboard as WpfClipboard,
    )
    from System.Windows.Controls import (
        Border as WpfBorder,
        StackPanel as WpfStackPanel,
        TextBlock as WpfTextBlock,
        Image as WpfImage,
        Button as WpfButton,
        WrapPanel as WpfWrapPanel,
    )
    from System.Windows.Input import (
        Cursors as WpfCursors,
        Key as WpfKey,
        MouseButtonState as WpfMouseBtnState,
    )
    from System.IO import MemoryStream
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
    WpfTextAlign = None
    WpfTextWrap = None
    WpfFontWeights = None
    WpfClipboard = None
    WpfBorder = None
    WpfStackPanel = None
    WpfTextBlock = None
    WpfImage = None
    WpfButton = None
    WpfWrapPanel = None
    WpfCursors = None
    WpfKey = None
    WpfMouseBtnState = None
    MemoryStream = None

try:
    from Autodesk.Revit.DB import *
    from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, Entity, AccessLevel
    from Autodesk.Revit.UI import RevitCommandId, PostableCommand
except Exception:
    Schema = None
    SchemaBuilder = None
    Entity = None
    AccessLevel = None
    RevitCommandId = None
    PostableCommand = None

try:
    from Autodesk.Revit.DB.Visual import (
        AppearanceAssetEditScope,
        AssetPropertyDistance,
        AssetPropertyDouble,
        AssetPropertyString,
        AssetPropertyBoolean,
        AssetPropertyDoubleArray4d,
    )
    HAS_REVIT_VISUAL = True
except Exception:
    AppearanceAssetEditScope = None
    AssetPropertyDistance = None
    AssetPropertyDouble = None
    AssetPropertyString = None
    AssetPropertyBoolean = None
    AssetPropertyDoubleArray4d = None
    HAS_REVIT_VISUAL = False

try:
    from pyrevit import forms, script
except Exception:
    forms = None
    script = None


doc = None
uidoc = None
view = None

FT = 1.0 / 0.3048
CM = 1.0 / 30.48
MM = 1.0 / 304.8

SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_materiais_gen_settings.json")
AUTOBIM_RECIPE_GUID_STR = "8D47C2A1-5F3B-4E92-A6C1-9B02E841D735"
AUTOBIM_RECIPE_SCHEMA_NAME = "AutoBIMMaterialRecipeV1"

FAMILIAS_MATERIAL = [
    (u"Porcelanato", u"Cerâmica", 2.0),
    (u"Cerâmica", u"Cerâmica", 3.0),
    (u"Ladrilho Hidráulico", u"Cerâmica", 2.0),
    (u"Pastilha", u"Cerâmica", 2.0),
    (u"Pedra - Granito", u"Pedra", 2.0),
    (u"Pedra - Mármore", u"Pedra", 2.0),
    (u"Pedra Natural", u"Pedra", 6.0),
    (u"Cimentício / Intertravado", u"Concreto", 3.0),
    (u"Tijolo Aparente", u"Alvenaria", 8.0),
    (u"Madeira - Taco / Assoalho", u"Madeira", 0.0),
    (u"Madeira - Deck", u"Madeira", 5.0),
    (u"Vinílico / Laminado", u"Plástico", 1.0),
    (u"Pintura Acrílica", u"Pintura", 0.0),
    (u"Textura Acrílica de Parede", u"Pintura", 0.0),
    (u"Microcimento / Cimento Queimado", u"Concreto", 0.0),
]

CATALOGO_PAGINACOES = [
    # Grade e tijolo (9)
    ("alinhado", u"Alinhado (Grade)", u"Grade e tijolo"),
    ("transpassado", u"Paginação Transpassada (Amarração)", u"Grade e tijolo"),
    ("horizontal", u"Horizontal", u"Grade e tijolo"),
    ("vertical", u"Vertical", u"Grade e tijolo"),
    ("diagonal", u"Diagonal 45°", u"Grade e tijolo"),
    ("aparelho_ingles", u"Aparelho Inglês (Faces e Topos)", u"Grade e tijolo"),
    ("aparelho_flamengo", u"Aparelho Flamengo (Face + Topo)", u"Grade e tijolo"),
    ("aparelho_americano", u"Aparelho Americano (5 Faces + 1 Topo)", u"Grade e tijolo"),
    ("solido", u"Preenchimento Sólido (Pintura / Monolítico)", u"Grade e tijolo"),
    # Espinha e chevron (5)
    ("espinha_peixe", u"Espinha de Peixe (45°)", u"Espinha e chevron"),
    ("escama_peixe", u"Escama de Peixe (90°)", u"Espinha e chevron"),
    ("chevron", u"Chevron (Espinha Húngara)", u"Espinha e chevron"),
    ("espinha_dupla", u"Espinha Dupla (2 peças por degrau)", u"Espinha e chevron"),
    ("espinha_tripla", u"Espinha Tripla (3 peças por degrau)", u"Espinha e chevron"),
    # Cesto e modular (7)
    ("dama", u"Dama (Cesto)", u"Cesto e modular"),
    ("cesto_miolo", u"Cesto com Miolo", u"Cesto e modular"),
    ("padrao_frances", u"Padrão Francês (Versailles)", u"Cesto e modular"),
    ("opus_romano", u"Opus Romano Modular", u"Cesto e modular"),
    ("ashlar", u"Ashlar Modular", u"Cesto e modular"),
    ("amarelinha", u"Amarelinha (Quadrado Grande + Pequeno)", u"Cesto e modular"),
    ("cata_vento", u"Cata-vento (Pinwheel)", u"Cesto e modular"),
    # Réguas e madeiras (4)
    ("tabua_corrida", u"Tábua Corrida (Fiadas Sorteadas)", u"Réguas e madeiras"),
    ("reguas", u"Réguas de Larguras Mistas", u"Réguas e madeiras"),
    ("deck", u"Deck sobre Barrotes", u"Réguas e madeiras"),
    ("paralelepipedo", u"Paralelepípedo (Fiadas Variadas)", u"Réguas e madeiras"),
    # Geométricos e mosaicos (6)
    ("hexagonal", u"Hexagonal em Colmeia", u"Geométricos"),
    ("losango", u"Losango (2 Diagonais)", u"Geométricos"),
    ("cubo_3d", u"Cubo 3D (3 Losangos 60°)", u"Geométricos"),
    ("triangulo", u"Triângulo (Cima / Baixo)", u"Geométricos"),
    ("octogono_tozinho", u"Octógono com Tozinho", u"Geométricos"),
    ("intertravado_16", u"Intertravado 16 Faces", u"Geométricos"),
    # Pedras (3)
    ("irregular", u"Pedra Irregular (Opus Incertum)", u"Pedras"),
    ("pedra_retangulos", u"Pedra em Retângulos (com Cortes Diagonais)", u"Pedras"),
    ("cacos", u"Cacos (Pedra Quebrada por Retas)", u"Pedras"),
]

MODOS_REPETICAO_ALINHADO = [
    ("direta", u"Direta (mesma orientação)"),
    ("florao", u"Florão 2×2 (rosácea)"),
    ("aleatorio", u"Aleatório 3×3 (giro sorteado)"),
    ("linhas_alternadas", u"Linhas Alternadas (0° / 180°)"),
]

FRACOES_TRANSPASSE = [
    ("1/2", u"1/2 (Meia vez - 50%)", 1, 2),
    ("1/3", u"1/3 (Um terço - 33%)", 1, 3),
    ("2/3", u"2/3 (Dois terços - 67%)", 2, 3),
    ("1/4", u"1/4 (Um quarto - 25%)", 1, 4),
    ("3/4", u"3/4 (Três quartos - 75%)", 3, 4),
]

REGRAS_MISTURA_CORES = [
    ("percentual", u"Por percentual (embaralhado)"),
    ("sorteio_vizinha", u"Sorteio sem repetir vizinha"),
    ("xadrez", u"Xadrez (alternado)"),
    ("listras", u"Listras (uma cor por fiada)"),
    ("listelo", u"Listelo (faixa a cada N fiadas)"),
]

BORDAS_PECA = [
    ("reta", u"Reta (esquadro)"),
    ("bisotada", u"Bisotada (chanfro ~3 mm)"),
    ("quebrada", u"Quebrada (lascas ~3 mm na beirada)"),
    ("natural", u"Natural (ondulada e gasta / rústica)"),
]

EFEITOS_TEXTURA_PAREDE = [
    ("liso", u"Liso (grão sutil de rolo de pintura)", 100.0),
    ("cimento_queimado", u"Cimento Queimado (manchas e arcos de desempenadeira)", 150.0),
    ("grafiato", u"Grafiato (sulcos longos arrastados sobre grão grosso)", 50.0),
    ("marmorizado", u"Marmorizado (veios finos sobre fundo nublado)", 120.0),
    ("espatulado", u"Espatulado (placas largas com marcas de espátula)", 120.0),
    ("ranhura", u"Ranhura (sulcos verticais regulares contínuos)", 50.0),
    ("riscado", u"Riscado (riscos verticais finos e irregulares)", 50.0),
    ("linho", u"Linho (trama de fios cruzados)", 50.0),
    ("chapiscado", u"Chapiscado (salpicos densos de argamassa)", 100.0),
    ("bico_de_jaca", u"Bico de Jaca (bolhas densas arredondadas)", 100.0),
]

PALETA_CIMENTO_MONOLITICO = [
    (u"Personalizada", None),
    (u"Everest", u"#DDDAD3"),
    (u"Pearl", u"#E5E1D8"),
    (u"Moon", u"#D2CFC8"),
    (u"Sand", u"#CFC5B4"),
    (u"Sahara", u"#C4B69E"),
    (u"Kalahari", u"#B8A992"),
    (u"Savana", u"#AE9E84"),
    (u"Ash", u"#B6B5B0"),
    (u"Silver", u"#A7A8A5"),
    (u"Concrete", u"#989996"),
    (u"Titanium", u"#898B88"),
    (u"Arcturus", u"#7C7E7C"),
    (u"Urban", u"#6F716F"),
    (u"Steel", u"#636665"),
    (u"Slate", u"#585B5B"),
    (u"Graphite", u"#4C4F50"),
    (u"Charcoal", u"#414445"),
    (u"Terracotta", u"#AD7E66"),
    (u"Olive", u"#8C8E7A"),
    (u"Fendi", u"#A69E92"),
]


def _pasta_padrao_texturas():
    docs = os.path.expanduser("~")
    for cand in (os.path.join(docs, "Documents"), os.path.join(docs, "Documentos"), docs):
        if os.path.isdir(cand):
            return os.path.join(cand, "AutoBIM", "Texturas")
    return os.path.join(docs, "AutoBIM_Texturas")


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


def _slug_arquivo(texto):
    s = unicode(texto or u"material").strip()
    s = re.sub(r"[^\w\s\-]", "", s, flags=re.UNICODE)
    s = re.sub(r"[\s]+", "_", s).strip("_")
    return s or u"AutoBIM_Material"


def _gcd_int(a, b):
    a = abs(int(a))
    b = abs(int(b))
    while b:
        a, b = b, a % b
    return a if a > 0 else 1


def _egcd_int(a, b):
    """Algoritmo de Euclides estendido: retorna (g, x, y) tal que a*x + b*y = g."""
    if b == 0:
        return (a, 1, 0)
    g, x1, y1 = _egcd_int(b, a % b)
    return (g, y1, x1 - (a // b) * y1)


def _semente_deterministica(texto_chave, semente_usuario=None):
    if semente_usuario is not None and unicode(semente_usuario).strip() != u"":
        try:
            return abs(int(semente_usuario)) % 2147483647
        except Exception:
            pass
    raw = unicode(texto_chave or u"AutoBIM").encode("utf-8")
    return int(zlib.crc32(raw) & 0x7FFFFFFF) or 42


# ==============================================================================
# 1. CORES FISICAS PBR, VARIACAO DE TOM E MISTURA DE CORES
# ==============================================================================

def parse_hex_cor(texto, fallback=(200, 196, 188)):
    if isinstance(texto, (tuple, list)) and len(texto) >= 3:
        return (
            max(0, min(255, int(texto[0]))),
            max(0, min(255, int(texto[1]))),
            max(0, min(255, int(texto[2]))),
        )
    s = unicode(texto or u"").strip()
    if s.startswith(u"#"):
        s = s[1:]
    if len(s) == 3:
        s = u"".join([c * 2 for c in s])
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except Exception:
            pass
    partes = re.findall(r"\d+", s)
    if len(partes) >= 3:
        return (
            max(0, min(255, int(partes[0]))),
            max(0, min(255, int(partes[1]))),
            max(0, min(255, int(partes[2]))),
        )
    return tuple(fallback)


def rgb_para_hex(rgb):
    r, g, b = parse_hex_cor(rgb)
    return u"#{:02X}{:02X}{:02X}".format(r, g, b)


def clamp_cor_pbr(rgb, ativar=True, min_canal=50, max_canal=240):
    """Limita canais RGB entre 50 e 240 para evitar preto absoluto ou estouro branco em renderizadores."""
    r, g, b = parse_hex_cor(rgb)
    if not ativar:
        return (r, g, b), False
    rc = max(min_canal, min(max_canal, r))
    gc = max(min_canal, min(max_canal, g))
    bc = max(min_canal, min(max_canal, b))
    alterou = (rc != r) or (gc != g) or (bc != b)
    return (rc, gc, bc), alterou


def aplicar_variacao_tom(rgb, variacao_pct, rng):
    """Aplica variacao sutil de luminosidade (+/- variacao_pct %) em uma peca individual."""
    vp = max(0.0, min(30.0, float(variacao_pct or 0.0)))
    if vp <= 1e-6:
        return rgb
    fator = 1.0 + rng.uniform(-vp / 100.0, vp / 100.0)
    r = max(35, min(245, int(round(rgb[0] * fator))))
    g = max(35, min(245, int(round(rgb[1] * fator))))
    b = max(35, min(245, int(round(rgb[2] * fator))))
    return (r, g, b)


CORES_INICIAIS_PINCEL = [u"#A63D2A", u"#C9A227", u"#225C75", u"#333333"]
MAX_CORES_PINCEL = 8
BLOCO_PINTURA_MIN = 1
BLOCO_PINTURA_MAX = 6
BLOCO_PINTURA_PADRAO = 3
MAX_PECAS_PINTURA = 2000

OPCOES_VARIACAO_TOM = [
    (0.0, u"Nenhuma"),
    (2.0, u"Sutil (2%)"),
    (4.0, u"Leve (4%)"),
    (7.0, u"Média (7%)"),
    (12.0, u"Forte (12%)"),
]


def distribuir_cores_mistura(
    pecas,
    cores_hex_lista,
    regra="percentual",
    percentuais=None,
    listelo_passo=5,
    variacao_tom_pct=0.0,
    clamp_pbr=True,
    semente=42,
    pintura_pecas=None,
):
    """Atribui uma cor RGB final a cada peca da celula conforme a regra de mistura, pintura a mao e variacao de tom."""
    if not pecas:
        return []
    cores_base = []
    for ch in (cores_hex_lista or [u"#C8C4BC"])[:6]:
        c_rgb, _ = clamp_cor_pbr(parse_hex_cor(ch), ativar=clamp_pbr)
        cores_base.append(c_rgb)
    if not cores_base:
        cores_base = [(200, 196, 188)]

    n_pecas = len(pecas)
    n_cores = len(cores_base)
    rng = random.Random(int(semente))

    def _aplicar_pintura_se_houver(lista_rgb):
        if not pintura_pecas:
            return lista_rgb
        saida_p = list(lista_rgb)
        for idx_p, p in enumerate(pecas):
            pk = p.get("pintura_key")
            if pk and pk in pintura_pecas:
                c_pint, _ = clamp_cor_pbr(parse_hex_cor(pintura_pecas[pk]), ativar=clamp_pbr)
                saida_p[idx_p] = aplicar_variacao_tom(c_pint, variacao_tom_pct, rng)
        return saida_p

    if n_cores == 1:
        out_1 = []
        for idx_i in range(n_pecas):
            cor_b = cores_base[0]
            if pecas[idx_i].get("face_cubo") is not None:
                fc = int(pecas[idx_i]["face_cubo"]) % 3
                fator_cb = (1.07, 1.00, 0.91)[fc]
                cor_b = (
                    int(round(cor_b[0] * fator_cb)),
                    int(round(cor_b[1] * fator_cb)),
                    int(round(cor_b[2] * fator_cb)),
                )
                cor_b, _ = clamp_cor_pbr(cor_b, ativar=clamp_pbr)
            out_1.append(aplicar_variacao_tom(cor_b, variacao_tom_pct, rng))
        return _aplicar_pintura_se_houver(out_1)

    pesos = list(percentuais or [])
    while len(pesos) < n_cores:
        pesos.append(100.0 / float(n_cores))
    pesos = [max(0.0, float(x)) for x in pesos[:n_cores]]
    soma_p = sum(pesos)
    if soma_p <= 1e-6:
        pesos = [1.0 for _ in range(n_cores)]
        soma_p = float(n_cores)

    indices_cor = [0] * n_pecas

    if regra == "xadrez":
        for idx, p in enumerate(pecas):
            r_i = int(p.get("row", idx))
            c_i = int(p.get("col", 0))
            indices_cor[idx] = (r_i + c_i) % n_cores
    elif regra == "listras":
        for idx, p in enumerate(pecas):
            r_i = int(p.get("row", idx))
            indices_cor[idx] = r_i % n_cores
    elif regra == "listelo":
        passo = max(2, min(12, int(listelo_passo or 5)))
        for idx, p in enumerate(pecas):
            r_i = int(p.get("row", idx))
            if (r_i % passo) == (passo - 1):
                indices_cor[idx] = 1 % n_cores
            else:
                indices_cor[idx] = 0
    else:
        # Pool proporcional exato
        pool = []
        for ic, w_c in enumerate(pesos):
            qtd = int(round((w_c / soma_p) * n_pecas))
            pool.extend([ic] * max(0, qtd))
        while len(pool) < n_pecas:
            pool.append(len(pool) % n_cores)
        pool = pool[:n_pecas]
        rng.shuffle(pool)

        if regra == "sorteio_vizinha" and n_cores >= 2:
            # Evita pecas adjacentes com a mesma cor usando distancia entre centroides na celula periodica
            atribuidos = []
            restantes = list(pool)
            for idx, p in enumerate(pecas):
                r_i = int(p.get("row", idx))
                c_i = int(p.get("col", 0))
                proibidas = set()
                for j_prev in range(idx):
                    p_ant = pecas[j_prev]
                    dr = abs(int(p_ant.get("row", j_prev)) - r_i)
                    dc = abs(int(p_ant.get("col", 0)) - c_i)
                    if (dr == 0 and dc == 1) or (dr == 1 and dc == 0):
                        proibidas.add(atribuidos[j_prev])
                escolhido = None
                for k_pos, cand_c in enumerate(restantes):
                    if cand_c not in proibidas:
                        escolhido = restantes.pop(k_pos)
                        break
                if escolhido is None:
                    escolhido = restantes.pop(0)
                atribuidos.append(escolhido)
            indices_cor = atribuidos
        else:
            indices_cor = pool

    resultado = []
    for idx_i, ic in enumerate(indices_cor):
        cor_b = cores_base[ic % n_cores]
        # No Cubo 3D com 1 unica cor, aplica sombreamento isometrico natural (+7% topo, 0% esq, -8% dir)
        if n_cores == 1 and idx_i < n_pecas and pecas[idx_i].get("face_cubo") is not None:
            fc = int(pecas[idx_i]["face_cubo"]) % 3
            fator_cb = (1.07, 1.00, 0.91)[fc]
            cor_b = (
                max(50, min(240, int(round(cor_b[0] * fator_cb)))),
                max(50, min(240, int(round(cor_b[1] * fator_cb)))),
                max(50, min(240, int(round(cor_b[2] * fator_cb)))),
            )
        resultado.append(aplicar_variacao_tom(cor_b, variacao_tom_pct, rng))
    return _aplicar_pintura_se_houver(resultado)


def expandir_celula_bloco_pintura(celula_base, bloco=BLOCO_PINTURA_PADRAO):
    """Expande uma celula base periodica em supercelula N x N (1..6) para o modo Pintar a mao."""
    if not celula_base:
        return celula_base
    b = max(BLOCO_PINTURA_MIN, min(BLOCO_PINTURA_MAX, int(bloco or BLOCO_PINTURA_PADRAO)))
    pecas_orig = celula_base.get("pecas") or []
    if celula_base.get("sem_hachura") or not pecas_orig:
        copia = dict(celula_base)
        copia["bloco_pintura"] = 1
        return copia

    n_base = len(pecas_orig)
    while b > 1 and (n_base * b * b) > MAX_PECAS_PINTURA:
        b -= 1

    cw = float(celula_base["cell_w_mm"])
    ch = float(celula_base["cell_h_mm"])
    novas_pecas = []
    for by in range(b):
        oy = by * ch
        for bx in range(b):
            ox = bx * cw
            for idx_p, p in enumerate(pecas_orig):
                np = dict(p)
                np["pts_mm"] = [(float(x_m) + ox, float(y_m) + oy) for x_m, y_m in p["pts_mm"]]
                np["pintura_key"] = u"{},{},{}".format(bx, by, idx_p)
                np["bloco_x"] = bx
                np["bloco_y"] = by
                np["peca_idx_base"] = idx_p
                novas_pecas.append(np)

    novas_j1 = []
    for by in range(b):
        oy = by * ch
        for bx in range(b):
            ox = bx * cw
            for pt_a, pt_b in (celula_base.get("juntas_1linha") or []):
                novas_j1.append(((pt_a[0] + ox, pt_a[1] + oy), (pt_b[0] + ox, pt_b[1] + oy)))

    novas_j2 = []
    if celula_base.get("juntas_2linhas") == celula_base.get("juntas_1linha"):
        novas_j2 = novas_j1
    else:
        for by in range(b):
            oy = by * ch
            for bx in range(b):
                ox = bx * cw
                for pt_a, pt_b in (celula_base.get("juntas_2linhas") or []):
                    novas_j2.append(((pt_a[0] + ox, pt_a[1] + oy), (pt_b[0] + ox, pt_b[1] + oy)))

    out = dict(celula_base)
    out["cell_w_mm"] = cw * b
    out["cell_h_mm"] = ch * b
    out["cell_base_w_mm"] = cw
    out["cell_base_h_mm"] = ch
    out["bloco_pintura"] = b
    out["pecas"] = novas_pecas
    out["juntas_1linha"] = novas_j1
    out["juntas_2linhas"] = novas_j2
    return out


def filtrar_pintura_ativa(pintura_pecas, bloco, qtd_pecas_base):
    """Normaliza chaves ('bx,by,idx_p' -> '#RRGGBB') mantendo apenas pecas dentro do bloco atual."""
    if not isinstance(pintura_pecas, dict) or int(qtd_pecas_base or 0) <= 0:
        return {}
    b = max(BLOCO_PINTURA_MIN, min(BLOCO_PINTURA_MAX, int(bloco or BLOCO_PINTURA_PADRAO)))
    q_base = int(qtd_pecas_base)
    limpo = {}
    for chave_raw, cor_raw in pintura_pecas.items():
        partes = unicode(chave_raw or u"").split(u",")
        if len(partes) != 3:
            continue
        try:
            bx = int(partes[0])
            by = int(partes[1])
            idx_p = int(partes[2])
        except Exception:
            continue
        if 0 <= bx < b and 0 <= by < b and 0 <= idx_p < q_base:
            limpo[u"{},{},{}".format(bx, by, idx_p)] = rgb_para_hex(parse_hex_cor(cor_raw))
    return limpo


def calcular_enquadramento_previa(celula, repetir_2x2=True, tamanho_quadro_px=380):
    """Calcula a janela fisica (alvo_mm) e a escala em pixels usada tanto pelo desenho quanto pelo mouse."""
    cw = max(1.0, float(celula["cell_w_mm"]))
    ch = max(1.0, float(celula["cell_h_mm"]))
    maior_dim = max(cw, ch)
    if celula.get("bloco_pintura", 1) > 1 or not repetir_2x2:
        alvo_mm = maior_dim
    else:
        alvo_mm = maior_dim * (1.25 if maior_dim >= 480.0 else 2.0)
    ow = oh = int(tamanho_quadro_px)
    esc = float(ow) / alvo_mm
    rep_x = max(1, int(math.ceil(alvo_mm / cw)))
    rep_y = max(1, int(math.ceil(alvo_mm / ch)))
    return {
        "ow": ow,
        "oh": oh,
        "alvo_mm": alvo_mm,
        "esc": esc,
        "rep_x": rep_x,
        "rep_y": rep_y,
        "cell_w_mm": cw,
        "cell_h_mm": ch,
    }


def identificar_peca_pintura_em_mm(celula_pintura, x_mm, y_mm, tol_junta_mm=2.0):
    """Dado um ponto em mm na previa, identifica a pintura_key da peca no toro periodico."""
    if not celula_pintura or celula_pintura.get("sem_hachura"):
        return None
    pecas = celula_pintura.get("pecas") or []
    if not pecas:
        return None
    sw = max(1e-3, float(celula_pintura["cell_w_mm"]))
    sh = max(1e-3, float(celula_pintura["cell_h_mm"]))
    qx = float(x_mm) % sw
    qy = float(y_mm) % sh

    melhor_pk = None
    melhor_dist = float(tol_junta_mm)
    for idx_p, p in enumerate(pecas):
        pts = p.get("pts_mm") or []
        if len(pts) < 3:
            continue
        p_min_x = min(pt[0] for pt in pts)
        p_max_x = max(pt[0] for pt in pts)
        p_min_y = min(pt[1] for pt in pts)
        p_max_y = max(pt[1] for pt in pts)
        kx0 = int(math.floor((qx - p_max_x) / sw)) - 1
        kx1 = int(math.ceil((qx - p_min_x) / sw)) + 1
        ky0 = int(math.floor((qy - p_max_y) / sh)) - 1
        ky1 = int(math.ceil((qy - p_min_y) / sh)) + 1
        pk = p.get("pintura_key") or u"0,0,{}".format(idx_p)
        for kx in range(kx0, kx1 + 1):
            tx = qx - kx * sw
            if tx < p_min_x - tol_junta_mm or tx > p_max_x + tol_junta_mm:
                continue
            for ky in range(ky0, ky1 + 1):
                ty = qy - ky * sh
                if ty < p_min_y - tol_junta_mm or ty > p_max_y + tol_junta_mm:
                    continue
                dentro, d_borda = _ponto_dentro_poligono_e_dist_borda(tx, ty, pts)
                if dentro:
                    return pk
                if d_borda <= melhor_dist:
                    melhor_dist = d_borda
                    melhor_pk = pk
    return melhor_pk


def aplicar_pincelada_em_mapa(pintura_pecas, pintura_key, cor_pincel_hex, modo_traco=None):
    """Pinta ou apaga uma peca no mapa de pintura.
    Se modo_traco for None (clique inicial) e a peca ja tiver a mesma cor do pincel, apaga-a.
    Retorna (novo_mapa, acao_usada, mudou).
    """
    if not pintura_key:
        return dict(pintura_pecas or {}), (modo_traco or "pintar"), False
    novo = dict(pintura_pecas or {})
    cor_norm = rgb_para_hex(parse_hex_cor(cor_pincel_hex))
    cor_atual = novo.get(pintura_key)
    acao = modo_traco
    if acao is None:
        acao = "apagar" if (cor_atual is not None and cor_atual.upper() == cor_norm.upper()) else "pintar"

    if acao == "apagar":
        if pintura_key in novo:
            del novo[pintura_key]
            return novo, acao, True
        return novo, acao, False

    if cor_atual is not None and cor_atual.upper() == cor_norm.upper():
        return novo, acao, False
    novo[pintura_key] = cor_norm
    return novo, acao, True


# ==============================================================================
# 2. MOTOR GEOMETRICO TOROIDAL DE PAGINACOES (PECAS + SEGMENTOS DE JUNTA)
# ==============================================================================

def _retangulo_pts(x0, y0, w, h):
    return [
        (float(x0), float(y0)),
        (float(x0 + w), float(y0)),
        (float(x0 + w), float(y0 + h)),
        (float(x0), float(y0 + h)),
    ]


def _rotacionar_pt(x, y, rad):
    c = math.cos(rad)
    s = math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def _rotacionar_celula_90(celula, vezes_90):
    """Gira uma celula periodica inteira em multiplos de 90 graus mantendo periodicidade positiva [0, W) x [0, H)."""
    k = int(vezes_90) % 4
    if k == 0:
        return celula
    w = float(celula["cell_w_mm"])
    h = float(celula["cell_h_mm"])

    def _map_pt(pt):
        x, y = float(pt[0]), float(pt[1])
        if k == 1:
            return (h - y, x)
        elif k == 2:
            return (w - x, h - y)
        return (y, w - x)

    novo_w = h if (k % 2 == 1) else w
    novo_h = w if (k % 2 == 1) else h

    novas_pecas = []
    for p in celula["pecas"]:
        np = dict(p)
        np["pts_mm"] = [_map_pt(pt) for pt in p["pts_mm"]]
        np["rot_deg"] = (float(p.get("rot_deg", 0.0)) + 90.0 * k) % 360.0
        novas_pecas.append(np)

    novas_juntas_1 = [(_map_pt(a), _map_pt(b)) for a, b in celula.get("juntas_1linha", [])]
    novas_juntas_2 = [(_map_pt(a), _map_pt(b)) for a, b in celula.get("juntas_2linhas", [])]

    out = dict(celula)
    out["cell_w_mm"] = novo_w
    out["cell_h_mm"] = novo_h
    out["pecas"] = novas_pecas
    out["juntas_1linha"] = novas_juntas_1
    out["juntas_2linhas"] = novas_juntas_2
    return out


def _arestas_pecas(pecas):
    segs = []
    for p in pecas:
        pts = p["pts_mm"]
        n = len(pts)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-4:
                segs.append((a, b))
    return segs


def _encolher_poligono_simples(pts_mm, recuo_mm):
    """Recua cada aresta de um poligono simples (convexo ou concavo suave) para dentro em recuo_mm."""
    d_in = float(recuo_mm or 0.0)
    n = len(pts_mm)
    if d_in <= 1e-5 or n < 3:
        return [(float(p[0]), float(p[1])) for p in pts_mm]

    xs = [float(p[0]) for p in pts_mm]
    ys = [float(p[1]) for p in pts_mm]
    min_dim = min(max(xs) - min(xs), max(ys) - min(ys))
    d = min(d_in, 0.22 * max(1.0, min_dim))

    area2 = 0.0
    for i in range(n):
        x0, y0 = xs[i], ys[i]
        x1, y1 = xs[(i + 1) % n], ys[(i + 1) % n]
        area2 += (x0 * y1 - x1 * y0)
    sinal_ccw = 1.0 if area2 >= 0.0 else -1.0

    normais = []
    for i in range(n):
        dx = xs[(i + 1) % n] - xs[i]
        dy = ys[(i + 1) % n] - ys[i]
        comp = math.hypot(dx, dy)
        if comp <= 1e-8:
            normais.append((0.0, 0.0))
        else:
            normais.append((-sinal_ccw * dy / comp, sinal_ccw * dx / comp))

    out = []
    for i in range(n):
        n_ant = normais[(i - 1) % n]
        n_atu = normais[i]
        denom = max(0.28, 1.0 + n_ant[0] * n_atu[0] + n_ant[1] * n_atu[1])
        mx = d * (n_ant[0] + n_atu[0]) / denom
        my = d * (n_ant[1] + n_atu[1]) / denom
        out.append((xs[i] + mx, ys[i] + my))
    return out


def _cortar_poligono_semiplano(poly, nx, ny, c_lim, lado_positivo=True):
    """Recorta um poligono convexo pelo semiplano nx*x + ny*y >= c_lim (ou <= c_lim)."""
    if not poly:
        return []
    sinal = 1.0 if lado_positivo else -1.0
    out = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        da = sinal * (nx * ax + ny * ay - c_lim)
        db = sinal * (nx * bx + ny * by - c_lim)
        if da >= -1e-7:
            out.append((ax, ay))
        if (da > 1e-7 and db < -1e-7) or (da < -1e-7 and db > 1e-7):
            t = da / (da - db)
            out.append((ax + t * (bx - ax), ay + t * (by - ay)))
    limpo = []
    for pt in out:
        if not limpo or math.hypot(pt[0] - limpo[-1][0], pt[1] - limpo[-1][1]) > 1e-4:
            limpo.append(pt)
    if len(limpo) >= 2 and math.hypot(limpo[0][0] - limpo[-1][0], limpo[0][1] - limpo[-1][1]) <= 1e-4:
        limpo.pop()
    return limpo if len(limpo) >= 3 else []


def _empacotar_modulos_sem_cruz(n_grid, rng, favorecer_grandes=True):
    """Empacota o toro [0..n_grid) x [0..n_grid) com retangulos de ate 3x2 sem cruzes de 4 cantos."""
    kit_padrao_6 = [
        (0, 0, 3, 2), (3, 0, 1, 1), (4, 0, 2, 2), (3, 1, 1, 2),
        (0, 2, 2, 2), (2, 2, 1, 1), (4, 2, 2, 1), (2, 3, 2, 3),
        (4, 3, 1, 1), (5, 3, 1, 2), (0, 4, 2, 2), (4, 4, 1, 2), (5, 5, 1, 1),
    ]
    if n_grid != 6:
        n_grid = 6
    if favorecer_grandes:
        tamanhos_base = [(3, 2), (2, 3), (2, 2), (3, 1), (1, 3), (2, 1), (1, 2), (1, 1)]
    else:
        tamanhos_base = [(3, 2), (2, 3), (2, 2), (2, 1), (1, 2), (1, 1)]

    for _tent in range(25):
        ocup = {}
        pecas_mod = []
        cantos_contagem = {}
        falhou = False

        for gy in range(n_grid):
            for gx in range(n_grid):
                if (gx, gy) in ocup:
                    continue
                opcoes = list(tamanhos_base)
                # Embaralha mantendo preferencia pelas maiores no topo
                if favorecer_grandes:
                    grandes = opcoes[:5]
                    pequenas = opcoes[5:]
                    rng.shuffle(grandes)
                    rng.shuffle(pequenas)
                    opcoes = grandes + pequenas
                else:
                    rng.shuffle(opcoes)

                escolhido = None
                for mw, mh in opcoes:
                    if gx + mw > n_grid or gy + mh > n_grid:
                        continue
                    livre = True
                    for dx in range(mw):
                        for dy in range(mh):
                            if (gx + dx, gy + dy) in ocup:
                                livre = False
                                break
                        if not livre:
                            break
                    if not livre:
                        continue
                    # Checa se algum dos 4 cantos no toro atingiria 4 pecas (cruz de 4 cantos)
                    novos_cantos = [
                        (gx % n_grid, gy % n_grid),
                        ((gx + mw) % n_grid, gy % n_grid),
                        ((gx + mw) % n_grid, (gy + mh) % n_grid),
                        (gx % n_grid, (gy + mh) % n_grid),
                    ]
                    gera_cruz = any(cantos_contagem.get(ct, 0) >= 3 for ct in set(novos_cantos))
                    if gera_cruz and (mw > 1 or mh > 1):
                        continue
                    escolhido = (mw, mh)
                    break

                if escolhido is None:
                    falhou = True
                    break
                mw, mh = escolhido
                for dx in range(mw):
                    for dy in range(mh):
                        ocup[(gx + dx, gy + dy)] = True
                for ct in set([
                    (gx % n_grid, gy % n_grid),
                    ((gx + mw) % n_grid, gy % n_grid),
                    ((gx + mw) % n_grid, (gy + mh) % n_grid),
                    (gx % n_grid, (gy + mh) % n_grid),
                ]):
                    cantos_contagem[ct] = cantos_contagem.get(ct, 0) + 1
                pecas_mod.append((gx, gy, mw, mh))
            if falhou:
                break
        if not falhou and len(ocup) == n_grid * n_grid:
            if all(v < 4 for v in cantos_contagem.values()):
                return pecas_mod

    shift_x = rng.randint(0, 5)
    shift_y = rng.randint(0, 5)
    espelhar = (rng.randint(0, 1) == 1)
    out_fb = list(kit_padrao_6)
    if espelhar:
        out_fb = [(6 - mx - mw, my, mw, mh) for (mx, my, mw, mh) in out_fb]
    return out_fb


def _poligono_paver_16(x0, y0, sx, sy):
    """Constroi o contorno exato de 16 faces (6 + 2 + 6 + 2 = 16 arestas) de um bloco intertravado
    cujo perfil superior/inferior tem periodo 0.5*sx (encaixe 100% exato em amarracao de meia vez 1/2).
    """
    dy = 0.085 * sy
    dx = 0.065 * sx
    return [
        # Base inferior (6 segmentos da esquerda p/ direita, periodo 0.5*sx)
        (x0 + 0.00 * sx, y0),
        (x0 + 0.10 * sx, y0 + dy),
        (x0 + 0.40 * sx, y0 + dy),
        (x0 + 0.50 * sx, y0),
        (x0 + 0.60 * sx, y0 + dy),
        (x0 + 0.90 * sx, y0 + dy),
        # Topo direito em '>' (2 segmentos)
        (x0 + 1.00 * sx, y0),
        (x0 + 1.00 * sx + dx, y0 + 0.50 * sy),
        # Lado superior (6 segmentos da direita p/ esquerda, encaixa com a base deslocada de 0.5*sx)
        (x0 + 1.00 * sx, y0 + sy),
        (x0 + 0.90 * sx, y0 + sy + dy),
        (x0 + 0.60 * sx, y0 + sy + dy),
        (x0 + 0.50 * sx, y0 + sy),
        (x0 + 0.40 * sx, y0 + sy + dy),
        (x0 + 0.10 * sx, y0 + sy + dy),
        # Topo esquerdo em '>' (2 segmentos)
        (x0 + 0.00 * sx, y0 + sy),
        (x0 + dx, y0 + 0.50 * sy),
    ]


def _rotacao_repeticao_alinhado(modo_rep, r_idx, c_idx, rng):
    if modo_rep == "florao":
        # Bloco 2x2 formando rosacea classica de ladrilho hidraulico (somente giros reais de obra: 0, 90, 180, 270)
        mapa_2x2 = {(0, 0): 0.0, (0, 1): 270.0, (1, 1): 180.0, (1, 0): 90.0}
        return mapa_2x2[(r_idx % 2, c_idx % 2)]
    elif modo_rep == "linhas_alternadas":
        return 180.0 if (r_idx % 2 == 1) else 0.0
    elif modo_rep == "aleatorio":
        return float(rng.choice([0.0, 90.0, 180.0, 270.0]))
    return 0.0


def construir_paginacao(
    padrao="alinhado",
    largura_mm=600.0,
    altura_mm=600.0,
    junta_h_mm=3.0,
    junta_v_mm=None,
    fracao_transpasse="1/2",
    modo_repeticao="direta",
    repeticao_alinhado=None,
    fracao_h=None,
    fracao_v=None,
    qtd_fotos=1,
    angulo_chevron_deg=45.0,
    giro_90_passos=0,
    orientacao_hex="topo_plano",
    comp_min_mm=None,
    transpasse_min_mm=None,
    modo_nao_fecha="peca_ajustada",
    semente=42,
):
    """Constroi a celula periodica completa [0, W_cell) x [0, H_cell) em milimetros:
    Retorna dict com:
      - valido (bool), encaixa_hachura (bool), aviso_encaixe (unicode), opcoes_encaixe (list)
      - cell_w_mm, cell_h_mm
      - pecas: list of {pts_mm, row, col, rot_deg, foto_idx}
      - juntas_1linha: list of ((x0, y0), (x1, y1)) (eixo central das juntas)
      - juntas_2linhas: list of ((x0, y0), (x1, y1)) (bordas das pecas quando junta > 0)
      - sem_hachura (bool)
    """
    w_in = max(10.0, float(largura_mm))
    h_in = max(10.0, float(altura_mm))
    gh = max(0.0, float(junta_h_mm))
    gv = gh if junta_v_mm is None else max(0.0, float(junta_v_mm))
    rng = random.Random(int(semente))
    n_fotos = max(1, int(qtd_fotos or 1))
    if repeticao_alinhado is not None:
        modo_repeticao = repeticao_alinhado
    if fracao_h is not None:
        fracao_transpasse = fracao_h

    pecas = []
    juntas_1 = []
    aviso = u""
    encaixa = True
    sem_hachura = False

    if padrao == "solido":
        cw = w_in
        ch = h_in
        pecas.append({
            "pts_mm": _retangulo_pts(0.0, 0.0, cw, ch),
            "row": 0,
            "col": 0,
            "rot_deg": 0.0,
            "foto_idx": 0,
        })
        return {
            "padrao": padrao,
            "valido": True,
            "encaixa_hachura": True,
            "aviso_encaixe": u"",
            "cell_w_mm": cw,
            "cell_h_mm": ch,
            "pecas": pecas,
            "juntas_1linha": [],
            "juntas_2linhas": [],
            "sem_hachura": True,
        }

    if padrao in ("alinhado", "horizontal", "vertical"):
        pw, ph = w_in, h_in
        if padrao == "horizontal" and pw < ph:
            pw, ph = ph, pw
        elif padrao == "vertical" and pw > ph:
            pw, ph = ph, pw

        sx = pw + gv
        sy = ph + gh
        if modo_repeticao == "florao":
            nx, ny = (4, 4) if n_fotos > 1 else (2, 2)
        elif modo_repeticao == "linhas_alternadas":
            nx, ny = (4, 4) if n_fotos > 1 else (1, 2)
        elif modo_repeticao == "aleatorio":
            nx, ny = 3, 3
        else:
            nx, ny = (3, 3) if n_fotos > 1 else (1, 1)

        cw = nx * sx
        ch = ny * sy
        fotos_grid = {}
        for r_i in range(ny):
            for c_i in range(nx):
                x0 = c_i * sx + 0.5 * gv
                y0 = r_i * sy + 0.5 * gh
                rot_d = _rotacao_repeticao_alinhado(modo_repeticao, r_i, c_i, rng) if padrao == "alinhado" else 0.0
                proib = set()
                if c_i > 0:
                    proib.add(fotos_grid[(r_i, c_i - 1)])
                if r_i > 0:
                    proib.add(fotos_grid[(r_i - 1, c_i)])
                cands_f = [fi for fi in range(n_fotos) if fi not in proib] or list(range(n_fotos))
                f_idx = rng.choice(cands_f)
                fotos_grid[(r_i, c_i)] = f_idx
                pecas.append({
                    "pts_mm": _retangulo_pts(x0, y0, pw, ph),
                    "row": r_i,
                    "col": c_i,
                    "rot_deg": rot_d,
                    "foto_idx": f_idx,
                })
        for r_i in range(ny):
            yj = r_i * sy
            juntas_1.append(((0.0, yj), (cw, yj)))
        for c_i in range(nx):
            xj = c_i * sx
            juntas_1.append(((xj, 0.0), (xj, ch)))

    elif padrao == "transpassado":
        num_f, den_f = 1, 2
        for cod_f, _, nf, df in FRACOES_TRANSPASSE:
            if cod_f == fracao_transpasse:
                num_f, den_f = nf, df
                break
        num_fv, den_fv = 0, 1
        if fracao_v:
            for cod_f, _, nf, df in FRACOES_TRANSPASSE:
                if cod_f == fracao_v:
                    num_fv, den_fv = nf, df
                    break
        sx = w_in + gv
        sy = h_in + gh
        if num_fv > 0 and not fracao_h:
            # Transpasse puramente vertical (colunas defasadas)
            nx = den_fv * (2 if (n_fotos > 1 and den_fv < 3) else 1)
            ny = max(1, (3 if n_fotos > 1 else 1))
            cw = nx * sx
            ch = ny * sy
            for c_i in range(nx):
                off_y = (c_i * num_fv * sy) / float(den_fv)
                xj = c_i * sx
                juntas_1.append(((xj, 0.0), (xj, ch)))
                for r_i in range(ny):
                    yj = (off_y + r_i * sy) % ch
                    juntas_1.append(((xj, yj), (xj + sx, yj)))
                    pecas.append({
                        "pts_mm": _retangulo_pts(xj + 0.5 * gv, yj + 0.5 * gh, w_in, h_in),
                        "row": r_i,
                        "col": c_i,
                        "rot_deg": 0.0,
                        "foto_idx": (r_i * 7 + c_i * 3) % n_fotos,
                    })
        else:
            nx = max(den_fv, (3 if n_fotos > 1 else den_fv))
            ny = den_f * (2 if (n_fotos > 1 and den_f < 3) else 1)
            cw = nx * sx
            ch = ny * sy
            for r_i in range(ny):
                off_x = (r_i * num_f * sx) / float(den_f)
                yj_base = r_i * sy
                if num_fv == 0:
                    juntas_1.append(((0.0, yj_base), (cw, yj_base)))
                for c_i in range(nx):
                    xj = (off_x + c_i * sx) % cw
                    off_y = (c_i * num_fv * sy) / float(den_fv) if num_fv > 0 else 0.0
                    yj = (yj_base + off_y) % ch
                    if num_fv > 0:
                        juntas_1.append(((xj, yj), (xj + sx, yj)))
                    juntas_1.append(((xj, yj), (xj, yj + sy)))
                    x0 = xj + 0.5 * gv
                    y0 = yj + 0.5 * gh
                    pecas.append({
                        "pts_mm": _retangulo_pts(x0, y0, w_in, h_in),
                        "row": r_i,
                        "col": c_i,
                        "rot_deg": 0.0,
                        "foto_idx": (r_i * 7 + c_i * 3) % n_fotos,
                    })

    elif padrao == "diagonal":
        g = gh
        su = w_in + g
        sv = h_in + g
        # Para fechar na diagonal 45 graus: su / sv deve ser racional p/q simples
        razao = max(su, sv) / min(su, sv)
        k_int = max(1, int(round(razao)))
        if abs(razao - k_int) > 1e-3:
            encaixa = False
            l_ajust = k_int * min(su, sv) - g
            aviso = u"Na Diagonal 45°, {:.1f}×{:.1f} cm com rejunte {:.1f} mm não fecha hachura periódica exata (peça ajustada sugerida: {:.1f} cm).".format(
                w_in / 10.0, h_in / 10.0, g, l_ajust / 10.0
            )
            if modo_nao_fecha == "junta_seca" and abs((max(w_in, h_in) / min(w_in, h_in)) - k_int) <= 1e-3:
                g = 0.0
                su, sv = w_in, h_in
            elif modo_nao_fecha == "so_textura":
                sem_hachura = True
                su = sv = max(su, sv)
            else:
                if su >= sv:
                    w_in = l_ajust
                    su = k_int * sv
                else:
                    h_in = l_ajust
                    sv = k_int * su

        # No plano rotacionado 45 graus, vetor (su, sv) com su = p*m, sv = q*m => lado da celula XY = m * p * q * sqrt(2)
        if su >= sv:
            p_m, q_m = k_int, 1
            m_step = sv
        else:
            p_m, q_m = 1, k_int
            m_step = su
        mult_n = 2 if (n_fotos > 1 and p_m * q_m == 1) else 1
        lado = mult_n * p_m * q_m * m_step * math.sqrt(2.0)
        cw = ch = lado
        ang = math.radians(45.0)
        n_span = mult_n * p_m * q_m * 2
        idx_p = 0
        for iu in range(-n_span, n_span + 1):
            for iv in range(-n_span, n_span + 1):
                u0 = iu * su + 0.5 * g
                v0 = iv * sv + 0.5 * g
                cx_uv = iu * su + 0.5 * su
                cy_uv = iv * sv + 0.5 * sv
                cx_xy, cy_xy = _rotacionar_pt(cx_uv, cy_uv, ang)
                if -1e-4 <= cx_xy < cw - 1e-4 and -1e-4 <= cy_xy < ch - 1e-4:
                    pts_uv = _retangulo_pts(u0, v0, su - g, sv - g)
                    pts_xy = [_rotacionar_pt(px, py, ang) for px, py in pts_uv]
                    pecas.append({
                        "pts_mm": pts_xy,
                        "row": iv,
                        "col": iu,
                        "rot_deg": 45.0,
                        "foto_idx": idx_p % n_fotos,
                    })
                    idx_p += 1
                    p00 = _rotacionar_pt(iu * su, iv * sv, ang)
                    p10 = _rotacionar_pt((iu + 1) * su, iv * sv, ang)
                    p01 = _rotacionar_pt(iu * su, (iv + 1) * sv, ang)
                    juntas_1.append((p00, p10))
                    juntas_1.append((p00, p01))

    elif padrao in ("espinha_peixe", "espinha_dupla", "espinha_tripla", "escama_peixe"):
        g = gh
        curto = min(w_in, h_in)
        longo = max(w_in, h_in)
        m_grp = 3 if padrao == "espinha_tripla" else (2 if padrao == "espinha_dupla" else 1)
        k_min = max(2, m_grp + 1)
        u_mod = curto + g
        razao = (longo + g) / u_mod
        k_n = max(k_min, int(round(razao)))
        if abs(razao - k_n) > 1e-3:
            encaixa = False
            longo_ajust = k_n * u_mod - g
            aviso = u"Em {}, {:.1f}×{:.1f} cm com rejunte {:.1f} mm não fecha exatamente (peça ajustada: {:.1f} cm, ou junta seca).".format(
                padrao, curto / 10.0, longo / 10.0, g, longo_ajust / 10.0
            )
            if modo_nao_fecha == "junta_seca" and abs((longo / curto) - round(longo / curto)) <= 1e-3 and int(round(longo / curto)) >= k_min:
                g = 0.0
                u_mod = curto
                k_n = max(k_min, int(round(longo / curto)))
            elif modo_nao_fecha == "so_textura":
                sem_hachura = True
                longo = longo_ajust
            else:
                longo = longo_ajust

        if padrao == "escama_peixe":
            cw = ch = 2.0 * k_n * u_mod
            idx_p = 0
            for s_i in range(2 * k_n):
                hx0 = s_i * u_mod + 0.5 * g
                hy0 = s_i * u_mod + 0.5 * g
                pecas.append({
                    "pts_mm": _retangulo_pts(hx0, hy0, k_n * u_mod - g, u_mod - g),
                    "row": s_i,
                    "col": 0,
                    "rot_deg": 0.0,
                    "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
                juntas_1.append(((s_i * u_mod, s_i * u_mod), ((s_i + k_n) * u_mod, s_i * u_mod)))
                juntas_1.append(((s_i * u_mod, (s_i + 1) * u_mod), ((s_i + k_n) * u_mod, (s_i + 1) * u_mod)))
                juntas_1.append(((s_i * u_mod, s_i * u_mod), (s_i * u_mod, (s_i + 1) * u_mod)))
                juntas_1.append((((s_i + k_n) * u_mod, s_i * u_mod), ((s_i + k_n) * u_mod, (s_i + 1) * u_mod)))

                vx0 = s_i * u_mod + 0.5 * g
                vy0 = (s_i + 1) * u_mod + 0.5 * g
                pecas.append({
                    "pts_mm": _retangulo_pts(vx0, vy0, u_mod - g, k_n * u_mod - g),
                    "row": s_i,
                    "col": 1,
                    "rot_deg": 90.0,
                    "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
                juntas_1.append(((s_i * u_mod, (s_i + 1) * u_mod), (s_i * u_mod, (s_i + 1 + k_n) * u_mod)))
                juntas_1.append((((s_i + 1) * u_mod, (s_i + 1) * u_mod), ((s_i + 1) * u_mod, (s_i + 1 + k_n) * u_mod)))
                juntas_1.append(((s_i * u_mod, (s_i + 1 + k_n) * u_mod), ((s_i + 1) * u_mod, (s_i + 1 + k_n) * u_mod)))
        else:
            # Rede bijetiva universal para Espinha Simples (m=1), Dupla (m=2) e Tripla (m=3) a +45 graus:
            # Dominio fundamental R_H = [0, k_n) x [0, m_grp) e R_V = [0, m_grp) x [m_grp, m_grp + k_n)
            # sob rede v1 = (m_grp, m_grp)*u_mod -> (0, m_grp*sqrt(2)*u_mod) e v2 = (k_n, -k_n)*u_mod -> (k_n*sqrt(2)*u_mod, 0)
            step_d = math.sqrt(2.0) * u_mod
            ny_mult = 2 if (n_fotos > 1 and m_grp == 1) else 1
            cw = k_n * step_d
            ch = m_grp * ny_mult * step_d
            ang = math.radians(45.0)
            idx_p = 0
            centros_vistos = set()
            span_ab = k_n + m_grp + 3
            for ia in range(-span_ab, span_ab + 1):
                for ib in range(-span_ab, span_ab + 1):
                    iu0 = ia * m_grp + ib * k_n
                    iv0 = ia * m_grp - ib * k_n
                    for j_g in range(m_grp):
                        # Peca inclinada +45 graus (grupo R_H)
                        iu_h = iu0
                        iv_h = iv0 + j_g
                        cx_h, cy_h = _rotacionar_pt((iu_h + 0.5 * k_n) * u_mod, (iv_h + 0.5) * u_mod, ang)
                        if -1e-4 <= cx_h < cw - 1e-4 and -1e-4 <= cy_h < ch - 1e-4:
                            chave_c = (int(round(cx_h * 10.0)), int(round(cy_h * 10.0)))
                            if chave_c not in centros_vistos:
                                centros_vistos.add(chave_c)
                                pts_uv = _retangulo_pts(iu_h * u_mod + 0.5 * g, iv_h * u_mod + 0.5 * g, k_n * u_mod - g, u_mod - g)
                                pecas.append({
                                    "pts_mm": [_rotacionar_pt(px, py, ang) for px, py in pts_uv],
                                    "row": ia * m_grp + j_g,
                                    "col": 0,
                                    "rot_deg": 45.0,
                                    "foto_idx": idx_p % n_fotos,
                                })
                                idx_p += 1
                                a0 = _rotacionar_pt(iu_h * u_mod, iv_h * u_mod, ang)
                                a1 = _rotacionar_pt((iu_h + k_n) * u_mod, iv_h * u_mod, ang)
                                a2 = _rotacionar_pt((iu_h + k_n) * u_mod, (iv_h + 1) * u_mod, ang)
                                a3 = _rotacionar_pt(iu_h * u_mod, (iv_h + 1) * u_mod, ang)
                                juntas_1.extend([(a0, a1), (a1, a2), (a3, a2), (a0, a3)])

                        # Peca inclinada +135 graus (grupo R_V)
                        iu_v = iu0 + j_g
                        iv_v = iv0 + m_grp
                        cx_v, cy_v = _rotacionar_pt((iu_v + 0.5) * u_mod, (iv_v + 0.5 * k_n) * u_mod, ang)
                        if -1e-4 <= cx_v < cw - 1e-4 and -1e-4 <= cy_v < ch - 1e-4:
                            chave_v = (int(round(cx_v * 10.0)), int(round(cy_v * 10.0)))
                            if chave_v not in centros_vistos:
                                centros_vistos.add(chave_v)
                                pts_uv = _retangulo_pts(iu_v * u_mod + 0.5 * g, iv_v * u_mod + 0.5 * g, u_mod - g, k_n * u_mod - g)
                                pecas.append({
                                    "pts_mm": [_rotacionar_pt(px, py, ang) for px, py in pts_uv],
                                    "row": ia * m_grp + j_g,
                                    "col": 1,
                                    "rot_deg": 135.0,
                                    "foto_idx": idx_p % n_fotos,
                                })
                                idx_p += 1
                                b0 = _rotacionar_pt(iu_v * u_mod, iv_v * u_mod, ang)
                                b1 = _rotacionar_pt((iu_v + 1) * u_mod, iv_v * u_mod, ang)
                                b2 = _rotacionar_pt((iu_v + 1) * u_mod, (iv_v + k_n) * u_mod, ang)
                                b3 = _rotacionar_pt(iu_v * u_mod, (iv_v + k_n) * u_mod, ang)
                                juntas_1.extend([(b0, b1), (b1, b2), (b3, b2), (b0, b3)])

    elif padrao == "chevron":
        g = gh
        curto = min(w_in, h_in)
        longo = max(w_in, h_in)
        ang_c = max(15.0, min(75.0, float(angulo_chevron_deg or 45.0)))
        rad_c = math.radians(ang_c)
        ca = math.cos(rad_c)
        sa = math.sin(rad_c)
        # Coluna de largura dx_col = longo * cos(ang_c) + g_x, passo vertical dy_row = (curto + g) / cos(ang_c)
        # Para que a diagonal do chevron (dx_col, longo*sin(ang_c)) feche racionalmente na celula (2*dx_col, ny*dy_row):
        # Precisamos que dy_diag = longo * sin(ang_c) seja multiplo racional simples de dy_row!
        dy_row = (curto + g) / ca
        dx_col = longo * ca + 0.5 * g
        dy_diag = longo * sa
        # Ajusta dy_diag para multiplo inteiro ou meio-inteiro de dy_row para fechar 100% a hachura periodica
        m_meios = max(1, int(round(2.0 * dy_diag / dy_row)))
        dy_diag_ideal = 0.5 * m_meios * dy_row
        if abs(dy_diag - dy_diag_ideal) > 1.5:
            encaixa = False
            longo_ajust = dy_diag_ideal / sa
            aviso = u"No Chevron {:.0f}°, o comprimento foi ajustado no desenho para {:.1f} cm para fechar a hachura periódica.".format(
                ang_c, longo_ajust / 10.0
            )
            if modo_nao_fecha == "so_textura":
                sem_hachura = True
            else:
                dy_diag = dy_diag_ideal
                dx_col = longo_ajust * ca
        else:
            dy_diag = dy_diag_ideal
            dx_col = (dy_diag / sa) * ca

        ny_ch = 2 if (m_meios % 2 == 1) else 1
        if n_fotos > 1 and ny_ch < 3:
            ny_ch = ny_ch * 2
        cw = 2.0 * dx_col
        ch = ny_ch * dy_row
        hx_g = 0.5 * g
        hy_g = (0.5 * g) / ca

        # Linhas verticais continuas das espinhas em x = 0 e x = dx_col
        juntas_1.append(((0.0, 0.0), (0.0, ch)))
        juntas_1.append(((dx_col, 0.0), (dx_col, ch)))

        for r_i in range(ny_ch):
            yb = r_i * dy_row
            # Ramo esquerdo subindo de (0, yb) a (dx_col, yb + dy_diag)
            juntas_1.append(((0.0, yb), (dx_col, yb + dy_diag)))
            pts_esq = [
                (hx_g, yb + hy_g + (hx_g * sa / ca)),
                (dx_col - hx_g, yb + dy_diag + hy_g - (hx_g * sa / ca)),
                (dx_col - hx_g, yb + dy_row + dy_diag - hy_g - (hx_g * sa / ca)),
                (hx_g, yb + dy_row - hy_g + (hx_g * sa / ca)),
            ]
            pecas.append({
                "pts_mm": pts_esq,
                "row": r_i,
                "col": 0,
                "rot_deg": ang_c,
                "foto_idx": (2 * r_i) % n_fotos,
            })
            # Ramo direito descendo de (dx_col, yb + dy_diag) a (2*dx_col, yb)
            juntas_1.append(((dx_col, yb + dy_diag), (2.0 * dx_col, yb)))
            pts_dir = [
                (dx_col + hx_g, yb + dy_diag + hy_g - (hx_g * sa / ca)),
                (2.0 * dx_col - hx_g, yb + hy_g + (hx_g * sa / ca)),
                (2.0 * dx_col - hx_g, yb + dy_row - hy_g + (hx_g * sa / ca)),
                (dx_col + hx_g, yb + dy_row + dy_diag - hy_g - (hx_g * sa / ca)),
            ]
            pecas.append({
                "pts_mm": pts_dir,
                "row": r_i,
                "col": 1,
                "rot_deg": (360.0 - ang_c) % 360.0,
                "foto_idx": (2 * r_i + 1) % n_fotos,
            })

    elif padrao in ("dama", "cesto_miolo"):
        g = gh
        curto = min(w_in, h_in)
        longo = max(w_in, h_in)
        u_mod = curto + g
        razao = (longo + g) / u_mod
        k_n = max(2, int(round(razao)))
        if abs(razao - k_n) > 1e-3:
            encaixa = False
            longo_ajust = k_n * u_mod - g
            aviso = u"Em {}, a peça longa precisa ser múltiplo inteiro da curta (ajustada no desenho para {:.1f} cm).".format(
                padrao, longo_ajust / 10.0
            )
            if modo_nao_fecha == "junta_seca" and abs((longo / curto) - round(longo / curto)) <= 1e-3:
                g = 0.0
                u_mod = curto
                k_n = max(2, int(round(longo / curto)))
                longo = k_n * curto
            else:
                longo = longo_ajust
        else:
            longo = k_n * u_mod - g

        bloco = k_n * u_mod
        if padrao == "dama":
            cw = ch = 2.0 * bloco
            # Contornos continuos dos blocos de dama (grade horizontal e vertical a cada 'bloco')
            juntas_1.append(((0.0, 0.0), (cw, 0.0)))
            juntas_1.append(((0.0, bloco), (cw, bloco)))
            juntas_1.append(((0.0, 0.0), (0.0, ch)))
            juntas_1.append(((bloco, 0.0), (bloco, ch)))
            idx_p = 0
            for bx in (0, 1):
                for by in (0, 1):
                    ox = bx * bloco
                    oy = by * bloco
                    horiz = ((bx + by) % 2 == 0)
                    for i_p in range(k_n):
                        if horiz:
                            pecas.append({
                                "pts_mm": _retangulo_pts(ox + 0.5 * g, oy + i_p * u_mod + 0.5 * g, bloco - g, u_mod - g),
                                "row": by * k_n + i_p,
                                "col": bx,
                                "rot_deg": 0.0,
                                "foto_idx": idx_p % n_fotos,
                            })
                            if i_p > 0:
                                juntas_1.append(((ox, oy + i_p * u_mod), (ox + bloco, oy + i_p * u_mod)))
                        else:
                            pecas.append({
                                "pts_mm": _retangulo_pts(ox + i_p * u_mod + 0.5 * g, oy + 0.5 * g, u_mod - g, bloco - g),
                                "row": by,
                                "col": bx * k_n + i_p,
                                "rot_deg": 90.0,
                                "foto_idx": idx_p % n_fotos,
                            })
                            if i_p > 0:
                                juntas_1.append(((ox + i_p * u_mod, oy), (ox + i_p * u_mod, oy + bloco)))
                        idx_p += 1
        else:
            # Cesto com miolo: 4 pecas retangulares (k_n x 1) girando em torno de um tozinho central ((k_n-1) x (k_n-1)) ou (1x1 quando k_n=2)
            # Para k_n=2: celula de lado (k_n + 1) * u_mod = 3 * u_mod (4 pecas 2x1 + 1 miolo 1x1? 4*2 + 1 = 9 = 3x3! EXATO!)
            # Em geral: 4 pecas de k_n x 1 + miolo central de (k_n - 1) x (k_n - 1): area = 4*k_n + (k_n-1)^2 = k_n^2 + 2*k_n + 1 = (k_n + 1)^2 !!
            passo_cm = (k_n + 1) * u_mod
            cw = ch = passo_cm
            # Base inferior horizontal: [0, k_n*u] x [0, u]
            # Direita vertical: [k_n*u, (k_n+1)*u] x [0, k_n*u]
            # Topo horizontal: [u, (k_n+1)*u] x [k_n*u, (k_n+1)*u]
            # Esquerda vertical: [0, u] x [u, (k_n+1)*u]
            # Miolo central: [u, k_n*u] x [u, k_n*u]
            rects_cm = [
                (0.0, 0.0, k_n * u_mod, u_mod, 0.0, 0, 0),
                (k_n * u_mod, 0.0, u_mod, k_n * u_mod, 90.0, 0, 1),
                (u_mod, k_n * u_mod, k_n * u_mod, u_mod, 180.0, 1, 1),
                (0.0, u_mod, u_mod, k_n * u_mod, 270.0, 1, 0),
                (u_mod, u_mod, (k_n - 1) * u_mod, (k_n - 1) * u_mod, 0.0, 2, 2),
            ]
            for idx_p, (rx, ry, rw, rh, rot_d, ri, ci) in enumerate(rects_cm):
                pecas.append({
                    "pts_mm": _retangulo_pts(rx + 0.5 * g, ry + 0.5 * g, rw - g, rh - g),
                    "row": ri,
                    "col": ci,
                    "rot_deg": rot_d,
                    "foto_idx": idx_p % n_fotos,
                })
                juntas_1.append(((rx, ry), (rx + rw, ry)))
                juntas_1.append(((rx + rw, ry), (rx + rw, ry + rh)))
                juntas_1.append(((rx + rw, ry + rh), (rx, ry + rh)))
                juntas_1.append(((rx, ry + rh), (rx, ry)))

    elif padrao == "hexagonal":
        # Hexagono regular: largura_mm interpretada como distancia entre faces paralelas (apotema*2 = sqrt(3)*a) ou diametro;
        # Padrao de mercado ceramico: medida nominal (ex. 20 cm) = distancia entre faces opostas D_flat = sqrt(3) * lado_peca
        g = gh
        d_flat_peca = max(20.0, min(w_in, h_in))
        d_passo = d_flat_peca + g  # distancia entre centros de hexagonos vizinhos!
        a_grid = d_passo / math.sqrt(3.0)  # lado da malha hexagonal central (junta central)
        a_peca = d_flat_peca / math.sqrt(3.0)  # lado real da peca descontando o rejunte!

        # Construimos em Topo Plano (W = 3 * a_grid, H = sqrt(3) * a_grid = d_passo) e giramos 90 se Topo Vertice
        cw = 3.0 * a_grid
        ch = d_passo
        centros_hex = [
            (a_grid, 0.5 * ch, 0, 0),
            (2.5 * a_grid, 0.0, 1, 1),
            (2.5 * a_grid, ch, 1, 1),
        ]
        # Nota: (2.5*a_grid, 0) e (2.5*a_grid, ch) sao o MESMO hexagono na celula periodica; mantemos apenas 2 centros unicos na lista de pecas!
        centros_unicos = [
            (a_grid, 0.5 * ch, 0, 0),
            (2.5 * a_grid, 0.0, 1, 1),
        ]
        for idx_h, (cx_h, cy_h, r_h, c_h) in enumerate(centros_unicos):
            pts_p = []
            pts_j = []
            for iv in range(6):
                ang_v = math.radians(60.0 * iv)
                pts_p.append((cx_h + a_peca * math.cos(ang_v), cy_h + a_peca * math.sin(ang_v)))
                pts_j.append((cx_h + a_grid * math.cos(ang_v), cy_h + a_grid * math.sin(ang_v)))
            pecas.append({
                "pts_mm": pts_p,
                "row": r_h,
                "col": c_h,
                "rot_deg": 0.0,
                "foto_idx": idx_h % n_fotos,
            })
            for iv in range(6):
                juntas_1.append((pts_j[iv], pts_j[(iv + 1) % 6]))

        if orientacao_hex == "topo_vertice":
            cel_tmp = {
                "padrao": padrao,
                "valido": True,
                "encaixa_hachura": True,
                "aviso_encaixe": u"",
                "cell_w_mm": cw,
                "cell_h_mm": ch,
                "pecas": pecas,
                "juntas_1linha": juntas_1,
                "juntas_2linhas": _arestas_pecas(pecas) if g > 1e-4 else juntas_1,
                "sem_hachura": False,
            }
            cel_rot = _rotacionar_celula_90(cel_tmp, 1)
            cw = cel_rot["cell_w_mm"]
            ch = cel_rot["cell_h_mm"]
            pecas = cel_rot["pecas"]
            juntas_1 = cel_rot["juntas_1linha"]

    elif padrao in ("tabua_corrida", "reguas", "deck"):
        curto = min(w_in, h_in)
        longo = max(w_in, h_in)
        g_f = gh
        g_p = gv

        if padrao == "deck":
            # Tabuas com juntas sobre barrotes espacados de vao_barrote (ex: 500 mm)
            vao_b = float(comp_min_mm) if (comp_min_mm and float(comp_min_mm) >= 100.0) else min(500.0, max(200.0, longo * 0.5))
            n_mod = max(2, int(round(longo / vao_b)))
            vao_b = (longo + g_p) / float(n_mod)
            n_barrotes = 2 * n_mod
            cw = n_barrotes * vao_b
            n_fiadas = 4
            sy = curto + g_f
            ch = n_fiadas * sy
            offsets_barrote = [0, n_mod // 2 if n_mod >= 2 else 1, 1, (1 + n_mod // 2) % n_barrotes]
            idx_p = 0
            for r_i in range(n_fiadas):
                yj = r_i * sy
                juntas_1.append(((0.0, yj), (cw, yj)))
                b_ini = offsets_barrote[r_i % len(offsets_barrote)] % n_mod
                for c_i in range(2):
                    xj = ((b_ini + c_i * n_mod) * vao_b) % cw
                    comp_t = n_mod * vao_b
                    juntas_1.append(((xj, yj), (xj, yj + sy)))
                    pecas.append({
                        "pts_mm": _retangulo_pts(xj + 0.5 * g_p, yj + 0.5 * g_f, comp_t - g_p, curto - g_f),
                        "row": r_i,
                        "col": c_i,
                        "rot_deg": 0.0,
                        "foto_idx": idx_p % n_fotos,
                    })
                    idx_p += 1
        else:
            # Tabua corrida (largura unica) ou Reguas (larguras 0.5, 0.75, 1.0 da largura base)
            if padrao == "reguas":
                alturas_f = [curto * 0.5, curto, curto * 0.75, curto]
            else:
                alturas_f = [curto, curto, curto, curto]
            l_max = longo + g_p
            l_min = float(comp_min_mm) + g_p if (comp_min_mm and float(comp_min_mm) > 50.0) else max(0.45 * l_max, 150.0)
            l_min = min(l_min, 0.85 * l_max)
            trans_min = float(transpasse_min_mm) if (transpasse_min_mm and float(transpasse_min_mm) > 10.0) else max(0.20 * l_max, 80.0)

            cw = 3.0 * l_max
            y_cursor = 0.0
            juntas_ant = []
            idx_p = 0
            for r_i, h_peca in enumerate(alturas_f):
                sy = h_peca + g_f
                juntas_1.append(((0.0, y_cursor), (cw, y_cursor)))
                # Sorteia 3 ou 4 comprimentos que somam exatamente cw = 3 * l_max respeitando [l_min, l_max] e transpasse_min
                melhor_juntas = None
                for _tent in range(40):
                    c1 = rng.uniform(l_min, l_max)
                    c2 = rng.uniform(l_min, l_max)
                    rem = cw - (c1 + c2)
                    if l_min <= rem <= l_max:
                        comps = [c1, c2, rem]
                    else:
                        c3 = rng.uniform(l_min, min(l_max, max(l_min, rem - l_min)))
                        c4 = cw - (c1 + c2 + c3)
                        if l_min * 0.8 <= c4 <= l_max * 1.15:
                            comps = [c1, c2, c3, c4]
                        else:
                            comps = [l_max, l_max, l_max]
                    off0 = rng.uniform(0.0, l_max)
                    pos_j = []
                    acc = off0
                    for cp in comps:
                        pos_j.append(acc % cw)
                        acc += cp
                    ok_tr = True
                    for xj in pos_j:
                        for x_ant in juntas_ant:
                            dist_c = abs(xj - x_ant) % cw
                            dist_c = min(dist_c, cw - dist_c)
                            if dist_c < trans_min:
                                ok_tr = False
                                break
                        if not ok_tr:
                            break
                    melhor_juntas = (off0, comps, pos_j)
                    if ok_tr:
                        break
                off0, comps, pos_j = melhor_juntas
                juntas_ant = pos_j
                acc = off0
                for c_i, cp in enumerate(comps):
                    xj = acc % cw
                    juntas_1.append(((xj, y_cursor), (xj, y_cursor + sy)))
                    pecas.append({
                        "pts_mm": _retangulo_pts(xj + 0.5 * g_p, y_cursor + 0.5 * g_f, cp - g_p, h_peca),
                        "row": r_i,
                        "col": c_i,
                        "rot_deg": 0.0,
                        "foto_idx": idx_p % n_fotos,
                    })
                    acc += cp
                    idx_p += 1
                y_cursor += sy
            ch = y_cursor

    elif padrao in ("padrao_frances", "opus_romano", "ashlar"):
        # Peca informada eh a maior (3 x 2 modulos, ex. 60 x 40 cm -> modulo M = 20 cm)
        g = gh
        longo = max(w_in, h_in)
        curto = min(w_in, h_in)
        m_x = (longo + g) / 3.0
        m_y = (curto + g) / 2.0
        if abs(m_x - m_y) > 2.0:
            encaixa = False
            aviso = u"No {}, a peça maior deve ter proporção 3:2 (ex.: 60×40 cm ou 90×60 cm). Usando módulo de {:.1f} cm.".format(
                padrao, m_x / 10.0
            )
        mod_u = m_x
        # Celula classica de 6 x 6 modulos com 12/13 pecas (1x1, 2x1, 1x2, 2x2, 3x2, 2x3) cobrindo exatamente 36 modulos sem cruzamentos 4-cantos!
        # Verificacao exata da soma de areas em [0, 6) x [0, 6) (36 quadrados unitarios):
        # Bloco A (18 quadrados) + Bloco B deslocado de (3, 3) mod 6 (18 quadrados) = 36 quadrados!
        # Vamos conferir os 6 retangulos do meio-periodo de 18 modulos:
        #   1) 3x2 em (0, 0) -> [0..3] x [0..2] (area 6)
        #   2) 1x1 em (3, 0) -> [3..4] x [0..1] (area 1)
        #   3) 2x2 em (4, 0) -> [4..6] x [0..2] (area 4)
        #   4) 2x1 em (2, 2) -> [2..4] x [2..3] (area 2)
        #   5) 2x2 em (0, 2) -> [0..2] x [2..4] (area 4)
        #   6) 1x1 em (3, 1) -> [3..4] x [1..2] (area 1) -> espera, (3,0)+(3,1) faria junta reta? Em vez disso:
        #   Usamos o Opus Romano / Versailles canonico de 12 pecas em 6x6 (soma = 36, ZERO cruzes de 4 cantos e ZERO linhas retas continuas!):
        #   Vamos checar cada quadrado de [0..6) x [0..6):
        blocos_6x6 = [
            (0, 0, 3, 2),  # [0,1,2] x [0,1] (6)
            (3, 0, 1, 2),  # [3]     x [0,1] (2)
            (4, 0, 2, 1),  # [4,5]   x [0]   (2)
            (4, 1, 2, 2),  # [4,5]   x [1,2] (4)
            (0, 2, 2, 2),  # [0,1]   x [2,3] (4)
            (2, 2, 2, 1),  # [2,3]   x [2]   (2)
            (2, 3, 3, 2),  # [2,3,4] x [3,4] (6)
            (5, 3, 1, 1),  # [5]     x [3]   (1)
            (0, 4, 1, 2),  # [0]     x [4,5] (2)
            (1, 4, 1, 1),  # [1]     x [4]   (1)
            (1, 5, 3, 1),  # [1,2,3] x [5]   -> trocamos por (1,5,2,1) + (3,5,1,1) + (4,5,2,1) + (5,4,1,1):
        ]
        # Vamos validar programaticamente uma grade 6x6 exata usando os 4 tamanhos autenticos de Versailles {1x1, 2x1 (e 1x2), 2x2, 3x2 (e 2x3)}!
        # Grade autentica Versailles 6x6 (12 pecas, apenas tamanhos 1x1, 2x1/1x2, 2x2, 3x2/2x3, soma = 2*(6 + 4 + 2 + 2 + 1 + 3? nao: 6+6 + 4+4 + 4*2 + 4*1 = 12+8+8+4? 32; 2*6 + 3*4 + 4*2 + 4*1 = 12+12+8+4 = 36!!)):
        # Confira os 13 retangulos (todos em {1x1, 2x1, 1x2, 2x2, 3x2, 2x3}) cobrindo CADA celula (x, y) de 6x6 exatamente 1 vez:
        # y=0: [0,0,3,2] cobre (0,0),(1,0),(2,0),(0,1),(1,1),(2,1)
        #      [3,0,1,1] cobre (3,0)
        #      [4,0,2,2] cobre (4,0),(5,0),(4,1),(5,1)
        # y=1: falta (3,1) -> [3,1,1,2] cobre (3,1),(3,2)
        # y=2: faltam (0,2),(1,2),(2,2),(4,2),(5,2):
        #      [0,2,2,2] cobre (0,2),(1,2),(0,3),(1,3)
        #      [2,2,1,1] cobre (2,2)
        #      [4,2,2,1] cobre (4,2),(5,2)
        # y=3: faltam (2,3),(3,3),(4,3),(5,3):
        #      [2,3,2,3] cobre (2,3),(3,3),(2,4),(3,4),(2,5),(3,5)
        #      [4,3,1,1] cobre (4,3)
        #      [5,3,1,2] cobre (5,3),(5,4)
        # y=4: faltam (0,4),(1,4),(4,4):
        #      [0,4,2,1] cobre (0,4),(1,4)
        #      [4,4,1,2] cobre (4,4),(4,5)
        # y=5: faltam (0,5),(1,5),(5,5):
        #      [0,5,2,1] cobre (0,5),(1,5) -> junto com [0,4,2,1] pode ser [0,4,2,2]! E sobra (5,5) = [5,5,1,1]!
        # CONFERINDO ESSA PARTICAO DE 12 PECAS EM 6x6:
        # 1. (0,0, 3,2) = 6  | {0,1,2}x{0,1}
        # 2. (3,0, 1,1) = 1  | {3}x{0}
        # 3. (4,0, 2,2) = 4  | {4,5}x{0,1}
        # 4. (3,1, 1,2) = 2  | {3}x{1,2}
        # 5. (0,2, 2,2) = 4  | {0,1}x{2,3}
        # 6. (2,2, 1,1) = 1  | {2}x{2}
        # 7. (4,2, 2,1) = 2  | {4,5}x{2}
        # 8. (2,3, 2,3) = 6  | {2,3}x{3,4,5}
        # 9. (4,3, 1,1) = 1  | {4}x{3}
        # 10.(5,3, 1,2) = 2  | {5}x{3,4}
        # 11.(0,4, 2,2) = 4  | {0,1}x{4,5}
        # 12.(4,4, 1,2) = 2  | {4}x{4,5}
        # 13.(5,5, 1,1) = 1  | {5}x{5}
        # SOMA = 6 + 1 + 4 + 2 + 4 + 1 + 2 + 6 + 1 + 2 + 4 + 2 + 1 = 36 EXATOS!!
        # E TODAS as 13 pecas pertencem ao kit autentico {1x1 (4 pecas), 2x1/1x2 (4 pecas), 2x2 (3 pecas), 3x2/2x3 (2 pecas)} = 13 pecas do Opus Romano / Padrao Frances!
        kit_13 = [
            (0, 0, 3, 2),
            (3, 0, 1, 1),
            (4, 0, 2, 2),
            (3, 1, 1, 2),
            (0, 2, 2, 2),
            (2, 2, 1, 1),
            (4, 2, 2, 1),
            (2, 3, 2, 3),
            (4, 3, 1, 1),
            (5, 3, 1, 2),
            (0, 4, 2, 2),
            (4, 4, 1, 2),
            (5, 5, 1, 1),
        ]
        if padrao == "padrao_frances":
            kit_13 = _empacotar_modulos_sem_cruz(6, rng, favorecer_grandes=False)
        elif padrao == "ashlar":
            kit_13 = _empacotar_modulos_sem_cruz(6, rng, favorecer_grandes=True)

        cw = ch = 6.0 * mod_u
        for idx_p, (mx, my, mw, mh) in enumerate(kit_13):
            rx = mx * mod_u
            ry = my * mod_u
            rw = mw * mod_u
            rh = mh * mod_u
            pecas.append({
                "pts_mm": _retangulo_pts(rx + 0.5 * g, ry + 0.5 * g, rw - g, rh - g),
                "row": my,
                "col": mx,
                "rot_deg": 90.0 if mh > mw else 0.0,
                "foto_idx": idx_p % n_fotos,
            })
            juntas_1.append(((rx, ry), (rx + rw, ry)))
            juntas_1.append(((rx + rw, ry), (rx + rw, ry + rh)))
            juntas_1.append(((rx + rw, ry + rh), (rx, ry + rh)))
            juntas_1.append(((rx, ry + rh), (rx, ry)))

    elif padrao in ("aparelho_ingles", "aparelho_flamengo", "aparelho_americano"):
        l_face = max(w_in, h_in)
        h_tij = min(w_in, h_in)
        sx_face = l_face + gv
        sx_topo = 0.5 * sx_face
        w_topo = max(10.0, sx_topo - gv)
        sy = h_tij + gh
        idx_p = 0

        if padrao == "aparelho_ingles":
            cw = sx_face
            ch = 2.0 * sy
            # Fiada 0: faces
            juntas_1.append(((0.0, 0.0), (cw, 0.0)))
            juntas_1.append(((0.0, 0.0), (0.0, sy)))
            pecas.append({
                "pts_mm": _retangulo_pts(0.5 * gv, 0.5 * gh, l_face, h_tij),
                "row": 0, "col": 0, "rot_deg": 0.0, "foto_idx": 0,
            })
            # Fiada 1: 2 topos centralizados nas juntas das faces (offset 0.25*sx_face)
            juntas_1.append(((0.0, sy), (cw, sy)))
            for c_i in range(2):
                xj = (0.25 * sx_face + c_i * sx_topo) % cw
                juntas_1.append(((xj, sy), (xj, 2.0 * sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(xj + 0.5 * gv, sy + 0.5 * gh, w_topo, h_tij),
                    "row": 1, "col": c_i, "rot_deg": 0.0, "foto_idx": (c_i + 1) % n_fotos,
                })
        elif padrao == "aparelho_flamengo":
            cw = sx_face + sx_topo
            ch = 2.0 * sy
            for r_i in range(2):
                yj = r_i * sy
                off_r = 0.5 * cw if r_i == 1 else 0.0
                juntas_1.append(((0.0, yj), (cw, yj)))
                # Face
                xf = off_r % cw
                juntas_1.append(((xf, yj), (xf, yj + sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(xf + 0.5 * gv, yj + 0.5 * gh, l_face, h_tij),
                    "row": r_i, "col": 0, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
                # Topo
                xt = (off_r + sx_face) % cw
                juntas_1.append(((xt, yj), (xt, yj + sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(xt + 0.5 * gv, yj + 0.5 * gh, w_topo, h_tij),
                    "row": r_i, "col": 1, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
        else:
            # Aparelho americano: 5 fiadas de faces em meia vez + 1 fiada de topos
            cw = sx_face
            ch = 6.0 * sy
            for r_i in range(5):
                yj = r_i * sy
                off_x = (0.5 * sx_face) if (r_i % 2 == 1) else 0.0
                juntas_1.append(((0.0, yj), (cw, yj)))
                juntas_1.append(((off_x, yj), (off_x, yj + sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(off_x + 0.5 * gv, yj + 0.5 * gh, l_face, h_tij),
                    "row": r_i, "col": 0, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
            yj_t = 5.0 * sy
            juntas_1.append(((0.0, yj_t), (cw, yj_t)))
            for c_i in range(2):
                xj = (0.25 * sx_face + c_i * sx_topo) % cw
                juntas_1.append(((xj, yj_t), (xj, 6.0 * sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(xj + 0.5 * gv, yj_t + 0.5 * gh, w_topo, h_tij),
                    "row": 5, "col": c_i, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1

    elif padrao == "paralelepipedo":
        curto = min(w_in, h_in)
        longo = max(w_in, h_in)
        alturas_p = [curto * 0.92, curto * 1.06, curto * 0.95, curto * 1.07]
        s_alvo = longo + gv
        cw = 4.0 * s_alvo
        y_cur = 0.0
        juntas_ant = []
        idx_p = 0
        for r_i, hp in enumerate(alturas_p):
            sy = hp + gh
            juntas_1.append(((0.0, y_cur), (cw, y_cur)))
            melhor = None
            for _t in range(30):
                c1 = rng.uniform(0.82 * s_alvo, 1.18 * s_alvo)
                c2 = rng.uniform(0.82 * s_alvo, 1.18 * s_alvo)
                c3 = rng.uniform(0.82 * s_alvo, 1.18 * s_alvo)
                c4 = cw - (c1 + c2 + c3)
                if not (0.72 * s_alvo <= c4 <= 1.28 * s_alvo):
                    comps = [0.90 * s_alvo, 1.10 * s_alvo, 0.95 * s_alvo, 1.05 * s_alvo]
                else:
                    comps = [c1, c2, c3, c4]
                off0 = rng.uniform(0.0, s_alvo)
                pos_j = []
                acc = off0
                for cp in comps:
                    pos_j.append(acc % cw)
                    acc += cp
                ok_j = True
                for xj in pos_j:
                    for xa in juntas_ant:
                        dc = abs(xj - xa) % cw
                        if min(dc, cw - dc) < 0.18 * s_alvo:
                            ok_j = False
                            break
                    if not ok_j:
                        break
                melhor = (off0, comps, pos_j)
                if ok_j:
                    break
            off0, comps, pos_j = melhor
            juntas_ant = pos_j
            acc = off0
            for c_i, cp in enumerate(comps):
                xj = acc % cw
                juntas_1.append(((xj, y_cur), (xj, y_cur + sy)))
                pecas.append({
                    "pts_mm": _retangulo_pts(xj + 0.5 * gv, y_cur + 0.5 * gh, cp - gv, hp),
                    "row": r_i, "col": c_i, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                acc += cp
                idx_p += 1
            y_cur += sy
        ch = y_cur

    elif padrao == "losango":
        g = gh
        cw = w_in + g
        ch = h_in + g
        rx = 0.5 * cw
        ry = 0.5 * ch
        for idx_l, (cx_l, cy_l) in enumerate(((rx, ry), (0.0, 0.0))):
            bruto = [(cx_l, cy_l - ry), (cx_l + rx, cy_l), (cx_l, cy_l + ry), (cx_l - rx, cy_l)]
            pecas.append({
                "pts_mm": _encolher_poligono_simples(bruto, 0.5 * g),
                "row": idx_l, "col": idx_l, "rot_deg": 0.0, "foto_idx": idx_l % n_fotos,
            })
        juntas_1.extend([
            ((0.0, ry), (rx, ch)),
            ((rx, 0.0), (cw, ry)),
            ((0.0, ry), (rx, 0.0)),
            ((rx, ch), (cw, ry)),
        ])

    elif padrao == "cubo_3d":
        g = gh
        longo = max(w_in, h_in)
        curto = min(w_in, h_in)
        razao_diag = longo / max(1.0, curto)
        if abs(razao_diag - math.sqrt(3.0)) > 0.12:
            encaixa = False
            curto_sug = longo / math.sqrt(3.0)
            aviso = u"No Cubo 3D, a diagonal longa do losango é 1,73× a curta (ex.: {:.1f}×{:.1f} cm). Ajustado para fechar o cubo.".format(
                longo / 10.0, curto_sug / 10.0
            )
            curto = curto_sug
        a_grid = curto + g
        cw = math.sqrt(3.0) * a_grid
        ch = 3.0 * a_grid
        centros_cubo = [(0.5 * cw, 1.0 * a_grid), (0.0, 2.5 * a_grid)]
        for idx_cb, (cx_c, cy_c) in enumerate(centros_cubo):
            vs = []
            for kv in range(6):
                ang_v = math.radians(30.0 + 60.0 * kv)
                vs.append((cx_c + a_grid * math.cos(ang_v), cy_c + a_grid * math.sin(ang_v)))
            faces_3 = [
                ([(cx_c, cy_c), vs[0], vs[1], vs[2]], 0, 0.0),    # Topo
                ([(cx_c, cy_c), vs[2], vs[3], vs[4]], 1, 120.0),  # Esquerda
                ([(cx_c, cy_c), vs[4], vs[5], vs[0]], 2, 240.0),  # Direita
            ]
            for poly_f, face_i, rot_f in faces_3:
                pecas.append({
                    "pts_mm": _encolher_poligono_simples(poly_f, 0.5 * g),
                    "row": face_i,
                    "col": idx_cb,
                    "face_cubo": face_i,
                    "rot_deg": rot_f,
                    "foto_idx": face_i % n_fotos,
                })
                for ie in range(4):
                    juntas_1.append((poly_f[ie], poly_f[(ie + 1) % 4]))

    elif padrao == "triangulo":
        g = gh
        sx = w_in + g
        sy = h_in + g
        cw = sx
        ch = 2.0 * sy
        tris = [
            ([(0.0, 0.0), (sx, 0.0), (0.5 * sx, sy)], 0, 0, 0.0),
            ([(0.5 * sx, sy), (sx, 0.0), (1.5 * sx, sy)], 0, 1, 180.0),
            ([(0.5 * sx, sy), (1.5 * sx, sy), (sx, 2.0 * sy)], 1, 0, 0.0),
            ([(0.0, 2.0 * sy), (0.5 * sx, sy), (sx, 2.0 * sy)], 1, 1, 180.0),
        ]
        for idx_t, (pt_t, r_t, c_t, rot_t) in enumerate(tris):
            pecas.append({
                "pts_mm": _encolher_poligono_simples(pt_t, 0.5 * g),
                "row": r_t, "col": c_t, "rot_deg": rot_t, "foto_idx": idx_t % n_fotos,
            })
        juntas_1.extend([
            ((0.0, 0.0), (cw, 0.0)),
            ((0.0, sy), (cw, sy)),
            ((0.0, 0.0), (sx, 2.0 * sy)),
            ((sx, 0.0), (0.0, 2.0 * sy)),
        ])

    elif padrao == "octogono_tozinho":
        g = gh
        if abs(w_in - h_in) > 2.0:
            encaixa = False
            lado_oct = min(w_in, h_in)
            aviso = u"No Octógono com tozinho, a peça base é quadrada (usando {:.1f}×{:.1f} cm).".format(
                lado_oct / 10.0, lado_oct / 10.0
            )
        else:
            lado_oct = w_in
        passo = lado_oct + g
        cw = ch = passo
        cg = 0.5 * passo * (2.0 - math.sqrt(2.0))
        poly_oct = [
            (cg, 0.0), (passo - cg, 0.0), (passo, cg), (passo, passo - cg),
            (passo - cg, passo), (cg, passo), (0.0, passo - cg), (0.0, cg),
        ]
        poly_toz = [(0.0, -cg), (cg, 0.0), (0.0, cg), (-cg, 0.0)]
        pecas.append({
            "pts_mm": _encolher_poligono_simples(poly_oct, 0.5 * g),
            "row": 0, "col": 0, "rot_deg": 0.0, "foto_idx": 0,
        })
        pecas.append({
            "pts_mm": _encolher_poligono_simples(poly_toz, 0.5 * g),
            "row": 1, "col": 1, "rot_deg": 45.0, "foto_idx": 1 % n_fotos,
        })
        for io in range(len(poly_oct)):
            juntas_1.append((poly_oct[io], poly_oct[(io + 1) % len(poly_oct)]))

    elif padrao == "intertravado_16":
        g = min(gh, gv) if (gh > 0 and gv > 0) else max(gh, gv)
        sx = max(w_in, h_in) + gv
        sy = min(w_in, h_in) + gh
        cw = sx
        ch = 2.0 * sy
        for r_i, x0_p in ((0, 0.0), (1, 0.5 * sx)):
            poly_16 = _poligono_paver_16(x0_p, r_i * sy, sx, sy)
            pecas.append({
                "pts_mm": _encolher_poligono_simples(poly_16, 0.5 * g),
                "row": r_i, "col": 0, "rot_deg": 0.0, "foto_idx": r_i % n_fotos,
            })
            for ip in range(len(poly_16)):
                juntas_1.append((poly_16[ip], poly_16[(ip + 1) % len(poly_16)]))

    elif padrao == "amarelinha":
        g = gh
        if abs(w_in - h_in) > 2.0:
            encaixa = False
            aviso = u"Na Amarelinha, a peça informada é o quadrado grande (usando {:.1f}×{:.1f} cm).".format(
                min(w_in, h_in) / 10.0, min(w_in, h_in) / 10.0
            )
        lado_g = min(w_in, h_in)
        u_mod = 0.5 * (lado_g + g)
        cw = ch = 5.0 * u_mod
        idx_p = 0
        for k_a in range(5):
            bx = ((2 * k_a) % 5) * u_mod
            by = (k_a % 5) * u_mod
            # Quadrado grande (2x2 modulos)
            pecas.append({
                "pts_mm": _retangulo_pts(bx + 0.5 * g, by + 0.5 * g, 2.0 * u_mod - g, 2.0 * u_mod - g),
                "row": k_a, "col": 0, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
            })
            idx_p += 1
            for a_pt, b_pt in (
                ((bx, by), (bx + 2.0 * u_mod, by)),
                ((bx + 2.0 * u_mod, by), (bx + 2.0 * u_mod, by + 2.0 * u_mod)),
                ((bx + 2.0 * u_mod, by + 2.0 * u_mod), (bx, by + 2.0 * u_mod)),
                ((bx, by + 2.0 * u_mod), (bx, by)),
            ):
                juntas_1.append((a_pt, b_pt))

            # Quadrado pequeno (1x1 modulo)
            sx_p = ((2 * k_a + 2) % 5) * u_mod
            sy_p = by
            pecas.append({
                "pts_mm": _retangulo_pts(sx_p + 0.5 * g, sy_p + 0.5 * g, u_mod - g, u_mod - g),
                "row": k_a, "col": 1, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
            })
            idx_p += 1
            for a_pt, b_pt in (
                ((sx_p, sy_p), (sx_p + u_mod, sy_p)),
                ((sx_p + u_mod, sy_p), (sx_p + u_mod, sy_p + u_mod)),
                ((sx_p + u_mod, sy_p + u_mod), (sx_p, sy_p + u_mod)),
                ((sx_p, sy_p + u_mod), (sx_p, sy_p)),
            ):
                juntas_1.append((a_pt, b_pt))

    elif padrao == "cata_vento":
        g = gh
        curto_u = min(w_in, h_in) + g
        longo_u = max(w_in, h_in) + g
        if longo_u - curto_u < 10.0:
            longo_u = 2.0 * curto_u
        cw = ch = longo_u + curto_u
        miolo_u = longo_u - curto_u
        rects_cv = [
            (0.0, 0.0, longo_u, curto_u, 0.0, 0, 0),
            (longo_u, 0.0, curto_u, longo_u, 90.0, 0, 1),
            (curto_u, longo_u, longo_u, curto_u, 180.0, 1, 1),
            (0.0, curto_u, curto_u, longo_u, 270.0, 1, 0),
            (curto_u, curto_u, miolo_u, miolo_u, 0.0, 2, 2),
        ]
        for idx_p, (rx, ry, rw, rh, rot_d, ri, ci) in enumerate(rects_cv):
            pecas.append({
                "pts_mm": _retangulo_pts(rx + 0.5 * g, ry + 0.5 * g, rw - g, rh - g),
                "row": ri, "col": ci, "rot_deg": rot_d, "foto_idx": idx_p % n_fotos,
            })
            juntas_1.extend([
                ((rx, ry), (rx + rw, ry)),
                ((rx + rw, ry), (rx + rw, ry + rh)),
                ((rx + rw, ry + rh), (rx, ry + rh)),
                ((rx, ry + rh), (rx, ry)),
            ])

    elif padrao == "irregular":
        # 16 pedras poligonais trivalentes (zero cruzes de 4 cantos) com vertices numa malha racional 24x24
        g = gh
        cw = 4.0 * (w_in + g)
        ch = 4.0 * (h_in + g)
        ux_g = cw / 24.0
        uy_g = ch / 24.0
        costuras = {}
        for r_s in range(4):
            for k_s in range(8):
                jx = rng.choice([-1, 0, 1])
                jy = rng.choice([-1, 0, 1])
                dente = 1 if ((k_s + r_s) % 2 == 0) else -1
                costuras[(r_s, k_s)] = (3 * k_s + jx, 6 * r_s + dente * 0.65 + jy * 0.55)

        def _v_costura(r_idx, k_idx):
            r_m = r_idx % 4
            volta_y = (r_idx // 4) * 24.0
            k_m = k_idx % 8
            volta_x = (k_idx // 8) * 24.0
            bx_g, by_g = costuras[(r_m, k_m)]
            return ((bx_g + volta_x) * ux_g, (by_g + volta_y) * uy_g)

        idx_p = 0
        for r_i in range(4):
            off_k = 0 if (r_i % 2 == 0) else 1
            for c_i in range(4):
                k0 = 2 * c_i + off_k
                poly_st = [
                    _v_costura(r_i, k0),
                    _v_costura(r_i, k0 + 1),
                    _v_costura(r_i, k0 + 2),
                    _v_costura(r_i + 1, k0 + 2),
                    _v_costura(r_i + 1, k0 + 1),
                    _v_costura(r_i + 1, k0),
                ]
                pecas.append({
                    "pts_mm": _encolher_poligono_simples(poly_st, 0.5 * g),
                    "row": r_i, "col": c_i, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
                for ie in range(len(poly_st)):
                    juntas_1.append((poly_st[ie], poly_st[(ie + 1) % len(poly_st)]))

    elif padrao == "pedra_retangulos":
        g = gh
        longo = max(w_in, h_in)
        mod_u = (longo + g) / 3.0
        cw = ch = 6.0 * mod_u
        blocos = _empacotar_modulos_sem_cruz(6, rng, favorecer_grandes=True)
        idx_p = 0
        for mx, my, mw, mh in blocos:
            rx = mx * mod_u
            ry = my * mod_u
            rw = mw * mod_u
            rh = mh * mod_u
            # Corta diagonalmente cerca de 35% das pedras maiores (>= 2x2)
            if mw >= 2 and mh >= 2 and rng.random() < 0.38:
                if rng.randint(0, 1) == 0:
                    t1 = [(rx, ry), (rx + rw, ry), (rx + rw, ry + rh)]
                    t2 = [(rx, ry), (rx + rw, ry + rh), (rx, ry + rh)]
                else:
                    t1 = [(rx, ry), (rx + rw, ry), (rx, ry + rh)]
                    t2 = [(rx + rw, ry), (rx + rw, ry + rh), (rx, ry + rh)]
                for pt_tri in (t1, t2):
                    pecas.append({
                        "pts_mm": _encolher_poligono_simples(pt_tri, 0.5 * g),
                        "row": my, "col": mx, "rot_deg": 0.0, "foto_idx": idx_p % n_fotos,
                    })
                    idx_p += 1
                    for ie in range(3):
                        juntas_1.append((pt_tri[ie], pt_tri[(ie + 1) % 3]))
            else:
                pecas.append({
                    "pts_mm": _retangulo_pts(rx + 0.5 * g, ry + 0.5 * g, rw - g, rh - g),
                    "row": my, "col": mx, "rot_deg": 90.0 if mh > mw else 0.0, "foto_idx": idx_p % n_fotos,
                })
                idx_p += 1
                juntas_1.extend([
                    ((rx, ry), (rx + rw, ry)),
                    ((rx + rw, ry), (rx + rw, ry + rh)),
                    ((rx + rw, ry + rh), (rx, ry + rh)),
                    ((rx, ry + rh), (rx, ry)),
                ])

    elif padrao == "cacos":
        # Cacos: pedras quebradas por retas continuas periodicas que atravessam varias pecas
        g = gh
        cw = 3.0 * (w_in + g)
        ch = 3.0 * (h_in + g)
        fx = rng.choice([4.0, 5.0, 7.0, 8.0]) / 12.0
        fy = rng.choice([4.0, 5.0, 7.0, 8.0]) / 12.0
        off_d1 = rng.choice([2.0, 3.0, 9.0, 10.0]) / 12.0
        off_d2 = rng.choice([3.0, 4.0, 8.0, 9.0]) / 12.0

        planos_corte = [
            (1.0, 0.0, fx * cw),
            (0.0, 1.0, fy * ch),
        ]
        # Familias diagonais periodicas (ch*x - cw*y = c) e (ch*x + cw*y = d)
        for k_d in (-1, 0, 1):
            planos_corte.append((ch, -cw, (k_d + off_d1) * cw * ch))
        for k_d in (0, 1, 2):
            planos_corte.append((ch, cw, (k_d + off_d2) * cw * ch))

        fragmentos = [[(0.0, 0.0), (cw, 0.0), (cw, ch), (0.0, ch)]]
        for nx_c, ny_c, c_lim in planos_corte:
            novos_frag = []
            for fg_poly in fragmentos:
                p_pos = _cortar_poligono_semiplano(fg_poly, nx_c, ny_c, c_lim, True)
                p_neg = _cortar_poligono_semiplano(fg_poly, nx_c, ny_c, c_lim, False)
                if p_pos and p_neg:
                    # Evita estilhaços minusculos menores que 12% da peca media
                    min_area = 0.015 * cw * ch
                    ok_areas = True
                    for cand_p in (p_pos, p_neg):
                        soma_area = 0.0
                        n_pts = len(cand_p)
                        for i in range(n_pts):
                            x_i, y_i = cand_p[i]
                            x_j, y_j = cand_p[(i + 1) % n_pts]
                            soma_area += (x_i * y_j) - (x_j * y_i)
                        a2 = abs(soma_area) * 0.5
                        if a2 < min_area:
                            ok_areas = False
                            break
                    if ok_areas:
                        novos_frag.extend([p_pos, p_neg])
                    else:
                        novos_frag.append(fg_poly)
                else:
                    novos_frag.append(fg_poly)
            fragmentos = novos_frag

        for idx_c, fg_poly in enumerate(fragmentos):
            pecas.append({
                "pts_mm": _encolher_poligono_simples(fg_poly, 0.5 * g),
                "row": idx_c // 4,
                "col": idx_c % 4,
                "rot_deg": 0.0,
                "foto_idx": idx_c % n_fotos,
            })
            for ie in range(len(fg_poly)):
                juntas_1.append((fg_poly[ie], fg_poly[(ie + 1) % len(fg_poly)]))

    else:
        # Fallback alinhado
        return construir_paginacao(
            padrao="alinhado",
            largura_mm=w_in,
            altura_mm=h_in,
            junta_h_mm=gh,
            junta_v_mm=gv,
            semente=semente,
        )

    tem_junta = (gh > 1e-4) or (gv > 1e-4)
    juntas_2 = _arestas_pecas(pecas) if tem_junta else list(juntas_1)

    celula = {
        "padrao": padrao,
        "valido": True,
        "encaixa_hachura": encaixa,
        "aviso_encaixe": aviso,
        "cell_w_mm": float(cw),
        "cell_h_mm": float(ch),
        "pecas": pecas,
        "juntas_1linha": juntas_1,
        "juntas_2linhas": juntas_2,
        "sem_hachura": sem_hachura,
    }
    if int(giro_90_passos or 0) % 4 != 0:
        celula = _rotacionar_celula_90(celula, int(giro_90_passos))
    return celula


# ==============================================================================
# 3. MOTOR ALGEBRICO UNIVERSAL DE HACHURAS (.PAT E FILLGRID) VIA LEMA DE BEZOUT
# ==============================================================================

def _aproximar_racional_simples(val, max_den=24, tol=1e-3):
    """Encontra p/q simples proximo de val."""
    melhor_p, melhor_q = int(round(val)), 1
    melhor_err = abs(val - melhor_p)
    if melhor_err <= tol:
        return melhor_p, 1
    for q in range(1, max_den + 1):
        p = int(round(val * q))
        err = abs(val - (float(p) / float(q)))
        if err < melhor_err - 1e-9:
            melhor_p, melhor_q, melhor_err = p, q, err
            if err <= tol:
                break
    g = _gcd_int(melhor_p, melhor_q)
    return melhor_p // g, melhor_q // g


def _vetor_periodo_primitivo(dx, dy, cw, ch):
    """Determina inteiros coprimos (p, q) tais que a direcao (dx, dy) eh paralela a (p*cw, q*ch)."""
    if abs(dy) <= 1e-6:
        return (1, 0)
    if abs(dx) <= 1e-6:
        return (0, 1)
    rx = dx / float(cw)
    ry = dy / float(ch)
    p, q = _aproximar_racional_simples(rx / ry, max_den=24)
    if q < 0:
        p, q = -p, -q
    # Normaliza o semiplano canonico: q > 0, ou (q == 0 e p > 0)
    if q == 0:
        return (1, 0)
    if p == 0:
        return (0, 1)
    g = _gcd_int(p, q)
    return (p // g, q // g)


def _fundir_intervalos_periodicos(intervalos, periodo, tol=1e-2):
    """Funde lista de intervalos (s0, s1) com 0 <= s0 < periodo e s1 > s0 no circulo de circunferencia periodo."""
    if not intervalos:
        return []
    # Desdobra intervalos que cruzam periodo para facilitar uniao linear em [0, 2*periodo)
    pedacos = []
    for a, b in intervalos:
        comp = float(b) - float(a)
        if comp >= periodo - tol:
            return [(0.0, float(periodo))]
        a_mod = float(a) % periodo
        if a_mod + comp <= periodo + tol:
            pedacos.append([a_mod, min(periodo, a_mod + comp)])
        else:
            pedacos.append([a_mod, periodo])
            pedacos.append([0.0, (a_mod + comp) - periodo])

    pedacos.sort(key=lambda iv: iv[0])
    unidos = [pedacos[0]]
    for ini, fim in pedacos[1:]:
        if ini <= unidos[-1][1] + tol:
            unidos[-1][1] = max(unidos[-1][1], fim)
        else:
            unidos.append([ini, fim])

    # Se o ultimo toca o final do periodo e o primeiro comeca em 0, funde atraves da costura!
    if len(unidos) >= 2 and unidos[0][0] <= tol and unidos[-1][1] >= periodo - tol:
        novo_ini = unidos[-1][0]
        novo_fim = periodo + unidos[0][1]
        meio = unidos[1:-1]
        meio.append([novo_ini, novo_fim])
        unidos = meio

    total = 0.0
    for iv in unidos:
        total += iv[1] - iv[0]
    if total >= periodo - tol:
        return [(0.0, float(periodo))]
    return [(iv[0], iv[1]) for iv in unidos if (iv[1] - iv[0]) > tol]


def converter_celula_para_linhas_pat(celula, duas_linhas=False):
    """Converte os segmentos de junta da celula periodica em familias de linhas .pat / FillGrid:
    Cada item retornado eh um dict:
      {
        "angle_deg": float,
        "x0_mm": float,
        "y0_mm": float,
        "shift_mm": float,
        "offset_mm": float,
        "segments_mm": [dash1, -gap1, ...]  # vazio [] = linha continua!
      }
    """
    if not celula or celula.get("sem_hachura"):
        return []
    cw = float(celula["cell_w_mm"])
    ch = float(celula["cell_h_mm"])
    if cw <= 1e-3 or ch <= 1e-3:
        return []

    brutos = celula.get("juntas_2linhas") if duas_linhas else celula.get("juntas_1linha")
    if not brutos:
        return []

    # Agrupa segmentos por direcao primitiva (p, q) e por posicao normal c_mod = (A . n_hat) mod offset
    grupos_pq = {}
    for pt_a, pt_b in brutos:
        dx = float(pt_b[0]) - float(pt_a[0])
        dy = float(pt_b[1]) - float(pt_a[1])
        comp = math.hypot(dx, dy)
        if comp <= 1e-3:
            continue
        pq = _vetor_periodo_primitivo(dx, dy, cw, ch)
        grupos_pq.setdefault(pq, []).append((pt_a, pt_b, comp))

    linhas_out = []
    for (p, q), lista_segs in sorted(grupos_pq.items()):
        tx = p * cw
        ty = q * ch
        lt = math.hypot(tx, ty)
        if lt <= 1e-4:
            continue
        ux = tx / lt
        uy = ty / lt
        nx = -uy
        ny = ux
        ang_deg = math.degrees(math.atan2(uy, ux)) % 360.0

        # Bezout: p * sz - q * r = 1  =>  p * sz + (-q) * r = 1
        g_bz, sz_bz, r_bz = _egcd_int(p, -q)
        if g_bz < 0:
            sz_bz, r_bz = -sz_bz, -r_bz
        vx = r_bz * cw
        vy = sz_bz * ch
        offset = (cw * ch) / lt
        shift = (vx * ux + vy * uy) % lt

        # Sub-agrupa segmentos pela coordenada normal c_mod in [0, offset)
        tol_n = 1e-2
        familias_n = []
        for pt_a, pt_b, comp in lista_segs:
            ax, ay = float(pt_a[0]), float(pt_a[1])
            bx, by = float(pt_b[0]), float(pt_b[1])
            c_val = (ax * nx + ay * ny) % offset
            if abs(c_val - offset) <= tol_n:
                c_val = 0.0
            proj_a = ax * ux + ay * uy
            proj_b = bx * ux + by * uy
            s_ini = min(proj_a, proj_b)
            s_fim = s_ini + comp

            achou = None
            for fam in familias_n:
                diff_c = abs(fam["c"] - c_val)
                diff_c = min(diff_c, offset - diff_c)
                if diff_c <= tol_n:
                    achou = fam
                    break
            if achou is None:
                achou = {"c": c_val, "ivs": []}
                familias_n.append(achou)
            achou["ivs"].append((s_ini, s_fim))

        familias_n.sort(key=lambda f: f["c"])
        continuas_c = []
        nao_continuas = []
        for fam in familias_n:
            c_n = fam["c"]
            ivs = _fundir_intervalos_periodicos(fam["ivs"], lt)
            if not ivs:
                continue
            if len(ivs) == 1 and (ivs[0][1] - ivs[0][0]) >= lt - 1e-2:
                continuas_c.append(c_n)
            else:
                nao_continuas.append((c_n, ivs))

        # Coalesce N linhas continuas igualmente espacadas (ex.: transpassado 1/2, 1/3, florao 2x2, aleatorio 3x3)
        m_cont = len(continuas_c)
        if m_cont > 1:
            sub_off = offset / float(m_cont)
            c0_base = continuas_c[0]
            equidistantes = all(
                abs((continuas_c[k_c] - c0_base) - k_c * sub_off) <= 2e-2
                for k_c in range(1, m_cont)
            )
            if equidistantes and sub_off > 1e-3:
                linhas_out.append({
                    "angle_deg": ang_deg,
                    "x0_mm": c0_base * nx,
                    "y0_mm": c0_base * ny,
                    "shift_mm": 0.0,
                    "offset_mm": sub_off,
                    "segments_mm": [],
                })
                continuas_c = []

        for c_n in continuas_c:
            linhas_out.append({
                "angle_deg": ang_deg,
                "x0_mm": c_n * nx,
                "y0_mm": c_n * ny,
                "shift_mm": 0.0,
                "offset_mm": offset,
                "segments_mm": [],
            })

        for c_n, ivs in nao_continuas:
            if True:
                # Verifica se os N intervalos sao igualmente espacados com periodo lt / N!
                n_iv = len(ivs)
                simplificou = False
                if n_iv > 1 and (lt % 1.0 == 0.0 or True):
                    sub_lt = lt / float(n_iv)
                    d0 = ivs[0][1] - ivs[0][0]
                    s0_base = ivs[0][0]
                    todos_iguais = True
                    for k_iv in range(1, n_iv):
                        dk = ivs[k_iv][1] - ivs[k_iv][0]
                        sk_esp = (s0_base + k_iv * sub_lt) % lt
                        diff_s = abs((ivs[k_iv][0] % lt) - sk_esp)
                        diff_s = min(diff_s, lt - diff_s)
                        if abs(dk - d0) > 2e-2 or diff_s > 2e-2:
                            todos_iguais = False
                            break
                    if todos_iguais and sub_lt > d0 + 1e-3:
                        x0 = c_n * nx + (s0_base % sub_lt) * ux
                        y0 = c_n * ny + (s0_base % sub_lt) * uy
                        linhas_out.append({
                            "angle_deg": ang_deg,
                            "x0_mm": x0,
                            "y0_mm": y0,
                            "shift_mm": shift % sub_lt,
                            "offset_mm": offset,
                            "segments_mm": [d0, -(sub_lt - d0)],
                        })
                        simplificou = True

                if not simplificou:
                    # Emite em blocos de ate 3 pares (dash, -gap) por linha .pat (limite de 6 segmentos do formato .pat)
                    ivs_ord = sorted([(iv[0] % lt, iv[1] - iv[0]) for iv in ivs], key=lambda t: t[0])
                    for i_chunk in range(0, len(ivs_ord), 3):
                        bloco = ivs_ord[i_chunk:i_chunk + 3]
                        s_orig = bloco[0][0]
                        x0 = c_n * nx + s_orig * ux
                        y0 = c_n * ny + s_orig * uy
                        segs_pat = []
                        for idx_b, (s_b, comp_b) in enumerate(bloco):
                            segs_pat.append(comp_b)
                            if idx_b + 1 < len(bloco):
                                prox_s = bloco[idx_b + 1][0]
                                gap = prox_s - (s_b + comp_b)
                            else:
                                gap = (s_orig + lt) - (s_b + comp_b)
                            segs_pat.append(-max(1e-3, gap))
                        linhas_out.append({
                            "angle_deg": ang_deg,
                            "x0_mm": x0,
                            "y0_mm": y0,
                            "shift_mm": shift,
                            "offset_mm": offset,
                            "segments_mm": segs_pat,
                        })

    return linhas_out


def gerar_texto_pat(nome_padrao, descricao, linhas_pat, tipo="MODEL", escala=1.0):
    """Formata um arquivo .pat completo compativel com Autodesk Revit e AutoCAD."""
    nm = re.sub(r"[,;\r\n]", " ", unicode(nome_padrao or u"AutoBIM_Padrao")).strip()
    desc = re.sub(r"[\r\n]", " ", unicode(descricao or nm)).strip()
    tp = "DRAFTING" if unicode(tipo).upper() == "DRAFTING" else "MODEL"
    esc = float(escala) if float(escala) > 0 else 1.0

    linhas_txt = [
        u";%VERSION=3.0",
        u";%UNITS=MM",
        u";Gerado por AutoBIM - Criador de Materiais",
        u"*{}, {}".format(nm, desc),
        u";%TYPE={}".format(tp),
    ]
    for ln in (linhas_pat or []):
        ang = float(ln["angle_deg"])
        x0 = float(ln["x0_mm"]) * esc
        y0 = float(ln["y0_mm"]) * esc
        sh = float(ln["shift_mm"]) * esc
        of = float(ln["offset_mm"]) * esc
        segs = [float(s) * esc for s in ln.get("segments_mm", [])]
        base_cols = [
            u"{:.6f}".format(ang).rstrip(u"0").rstrip(u"."),
            u"{:.6f}".format(x0).rstrip(u"0").rstrip(u"."),
            u"{:.6f}".format(y0).rstrip(u"0").rstrip(u"."),
            u"{:.6f}".format(sh).rstrip(u"0").rstrip(u"."),
            u"{:.6f}".format(of).rstrip(u"0").rstrip(u"."),
        ]
        for s_v in segs:
            txt_s = u"{:.6f}".format(s_v).rstrip(u"0").rstrip(u".")
            if txt_s in (u"-0", u""):
                txt_s = u"0"
            base_cols.append(txt_s)
        linhas_txt.append(u", ".join([c if c != u"-0" else u"0" for c in base_cols]))
    return u"\r\n".join(linhas_txt) + u"\r\n"


def exportar_arquivos_pat(pasta_saida, slug_base, nome_hachura, linhas_pat_modelo):
    """Grava os dois arquivos .pat na pasta de texturas: modelo (1:1) e desenho (1:50)."""
    if not os.path.isdir(pasta_saida):
        os.makedirs(pasta_saida)
    slug = _slug_arquivo(slug_base)
    path_mod = os.path.join(pasta_saida, slug + u"_hachura_modelo.pat")
    path_des = os.path.join(pasta_saida, slug + u"_hachura_desenho_1-50.pat")

    txt_mod = gerar_texto_pat(nome_hachura, nome_hachura, linhas_pat_modelo, tipo="MODEL", escala=1.0)
    nm_des = unicode(nome_hachura) + u" - desenho 1-50"
    txt_des = gerar_texto_pat(nm_des, nm_des, linhas_pat_modelo, tipo="DRAFTING", escala=0.02)

    with codecs.open(path_mod, "w", encoding="utf-8") as f:
        f.write(txt_mod)
    with codecs.open(path_des, "w", encoding="utf-8") as f:
        f.write(txt_des)
    return path_mod, path_des


def parse_texto_pat(texto_pat):
    """Interpreta o conteudo de um arquivo .pat (AutoCAD / Revit), suportando multiplos padroes."""
    unidades_globais = None
    tipo_atual = None
    padroes = []
    atual = None

    for raw_ln in unicode(texto_pat or u"").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        up = ln.upper()
        if up.startswith(u";%UNITS="):
            val_u = up.split(u"=", 1)[1].strip()
            if u"MM" in val_u or u"MILLI" in val_u:
                unidades_globais = "MM"
            elif u"INCH" in val_u:
                unidades_globais = "INCH"
            continue
        if up.startswith(u";%TYPE="):
            val_t = up.split(u"=", 1)[1].strip()
            if u"MODEL" in val_t:
                tipo_atual = "MODEL"
            elif u"DRAFT" in val_t:
                tipo_atual = "DRAFTING"
            if atual is not None and atual["type"] is None:
                atual["type"] = tipo_atual
            continue
        if ln.startswith(u";"):
            continue
        if ln.startswith(u"*"):
            corpo = ln[1:].strip()
            if u"," in corpo:
                nm_p, desc_p = corpo.split(u",", 1)
            else:
                nm_p, desc_p = corpo, corpo
            atual = {
                "name": nm_p.strip(),
                "description": desc_p.strip(),
                "units": unidades_globais,
                "type": tipo_atual,
                "lines": [],
            }
            padroes.append(atual)
            tipo_atual = None
            continue
        if atual is not None:
            # Remove comentarios inline apos ';'
            if u";" in ln:
                ln = ln.split(u";", 1)[0].strip()
            cols = [c.strip() for c in ln.split(u",") if c.strip() != u""]
            if len(cols) >= 5:
                try:
                    nums = [float(c) for c in cols]
                except Exception:
                    continue
                atual["lines"].append({
                    "angle_deg": nums[0],
                    "x0_raw": nums[1],
                    "y0_raw": nums[2],
                    "shift_raw": nums[3],
                    "offset_raw": nums[4],
                    "segments_raw": nums[5:],
                })

    return {"units": unidades_globais, "patterns": padroes}


def normalizar_padrao_pat_para_mm(padrao_parsed, unidade_forcada=None, tipo_forcado=None):
    """Converte um padrao lido por parse_texto_pat para milimetros e verifica densidade segura para o Revit."""
    un = (unidade_forcada or padrao_parsed.get("units") or "MM").upper()
    tp = (tipo_forcado or padrao_parsed.get("type") or "MODEL").upper()
    fator_mm = 25.4 if un == "INCH" else 1.0

    linhas_mm = []
    menor_offset = 1e9
    for ln in padrao_parsed.get("lines", []):
        off_mm = abs(float(ln["offset_raw"])) * fator_mm
        if off_mm <= 1e-4:
            continue
        menor_offset = min(menor_offset, off_mm)
        linhas_mm.append({
            "angle_deg": float(ln["angle_deg"]),
            "x0_mm": float(ln["x0_raw"]) * fator_mm,
            "y0_mm": float(ln["y0_raw"]) * fator_mm,
            "shift_mm": float(ln["shift_raw"]) * fator_mm,
            "offset_mm": off_mm,
            "segments_mm": [float(s) * fator_mm for s in ln.get("segments_raw", [])],
        })

    # Em hachura de MODELO, offsets menores que 1.0 mm ou > 300 linhas geram borrao/lentidao no Revit
    muito_densa = False
    motivo_densidade = u""
    if tp == "MODEL":
        if menor_offset < 1.0 and linhas_mm:
            muito_densa = True
            motivo_densidade = u"Espaçamento entre linhas ({:.2f} mm) é menor que 1,0 mm para hachura de Modelo (sugestão: importar como Desenho ou verificar se a unidade é Polegada).".format(
                menor_offset
            )
        elif len(linhas_mm) > 250:
            muito_densa = True
            motivo_densidade = u"O padrão contém {} famílias de linhas, acima do limite recomendado para planta.".format(
                len(linhas_mm)
            )

    return {
        "name": padrao_parsed.get("name") or u"AutoBIM_Importado",
        "type": tp,
        "units": un,
        "lines_mm": linhas_mm,
        "muito_densa": muito_densa,
        "motivo_densidade": motivo_densidade,
    }


# ==============================================================================
# 4. GERADOR PROCEDURAL DE TEXTURAS PBR SEAMLESS (COR, RELEVO, NORMAL, LUZ)
# ==============================================================================

def _escrever_png_rgb_puro(caminho, largura, altura, bytes_rgb):
    """Gravador PNG 24-bit RGB 100% Python puro (zlib + struct) sem dependencias externas."""
    w = int(largura)
    h = int(altura)
    stride = w * 3
    linhas_raw = bytearray()
    mv = memoryview(bytes_rgb)
    for y in range(h):
        linhas_raw.append(0)  # Filter type 0 (None)
        ini = y * stride
        linhas_raw.extend(mv[ini:ini + stride])

    def _chunk(tag, dados):
        crc = zlib.crc32(tag + dados) & 0xFFFFFFFF
        return struct.pack(">I", len(dados)) + tag + dados + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(linhas_raw), 6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )
    if caminho:
        pasta = os.path.dirname(os.path.abspath(caminho))
        if pasta and not os.path.isdir(pasta):
            os.makedirs(pasta)
        with open(caminho, "wb") as f:
            f.write(png_bytes)
    return png_bytes


def _ponto_dentro_poligono_e_dist_borda(px, py, pts):
    """Retorna (dentro: bool, dist_min_aresta: float) para um poligono convexo ou simples."""
    dentro = False
    n = len(pts)
    d_min_sq = 1e18
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
            dentro = not dentro
        dx = xj - xi
        dy = yj - yi
        l2 = dx * dx + dy * dy
        if l2 <= 1e-12:
            t = 0.0
        else:
            t = max(0.0, min(1.0, ((px - xi) * dx + (py - yi) * dy) / l2))
        proj_x = xi + t * dx
        proj_y = yi + t * dy
        dsq = (px - proj_x) ** 2 + (py - proj_y) ** 2
        if dsq < d_min_sq:
            d_min_sq = dsq
        j = i
    if d_min_sq <= 1e-12:
        return True, 0.0
    return dentro, math.sqrt(d_min_sq)


def _calcular_normal_e_luz_de_heightmap(buf_cor, buf_h, w, h, intensidade=0.5, ang_luz_elev_deg=45.0):
    """Gera (bytes_normal_rgb, bytes_previa_luz_rgb) com wraparound periodico seamless."""
    n_pix = w * h
    norm_rgb = bytearray(n_pix * 3)
    luz_rgb = bytearray(n_pix * 3)
    forca = max(0.0, min(2.0, float(intensidade) * 4.0))

    el = math.radians(float(ang_luz_elev_deg))
    az = math.radians(135.0)
    lx = math.cos(el) * math.cos(az)
    ly = math.cos(el) * math.sin(az)
    lz = math.sin(el)

    for y in range(h):
        ym = (y - 1) % h
        yp = (y + 1) % h
        row_off = y * w
        row_m = ym * w
        row_p = yp * w
        for x in range(w):
            xm = (x - 1) % w
            xp = (x + 1) % w
            # Diferencas centrais periodicas
            dh_dx = (buf_h[row_off + xp] - buf_h[row_off + xm]) / 255.0
            dh_dy = (buf_h[row_m + x] - buf_h[row_p + x]) / 255.0
            nx = -dh_dx * forca
            ny = -dh_dy * forca
            nz = 1.0
            inv_l = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            nx *= inv_l
            ny *= inv_l
            nz *= inv_l

            idx3 = (row_off + x) * 3
            norm_rgb[idx3] = max(0, min(255, int(round((nx * 0.5 + 0.5) * 255.0))))
            norm_rgb[idx3 + 1] = max(0, min(255, int(round((ny * 0.5 + 0.5) * 255.0))))
            norm_rgb[idx3 + 2] = max(0, min(255, int(round((nz * 0.5 + 0.5) * 255.0))))

            dot = max(0.15, nx * lx + ny * ly + nz * lz)
            ganho = min(1.35, 0.35 + 0.95 * dot)
            luz_rgb[idx3] = max(0, min(255, int(round(buf_cor[idx3] * ganho))))
            luz_rgb[idx3 + 1] = max(0, min(255, int(round(buf_cor[idx3 + 1] * ganho))))
            luz_rgb[idx3 + 2] = max(0, min(255, int(round(buf_cor[idx3 + 2] * ganho))))

    return norm_rgb, luz_rgb


def _dimensoes_bitmap_proporcionais(cw_mm, ch_mm, res_max_px):
    rmax = max(64, min(4096, int(res_max_px or 1024)))
    if cw_mm >= ch_mm:
        iw = rmax
        ih = max(64, int(round(rmax * (float(ch_mm) / float(cw_mm)))))
    else:
        ih = rmax
        iw = max(64, int(round(rmax * (float(cw_mm) / float(ch_mm)))))
    return iw, ih


def _gerar_campo_ruido_periodico_2d(bw, bh, nx_g, ny_g, semente_oct):
    """Sintetiza um campo 2D periodico suave em [-1, +1] de dimensao bw x bh via interpolacao Hermite 1D pre-calculada."""
    rng_o = random.Random(int(semente_oct) & 0x7FFFFFFF)
    grade = [rng_o.uniform(-1.0, 1.0) for _ in range(nx_g * ny_g)]

    ix0_t = [0] * bw
    ix1_t = [0] * bw
    tx_t = [0.0] * bw
    for x in range(bw):
        fx = (float(x) / float(bw)) * nx_g
        i0 = int(fx) % nx_g
        t = fx - int(fx)
        ix0_t[x] = i0
        ix1_t[x] = (i0 + 1) % nx_g
        tx_t[x] = t * t * (3.0 - 2.0 * t)

    iy0_t = [0] * bh
    iy1_t = [0] * bh
    ty_t = [0.0] * bh
    for y in range(bh):
        fy = (float(y) / float(bh)) * ny_g
        j0 = int(fy) % ny_g
        t = fy - int(fy)
        iy0_t[y] = j0 * nx_g
        iy1_t[y] = ((j0 + 1) % ny_g) * nx_g
        ty_t[y] = t * t * (3.0 - 2.0 * t)

    out = [0.0] * (bw * bh)
    for y in range(bh):
        r0 = iy0_t[y]
        r1 = iy1_t[y]
        ty = ty_t[y]
        um_ty = 1.0 - ty
        off = y * bw
        for x in range(bw):
            c0 = ix0_t[x]
            c1 = ix1_t[x]
            tx = tx_t[x]
            v0 = grade[r0 + c0] * (1.0 - tx) + grade[r0 + c1] * tx
            v1 = grade[r1 + c0] * (1.0 - tx) + grade[r1 + c1] * tx
            out[off + x] = v0 * um_ty + v1 * ty
    return out


def sintetizar_textura_procedural_parede(efeito, cor_base_rgb, iw, ih, intensidade=0.5, semente=42):
    """Gera (buf_cor, buf_h) 100% seamless para os 10 efeitos procedurais de parede e piso monolitico:
    liso, cimento_queimado, grafiato, marmorizado, espatulado, ranhura, riscado, linho, chapiscado, bico_de_jaca.
    """
    ef = unicode(efeito or "liso").strip().lower()
    forca = max(0.0, min(1.0, float(intensidade)))
    r0, g0, b0 = int(cor_base_rgb[0]), int(cor_base_rgb[1]), int(cor_base_rgb[2])

    if forca <= 1e-4:
        n_tot = iw * ih
        bc = bytearray(n_tot * 3)
        bh_out = bytearray([200] * n_tot)
        for i in range(n_tot):
            i3 = i * 3
            bc[i3] = r0
            bc[i3 + 1] = g0
            bc[i3 + 2] = b0
        return bc, bh_out

    # Sintetiza em resolucao base rapida (ate 256x256) e reescala com WrapMode.Tile quando em 1K/2K/4K
    usar_upscale = HAS_SYSTEM_DRAWING and (iw > 256 or ih > 256)
    bw = min(iw, 256) if usar_upscale else iw
    bh = min(ih, 256) if usar_upscale else ih
    n_b = bw * bh

    # Reduz variacao de cor em tons muito claros (preservando 100% do relevo)
    max_c = max(r0, g0, b0)
    fator_cor_clara = max(0.35, min(1.0, (248.0 - max_c) / 28.0)) if max_c > 220 else 1.0

    s_base = int(semente) & 0x7FFFFFFF
    buf_cb = bytearray(n_b * 3)
    buf_hb = bytearray(n_b)

    if ef == "liso":
        f1 = _gerar_campo_ruido_periodico_2d(bw, bh, 32, 32, s_base + 11)
        f2 = _gerar_campo_ruido_periodico_2d(bw, bh, 64, 64, s_base + 23)
        amp_h = 14.0 * forca
        amp_c = 5.0 * forca * fator_cor_clara
        for i in range(n_b):
            val = 0.55 * f1[i] + 0.45 * f2[i]
            dh = int(round(amp_h * val))
            dc = int(round(amp_c * val))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(20, min(250, 200 + dh))

    elif ef == "cimento_queimado":
        f1 = _gerar_campo_ruido_periodico_2d(bw, bh, 4, 4, s_base + 31)
        f2 = _gerar_campo_ruido_periodico_2d(bw, bh, 8, 8, s_base + 47)
        f3 = _gerar_campo_ruido_periodico_2d(bw, bh, 16, 16, s_base + 59)
        f4 = _gerar_campo_ruido_periodico_2d(bw, bh, 32, 32, s_base + 71)
        amp_h = 34.0 * forca
        amp_c = 24.0 * forca * fator_cor_clara
        for y in range(bh):
            vn = float(y) / float(bh)
            off = y * bw
            for x in range(bw):
                un = float(x) / float(bw)
                i = off + x
                nuvem = 0.48 * f1[i] + 0.28 * f2[i] + 0.16 * f3[i] + 0.08 * f4[i]
                arco = abs(math.sin(math.pi * (2.0 * un + 1.0 * vn + 1.15 * f1[i]))) ** 0.65 - 0.55
                val_c = 0.78 * nuvem + 0.22 * arco
                val_h = 0.45 * nuvem + 0.55 * arco
                dc = int(round(amp_c * val_c))
                dh = int(round(amp_h * val_h))
                i3 = i * 3
                buf_cb[i3] = max(35, min(244, r0 + dc))
                buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
                buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
                buf_hb[i] = max(20, min(250, 195 + dh))

    elif ef == "marmorizado":
        f1 = _gerar_campo_ruido_periodico_2d(bw, bh, 4, 4, s_base + 101)
        f2 = _gerar_campo_ruido_periodico_2d(bw, bh, 10, 10, s_base + 113)
        f3 = _gerar_campo_ruido_periodico_2d(bw, bh, 22, 22, s_base + 127)
        amp_h = 18.0 * forca
        amp_c = 36.0 * forca * fator_cor_clara
        for y in range(bh):
            vn = float(y) / float(bh)
            off = y * bw
            for x in range(bw):
                un = float(x) / float(bw)
                i = off + x
                turb = 0.60 * f1[i] + 0.28 * f2[i] + 0.12 * f3[i]
                veio = (1.0 - abs(math.sin(math.pi * (2.0 * un + 1.0 * vn + 1.45 * turb)))) ** 7
                val_c = 0.28 * turb - 0.85 * veio
                dc = int(round(amp_c * val_c))
                dh = int(round(amp_h * (0.3 * turb - 0.7 * veio)))
                i3 = i * 3
                buf_cb[i3] = max(35, min(244, r0 + dc))
                buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
                buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
                buf_hb[i] = max(20, min(250, 210 + dh))

    elif ef == "espatulado":
        f1 = _gerar_campo_ruido_periodico_2d(bw, bh, 5, 5, s_base + 139)
        f2 = _gerar_campo_ruido_periodico_2d(bw, bh, 12, 12, s_base + 151)
        f3 = _gerar_campo_ruido_periodico_2d(bw, bh, 28, 28, s_base + 163)
        amp_h = 46.0 * forca
        amp_c = 18.0 * forca * fator_cor_clara
        for i in range(n_b):
            base = (0.65 * f1[i] + 0.25 * f2[i] + 0.10 * f3[i]) * 0.5 + 0.5
            degrau = math.floor(base * 4.5) / 4.5
            frac = (base * 4.5) - math.floor(base * 4.5)
            crista = math.exp(-22.0 * ((frac - 0.08) ** 2)) * 0.45
            val_h = (degrau - 0.5) * 1.1 + crista
            dc = int(round(amp_c * (degrau - 0.5 + 0.3 * crista)))
            dh = int(round(amp_h * val_h))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(20, min(250, 185 + dh))

    elif ef == "ranhura":
        f_low = _gerar_campo_ruido_periodico_2d(bw, bh, 6, 6, s_base + 179)
        f_grit = _gerar_campo_ruido_periodico_2d(bw, bh, 48, 48, s_base + 191)
        amp_h = 62.0 * forca
        amp_c = 16.0 * forca * fator_cor_clara
        for y in range(bh):
            off = y * bw
            for x in range(bw):
                un = float(x) / float(bw)
                i = off + x
                sulco = math.cos(2.0 * math.pi * 28.0 * (un + 0.005 * f_low[i]))
                val = 0.80 * sulco + 0.20 * f_grit[i]
                dc = int(round(amp_c * val * 0.6))
                dh = int(round(amp_h * val))
                i3 = i * 3
                buf_cb[i3] = max(35, min(244, r0 + dc))
                buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
                buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
                buf_hb[i] = max(15, min(250, 175 + dh))

    elif ef == "riscado":
        f_streak1 = _gerar_campo_ruido_periodico_2d(bw, bh, 56, 5, s_base + 211)
        f_streak2 = _gerar_campo_ruido_periodico_2d(bw, bh, 96, 8, s_base + 223)
        f_grit = _gerar_campo_ruido_periodico_2d(bw, bh, 48, 48, s_base + 239)
        amp_h = 64.0 * forca
        amp_c = 16.0 * forca * fator_cor_clara
        for i in range(n_b):
            risco = min(f_streak1[i], f_streak2[i])
            sulco = -max(0.0, (-risco - 0.15) * 1.45)
            val = sulco + 0.18 * f_grit[i]
            dc = int(round(amp_c * val))
            dh = int(round(amp_h * val))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(15, min(250, 210 + dh))

    elif ef == "linho":
        fx_trama = _gerar_campo_ruido_periodico_2d(bw, bh, 6, 64, s_base + 251)
        fy_urd = _gerar_campo_ruido_periodico_2d(bw, bh, 64, 6, s_base + 263)
        amp_h = 42.0 * forca
        amp_c = 16.0 * forca * fator_cor_clara
        sin_x = [math.sin(2.0 * math.pi * 44.0 * x / float(bw)) for x in range(bw)]
        sin_y = [math.sin(2.0 * math.pi * 44.0 * y / float(bh)) for y in range(bh)]
        for y in range(bh):
            sy_v = sin_y[y]
            off = y * bw
            for x in range(bw):
                i = off + x
                trama = 0.45 * fx_trama[i] + 0.45 * fy_urd[i] + 0.35 * (sin_x[x] * sy_v)
                dc = int(round(amp_c * trama))
                dh = int(round(amp_h * trama))
                i3 = i * 3
                buf_cb[i3] = max(35, min(244, r0 + dc))
                buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
                buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
                buf_hb[i] = max(20, min(250, 185 + dh))

    elif ef == "chapiscado":
        f_base = _gerar_campo_ruido_periodico_2d(bw, bh, 18, 18, s_base + 277)
        f_med = _gerar_campo_ruido_periodico_2d(bw, bh, 42, 42, s_base + 293)
        f_pico = _gerar_campo_ruido_periodico_2d(bw, bh, 76, 76, s_base + 307)
        amp_h = 85.0 * forca
        amp_c = 20.0 * forca * fator_cor_clara
        for i in range(n_b):
            salpico = max(0.0, 0.65 * f_pico[i] + 0.45 * f_med[i]) ** 1.25
            val = salpico * 1.15 + 0.25 * f_base[i] - 0.35
            dc = int(round(amp_c * val))
            dh = int(round(amp_h * val))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(15, min(250, 165 + dh))

    elif ef == "bico_de_jaca":
        f1 = _gerar_campo_ruido_periodico_2d(bw, bh, 26, 26, s_base + 317)
        f2 = _gerar_campo_ruido_periodico_2d(bw, bh, 44, 44, s_base + 331)
        amp_h = 78.0 * forca
        amp_c = 17.0 * forca * fator_cor_clara
        for i in range(n_b):
            bolha = max(0.0, 1.0 - 1.35 * abs(f1[i]) - 0.55 * abs(f2[i]))
            domo = math.sqrt(bolha) - 0.42
            dc = int(round(amp_c * domo))
            dh = int(round(amp_h * domo))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(15, min(250, 170 + dh))

    else:
        # Grafiato (padrao para grafiato / graffiato): grao grosso + sulcos longos arrastados verticalmente
        f_grit = _gerar_campo_ruido_periodico_2d(bw, bh, 52, 52, s_base + 349)
        f_sulco1 = _gerar_campo_ruido_periodico_2d(bw, bh, 48, 4, s_base + 367)
        f_sulco2 = _gerar_campo_ruido_periodico_2d(bw, bh, 72, 7, s_base + 383)
        amp_h = 84.0 * forca
        amp_c = 22.0 * forca * fator_cor_clara
        for i in range(n_b):
            arrasto = 0.6 * f_sulco1[i] + 0.4 * f_sulco2[i]
            if arrasto < -0.24:
                val = -0.85 + 0.12 * f_grit[i]
            else:
                val = 0.35 + 0.32 * f_grit[i]
            dc = int(round(amp_c * val * 0.75))
            dh = int(round(amp_h * val))
            i3 = i * 3
            buf_cb[i3] = max(35, min(244, r0 + dc))
            buf_cb[i3 + 1] = max(35, min(244, g0 + dc))
            buf_cb[i3 + 2] = max(35, min(244, b0 + dc))
            buf_hb[i] = max(15, min(250, 175 + dh))

    if not usar_upscale:
        return buf_cb, buf_hb

    # Reescala (bw x bh) -> (iw x ih) de forma 100% seamless com GDI+ WrapMode.Tile
    bmp_sc_c = SD.Bitmap(bw, bh, SDI.PixelFormat.Format24bppRgb)
    bmp_sc_h = SD.Bitmap(bw, bh, SDI.PixelFormat.Format24bppRgb)
    bmp_up_c = SD.Bitmap(iw, ih, SDI.PixelFormat.Format24bppRgb)
    bmp_up_h = SD.Bitmap(iw, ih, SDI.PixelFormat.Format24bppRgb)
    try:
        rc_b = SD.Rectangle(0, 0, bw, bh)
        bdc = bmp_sc_c.LockBits(rc_b, SDI.ImageLockMode.WriteOnly, SDI.PixelFormat.Format24bppRgb)
        bdh = bmp_sc_h.LockBits(rc_b, SDI.ImageLockMode.WriteOnly, SDI.PixelFormat.Format24bppRgb)
        try:
            st_b = abs(bdc.Stride)
            arr_c = bytearray(st_b * bh)
            arr_h = bytearray(st_b * bh)
            for y in range(bh):
                sr = y * bw
                dr = y * st_b
                for x in range(bw):
                    i = sr + x
                    i3 = i * 3
                    di = dr + x * 3
                    arr_c[di] = buf_cb[i3 + 2]
                    arr_c[di + 1] = buf_cb[i3 + 1]
                    arr_c[di + 2] = buf_cb[i3]
                    vh_v = buf_hb[i]
                    arr_h[di] = vh_v
                    arr_h[di + 1] = vh_v
                    arr_h[di + 2] = vh_v
            Marshal.Copy(Array[Byte](arr_c), 0, bdc.Scan0, len(arr_c))
            Marshal.Copy(Array[Byte](arr_h), 0, bdh.Scan0, len(arr_h))
        finally:
            bmp_sc_c.UnlockBits(bdc)
            bmp_sc_h.UnlockBits(bdh)

        ia = SDI.ImageAttributes()
        try:
            ia.SetWrapMode(SD2D.WrapMode.Tile)
            dest_r = SD.Rectangle(0, 0, iw, ih)
            for src_b, dst_b in ((bmp_sc_c, bmp_up_c), (bmp_sc_h, bmp_up_h)):
                gg = SD.Graphics.FromImage(dst_b)
                try:
                    gg.InterpolationMode = SD2D.InterpolationMode.HighQualityBicubic
                    gg.DrawImage(src_b, dest_r, 0, 0, bw, bh, SD.GraphicsUnit.Pixel, ia)
                finally:
                    gg.Dispose()
        finally:
            ia.Dispose()

        rc_u = SD.Rectangle(0, 0, iw, ih)
        udc = bmp_up_c.LockBits(rc_u, SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
        udh = bmp_up_h.LockBits(rc_u, SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
        try:
            st_u = abs(udc.Stride)
            tot_u = st_u * ih
            raw_uc = Array.CreateInstance(Byte, tot_u)
            raw_uh = Array.CreateInstance(Byte, tot_u)
            Marshal.Copy(udc.Scan0, raw_uc, 0, tot_u)
            Marshal.Copy(udh.Scan0, raw_uh, 0, tot_u)
            out_c = bytearray(iw * ih * 3)
            out_h = bytearray(iw * ih)
            for y in range(ih):
                sr = y * st_u
                dr = y * iw
                for x in range(iw):
                    si = sr + x * 3
                    di3 = (dr + x) * 3
                    out_c[di3] = int(raw_uc[si + 2])
                    out_c[di3 + 1] = int(raw_uc[si + 1])
                    out_c[di3 + 2] = int(raw_uc[si])
                    out_h[dr + x] = int(raw_uh[si])
            return out_c, out_h
        finally:
            bmp_up_c.UnlockBits(udc)
            bmp_up_h.UnlockBits(udh)
    finally:
        bmp_sc_c.Dispose()
        bmp_sc_h.Dispose()
        bmp_up_c.Dispose()
        bmp_up_h.Dispose()


def _perturbar_poligono_borda_mm(pts_base, cw, ch, borda, semente):
    """Subdivide e perturba o contorno da peca em mm para bordas 'quebrada' (lascas ~3mm) e 'natural' (ondulada ~4mm)."""
    if borda not in ("quebrada", "natural") or len(pts_base) < 3:
        return pts_base
    area2 = 0.0
    n = len(pts_base)
    for i in range(n):
        x0, y0 = pts_base[i]
        x1, y1 = pts_base[(i + 1) % n]
        area2 += (x0 * y1 - x1 * y0)
    sinal_ccw = 1.0 if area2 >= 0.0 else -1.0

    passo_mm = 7.5 if borda == "quebrada" else 11.0
    amp_max = 2.8 if borda == "quebrada" else 3.6
    novos_pts = []
    for i in range(n):
        ax, ay = float(pts_base[i][0]), float(pts_base[i][1])
        bx, by = float(pts_base[(i + 1) % n][0]), float(pts_base[(i + 1) % n][1])
        dx = bx - ax
        dy = by - ay
        comp = math.hypot(dx, dy)
        novos_pts.append((ax, ay))
        if comp <= passo_mm * 1.5:
            continue
        nx_in = -sinal_ccw * dy / comp
        ny_in = sinal_ccw * dx / comp
        # Semente invariante por periodicidade toroidal para cada aresta
        mx_mod = int(round(((0.5 * (ax + bx)) % cw) * 2.0))
        my_mod = int(round(((0.5 * (ay + by)) % ch) * 2.0))
        rng_e = random.Random(((mx_mod * 73856093) ^ (my_mod * 19349663) ^ int(semente)) & 0x7FFFFFFF)
        n_sub = min(48, max(2, int(round(comp / passo_mm))))
        fase_nat = rng_e.uniform(0.0, 2.0 * math.pi)
        for k_s in range(1, n_sub):
            t_s = float(k_s) / float(n_sub)
            envelope = min(1.0, min(t_s, 1.0 - t_s) * 5.0)
            if borda == "quebrada":
                lasca = amp_max * rng_e.uniform(0.35, 1.0) if (rng_e.random() < 0.38) else rng_e.uniform(0.0, 0.45)
                rec = lasca * envelope
            else:
                onda = 0.55 + 0.45 * math.sin(2.0 * math.pi * 2.0 * t_s + fase_nat) + 0.25 * rng_e.uniform(-1.0, 1.0)
                rec = max(0.0, amp_max * onda * envelope)
            rec = min(rec, 0.16 * comp)
            novos_pts.append((ax + t_s * dx + rec * nx_in, ay + t_s * dy + rec * ny_in))
    return novos_pts


def _rasterizar_pbr_python_puro(
    celula,
    cores_pecas,
    cor_rejunte_rgb,
    iw,
    ih,
    borda="reta",
    intensidade=0.5,
    grao_solido=True,
    efeito_parede="liso",
    semente=42,
):
    """Rasterizador seamless em memoria (usado em CPython/testes e previews leves)."""
    cw = float(celula["cell_w_mm"])
    ch = float(celula["cell_h_mm"])
    n_pix = iw * ih
    buf_cor = bytearray(n_pix * 3)
    buf_h = bytearray(n_pix)

    rj_r, rj_g, rj_b = cor_rejunte_rgb
    h_fundo = 55
    for i in range(n_pix):
        i3 = i * 3
        buf_cor[i3] = rj_r
        buf_cor[i3 + 1] = rj_g
        buf_cor[i3 + 2] = rj_b
        buf_h[i] = h_fundo

    eh_solido = bool(celula.get("sem_hachura")) and celula.get("padrao") == "solido"
    if eh_solido:
        c0 = cores_pecas[0] if cores_pecas else (200, 196, 188)
        eff_int = float(intensidade) if grao_solido else 0.0
        return sintetizar_textura_procedural_parede(
            efeito=efeito_parede, cor_base_rgb=c0, iw=iw, ih=ih, intensidade=eff_int, semente=semente
        )

    sx = iw / cw
    sy = ih / ch
    escala_px = 0.5 * (sx + sy)
    bisote_px = max(1.5, 3.0 * escala_px) if borda == "bisotada" else (max(2.0, 4.2 * escala_px) if borda == "natural" else (max(1.2, 1.8 * escala_px) if borda == "quebrada" else 0.0))

    # Desenha cada peca com wrapping toroidal dinamico exato (suporta pecas maiores que a celula, ex. Espinha 45)
    pecas = celula.get("pecas", [])
    for idx_p, p in enumerate(pecas):
        c_rgb = cores_pecas[idx_p % len(cores_pecas)] if cores_pecas else (200, 196, 188)
        pts_base = _perturbar_poligono_borda_mm(p["pts_mm"], cw, ch, borda, semente + idx_p * 17)
        p_min_x = min(pt[0] for pt in pts_base)
        p_max_x = max(pt[0] for pt in pts_base)
        p_min_y = min(pt[1] for pt in pts_base)
        p_max_y = max(pt[1] for pt in pts_base)
        kx0 = int(math.floor(-p_max_x / cw))
        kx1 = int(math.ceil((cw - p_min_x) / cw))
        ky0 = int(math.floor(-p_max_y / ch))
        ky1 = int(math.ceil((ch - p_min_y) / ch))
        for kx_t in range(kx0, kx1 + 1):
            ox_t = kx_t * cw
            for ky_t in range(ky0, ky1 + 1):
                oy_t = ky_t * ch
                pts_px = []
                min_x, max_x = 1e9, -1e9
                min_y, max_y = 1e9, -1e9
                for x_m, y_m in pts_base:
                    px_f = (x_m + ox_t) * sx
                    py_f = (1.0 - ((y_m + oy_t) / ch)) * ih
                    pts_px.append((px_f, py_f))
                    if px_f < min_x:
                        min_x = px_f
                    if px_f > max_x:
                        max_x = px_f
                    if py_f < min_y:
                        min_y = py_f
                    if py_f > max_y:
                        max_y = py_f
                if max_x < 0.0 or min_x >= iw or max_y < 0.0 or min_y >= ih:
                    continue
                x_i0 = max(0, int(math.floor(min_x)))
                x_i1 = min(iw - 1, int(math.ceil(max_x)))
                y_i0 = max(0, int(math.floor(min_y)))
                y_i1 = min(ih - 1, int(math.ceil(max_y)))
                for py_i in range(y_i0, y_i1 + 1):
                    cy_p = py_i + 0.5
                    row_off = py_i * iw
                    for px_i in range(x_i0, x_i1 + 1):
                        cx_p = px_i + 0.5
                        dentro, d_borda = _ponto_dentro_poligono_e_dist_borda(cx_p, cy_p, pts_px)
                        if not dentro:
                            continue
                        idx = row_off + px_i
                        i3 = idx * 3
                        if bisote_px > 0.0 and d_borda < bisote_px:
                            t_b = max(0.0, min(1.0, d_borda / bisote_px))
                            esc_b = 0.86 + 0.14 * t_b
                            buf_cor[i3] = int(round(c_rgb[0] * esc_b))
                            buf_cor[i3 + 1] = int(round(c_rgb[1] * esc_b))
                            buf_cor[i3 + 2] = int(round(c_rgb[2] * esc_b))
                            buf_h[idx] = int(round(h_fundo + (235 - h_fundo) * t_b))
                        else:
                            buf_cor[i3] = c_rgb[0]
                            buf_cor[i3 + 1] = c_rgb[1]
                            buf_cor[i3 + 2] = c_rgb[2]
                            buf_h[idx] = 235

    return buf_cor, buf_h


def _rasterizar_pbr_system_drawing(
    celula,
    cores_pecas,
    cor_rejunte_rgb,
    fotos_caminhos,
    iw,
    ih,
    borda="reta",
    intensidade=0.5,
    efeito_parede="liso",
    semente=42,
    extrair_relevo=True,
):
    """Rasterizador acelerado em .NET System.Drawing (suporta ate 12 fotos reais das pecas + alta resolucao 2048/4096 px)."""
    cw = float(celula["cell_w_mm"])
    ch = float(celula["cell_h_mm"])
    eh_solido = bool(celula.get("sem_hachura")) and celula.get("padrao") == "solido"
    if eh_solido and not fotos_caminhos:
        c0 = cores_pecas[0] if cores_pecas else (200, 196, 188)
        return sintetizar_textura_procedural_parede(
            efeito=efeito_parede, cor_base_rgb=c0, iw=iw, ih=ih, intensidade=intensidade, semente=semente
        )

    imgs_carregadas = []
    for fp_img in (fotos_caminhos or [])[:12]:
        if fp_img and os.path.isfile(fp_img):
            try:
                imgs_carregadas.append(SD.Image.FromFile(fp_img))
            except Exception:
                pass

    bmp_cor = SD.Bitmap(iw, ih, SDI.PixelFormat.Format24bppRgb)
    bmp_h = SD.Bitmap(iw, ih, SDI.PixelFormat.Format24bppRgb) if extrair_relevo else None
    try:
        g_cor = SD.Graphics.FromImage(bmp_cor)
        g_h = SD.Graphics.FromImage(bmp_h) if bmp_h is not None else None
        try:
            g_cor.SmoothingMode = SD2D.SmoothingMode.AntiAlias
            g_cor.InterpolationMode = SD2D.InterpolationMode.HighQualityBicubic
            g_cor.Clear(SD.Color.FromArgb(cor_rejunte_rgb[0], cor_rejunte_rgb[1], cor_rejunte_rgb[2]))
            if g_h is not None:
                g_h.SmoothingMode = SD2D.SmoothingMode.AntiAlias
                g_h.Clear(SD.Color.FromArgb(55, 55, 55))

            sx = iw / cw
            sy = ih / ch
            esc_px = 0.5 * (sx + sy)
            bisote_px = max(1.5, 3.0 * esc_px) if borda == "bisotada" else 0.0
            nat_px = max(2.2, 4.5 * esc_px) if borda == "natural" else 0.0
            queb_px = max(1.2, 1.8 * esc_px) if borda == "quebrada" else 0.0

            pecas = celula.get("pecas", [])
            for idx_p, p in enumerate(pecas):
                c_rgb = cores_pecas[idx_p % len(cores_pecas)] if cores_pecas else (200, 196, 188)
                pts_base = _perturbar_poligono_borda_mm(p["pts_mm"], cw, ch, borda, semente + idx_p * 17)
                rot_d = float(p.get("rot_deg", 0.0))
                f_idx = int(p.get("foto_idx", 0))
                img_uso = imgs_carregadas[f_idx % len(imgs_carregadas)] if imgs_carregadas else None

                p_min_x = min(pt[0] for pt in pts_base)
                p_max_x = max(pt[0] for pt in pts_base)
                p_min_y = min(pt[1] for pt in pts_base)
                p_max_y = max(pt[1] for pt in pts_base)
                kx0 = int(math.floor(-p_max_x / cw))
                kx1 = int(math.ceil((cw - p_min_x) / cw))
                ky0 = int(math.floor(-p_max_y / ch))
                ky1 = int(math.ceil((ch - p_min_y) / ch))

                for kx_t in range(kx0, kx1 + 1):
                    ox_t = kx_t * cw
                    for ky_t in range(ky0, ky1 + 1):
                        oy_t = ky_t * ch
                        pts_sd = []
                        min_x, max_x = 1e9, -1e9
                        min_y, max_y = 1e9, -1e9
                        for x_m, y_m in pts_base:
                            px_f = float((x_m + ox_t) * sx)
                            py_f = float((1.0 - ((y_m + oy_t) / ch)) * ih)
                            pts_sd.append(SD.PointF(px_f, py_f))
                            min_x = min(min_x, px_f)
                            max_x = max(max_x, px_f)
                            min_y = min(min_y, py_f)
                            max_y = max(max_y, py_f)
                        if max_x < -1.0 or min_x > iw + 1.0 or max_y < -1.0 or min_y > ih + 1.0:
                            continue

                        arr_pts = Array[SD.PointF](pts_sd)
                        path = SD2D.GraphicsPath()
                        path.AddPolygon(arr_pts)

                        if img_uso is not None:
                            st_g = g_cor.Save()
                            g_cor.SetClip(path)
                            cx_p = 0.5 * (min_x + max_x)
                            cy_p = 0.5 * (min_y + max_y)
                            bw_p = max(4.0, max_x - min_x)
                            bh_p = max(4.0, max_y - min_y)
                            g_cor.TranslateTransform(cx_p, cy_p)
                            if abs(rot_d) > 1e-3:
                                g_cor.RotateTransform(float(-rot_d))
                            lado_m = max(bw_p, bh_p) * 1.42 if (abs(rot_d % 90.0) > 1.0) else bw_p
                            alt_m = max(bw_p, bh_p) * 1.42 if (abs(rot_d % 90.0) > 1.0) else bh_p
                            g_cor.DrawImage(img_uso, -0.5 * lado_m, -0.5 * alt_m, lado_m, alt_m)
                            g_cor.Restore(st_g)
                        else:
                            br_c = SD.SolidBrush(SD.Color.FromArgb(c_rgb[0], c_rgb[1], c_rgb[2]))
                            g_cor.FillPath(br_c, path)
                            br_c.Dispose()

                        if g_h is not None:
                            br_h = SD.SolidBrush(SD.Color.FromArgb(235, 235, 235))
                            g_h.FillPath(br_h, path)
                            br_h.Dispose()

                        if bisote_px > 0.0:
                            pen_c = SD.Pen(SD.Color.FromArgb(60, 20, 20, 20), float(bisote_px))
                            pen_c.Alignment = SD2D.PenAlignment.Inset
                            g_cor.DrawPath(pen_c, path)
                            pen_c.Dispose()

                            if g_h is not None:
                                pen_h = SD.Pen(SD.Color.FromArgb(145, 145, 145), float(bisote_px))
                                pen_h.Alignment = SD2D.PenAlignment.Inset
                                g_h.DrawPath(pen_h, path)
                                pen_h.Dispose()
                        elif nat_px > 0.0:
                            # Borda natural arredondada e gasta em 3 degraus suaves de altura
                            for fr_w, alpha_c, val_h in ((1.0, 40, 115), (0.65, 28, 165), (0.35, 18, 205)):
                                pw = max(1.0, nat_px * fr_w)
                                pc = SD.Pen(SD.Color.FromArgb(alpha_c, 25, 22, 18), float(pw))
                                pc.Alignment = SD2D.PenAlignment.Inset
                                g_cor.DrawPath(pc, path)
                                pc.Dispose()
                                if g_h is not None:
                                    ph = SD.Pen(SD.Color.FromArgb(val_h, val_h, val_h), float(pw))
                                    ph.Alignment = SD2D.PenAlignment.Inset
                                    g_h.DrawPath(ph, path)
                                    ph.Dispose()
                        elif queb_px > 0.0:
                            pc_q = SD.Pen(SD.Color.FromArgb(75, 24, 22, 20), float(queb_px))
                            pc_q.Alignment = SD2D.PenAlignment.Inset
                            g_cor.DrawPath(pc_q, path)
                            pc_q.Dispose()
                            if g_h is not None:
                                ph_q = SD.Pen(SD.Color.FromArgb(135, 135, 135), float(queb_px))
                                ph_q.Alignment = SD2D.PenAlignment.Inset
                                g_h.DrawPath(ph_q, path)
                                ph_q.Dispose()

                        path.Dispose()

            # Em junta seca (ou quando a junta fisica fica menor que 1.2 px), grava micro-vinco realista no PBR
            segs_j1 = celula.get("juntas_1linha") or []
            if segs_j1 and not eh_solido:
                eh_junta_seca = (celula.get("juntas_2linhas") == segs_j1)
                if eh_junta_seca:
                    esp_vinco = max(1.0, min(2.2, float(iw) / 512.0))
                    pen_vc = SD.Pen(SD.Color.FromArgb(135, cor_rejunte_rgb[0], cor_rejunte_rgb[1], cor_rejunte_rgb[2]), float(esp_vinco))
                    pen_vh = SD.Pen(SD.Color.FromArgb(90, 90, 90), float(esp_vinco)) if g_h is not None else None
                    try:
                        for pt_a, pt_b in segs_j1:
                            s_min_x = min(pt_a[0], pt_b[0])
                            s_max_x = max(pt_a[0], pt_b[0])
                            s_min_y = min(pt_a[1], pt_b[1])
                            s_max_y = max(pt_a[1], pt_b[1])
                            kx0 = int(math.floor(-s_max_x / cw))
                            kx1 = int(math.ceil((cw - s_min_x) / cw))
                            ky0 = int(math.floor(-s_max_y / ch))
                            ky1 = int(math.ceil((ch - s_min_y) / ch))
                            for kx_t in range(kx0, kx1 + 1):
                                ox_t = kx_t * cw
                                for ky_t in range(ky0, ky1 + 1):
                                    oy_t = ky_t * ch
                                    ax = float((pt_a[0] + ox_t) * sx)
                                    ay = float((1.0 - ((pt_a[1] + oy_t) / ch)) * ih)
                                    bx = float((pt_b[0] + ox_t) * sx)
                                    by = float((1.0 - ((pt_b[1] + oy_t) / ch)) * ih)
                                    if max(ax, bx) < -2.0 or min(ax, bx) > iw + 2.0:
                                        continue
                                    if max(ay, by) < -2.0 or min(ay, by) > ih + 2.0:
                                        continue
                                    g_cor.DrawLine(pen_vc, ax, ay, bx, by)
                                    if g_h is not None and pen_vh is not None:
                                        g_h.DrawLine(pen_vh, ax, ay, bx, by)
                    finally:
                        pen_vc.Dispose()
                        if pen_vh is not None:
                            pen_vh.Dispose()
        finally:
            g_cor.Dispose()
            if g_h is not None:
                g_h.Dispose()

        # Extrai buffers em memoria para calcular Normal Map e Luz
        rect = SD.Rectangle(0, 0, iw, ih)
        bd_c = bmp_cor.LockBits(rect, SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
        bd_h = bmp_h.LockBits(rect, SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb) if bmp_h is not None else None
        try:
            stride = abs(bd_c.Stride)
            tot_bytes = stride * ih
            raw_c = Array.CreateInstance(Byte, tot_bytes)
            Marshal.Copy(bd_c.Scan0, raw_c, 0, tot_bytes)
            raw_h = None
            if bd_h is not None:
                raw_h = Array.CreateInstance(Byte, tot_bytes)
                Marshal.Copy(bd_h.Scan0, raw_h, 0, tot_bytes)

            buf_cor = bytearray(iw * ih * 3)
            buf_h = bytearray(iw * ih) if raw_h is not None else bytearray([200] * (iw * ih))
            for y in range(ih):
                s_row = y * stride
                d_row = y * iw
                for x in range(iw):
                    si = s_row + x * 3
                    di3 = (d_row + x) * 3
                    # Format24bppRgb no Windows GDI+ armazena BGR!
                    buf_cor[di3] = int(raw_c[si + 2])
                    buf_cor[di3 + 1] = int(raw_c[si + 1])
                    buf_cor[di3 + 2] = int(raw_c[si])
                    if raw_h is not None:
                        buf_h[d_row + x] = int(raw_h[si])
            return buf_cor, buf_h
        finally:
            bmp_cor.UnlockBits(bd_c)
            if bmp_h is not None and bd_h is not None:
                bmp_h.UnlockBits(bd_h)
    finally:
        bmp_cor.Dispose()
        if bmp_h is not None:
            bmp_h.Dispose()
        for im in imgs_carregadas:
            try:
                im.Dispose()
            except Exception:
                pass


def gerar_mapas_pbr(
    celula,
    pasta_saida=None,
    slug_base=u"AutoBIM_Material",
    cores_hex_lista=None,
    regra_mistura="percentual",
    percentuais_mistura=None,
    listelo_passo=5,
    variacao_tom_pct=0.0,
    cor_rejunte_hex=u"#8C8A86",
    fotos_caminhos=None,
    borda="reta",
    efeito_parede="liso",
    intensidade_relevo=0.5,
    resolucao_px=1024,
    clamp_pbr=True,
    gerar_normal=True,
    ang_luz_previa_deg=45.0,
    gravar_arquivos=True,
    semente=42,
    pintura_pecas=None,
    gerar_luz=True,
):
    """Gera os mapas PBR seamless (_cor.png, _relevo.png, _normal.png) + bytes PNG da previa (plana e com luz)."""
    fotos_validas = [p for p in (fotos_caminhos or []) if p and os.path.isfile(p)]
    cores_pecas = distribuir_cores_mistura(
        celula.get("pecas", []),
        cores_hex_lista or [u"#D6D1C7"],
        regra=regra_mistura,
        percentuais=percentuais_mistura,
        listelo_passo=listelo_passo,
        variacao_tom_pct=(0.0 if fotos_validas else variacao_tom_pct),
        clamp_pbr=clamp_pbr,
        semente=semente,
        pintura_pecas=pintura_pecas,
    )
    cor_rj, _ = clamp_cor_pbr(parse_hex_cor(cor_rejunte_hex, (138, 136, 132)), ativar=clamp_pbr)
    iw, ih = _dimensoes_bitmap_proporcionais(celula["cell_w_mm"], celula["cell_h_mm"], resolucao_px)

    precisa_relevo = bool(gravar_arquivos or gerar_normal or gerar_luz)
    if HAS_SYSTEM_DRAWING and (fotos_validas or iw >= 256 or len(celula.get("pecas") or []) > 12):
        buf_cor, buf_h = _rasterizar_pbr_system_drawing(
            celula, cores_pecas, cor_rj, fotos_validas, iw, ih,
            borda=borda, intensidade=intensidade_relevo, efeito_parede=efeito_parede,
            semente=semente, extrair_relevo=precisa_relevo,
        )
    else:
        buf_cor, buf_h = _rasterizar_pbr_python_puro(
            celula, cores_pecas, cor_rj, iw, ih,
            borda=borda, intensidade=intensidade_relevo, efeito_parede=efeito_parede, semente=semente,
        )

    slug = _slug_arquivo(slug_base)
    path_cor = os.path.join(pasta_saida, slug + u"_cor.png") if (gravar_arquivos and pasta_saida) else None
    path_rel = os.path.join(pasta_saida, slug + u"_relevo.png") if (gravar_arquivos and pasta_saida) else None
    path_nrm = (
        os.path.join(pasta_saida, slug + u"_normal.png")
        if (gravar_arquivos and pasta_saida and gerar_normal)
        else None
    )

    if path_rel:
        buf_h_rgb = bytearray(iw * ih * 3)
        for idx_px in range(iw * ih):
            vh = buf_h[idx_px]
            i3 = idx_px * 3
            buf_h_rgb[i3] = vh
            buf_h_rgb[i3 + 1] = vh
            buf_h_rgb[i3 + 2] = vh
        _escrever_png_rgb_puro(path_rel, iw, ih, buf_h_rgb)

    bytes_nrm = None
    bytes_luz = None
    if gerar_normal or gerar_luz or path_nrm:
        buf_norm, buf_luz = _calcular_normal_e_luz_de_heightmap(
            buf_cor, buf_h, iw, ih, intensidade=intensidade_relevo, ang_luz_elev_deg=ang_luz_previa_deg
        )
        if path_nrm or (not gravar_arquivos and gerar_normal):
            bytes_nrm = _escrever_png_rgb_puro(path_nrm, iw, ih, buf_norm)
        if gerar_luz:
            bytes_luz = _escrever_png_rgb_puro(None, iw, ih, buf_luz)

    bytes_cor = _escrever_png_rgb_puro(path_cor, iw, ih, buf_cor)

    return {
        "width_px": iw,
        "height_px": ih,
        "path_cor": path_cor,
        "path_relevo": path_rel,
        "path_normal": path_nrm,
        "png_cor_bytes": bytes_cor,
        "png_luz_bytes": bytes_luz,
        "png_normal_bytes": bytes_nrm,
    }

    return {
        "width_px": iw,
        "height_px": ih,
        "path_cor": path_cor,
        "path_relevo": path_rel,
        "path_normal": path_nrm,
        "png_cor_bytes": bytes_cor,
        "png_luz_bytes": bytes_luz,
        "png_normal_bytes": bytes_nrm,
    }


# ==============================================================================
# 5. INTEGRACAO REVIT API: HACHURAS, MATERIAL PBR, RECEITA E CAMADAS
# ==============================================================================

ACABAMENTOS_MATERIAL = [
    (u"Natural", 0.35),
    (u"Acetinado", 0.22),
    (u"Polido", 0.06),
    (u"Fosco", 0.55),
    (u"Rústico", 0.72),
]

MODOS_NAO_FECHA = [
    ("peca_ajustada", u"Ajustar medida na hachura para fechar o encaixe"),
    ("junta_seca", u"Usar junta seca (0 mm) quando fechar sem rejunte"),
    ("so_textura", u"Gerar apenas textura PBR (sem hachura 2D)"),
]

ORIENTACOES_HEX = [
    ("topo_plano", u"Topo Plano (horizontal)"),
    ("topo_vertice", u"Topo em Vértice (vertical)"),
]

RESOLUCOES_PBR = [512, 1024, 2048, 4096]

_BaseFailuresPrep = (
    IFailuresPreprocessor
    if ("IFailuresPreprocessor" in globals() and IFailuresPreprocessor is not None)
    else object
)


def _init_ctx():
    global doc, uidoc, view
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView


def _eid_int(eid):
    if eid is None:
        return -1
    if hasattr(eid, "Value"):
        return int(eid.Value)
    if hasattr(eid, "IntegerValue"):
        return int(eid.IntegerValue)
    try:
        return int(eid)
    except Exception:
        return -1


def _nome_elemento(el):
    if el is None:
        return u""
    try:
        nm = el.Name
        if nm is not None and unicode(nm) != u"":
            return unicode(nm)
    except Exception:
        pass
    try:
        if "Element" in globals() and Element is not None:
            nm = Element.Name.__get__(el)
            if nm is not None and unicode(nm) != u"":
                return unicode(nm)
    except Exception:
        pass
    if "BuiltInParameter" in globals() and BuiltInParameter is not None:
        for bip_nm in ("ALL_MODEL_TYPE_NAME", "SYMBOL_NAME_PARAM", "MATERIAL_NAME"):
            try:
                bip = getattr(BuiltInParameter, bip_nm, None)
                if bip is not None and hasattr(el, "get_Parameter"):
                    p = el.get_Parameter(bip)
                    if p is not None and p.AsString():
                        return unicode(p.AsString())
            except Exception:
                pass
    return u""


def _sanitizar_nome_revit(texto, fallback=u"AutoBIM - Material"):
    """Remove caracteres proibidos pelo Revit em nomes de Material, FillPattern e ElementType."""
    s = unicode(texto or u"").strip()
    s = re.sub(r'[\\:\{\}\[\]\|;<>?`~\r\n\t]', u" ", s)
    s = re.sub(r"\s+", u" ", s).strip()
    return s or unicode(fallback)


def _fmt_medida_cm(val_cm):
    v = float(val_cm)
    if abs(v - round(v)) < 1e-2:
        return u"{}".format(int(round(v)))
    return u"{:.1f}".format(v).replace(u".", u",")


def _rotulo_padrao_curto(cfg):
    pad = unicode(cfg.get("padrao") or "alinhado")
    mapa = dict((k, lbl.split(u" (")[0]) for (k, lbl, _) in CATALOGO_PAGINACOES)
    base = mapa.get(pad, pad)
    if pad == "transpassado":
        fh = unicode(cfg.get("fracao_h") or "1/2")
        return u"Transpassado {}".format(fh)
    if pad == "chevron":
        ang = int(round(float(cfg.get("angulo_chevron_deg") or 45.0)))
        return u"Chevron {}°".format(ang)
    return base


def montar_nome_material(cfg):
    """Monta o nome padronizado AutoBIM para o material a partir dos metadados e dimensoes."""
    partes = [u"AutoBIM"]
    fam = unicode(cfg.get("familia") or u"Porcelanato").strip()
    if fam:
        partes.append(fam)
    for chave in ("fabricante", "modelo", "cor_nome", "acabamento"):
        val = unicode(cfg.get(chave) or u"").strip()
        if val:
            partes.append(val)

    pad = unicode(cfg.get("padrao") or "alinhado")
    if pad != "solido":
        w_cm = float(cfg.get("largura_mm", 600.0)) / 10.0
        h_cm = float(cfg.get("altura_mm", 600.0)) / 10.0
        if pad == "hexagonal":
            partes.append(u"Hex {} cm".format(_fmt_medida_cm(min(w_cm, h_cm))))
        else:
            partes.append(u"{}x{} cm".format(_fmt_medida_cm(w_cm), _fmt_medida_cm(h_cm)))
            partes.append(_rotulo_padrao_curto(cfg))

    return _sanitizar_nome_revit(u" - ".join(partes))


def _rugosidade_de_acabamento(nome_acab):
    alvo = unicode(nome_acab or u"").strip().lower()
    for nm, rug in ACABAMENTOS_MATERIAL:
        if nm.lower() == alvo:
            return rug
    return 0.30


class _SilenciadorAvisosMat(_BaseFailuresPrep):
    def PreprocessFailures(self, failuresAccessor):
        try:
            msgs = failuresAccessor.GetFailureMessages()
            if msgs:
                for fm_msg in list(msgs):
                    if fm_msg.GetSeverity() == FailureSeverity.Warning:
                        failuresAccessor.DeleteWarning(fm_msg)
        except Exception:
            pass
        try:
            return FailureProcessingResult.Continue
        except Exception:
            return 0


def _iniciar_transacao_silenciosa(doc_alvo, titulo):
    tx = Transaction(doc_alvo, unicode(titulo))
    tx.Start()
    try:
        opts = tx.GetFailureHandlingOptions()
        opts.SetFailuresPreprocessor(_SilenciadorAvisosMat())
        opts.SetClearAfterRollback(True)
        tx.SetFailureHandlingOptions(opts)
    except Exception:
        pass
    return tx


def ler_arquivo_pat_disco(caminho):
    """Le arquivo .pat do disco tratando UTF-8 (com ou sem BOM) e codificacoes legadas ANSI/CP1252."""
    with open(caminho, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("latin-1", "ignore")


def converter_linhas_pat_para_fillgrids_spec(linhas_pat_mm, escala=1.0):
    """Converte familias de linhas .pat (em mm) para especificacoes estritas de FillGrid do Revit (em pes):
    - Offset estritamente positivo (> 0);
    - Segmentos todos estritamente positivos [traco1_ft, espaco1_ft, ...] em quantidade par,
      deslocando a origem (x0, y0) quando uma linha .pat importada iniciar por espaco negativo (-gap)
      e convertendo pontos (0) em micro-tracos visiveis (0.15 mm).
    """
    esc = float(escala) if float(escala) > 0.0 else 1.0
    specs = []
    for ln in (linhas_pat_mm or []):
        raw_off = float(ln.get("offset_mm", 0.0)) * esc
        if abs(raw_off) <= 1e-5:
            continue

        ang_deg = float(ln.get("angle_deg", 0.0)) % 360.0
        ang_rad = math.radians(ang_deg)
        ux = math.cos(ang_rad)
        uy = math.sin(ang_rad)

        x0_mm = float(ln.get("x0_mm", 0.0)) * esc
        y0_mm = float(ln.get("y0_mm", 0.0)) * esc
        sh_mm = float(ln.get("shift_mm", 0.0)) * esc
        if raw_off < 0.0:
            sh_mm = -sh_mm
        off_mm = abs(raw_off)

        segs_in = [float(s) * esc for s in (ln.get("segments_mm") or [])]
        segs_ft = []
        if segs_in:
            # 1) Converte pontos 0.0 em micro-tracos positivos de 0.15 mm * esc
            dot_mm = max(0.05, 0.15 * min(1.0, esc * 10.0))
            norm_s = []
            for s_v in segs_in:
                if abs(s_v) <= 1e-6:
                    norm_s.append(dot_mm)
                else:
                    norm_s.append(s_v)

            # 2) Funde segmentos consecutivos de mesmo sinal (+ com +, - com -)
            mesclados = []
            for s_v in norm_s:
                if not mesclados:
                    mesclados.append(s_v)
                elif (mesclados[-1] > 0.0 and s_v > 0.0) or (mesclados[-1] < 0.0 and s_v < 0.0):
                    mesclados[-1] += s_v
                else:
                    mesclados.append(s_v)

            tem_pos = any(s_v > 0.0 for s_v in mesclados)
            tem_neg = any(s_v < 0.0 for s_v in mesclados)
            if not tem_pos:
                # Linha inteiramente levantada (invisivel)
                continue
            if tem_pos and not tem_neg:
                # Apenas tracos positivos = linha continua
                segs_ft = []
            else:
                # 3) Se comeca com espaco negativo (-gap), avanca a origem por |gap| ao longo da linha
                if mesclados[0] < 0.0:
                    gap0 = abs(mesclados[0])
                    x0_mm += gap0 * ux
                    y0_mm += gap0 * uy
                    resto = mesclados[1:]
                    if resto and resto[-1] < 0.0:
                        resto[-1] -= gap0
                    else:
                        resto.append(-gap0)
                    mesclados = resto

                # 4) Se terminar com traco positivo (quantidade impar), funde com o primeiro traco recuando a origem
                if len(mesclados) >= 3 and (len(mesclados) % 2 == 1) and mesclados[-1] > 0.0:
                    tr_fim = mesclados.pop()
                    x0_mm -= tr_fim * ux
                    y0_mm -= tr_fim * uy
                    mesclados[0] += tr_fim

                if len(mesclados) >= 2 and (len(mesclados) % 2 == 0):
                    segs_ft = [max(1e-5, abs(s_v) * MM) for s_v in mesclados]

        specs.append({
            "angle_rad": ang_rad,
            "origin_x_ft": x0_mm * MM,
            "origin_y_ft": y0_mm * MM,
            "shift_ft": sh_mm * MM,
            "offset_ft": max(1e-5, off_mm * MM),
            "segments_ft": segs_ft,
        })
    return specs


def _procurar_fill_pattern_element(doc_alvo, nome_limpo, target):
    try:
        fpe = FillPatternElement.GetFillPatternElementByName(doc_alvo, target, nome_limpo)
        if fpe is not None:
            return fpe
    except Exception:
        pass
    try:
        alvo_low = unicode(nome_limpo).lower()
        for el in FilteredElementCollector(doc_alvo).OfClass(FillPatternElement).ToElements():
            try:
                fp_ex = el.GetFillPattern()
                if fp_ex is not None and fp_ex.Target == target:
                    if unicode(fp_ex.Name or _nome_elemento(el)).lower() == alvo_low:
                        return el
            except Exception:
                continue
    except Exception:
        pass
    return None


def criar_ou_atualizar_hachura_revit(doc_alvo, nome_hachura, linhas_pat_mm, eh_modelo=True, escala=1.0):
    """Cria ou atualiza um FillPatternElement (Modelo 1:1 ou Desenho) no projeto Revit."""
    specs = converter_linhas_pat_para_fillgrids_spec(linhas_pat_mm, escala=escala)
    if not specs:
        return None

    nome_limpo = _sanitizar_nome_revit(nome_hachura, fallback=u"AutoBIM - Hachura")
    target = FillPatternTarget.Model if eh_modelo else FillPatternTarget.Drafting
    fp = FillPattern(nome_limpo, target, FillPatternHostOrientation.ToView)

    usar_net_list = (NetList is not None and NetList is not list)
    grids = NetList[FillGrid]() if usar_net_list else []

    for sp in specs:
        fg = FillGrid()
        fg.Angle = float(sp["angle_rad"])
        fg.Origin = UV(float(sp["origin_x_ft"]), float(sp["origin_y_ft"]))
        fg.Offset = float(sp["offset_ft"])
        fg.Shift = float(sp["shift_ft"])
        if sp["segments_ft"]:
            segs_list = NetList[float](sp["segments_ft"]) if usar_net_list else list(sp["segments_ft"])
            fg.SetSegments(segs_list)
        grids.append(fg) if not usar_net_list else grids.Add(fg)

    fp.SetFillGrids(grids)

    existente = _procurar_fill_pattern_element(doc_alvo, nome_limpo, target)
    if existente is not None:
        existente.SetFillPattern(fp)
        return existente
    return FillPatternElement.Create(doc_alvo, fp)


def importar_pat_no_projeto(doc_alvo, padrao_normalizado, usar_transacao=True):
    """Cria ou atualiza um FillPatternElement no Revit a partir do retorno de normalizar_padrao_pat_para_mm."""
    eh_mod = unicode(padrao_normalizado.get("type") or "MODEL").upper() == "MODEL"
    nome_h = padrao_normalizado.get("name") or u"AutoBIM - Importado"
    linhas_mm = padrao_normalizado.get("lines_mm") or []

    tx = None
    if usar_transacao and not bool(getattr(doc_alvo, "IsModifiable", False)):
        tx = _iniciar_transacao_silenciosa(doc_alvo, u"AutoBIM - Importar Hachura .pat")
    try:
        fpe = criar_ou_atualizar_hachura_revit(doc_alvo, nome_h, linhas_mm, eh_modelo=eh_mod, escala=1.0)
        if tx is not None:
            tx.Commit()
        return fpe
    except Exception:
        if tx is not None:
            try:
                tx.RollBack()
            except Exception:
                pass
        raise


def _obter_ou_criar_schema_receita():
    if Schema is None or SchemaBuilder is None or Guid is None:
        return None
    try:
        guid_obj = Guid(AUTOBIM_RECIPE_GUID_STR)
        sc = Schema.Lookup(guid_obj)
        if sc is not None:
            return sc
        sb = SchemaBuilder(guid_obj)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.SetSchemaName(AUTOBIM_RECIPE_SCHEMA_NAME)
        sb.SetDocumentation(u"Receita JSON de material parametrico gerado pelo AutoBIM.")
        tipo_str = clr.GetClrType(str) if (clr is not None and hasattr(clr, "GetClrType")) else str
        sb.AddSimpleField("RecipeJson", tipo_str)
        return sb.Finish()
    except Exception:
        return None


def salvar_receita_no_material(mat, dict_receita):
    """Persiste a receita completa (JSON) no elemento Material via ExtensibleStorage (com fallback em memoria)."""
    if mat is None or not isinstance(dict_receita, dict):
        return False
    copia = {}
    for k, v in dict_receita.items():
        if k.startswith("_"):
            continue
        copia[k] = v
    raw_json = json.dumps(copia, ensure_ascii=False)

    sc = _obter_ou_criar_schema_receita()
    if sc is not None and Entity is not None:
        try:
            ent = Entity(sc)
            ent.Set("RecipeJson", unicode(raw_json))
            mat.SetEntity(ent)
            return True
        except Exception:
            pass
    try:
        setattr(mat, "_autobim_recipe_json", unicode(raw_json))
        return True
    except Exception:
        return False


def ler_receita_do_material(mat):
    """Recupera o dicionario da receita AutoBIM salva em um Material, ou None se nao houver."""
    if mat is None:
        return None
    sc = _obter_ou_criar_schema_receita()
    if sc is not None and hasattr(mat, "GetEntity"):
        try:
            ent = mat.GetEntity(sc)
            if ent is not None and ent.IsValid():
                raw = ent.Get[str]("RecipeJson") if hasattr(ent.Get, "__getitem__") else ent.Get("RecipeJson")
                if raw:
                    return json.loads(unicode(raw))
        except Exception:
            pass
    raw_fb = getattr(mat, "_autobim_recipe_json", None)
    if raw_fb:
        try:
            return json.loads(unicode(raw_fb))
        except Exception:
            return None
    return None


def listar_materiais_com_receita(doc_alvo):
    """Retorna lista ordenada [(nome_mat, mat_elem, dict_receita), ...] dos materiais AutoBIM editaveis no projeto."""
    achados = []
    if doc_alvo is None:
        return achados
    try:
        mats = FilteredElementCollector(doc_alvo).OfClass(Material).ToElements()
    except Exception:
        mats = []
    for m in mats:
        rec = ler_receita_do_material(m)
        if isinstance(rec, dict) and rec.get("padrao"):
            achados.append((_nome_elemento(m), m, rec))
    achados.sort(key=lambda item: item[0].lower())
    return achados


def listar_hachuras_modelo_projeto(doc_alvo):
    """Lista todas as hachuras de Modelo disponiveis no projeto [(nome, fpe_id_int, fpe_elem), ...]."""
    out = []
    if doc_alvo is None:
        return out
    try:
        elems = FilteredElementCollector(doc_alvo).OfClass(FillPatternElement).ToElements()
    except Exception:
        elems = []
    for el in elems:
        try:
            fp = el.GetFillPattern()
            if fp is not None and fp.Target == FillPatternTarget.Model:
                nm = unicode(fp.Name or _nome_elemento(el))
                out.append((nm, _eid_int(el.Id), el))
        except Exception:
            continue
    out.sort(key=lambda t: t[0].lower())
    return out


def _buscar_prop_asset(asset_obj, nome_prop):
    if asset_obj is None:
        return None
    try:
        p = asset_obj.FindByName(nome_prop)
        if p is not None:
            return p
    except Exception:
        pass
    try:
        return asset_obj[nome_prop]
    except Exception:
        return None


def _definir_escala_distancia_asset(prop_dist, valor_mm):
    """Converte milimetros para a unidade exata exigida por AssetPropertyDistance (Revit 2020-2027)."""
    if prop_dist is None:
        return False
    val_ft = max(1.0, float(valor_mm)) * MM
    val_convertido = None
    if "UnitUtils" in globals() and UnitUtils is not None:
        try:
            if hasattr(prop_dist, "GetUnitTypeId"):
                val_convertido = UnitUtils.ConvertFromInternalUnits(val_ft, prop_dist.GetUnitTypeId())
            elif hasattr(prop_dist, "DisplayUnitType"):
                val_convertido = UnitUtils.ConvertFromInternalUnits(val_ft, prop_dist.DisplayUnitType)
        except Exception:
            val_convertido = None
    if val_convertido is None:
        # Fallback padrao polegadas de UnifiedBitmap caso UnitUtils nao esteja ativo (ex.: mocks de teste)
        val_convertido = float(valor_mm) / 25.4
    try:
        prop_dist.Value = float(val_convertido)
        return True
    except Exception:
        return False


def _configurar_unified_bitmap_asset(bitmap_asset, caminho_png, cell_w_mm, cell_h_mm, vincular_transf=True):
    """Ajusta arquivo, escala fisica X/Y destravada, offset (0,0) e rotacao 0 em um UnifiedBitmap."""
    if bitmap_asset is None or not caminho_png:
        return False
    # 1) Destrava proporcao antes de atribuir larguras e alturas independentes!
    for nm_lock in ("texture_ScaleLock", "texture_Lock"):
        p_lk = _buscar_prop_asset(bitmap_asset, nm_lock)
        if p_lk is not None:
            try:
                p_lk.Value = False
            except Exception:
                pass

    p_bmp = _buscar_prop_asset(bitmap_asset, "unifiedbitmap_Bitmap")
    if p_bmp is not None:
        try:
            p_bmp.Value = unicode(os.path.abspath(caminho_png))
        except Exception:
            pass

    _definir_escala_distancia_asset(_buscar_prop_asset(bitmap_asset, "texture_RealWorldScaleX"), cell_w_mm)
    _definir_escala_distancia_asset(_buscar_prop_asset(bitmap_asset, "texture_RealWorldScaleY"), cell_h_mm)

    for nm_off in ("texture_RealWorldOffsetX", "texture_RealWorldOffsetY"):
        p_off = _buscar_prop_asset(bitmap_asset, nm_off)
        if p_off is not None:
            try:
                p_off.Value = 0.0
            except Exception:
                pass

    p_ang = _buscar_prop_asset(bitmap_asset, "texture_WAngle")
    if p_ang is not None:
        try:
            p_ang.Value = 0.0
        except Exception:
            pass

    for nm_rep in ("texture_URepeat", "texture_VRepeat"):
        p_rep = _buscar_prop_asset(bitmap_asset, nm_rep)
        if p_rep is not None:
            try:
                p_rep.Value = True
            except Exception:
                pass

    p_lnk = _buscar_prop_asset(bitmap_asset, "texture_LinkTextureTransforms")
    if p_lnk is not None:
        try:
            p_lnk.Value = bool(vincular_transf)
        except Exception:
            pass
    return True


def _garantir_appearance_asset_exclusivo(doc_alvo, mat, nome_desejado):
    """Garante que o Material possua um AppearanceAssetElement proprio (nao compartilhado com outros materiais)."""
    aid_atual = getattr(mat, "AppearanceAssetId", None)
    id_int = _eid_int(aid_atual)

    compartilhado = False
    if id_int > 0:
        try:
            for outro in FilteredElementCollector(doc_alvo).OfClass(Material).ToElements():
                if _eid_int(outro.Id) != _eid_int(mat.Id) and _eid_int(outro.AppearanceAssetId) == id_int:
                    compartilhado = True
                    break
        except Exception:
            compartilhado = False

    if id_int > 0 and not compartilhado:
        return aid_atual

    nome_base = _sanitizar_nome_revit(u"AutoBIM Asset - " + unicode(nome_desejado))
    nome_unico = nome_base
    suf = 2
    nomes_existentes = set()
    candidato_generic = None
    qualquer_asset = None

    try:
        for ael in FilteredElementCollector(doc_alvo).OfClass(AppearanceAssetElement).ToElements():
            nm_a = _nome_elemento(ael)
            nomes_existentes.add(nm_a.lower())
            if qualquer_asset is None:
                qualquer_asset = ael
            if candidato_generic is None:
                try:
                    ra = ael.GetRenderingAsset()
                    if ra is not None and _buscar_prop_asset(ra, "generic_diffuse") is not None:
                        candidato_generic = ael
                except Exception:
                    pass
    except Exception:
        pass

    while nome_unico.lower() in nomes_existentes:
        nome_unico = u"{} ({})".format(nome_base, suf)
        suf += 1

    origem_dup = None
    if id_int > 0:
        try:
            origem_dup = doc_alvo.GetElement(aid_atual)
        except Exception:
            origem_dup = None
    if origem_dup is None:
        origem_dup = candidato_generic or qualquer_asset

    novo_ael = None
    if origem_dup is not None and hasattr(origem_dup, "Duplicate"):
        try:
            novo_ael = origem_dup.Duplicate(nome_unico)
        except Exception:
            novo_ael = None

    if novo_ael is None and hasattr(doc_alvo, "Application"):
        try:
            app_assets = doc_alvo.Application.GetAssets(AssetType.Appearance)
            escolhido = None
            for ast in app_assets:
                if _buscar_prop_asset(ast, "generic_diffuse") is not None:
                    escolhido = ast
                    break
                if escolhido is None:
                    escolhido = ast
            if escolhido is not None:
                novo_ael = AppearanceAssetElement.Create(doc_alvo, nome_unico, escolhido)
        except Exception:
            novo_ael = None

    if novo_ael is not None:
        mat.AppearanceAssetId = novo_ael.Id
        return novo_ael.Id
    return aid_atual


def _obter_ou_conectar_bitmap(prop_alvo):
    if prop_alvo is None:
        return None
    conectado = None
    try:
        conectado = prop_alvo.GetSingleConnectedAsset()
    except Exception:
        conectado = None
    if conectado is None:
        for schema_id in ("UnifiedBitmapSchema", "UnifiedBitmap"):
            try:
                prop_alvo.AddConnectedAsset(schema_id)
                conectado = prop_alvo.GetSingleConnectedAsset()
                if conectado is not None:
                    break
            except Exception:
                continue
    return conectado


def configurar_aparencia_pbr_material(
    doc_alvo,
    mat,
    nome_material,
    path_cor,
    path_relevo,
    cell_w_mm,
    cell_h_mm,
    cor_rgb,
    intensidade_relevo=0.5,
    rugosidade=0.30,
):
    """Configura cor sombreada e o AppearanceAsset PBR (Diffuse + Bump em escala real 1:1 com a hachura)."""
    r_c, g_c, b_c = int(cor_rgb[0]), int(cor_rgb[1]), int(cor_rgb[2])
    rug = max(0.0, min(1.0, float(rugosidade)))

    try:
        mat.Color = Color(r_c, g_c, b_c)
    except Exception:
        pass
    try:
        mat.UseRenderAppearanceForShading = True
    except Exception:
        pass
    try:
        mat.Smoothness = int(round((1.0 - rug) * 100.0))
        mat.Shininess = int(round((1.0 - rug) * 128.0))
    except Exception:
        pass

    aid = _garantir_appearance_asset_exclusivo(doc_alvo, mat, nome_material)
    if _eid_int(aid) <= 0 or AppearanceAssetEditScope is None:
        return False

    scope = AppearanceAssetEditScope(doc_alvo)
    try:
        editable = scope.Start(aid)

        # Cor base e brilho/rugosidade no schema Generic
        p_diff = _buscar_prop_asset(editable, "generic_diffuse")
        if p_diff is not None:
            try:
                if hasattr(p_diff, "SetValueAsDoubles"):
                    p_diff.SetValueAsDoubles([r_c / 255.0, g_c / 255.0, b_c / 255.0, 1.0])
            except Exception:
                pass
            if path_cor and os.path.isfile(path_cor):
                bmp_diff = _obter_ou_conectar_bitmap(p_diff)
                _configurar_unified_bitmap_asset(bmp_diff, path_cor, cell_w_mm, cell_h_mm, vincular_transf=True)

        p_gloss = _buscar_prop_asset(editable, "generic_glossiness")
        if p_gloss is not None:
            try:
                p_gloss.Value = float(max(0.02, min(0.98, 1.0 - rug)))
            except Exception:
                pass

        p_metal = _buscar_prop_asset(editable, "generic_is_metal")
        if p_metal is not None:
            try:
                p_metal.Value = False
            except Exception:
                pass

        # Mapa de Relevo (Bump) sincronizado na mesma escala fisica X/Y
        p_bump = _buscar_prop_asset(editable, "generic_bump_map")
        p_bump_amt = _buscar_prop_asset(editable, "generic_bump_amount")
        if p_bump is not None:
            if path_relevo and os.path.isfile(path_relevo) and float(intensidade_relevo) > 1e-3:
                bmp_bump = _obter_ou_conectar_bitmap(p_bump)
                _configurar_unified_bitmap_asset(bmp_bump, path_relevo, cell_w_mm, cell_h_mm, vincular_transf=True)
                if p_bump_amt is not None:
                    try:
                        p_bump_amt.Value = float(max(0.02, min(1.0, float(intensidade_relevo) * 0.35)))
                    except Exception:
                        pass
            else:
                try:
                    if p_bump.NumberOfConnectedProperties > 0:
                        p_bump.RemoveConnectedAsset()
                except Exception:
                    pass
                if p_bump_amt is not None:
                    try:
                        p_bump_amt.Value = 0.0
                    except Exception:
                        pass

        scope.Commit(True)
        return True
    except Exception:
        try:
            scope.Cancel()
        except Exception:
            pass
        return False


def _definir_parametro_texto_seguro(elem, bip_nome, texto):
    if elem is None or "BuiltInParameter" not in globals() or BuiltInParameter is None:
        return
    val = unicode(texto or u"").strip()
    try:
        bip = getattr(BuiltInParameter, bip_nome, None)
        if bip is not None and hasattr(elem, "get_Parameter"):
            p = elem.get_Parameter(bip)
            if p is not None and not p.IsReadOnly:
                p.Set(val)
    except Exception:
        pass


def _procurar_material_por_nome(doc_alvo, nome_mat):
    alvo = unicode(nome_mat or u"").strip().lower()
    if not alvo:
        return None
    try:
        for m in FilteredElementCollector(doc_alvo).OfClass(Material).ToElements():
            if _nome_elemento(m).strip().lower() == alvo:
                return m
    except Exception:
        pass
    return None


def _classe_de_familia(nome_familia):
    alvo = unicode(nome_familia or u"").strip().lower()
    for nm, cls_m, _ in FAMILIAS_MATERIAL:
        if nm.lower() == alvo:
            return cls_m
    return u"Cerâmica"


def criar_ou_atualizar_material_completo(doc_alvo, cfg, usar_transacao=True):
    """Pipeline completo:
    1) Calcula celula periodica da paginacao + familias de linhas .pat;
    2) Gera texturas PBR seamless (_cor.png, _relevo.png, _normal.png) e opcionalmente exporta .pat;
    3) Cria/atualiza FillPatternElement de Modelo (1:1) e opcionalmente de Desenho (1:50);
    4) Cria/atualiza o Material no Revit (Identidade, Graficos, Hachura de Superficie, Aparencia PBR e Receita JSON).
    """
    nome_mat = _sanitizar_nome_revit(cfg.get("nome_material") or montar_nome_material(cfg))
    slug = _slug_arquivo(nome_mat)
    pasta_saida = unicode(cfg.get("pasta_saida") or _pasta_padrao_texturas())
    if not os.path.isdir(pasta_saida):
        os.makedirs(pasta_saida)

    fotos_lista = [p for p in (cfg.get("fotos_caminhos") or []) if p and os.path.isfile(p)]
    semente_num = _semente_deterministica(nome_mat, cfg.get("semente"))

    celula = construir_paginacao(
        padrao=cfg.get("padrao", "alinhado"),
        largura_mm=float(cfg.get("largura_mm", 600.0)),
        altura_mm=float(cfg.get("altura_mm", 600.0)),
        junta_h_mm=float(cfg.get("junta_h_mm", 2.0)),
        junta_v_mm=float(cfg.get("junta_v_mm", cfg.get("junta_h_mm", 2.0))),
        repeticao_alinhado=cfg.get("repeticao_alinhado", "direta"),
        fracao_h=cfg.get("fracao_h", "1/2"),
        fracao_v=cfg.get("fracao_v", None),
        angulo_chevron_deg=float(cfg.get("angulo_chevron_deg", 45.0)),
        orientacao_hex=cfg.get("orientacao_hex", "topo_plano"),
        comp_min_mm=cfg.get("comp_min_mm", None),
        transpasse_min_mm=cfg.get("transpasse_min_mm", None),
        giro_90_passos=int(cfg.get("giro_90_passos", 0)),
        modo_nao_fecha=cfg.get("modo_nao_fecha", "peca_ajustada"),
        qtd_fotos=len(fotos_lista),
        semente=semente_num,
    )

    duas_linhas = bool(cfg.get("hachura_duas_linhas", False))
    linhas_pat = converter_celula_para_linhas_pat(celula, duas_linhas=duas_linhas)

    cores_hex = list(cfg.get("cores_hex_lista") or [u"#D6D1C7"])
    clamp_ativo = bool(cfg.get("clamp_pbr", True))
    cor_principal_rgb, _ = clamp_cor_pbr(parse_hex_cor(cores_hex[0]), ativar=clamp_ativo)
    cor_rj_rgb, _ = clamp_cor_pbr(
        parse_hex_cor(cfg.get("cor_rejunte_hex", u"#8C8A86"), (138, 136, 132)),
        ativar=clamp_ativo,
    )

    borda_uso = cfg.get("borda", "reta")
    efeito_uso = cfg.get("efeito_parede", "liso")
    celula_pbr, pintura_ativa, slug_tex = _preparar_celula_pbr_e_slug(celula, cfg, slug, borda_uso, efeito_uso)

    res_pbr = gerar_mapas_pbr(
        celula=celula_pbr,
        pasta_saida=pasta_saida,
        slug_base=slug_tex,
        cores_hex_lista=cores_hex,
        regra_mistura=cfg.get("regra_mistura", "percentual"),
        percentuais_mistura=cfg.get("percentuais_mistura", None),
        listelo_passo=int(cfg.get("listelo_passo", 5)),
        variacao_tom_pct=float(cfg.get("variacao_tom_pct", 0.0)),
        cor_rejunte_hex=cfg.get("cor_rejunte_hex", u"#8C8A86"),
        fotos_caminhos=fotos_lista,
        borda=borda_uso,
        efeito_parede=efeito_uso,
        intensidade_relevo=float(cfg.get("intensidade_relevo", 0.5)),
        resolucao_px=int(cfg.get("resolucao_px", 1024)),
        clamp_pbr=clamp_ativo,
        gerar_normal=bool(cfg.get("gerar_normal", True)),
        gravar_arquivos=True,
        semente=semente_num,
        pintura_pecas=pintura_ativa,
    )

    paths_pat = (None, None)
    if bool(cfg.get("exportar_pat", False)) and linhas_pat:
        paths_pat = exportar_arquivos_pat(pasta_saida, slug, nome_mat, linhas_pat)

    tx = None
    if usar_transacao and not bool(getattr(doc_alvo, "IsModifiable", False)):
        tx = _iniciar_transacao_silenciosa(doc_alvo, u"AutoBIM - Criar/Atualizar Material")

    try:
        mat = None
        mat_orig_id = cfg.get("material_editar_id")
        if mat_orig_id is not None and int(mat_orig_id) > 0:
            try:
                cand_m = doc_alvo.GetElement(ElementId(int(mat_orig_id)))
                if isinstance(cand_m, Material):
                    mat = cand_m
                    if _nome_elemento(mat) != nome_mat and _procurar_material_por_nome(doc_alvo, nome_mat) is None:
                        try:
                            mat.Name = nome_mat
                        except Exception:
                            pass
            except Exception:
                mat = None

        if mat is None:
            mat = _procurar_material_por_nome(doc_alvo, nome_mat)
        if mat is None:
            mid = Material.Create(doc_alvo, nome_mat)
            mat = doc_alvo.GetElement(mid)

        # Metadados de Identidade
        fam_str = unicode(cfg.get("familia") or u"Porcelanato")
        try:
            mat.MaterialClass = _classe_de_familia(fam_str)
        except Exception:
            pass

        w_cm = float(cfg.get("largura_mm", 600.0)) / 10.0
        h_cm = float(cfg.get("altura_mm", 600.0)) / 10.0
        jh_mm = float(cfg.get("junta_h_mm", 2.0))
        jv_mm = float(cfg.get("junta_v_mm", jh_mm))
        if cfg.get("padrao") == "solido":
            desc_auto = u"{} - Superfície contínua".format(fam_str)
        else:
            desc_auto = u"{} - {} ({}x{} cm, junta {:.1f}x{:.1f} mm)".format(
                fam_str, _rotulo_padrao_curto(cfg), _fmt_medida_cm(w_cm), _fmt_medida_cm(h_cm), jh_mm, jv_mm
            )

        _definir_parametro_texto_seguro(mat, "ALL_MODEL_MANUFACTURER", cfg.get("fabricante", u""))
        _definir_parametro_texto_seguro(mat, "ALL_MODEL_MODEL", cfg.get("modelo", u""))
        _definir_parametro_texto_seguro(mat, "ALL_MODEL_DESCRIPTION", cfg.get("descricao") or desc_auto)
        _definir_parametro_texto_seguro(
            mat, "ALL_MODEL_INSTANCE_COMMENTS", cfg.get("comentarios") or u"Gerado por AutoBIM - Criador de Materiais"
        )

        # Hachura de Superficie (Primeiro Plano) + opcional Desenho 1:50
        fonte_hachura = unicode(cfg.get("fonte_hachura") or "gerar")
        fpe_mod = None
        fpe_des = None

        if fonte_hachura == "gerar" and linhas_pat and not celula.get("sem_hachura"):
            fpe_mod = criar_ou_atualizar_hachura_revit(doc_alvo, nome_mat, linhas_pat, eh_modelo=True, escala=1.0)
            if fpe_mod is not None:
                try:
                    mat.SurfaceForegroundPatternId = fpe_mod.Id
                    mat.SurfaceForegroundPatternColor = Color(cor_rj_rgb[0], cor_rj_rgb[1], cor_rj_rgb[2])
                except Exception:
                    pass
        elif fonte_hachura == "existente" and int(cfg.get("hachura_existente_id") or -1) > 0:
            try:
                mat.SurfaceForegroundPatternId = ElementId(int(cfg["hachura_existente_id"]))
                mat.SurfaceForegroundPatternColor = Color(cor_rj_rgb[0], cor_rj_rgb[1], cor_rj_rgb[2])
            except Exception:
                pass
        else:
            try:
                mat.SurfaceForegroundPatternId = ElementId.InvalidElementId
            except Exception:
                pass

        if bool(cfg.get("criar_hachura_desenho_1_50", False)) and linhas_pat and not celula.get("sem_hachura"):
            nm_des = _sanitizar_nome_revit(nome_mat + u" - Desenho 1-50")
            fpe_des = criar_ou_atualizar_hachura_revit(doc_alvo, nm_des, linhas_pat, eh_modelo=False, escala=0.02)

        # Aparencia PBR em escala fisica 1:1 com a celula PBR (base ou supercelula pintada a mao)
        rug = _rugosidade_de_acabamento(cfg.get("acabamento"))
        ok_pbr = configurar_aparencia_pbr_material(
            doc_alvo=doc_alvo,
            mat=mat,
            nome_material=nome_mat,
            path_cor=res_pbr["path_cor"],
            path_relevo=res_pbr["path_relevo"],
            cell_w_mm=celula_pbr["cell_w_mm"],
            cell_h_mm=celula_pbr["cell_h_mm"],
            cor_rgb=cor_principal_rgb,
            intensidade_relevo=float(cfg.get("intensidade_relevo", 0.5)),
            rugosidade=rug,
        )

        receita_salvar = dict(cfg)
        receita_salvar["nome_material"] = nome_mat
        if pintura_ativa is not None:
            receita_salvar["pintura_pecas"] = pintura_ativa
        salvar_receita_no_material(mat, receita_salvar)

        if tx is not None:
            tx.Commit()

        return {
            "material": mat,
            "material_id": _eid_int(mat.Id),
            "nome_material": nome_mat,
            "celula": celula_pbr,
            "celula_base": celula,
            "linhas_pat": linhas_pat,
            "fill_pattern_modelo": fpe_mod,
            "fill_pattern_desenho": fpe_des,
            "texturas": res_pbr,
            "arquivos_pat": paths_pat,
            "aparencia_pbr_aplicada": ok_pbr,
        }
    except Exception:
        if tx is not None:
            try:
                tx.RollBack()
            except Exception:
                pass
        raise


def inspecionar_camadas_elemento(doc_alvo, elem):
    """Inspeciona as camadas de CompoundStructure de um Piso, Parede, Forro ou Telhado selecionado."""
    if doc_alvo is None or elem is None:
        return None
    try:
        tid = elem.GetTypeId()
        if tid is None or _eid_int(tid) <= 0:
            return None
        etype = doc_alvo.GetElement(tid)
        if etype is None or not hasattr(etype, "GetCompoundStructure"):
            return None
        cs = etype.GetCompoundStructure()
        if cs is None:
            return None
        layers = list(cs.GetLayers())
        if not layers:
            return None
    except Exception:
        return None

    cat_nome = u"Elemento"
    try:
        if elem.Category is not None:
            cat_nome = unicode(elem.Category.Name)
    except Exception:
        pass

    camadas_info = []
    idx_padrao = None
    idx_largura_pos = None

    for idx_l, ly in enumerate(layers):
        fn_str = unicode(getattr(ly, "Function", u"Layer"))
        esp_mm = round(float(getattr(ly, "Width", 0.0)) / MM, 1)
        mid = getattr(ly, "MaterialId", None)
        mat_el = doc_alvo.GetElement(mid) if (mid is not None and _eid_int(mid) > 0) else None
        mat_nm = _nome_elemento(mat_el) if mat_el is not None else u"<Por categoria>"

        eh_acab = ("finish" in fn_str.lower()) or ("acabamento" in fn_str.lower())
        if eh_acab and idx_padrao is None:
            idx_padrao = idx_l
        if esp_mm > 0.0 and idx_largura_pos is None:
            idx_largura_pos = idx_l

        rotulo = u"[{}] {} ({:.1f} mm) — {}".format(idx_l + 1, fn_str, esp_mm, mat_nm)
        camadas_info.append({
            "indice": idx_l,
            "funcao": fn_str,
            "espessura_mm": esp_mm,
            "material_atual": mat_nm,
            "eh_acabamento": eh_acab,
            "rotulo": rotulo,
        })

    if idx_padrao is None:
        idx_padrao = idx_largura_pos if idx_largura_pos is not None else 0

    return {
        "elemento": elem,
        "elem_id": _eid_int(elem.Id),
        "categoria": cat_nome,
        "tipo_elemento": etype,
        "tipo_id": _eid_int(etype.Id),
        "tipo_nome": _nome_elemento(etype),
        "indice_padrao": idx_padrao,
        "camadas": camadas_info,
    }


def _procurar_tipo_mesma_classe_por_nome(doc_alvo, etype_ref, nome_alvo):
    alvo_low = unicode(nome_alvo or u"").strip().lower()
    if not alvo_low:
        return None
    try:
        cls_tipo = type(etype_ref)
        for t in FilteredElementCollector(doc_alvo).OfClass(cls_tipo).ToElements():
            if _nome_elemento(t).strip().lower() == alvo_low:
                return t
    except Exception:
        pass
    return None


def aplicar_material_em_elemento(
    doc_alvo,
    elem,
    mat_id,
    indice_camada=None,
    nome_novo_tipo=None,
    duplicar_tipo=True,
    usar_transacao=True,
):
    """Duplica o tipo do elemento hospedeiro (Piso/Parede/Forro/Telhado), substitui apenas o MaterialId
    da camada escolhida (padrao: acabamento) e aplica o novo tipo ao elemento selecionado.
    """
    info = inspecionar_camadas_elemento(doc_alvo, elem)
    if info is None:
        raise ValueError(u"O elemento selecionado não possui estrutura em camadas editável.")

    idx_c = info["indice_padrao"] if indice_camada is None else int(indice_camada)
    if idx_c < 0 or idx_c >= len(info["camadas"]):
        idx_c = info["indice_padrao"]

    mat_elem = doc_alvo.GetElement(mat_id) if not isinstance(mat_id, int) else doc_alvo.GetElement(ElementId(mat_id))
    mid_obj = mat_id if not isinstance(mat_id, int) else ElementId(int(mat_id))
    nm_mat = _nome_elemento(mat_elem) if mat_elem is not None else u"AutoBIM"

    tx = None
    if usar_transacao and not bool(getattr(doc_alvo, "IsModifiable", False)):
        tx = _iniciar_transacao_silenciosa(doc_alvo, u"AutoBIM - Aplicar Material na Camada")

    try:
        etype_orig = info["tipo_elemento"]
        if duplicar_tipo:
            sugestao = _sanitizar_nome_revit(
                nome_novo_tipo or u"{} - {}".format(info["tipo_nome"], nm_mat),
                fallback=u"AutoBIM - Tipo Revestido",
            )
            etype_alvo = _procurar_tipo_mesma_classe_por_nome(doc_alvo, etype_orig, sugestao)
            if etype_alvo is None:
                etype_alvo = etype_orig.Duplicate(sugestao)
        else:
            etype_alvo = etype_orig

        cs = etype_alvo.GetCompoundStructure()
        cs.SetMaterialId(idx_c, mid_obj)
        etype_alvo.SetCompoundStructure(cs)

        if _eid_int(etype_alvo.Id) != _eid_int(etype_orig.Id):
            elem.ChangeTypeId(etype_alvo.Id)

        if tx is not None:
            tx.Commit()

        return {
            "tipo_aplicado": etype_alvo,
            "tipo_nome": _nome_elemento(etype_alvo),
            "indice_camada": idx_c,
        }
    except Exception:
        if tx is not None:
            try:
                tx.RollBack()
            except Exception:
                pass
        raise


def obter_elemento_camadas_selecionado(doc_alvo, uidoc_alvo):
    """Retorna inspecionar_camadas_elemento do primeiro Piso/Parede/Forro/Telhado atualmente selecionado, ou None."""
    if doc_alvo is None or uidoc_alvo is None:
        return None
    try:
        ids_sel = list(uidoc_alvo.Selection.GetElementIds())
    except Exception:
        ids_sel = []
    for eid in ids_sel:
        try:
            el = doc_alvo.GetElement(eid)
            info = inspecionar_camadas_elemento(doc_alvo, el)
            if info is not None:
                return info
        except Exception:
            continue
    return None


# ==============================================================================
# 6. PRESETS INTELIGENTES, MINIATURAS VETORIAIS E INTERFACE VISUAL WPF (AUTOBIM)
# ==============================================================================

PRESETS_MEDIDA_PAGINACAO = {
    "alinhado": (60.0, 60.0, 3.0),
    "horizontal": (30.0, 60.0, 2.0),
    "vertical": (60.0, 30.0, 2.0),
    "transpassado": (20.0, 10.0, 2.0),
    "diagonal": (60.0, 60.0, 3.0),
    "aparelho_ingles": (20.0, 6.0, 5.0),
    "aparelho_flamengo": (20.0, 6.0, 5.0),
    "aparelho_americano": (20.0, 6.0, 5.0),
    "espinha_peixe": (7.0, 42.0, 0.0),
    "escama_peixe": (7.0, 42.0, 0.0),
    "chevron": (15.0, 60.0, 0.0),
    "espinha_dupla": (7.0, 42.0, 0.0),
    "espinha_tripla": (7.0, 42.0, 0.0),
    "dama": (7.0, 21.0, 0.0),
    "cesto_miolo": (15.0, 30.0, 0.0),
    "padrao_frances": (60.0, 40.0, 3.0),
    "opus_romano": (60.0, 40.0, 3.0),
    "ashlar": (60.0, 40.0, 3.0),
    "amarelinha": (40.0, 40.0, 2.0),
    "cata_vento": (20.0, 40.0, 2.0),
    "tabua_corrida": (15.0, 120.0, 0.0),
    "reguas": (15.0, 120.0, 0.0),
    "deck": (14.0, 100.0, 5.0),
    "paralelepipedo": (20.0, 12.0, 8.0),
    "hexagonal": (20.0, 20.0, 2.0),
    "losango": (20.0, 34.0, 2.0),
    "cubo_3d": (20.0, 11.5, 2.0),
    "triangulo": (20.0, 17.3, 2.0),
    "octogono_tozinho": (20.0, 20.0, 2.0),
    "intertravado_16": (22.0, 11.0, 3.0),
    "irregular": (40.0, 40.0, 8.0),
    "pedra_retangulos": (60.0, 40.0, 8.0),
    "cacos": (25.0, 25.0, 6.0),
    "solido": (100.0, 100.0, 0.0),
}

CATEGORIAS_GALERIA = [
    ("todos", u"Todos"),
    ("grade", u"Grade e tijolo"),
    ("espinha", u"Espinha e chevron"),
    ("modular", u"Cesto e modular"),
    ("reguas", u"Réguas e madeiras"),
    ("geometricos", u"Geométricos"),
    ("pedras", u"Pedras"),
]

CATEGORIA_DE_PAGINACAO = {
    "alinhado": "grade",
    "transpassado": "grade",
    "horizontal": "grade",
    "vertical": "grade",
    "diagonal": "grade",
    "aparelho_ingles": "grade",
    "aparelho_flamengo": "grade",
    "aparelho_americano": "grade",
    "solido": "grade",
    "espinha_peixe": "espinha",
    "escama_peixe": "espinha",
    "chevron": "espinha",
    "espinha_dupla": "espinha",
    "espinha_tripla": "espinha",
    "dama": "modular",
    "cesto_miolo": "modular",
    "padrao_frances": "modular",
    "opus_romano": "modular",
    "ashlar": "modular",
    "amarelinha": "modular",
    "cata_vento": "modular",
    "tabua_corrida": "reguas",
    "reguas": "reguas",
    "deck": "reguas",
    "paralelepipedo": "reguas",
    "hexagonal": "geometricos",
    "losango": "geometricos",
    "cubo_3d": "geometricos",
    "triangulo": "geometricos",
    "octogono_tozinho": "geometricos",
    "intertravado_16": "geometricos",
    "irregular": "pedras",
    "pedra_retangulos": "pedras",
    "cacos": "pedras",
}

SINONIMOS_BUSCA_PAGINACAO = {
    "espinha_peixe": u"espiga herringbone 45",
    "escama_peixe": u"espinha 90 paver",
    "chevron": u"espinha hungara seta",
    "dama": u"basketweave cesto taco",
    "cesto_miolo": u"basketweave tozinho",
    "padrao_frances": u"versailles travertino",
    "amarelinha": u"hopscotch",
    "cata_vento": u"pinwheel",
    "intertravado_16": u"paver onda bloquete calçada",
    "irregular": u"opus incertum crazy paving flagging pedra rustica",
    "cacos": u"ardosia quebrada",
    "solido": u"pintura tinta cimento queimado microcimento grafiato marmorizado",
}

MAIS_USADOS_PAGINACOES = [
    "alinhado",
    "transpassado",
    "espinha_peixe",
    "escama_peixe",
    "dama",
    "hexagonal",
]

_CACHE_MINIATURAS = {}


def calcular_medida_real_peca(larg_cm, alt_cm, junta_h_mm, junta_v_mm, eh_medida_real=True):
    """Retorna (larg_real_mm, alt_real_mm).
    Se eh_medida_real=False (medida nominal), desconta o rejunte para que (peca + junta) feche o modulo nominal exato.
    """
    w_mm = max(10.0, float(larg_cm) * 10.0)
    h_mm = max(10.0, float(alt_cm) * 10.0)
    if eh_medida_real:
        return w_mm, h_mm
    jh = max(0.0, float(junta_h_mm))
    jv = max(0.0, float(junta_v_mm))
    return max(10.0, w_mm - jv), max(10.0, h_mm - jh)


def calcular_rejunte_em_pixels(celula, junta_mm, resolucao_px):
    """Calcula quantos pixels o rejunte ocupara na textura PBR na resolucao selecionada."""
    if not celula or float(junta_mm) <= 1e-4:
        return 0.0
    cw = max(1.0, float(celula.get("cell_w_mm") or 100.0))
    ch = max(1.0, float(celula.get("cell_h_mm") or 100.0))
    iw, _ = _dimensoes_bitmap_proporcionais(cw, ch, resolucao_px)
    return round(float(junta_mm) * (float(iw) / cw), 1)


def gerar_miniatura_padrao_png(chave_padrao, tamanho_px=64):
    """Gera e coloca em cache uma miniatura visual nitida (PNG) da paginacao para a galeria de escolha."""
    chave = unicode(chave_padrao or "alinhado")
    sz = max(32, min(128, int(tamanho_px or 64)))
    cache_key = (chave, sz)
    if cache_key in _CACHE_MINIATURAS:
        return _CACHE_MINIATURAS[cache_key]

    w_cm, h_cm, j_mm = PRESETS_MEDIDA_PAGINACAO.get(chave, (60.0, 60.0, 2.0))
    if chave == "solido":
        buf = bytearray(sz * sz * 3)
        for i in range(sz * sz):
            i3 = i * 3
            buf[i3] = 235
            buf[i3 + 1] = 232
            buf[i3 + 2] = 226
        png_bytes = _escrever_png_rgb_puro(None, sz, sz, buf)
        _CACHE_MINIATURAS[cache_key] = png_bytes
        return png_bytes

    cel = construir_paginacao(
        padrao=chave,
        largura_mm=w_cm * 10.0,
        altura_mm=h_cm * 10.0,
        junta_h_mm=j_mm,
        junta_v_mm=j_mm,
        semente=42,
    )

    if HAS_SYSTEM_DRAWING:
        bmp = SD.Bitmap(sz, sz, SDI.PixelFormat.Format24bppRgb)
        try:
            g = SD.Graphics.FromImage(bmp)
            try:
                g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
                g.Clear(SD.Color.FromArgb(241, 239, 234))

                cw = max(1.0, float(cel["cell_w_mm"]))
                ch = max(1.0, float(cel["cell_h_mm"]))
                # Repete celulas suficientes para preencher o quadrado de miniatura com leitura imediata
                alvo_lado = max(cw, ch) * (1.15 if len(cel.get("pecas") or []) >= 6 else 2.2)
                rep_x = max(1, int(math.ceil(alvo_lado / cw)) + 1)
                rep_y = max(1, int(math.ceil(alvo_lado / ch)) + 1)
                esc = float(sz) / alvo_lado

                pen = SD.Pen(SD.Color.FromArgb(230, 30, 41, 59), 1.1)
                try:
                    segs = cel.get("juntas_1linha") or []
                    for pt_a, pt_b in segs:
                        s_min_x = min(pt_a[0], pt_b[0])
                        s_max_x = max(pt_a[0], pt_b[0])
                        s_min_y = min(pt_a[1], pt_b[1])
                        s_max_y = max(pt_a[1], pt_b[1])
                        kx0 = int(math.floor(-s_max_x / cw))
                        kx1 = int(math.ceil((alvo_lado - s_min_x) / cw))
                        ky0 = int(math.floor(-s_max_y / ch))
                        ky1 = int(math.ceil((alvo_lado - s_min_y) / ch))
                        for rx in range(kx0, kx1 + 1):
                            ox = rx * cw
                            for ry in range(ky0, ky1 + 1):
                                oy = ry * ch
                                ax = float((pt_a[0] + ox) * esc)
                                ay = float(sz - ((pt_a[1] + oy) * esc))
                                bx = float((pt_b[0] + ox) * esc)
                                by = float(sz - ((pt_b[1] + oy) * esc))
                                if max(ax, bx) < -2 or min(ax, bx) > sz + 2:
                                    continue
                                if max(ay, by) < -2 or min(ay, by) > sz + 2:
                                    continue
                                g.DrawLine(pen, ax, ay, bx, by)
                finally:
                    pen.Dispose()
            finally:
                g.Dispose()

            ms = MemoryStream()
            bmp.Save(ms, SDI.ImageFormat.Png)
            png_bytes = bytes(bytearray(ms.ToArray()))
            _CACHE_MINIATURAS[cache_key] = png_bytes
            return png_bytes
        finally:
            bmp.Dispose()

    # Fallback 100% Python puro (CPython / testes)
    buf_c, _ = _rasterizar_pbr_python_puro(
        cel, [(238, 235, 229)], (51, 65, 85), sz, sz, borda="reta", intensidade=0.2, semente=42
    )
    png_bytes = _escrever_png_rgb_puro(None, sz, sz, buf_c)
    _CACHE_MINIATURAS[cache_key] = png_bytes
    return png_bytes


def _preparar_celula_pbr_e_slug(celula_base, cfg, slug, borda_uso, efeito_uso):
    """Determina a celula PBR (supercelula quando em Pintar a mao), o mapa filtrado de pintura e o slug de textura."""
    modo_sup = int(cfg.get("modo_superficie") or 0)
    if modo_sup == 3 and celula_base and not celula_base.get("sem_hachura"):
        bloco_p = int(cfg.get("bloco_pintura") or BLOCO_PINTURA_PADRAO)
        celula_pbr = expandir_celula_bloco_pintura(celula_base, bloco_p)
        b_ef = int(celula_pbr.get("bloco_pintura", 1))
        pintura_ativa = filtrar_pintura_ativa(
            cfg.get("pintura_pecas") or {}, b_ef, len(celula_base.get("pecas") or [])
        )
        slug_tex = u"{}_pintura_{}x{}".format(slug, b_ef, b_ef)
        if borda_uso != "reta":
            slug_tex = u"{}_borda_{}".format(slug_tex, borda_uso)
        return celula_pbr, pintura_ativa, slug_tex

    slug_tex = (
        u"{}_{}".format(slug, efeito_uso)
        if cfg.get("padrao") == "solido"
        else (u"{}_borda_{}".format(slug, borda_uso) if borda_uso != "reta" else slug)
    )
    return celula_base, None, slug_tex


def disparar_comando_pos_criacao_revit(uidoc_alvo, acao_pos):
    """Dispara o comando nativo do Revit apos criar o material: Paint ('aplicar_face') ou Materials ('ver_navegador')."""
    if uidoc_alvo is None or RevitCommandId is None or PostableCommand is None:
        return False
    uiapp = getattr(uidoc_alvo, "Application", None)
    if uiapp is None:
        return False
    mapa_cmd = {
        "aplicar_face": getattr(PostableCommand, "Paint", None),
        "ver_navegador": getattr(PostableCommand, "Materials", None),
    }
    pc = mapa_cmd.get(unicode(acao_pos or u"").strip().lower())
    if pc is None:
        return False
    try:
        cmd_id = RevitCommandId.LookupPostableCommandId(pc)
        if cmd_id is not None and uiapp.CanPostCommand(cmd_id):
            uiapp.PostCommand(cmd_id)
            return True
    except Exception:
        pass
    return False


def criar_hachura_e_texturas_sem_material(doc_alvo, cfg, usar_transacao=True):
    """Cria/atualiza apenas as hachuras no Revit (Modelo/Desenho) e exporta os PNGs PBR sem criar Material."""
    nome_mat = _sanitizar_nome_revit(cfg.get("nome_material") or montar_nome_material(cfg))
    slug = _slug_arquivo(nome_mat)
    pasta_saida = unicode(cfg.get("pasta_saida") or _pasta_padrao_texturas())
    if not os.path.isdir(pasta_saida):
        os.makedirs(pasta_saida)

    fotos_lista = [p for p in (cfg.get("fotos_caminhos") or []) if p and os.path.isfile(p)]
    semente_num = _semente_deterministica(nome_mat, cfg.get("semente"))

    celula = construir_paginacao(
        padrao=cfg.get("padrao", "alinhado"),
        largura_mm=float(cfg.get("largura_mm", 600.0)),
        altura_mm=float(cfg.get("altura_mm", 600.0)),
        junta_h_mm=float(cfg.get("junta_h_mm", 2.0)),
        junta_v_mm=float(cfg.get("junta_v_mm", cfg.get("junta_h_mm", 2.0))),
        repeticao_alinhado=cfg.get("repeticao_alinhado", "direta"),
        fracao_h=cfg.get("fracao_h", "1/2"),
        fracao_v=cfg.get("fracao_v", None),
        angulo_chevron_deg=float(cfg.get("angulo_chevron_deg", 45.0)),
        orientacao_hex=cfg.get("orientacao_hex", "topo_plano"),
        comp_min_mm=cfg.get("comp_min_mm", None),
        transpasse_min_mm=cfg.get("transpasse_min_mm", None),
        giro_90_passos=int(cfg.get("giro_90_passos", 0)),
        modo_nao_fecha=cfg.get("modo_nao_fecha", "peca_ajustada"),
        qtd_fotos=len(fotos_lista),
        semente=semente_num,
    )
    duas_linhas = bool(cfg.get("hachura_duas_linhas", False))
    linhas_pat = converter_celula_para_linhas_pat(celula, duas_linhas=duas_linhas)

    gerar_cor = bool(cfg.get("gerar_png_cor", True))
    gerar_rel = bool(cfg.get("gerar_png_relevo", True))
    gerar_nrm = bool(cfg.get("gerar_normal", True))
    borda_uso = cfg.get("borda", "reta")
    efeito_uso = cfg.get("efeito_parede", "liso")
    celula_pbr, pintura_ativa, slug_tex = _preparar_celula_pbr_e_slug(celula, cfg, slug, borda_uso, efeito_uso)
    res_pbr = None
    if gerar_cor or gerar_rel or gerar_nrm:
        res_pbr = gerar_mapas_pbr(
            celula=celula_pbr,
            pasta_saida=pasta_saida,
            slug_base=slug_tex,
            cores_hex_lista=list(cfg.get("cores_hex_lista") or [u"#D6D1C7"]),
            regra_mistura=cfg.get("regra_mistura", "percentual"),
            percentuais_mistura=cfg.get("percentuais_mistura", None),
            listelo_passo=int(cfg.get("listelo_passo", 5)),
            variacao_tom_pct=float(cfg.get("variacao_tom_pct", 0.0)),
            cor_rejunte_hex=cfg.get("cor_rejunte_hex", u"#8C8A86"),
            fotos_caminhos=fotos_lista,
            borda=borda_uso,
            efeito_parede=efeito_uso,
            intensidade_relevo=float(cfg.get("intensidade_relevo", 0.5)),
            resolucao_px=int(cfg.get("resolucao_px", 1024)),
            clamp_pbr=bool(cfg.get("clamp_pbr", True)),
            gerar_normal=gerar_nrm,
            gravar_arquivos=True,
            semente=semente_num,
            pintura_pecas=pintura_ativa,
        )

    fpe_mod = None
    fpe_des = None
    tx = None
    if usar_transacao and doc_alvo is not None and not bool(getattr(doc_alvo, "IsModifiable", False)):
        tx = _iniciar_transacao_silenciosa(doc_alvo, u"AutoBIM - Criar Hachura e Texturas")
    try:
        if doc_alvo is not None and linhas_pat and not celula.get("sem_hachura"):
            if bool(cfg.get("criar_hachura_modelo", True)):
                fpe_mod = criar_ou_atualizar_hachura_revit(doc_alvo, nome_mat, linhas_pat, eh_modelo=True, escala=1.0)
            if bool(cfg.get("criar_hachura_desenho_1_50", False)):
                nm_des = _sanitizar_nome_revit(nome_mat + u" - Desenho 1-50")
                fpe_des = criar_ou_atualizar_hachura_revit(doc_alvo, nm_des, linhas_pat, eh_modelo=False, escala=0.02)
        if tx is not None:
            tx.Commit()
    except Exception:
        if tx is not None:
            try:
                tx.RollBack()
            except Exception:
                pass
        raise

    return {
        "nome_material": nome_mat,
        "celula": celula_pbr,
        "celula_base": celula,
        "linhas_pat": linhas_pat,
        "fill_pattern_modelo": fpe_mod,
        "fill_pattern_desenho": fpe_des,
        "texturas": res_pbr,
    }


def gerar_png_previa_ui(
    celula,
    res_pbr,
    modo_previa="imagem",
    repetir_2x2=True,
    duas_linhas_hachura=False,
    mostrar_borda_bloco=False,
):
    """Compoe o PNG exibido na previa ao vivo:
    - 'imagem': textura PBR seamless (2x2, 1x1 ou supercelula pintada)
    - 'hachura': desenho vetorial limpo da hachura 2D sobre fundo claro
    - 'luz_45' / 'luz_15': previa de relevo com luz a 45 ou 15 graus rasante
    """
    bytes_base = (
        res_pbr["png_luz_bytes"]
        if modo_previa in ("luz_45", "luz_15")
        else res_pbr["png_cor_bytes"]
    )
    if not HAS_SYSTEM_DRAWING or not bytes_base:
        return bytes_base

    enq = calcular_enquadramento_previa(celula, repetir_2x2=repetir_2x2, tamanho_quadro_px=380)
    cw = enq["cell_w_mm"]
    ch = enq["cell_h_mm"]
    alvo_mm = enq["alvo_mm"]
    rep_x = enq["rep_x"]
    rep_y = enq["rep_y"]
    ow = enq["ow"]
    oh = enq["oh"]
    esc = enq["esc"]

    bmp_out = SD.Bitmap(ow, oh, SDI.PixelFormat.Format24bppRgb)
    bmp_tile = None
    ms_in = None
    try:
        g = SD.Graphics.FromImage(bmp_out)
        try:
            g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
            g.InterpolationMode = SD2D.InterpolationMode.HighQualityBicubic

            def _desenhar_juntas_canvas(segs_lista, pen_uso):
                for pt_a, pt_b in (segs_lista or []):
                    s_min_x = min(pt_a[0], pt_b[0])
                    s_max_x = max(pt_a[0], pt_b[0])
                    s_min_y = min(pt_a[1], pt_b[1])
                    s_max_y = max(pt_a[1], pt_b[1])
                    kx0 = int(math.floor(-s_max_x / cw))
                    kx1 = int(math.ceil((alvo_mm - s_min_x) / cw))
                    ky0 = int(math.floor(-s_max_y / ch))
                    ky1 = int(math.ceil((alvo_mm - s_min_y) / ch))
                    for rx in range(kx0, kx1 + 1):
                        ox_mm = rx * cw
                        for ry in range(ky0, ky1 + 1):
                            oy_mm = ry * ch
                            ax = float((pt_a[0] + ox_mm) * esc)
                            ay = float(oh - ((pt_a[1] + oy_mm) * esc))
                            bx = float((pt_b[0] + ox_mm) * esc)
                            by = float(oh - ((pt_b[1] + oy_mm) * esc))
                            if max(ax, bx) < -2.0 or min(ax, bx) > ow + 2.0:
                                continue
                            if max(ay, by) < -2.0 or min(ay, by) > oh + 2.0:
                                continue
                            g.DrawLine(pen_uso, ax, ay, bx, by)

            if modo_previa == "hachura":
                g.Clear(SD.Color.FromArgb(248, 250, 252))
                if not celula.get("sem_hachura"):
                    segs_j = celula.get("juntas_2linhas") if duas_linhas_hachura else celula.get("juntas_1linha")
                    pen_h = SD.Pen(SD.Color.FromArgb(235, 30, 41, 59), 1.25)
                    try:
                        _desenhar_juntas_canvas(segs_j, pen_h)
                    finally:
                        pen_h.Dispose()
            else:
                arr_in = Array[Byte](bytearray(bytes_base))
                ms_in = MemoryStream(arr_in)
                bmp_tile = SD.Bitmap(ms_in)
                tw = cw * esc
                th = ch * esc
                # WrapMode.Tile elimina qualquer costura/linha fantasma nas bordas da repeticao
                ia = SDI.ImageAttributes()
                try:
                    ia.SetWrapMode(SD2D.WrapMode.Tile)
                    for rx in range(rep_x):
                        for ry in range(rep_y):
                            y_top = oh - (ry + 1) * th
                            dest_rect = SD.Rectangle(
                                int(math.floor(rx * tw)),
                                int(math.floor(y_top)),
                                int(math.ceil(tw)) + 1,
                                int(math.ceil(th)) + 1,
                            )
                            g.DrawImage(
                                bmp_tile, dest_rect, 0, 0, bmp_tile.Width, bmp_tile.Height, SD.GraphicsUnit.Pixel, ia
                            )
                finally:
                    ia.Dispose()

                # Na aba Imagem, garante leitura nitida das juntas mesmo em junta seca ou celulas grandes
                if modo_previa == "imagem" and not celula.get("sem_hachura"):
                    segs_j = celula.get("juntas_1linha") or []
                    pen_j = SD.Pen(SD.Color.FromArgb(195, 55, 60, 68), 1.05)
                    try:
                        _desenhar_juntas_canvas(segs_j, pen_j)
                    finally:
                        pen_j.Dispose()

            # No modo Pintar a mao, desenha linhas tracejadas marcando a fronteira de repeticao do bloco
            if mostrar_borda_bloco and not celula.get("sem_hachura"):
                pen_bl = SD.Pen(SD.Color.FromArgb(230, 217, 78, 40), 1.8)
                pen_bl.DashStyle = SD2D.DashStyle.Dash
                try:
                    kx_b = 1
                    while (kx_b * cw * esc) < ow - 1.0:
                        xp = float(kx_b * cw * esc)
                        g.DrawLine(pen_bl, xp, 0.0, xp, float(oh))
                        kx_b += 1
                    ky_b = 1
                    while (ky_b * ch * esc) < oh - 1.0:
                        yp = float(oh - (ky_b * ch * esc))
                        g.DrawLine(pen_bl, 0.0, yp, float(ow), yp)
                        ky_b += 1
                finally:
                    pen_bl.Dispose()
        finally:
            g.Dispose()

        ms_out = MemoryStream()
        bmp_out.Save(ms_out, SDI.ImageFormat.Png)
        return bytes(bytearray(ms_out.ToArray()))
    finally:
        bmp_out.Dispose()
        if bmp_tile is not None:
            bmp_tile.Dispose()
        if ms_in is not None:
            ms_in.Dispose()


PASSOS_GUIA = (
    ("guia_identidade", None, u"Identifique o material",
     u"Escolha a família e informe fabricante, modelo, cor e acabamento. Confira o nome que aparecerá no Revit."),
    ("btn_abrir_galeria", None, u"Escolha a paginação",
     u"Abra a galeria para visualizar e escolher um padrão. Use as opções abaixo do seletor para ajustar o padrão escolhido."),
    ("txt_larg_cm", "txt_alt_cm", u"Informe as dimensões",
     u"Defina largura e altura da peça e confira as medidas do rejunte. Para acabamentos monolíticos, ajuste a escala da textura na seção de paginação."),
    ("btn_prev_imagem", "btn_prev_luz15", u"Compare as prévias",
     u"Alterne entre imagem, hachura e iluminação. Use a fonte da cor abaixo da prévia para escolher cores, imagens ou pintar à mão."),
    ("btn_gen_relevo", "btn_gen_normal", u"Escolha as saídas",
     u"Configure a hachura e os mapas de textura que deseja gerar. Mais abaixo, ajuste a resolução e a pasta de saída."),
    ("btn_exportar_pat", "btn_criar_material", u"Exporte ou crie o material",
     u"Use Exportar .pat para a hachura ou escolha uma das ações de criação. Concluir fecha o guia."),
)

PASSOS_GALERIA = (
    ("txt_busca_padrao", "pnl_filtros_cat", u"Encontre um padrão",
     u"Pesquise pelo nome ou filtre pela categoria. Selecione um cartão para voltar ao formulário com o padrão escolhido."),
    ("btn_fechar_galeria", None, u"Volte à paginação",
     u"Use Fechar para voltar ao formulário com a seleção atual."),
)

XAML_CRIADOR_MATERIAIS = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM - Criador de Materiais e Paginações PBR"
        Width="1080" Height="820" MinWidth="960" MinHeight="680"
        WindowStartupLocation="CenterScreen" Background="#F8FAFC">
    <Window.Resources>
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,10,0,6"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="VerticalAlignment" Value="Center"/>
        </Style>
""" + XAML_OPCAO_C + u"""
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
    </Window.Resources>

    <Grid Background="#F8FAFC">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <!-- Barra Superior AutoBIM -->
        <Border Grid.Row="0" x:Name="brd_cabecalho" Style="{StaticResource CabecalhoClaro}">
            <DockPanel>
                <Image x:Name="img_comando" Width="36" Height="36" Stretch="Uniform"
                       VerticalAlignment="Center" Margin="0,0,14,0"/>
                <StackPanel DockPanel.Dock="Right" Orientation="Horizontal" VerticalAlignment="Center" Margin="14,0,0,0">
                    <TextBlock Text="Receitas" Foreground="#475569" VerticalAlignment="Center" Margin="0,0,8,0" FontSize="11.5"/>
                    <ComboBox x:Name="cmb_receita_existente" Width="210" Height="30" VerticalContentAlignment="Center"/>
                    <Button x:Name="btn_como_usar" Content="Como usar" Style="{StaticResource PrimaryCta}"
                            Foreground="White" Margin="10,0,0,0" VerticalAlignment="Center"/>
                </StackPanel>
                <StackPanel VerticalAlignment="Center">
                    <TextBlock Text="Criador de Materiais" Style="{StaticResource TituloCabecalhoClaro}"/>
                    <TextBlock Text="Crie hachuras e texturas PBR a partir da peça, do rejunte e da paginação."
                               Style="{StaticResource DescricaoCabecalhoClaro}"/>
                </StackPanel>
            </DockPanel>
        </Border>

        <!-- Corpo Principal em 2 Colunas -->
        <Grid Grid.Row="1" Margin="18,12,18,8">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="16"/>
                <ColumnDefinition Width="445"/>
            </Grid.ColumnDefinitions>

            <!-- COLUNA ESQUERDA: Alterna entre Formulario Principal e Galeria Visual de Padroes -->
            <Grid Grid.Column="0">

                <!-- MODO 1: Formulario Principal -->
                <ScrollViewer x:Name="scr_formulario" VerticalScrollBarVisibility="Auto" Padding="0,0,8,0">
                    <StackPanel>

                        <Border x:Name="guia_identidade" Background="White" BorderBrush="#E2E8F0" BorderThickness="1"
                                CornerRadius="8" Padding="14,12" Margin="0,0,0,10">
                            <StackPanel>
                                <TextBlock Text="IDENTIFICAÇÃO" Style="{StaticResource SecTitle}"/>
                                <!-- Identidade -->
                                <Grid Margin="0,0,0,4">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="105"/>
                                        <ColumnDefinition Width="*"/>
                                        <ColumnDefinition Width="12"/>
                                        <ColumnDefinition Width="85"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <Grid.RowDefinitions>
                                        <RowDefinition Height="Auto"/>
                                        <RowDefinition Height="Auto"/>
                                        <RowDefinition Height="Auto"/>
                                        <RowDefinition Height="Auto"/>
                                    </Grid.RowDefinitions>

                                    <TextBlock Grid.Row="0" Grid.Column="0" Text="Família *" Style="{StaticResource FieldLabel}" Margin="0,0,0,7"/>
                                    <ComboBox x:Name="cmb_familia" Grid.Row="0" Grid.Column="1" Grid.ColumnSpan="4" Height="28" VerticalContentAlignment="Center" Margin="0,0,0,7"/>

                                    <TextBlock Grid.Row="1" Grid.Column="0" Text="Fabricante" Style="{StaticResource FieldLabel}" Margin="0,0,0,7"/>
                                    <TextBox x:Name="txt_fabricante" Grid.Row="1" Grid.Column="1" Height="27" VerticalContentAlignment="Center" Padding="6,0" Margin="0,0,0,7"/>
                                    <TextBlock Grid.Row="1" Grid.Column="3" Text="Modelo" Style="{StaticResource FieldLabel}" Margin="0,0,0,7"/>
                                    <TextBox x:Name="txt_modelo" Grid.Row="1" Grid.Column="4" Height="27" VerticalContentAlignment="Center" Padding="6,0" Margin="0,0,0,7"/>

                                    <TextBlock Grid.Row="2" Grid.Column="0" Text="Nome da cor" Style="{StaticResource FieldLabel}" Margin="0,0,0,7"/>
                                    <TextBox x:Name="txt_cor_nome" Grid.Row="2" Grid.Column="1" Height="27" VerticalContentAlignment="Center" Padding="6,0" Margin="0,0,0,7"/>
                                    <TextBlock Grid.Row="2" Grid.Column="3" Text="Acabamento" Style="{StaticResource FieldLabel}" Margin="0,0,0,7"/>
                                    <ComboBox x:Name="cmb_acabamento" Grid.Row="2" Grid.Column="4" Height="27" VerticalContentAlignment="Center" Margin="0,0,0,7"/>

                                    <TextBlock Grid.Row="3" Grid.Column="0" Text="Nome no Revit" Style="{StaticResource FieldLabel}" FontWeight="SemiBold"/>
                                    <Grid Grid.Row="3" Grid.Column="1" Grid.ColumnSpan="4">
                                        <Grid.ColumnDefinitions>
                                            <ColumnDefinition Width="*"/>
                                            <ColumnDefinition Width="Auto"/>
                                        </Grid.ColumnDefinitions>
                                        <TextBox x:Name="txt_nome_material" Grid.Column="0" Height="27" VerticalContentAlignment="Center" Padding="6,0" Background="#F1F5F9" FontWeight="SemiBold" Margin="0,0,8,0"/>
                                        <CheckBox x:Name="chk_nome_auto" Grid.Column="1" Content="Automático" IsChecked="True" VerticalAlignment="Center" FontSize="11.5"/>
                                    </Grid>
                                </Grid>

                                <Border Height="1" Background="#E2E8F0" Margin="0,10,0,2"/>

                            </StackPanel>
                        </Border>
                        <Border Background="White" BorderBrush="#E2E8F0" BorderThickness="1"
                                CornerRadius="8" Padding="14,12" Margin="0,0,0,10">
                            <StackPanel>
                                <!-- PAGINACAO -->
                                <TextBlock Text="PAGINAÇÃO" Style="{StaticResource SecTitle}"/>

                                <!-- Seletor Visual de Padrao (abre a Galeria) + Botao Girar 90 -->
                                <Grid Margin="0,0,0,8">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="105"/>
                                        <ColumnDefinition Width="*"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Padrão" Style="{StaticResource FieldLabel}"/>
                                    <Button x:Name="btn_abrir_galeria" Grid.Column="1" Height="42" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" Cursor="Hand" Margin="0,0,8,0" HorizontalContentAlignment="Stretch" Padding="6,3">
                                        <Grid>
                                            <Grid.ColumnDefinitions>
                                                <ColumnDefinition Width="Auto"/>
                                                <ColumnDefinition Width="*"/>
                                                <ColumnDefinition Width="Auto"/>
                                            </Grid.ColumnDefinitions>
                                            <Border Grid.Column="0" Width="32" Height="32" CornerRadius="4" BorderBrush="#CBD5E1" BorderThickness="1" Background="#F1EFEA" Margin="0,0,10,0">
                                                <Image x:Name="img_padrao_atual" Stretch="UniformToFill"/>
                                            </Border>
                                            <StackPanel Grid.Column="1" VerticalAlignment="Center">
                                                <TextBlock x:Name="lbl_padrao_atual" Text="Alinhado" FontSize="12.5" FontWeight="SemiBold" Foreground="#0F172A"/>
                                                <TextBlock Text="Abrir galeriamente" FontSize="10.5" Foreground="#64748B"/>
                                            </StackPanel>
                                            <TextBlock Grid.Column="2" Text="▾" FontSize="14" Foreground="#475569" VerticalAlignment="Center" Margin="6,0,4,0"/>
                                        </Grid>
                                    </Button>
                                    <Button x:Name="btn_girar_90" Grid.Column="2" Content="↻ 0°" Width="54" Height="42" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" Foreground="#0F172A" FontWeight="SemiBold" Cursor="Hand" ToolTip="Girar paginação em passos de 90°"/>
                                </Grid>

                                <!-- Sub-opcoes dinamicas por padrao -->
                                <WrapPanel x:Name="pnl_sub_alinhado" Margin="105,0,0,8">
                                    <TextBlock Text="Repetição:" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                    <ComboBox x:Name="cmb_repeticao" Width="230" Height="26"/>
                                </WrapPanel>

                                <WrapPanel x:Name="pnl_sub_transpasse" Margin="105,0,0,8" Visibility="Collapsed">
                                    <TextBlock Text="Transpasse:" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                    <ComboBox x:Name="cmb_transpasse_h" Width="155" Height="26" Margin="0,0,10,0"/>
                                    <CheckBox x:Name="chk_transpasse_v" Content="Vertical:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                                    <ComboBox x:Name="cmb_transpasse_v" Width="130" Height="26" IsEnabled="False"/>
                                </WrapPanel>

                                <WrapPanel x:Name="pnl_sub_chevron" Margin="105,0,0,8" Visibility="Collapsed">
                                    <TextBlock Text="Ângulo Chevron (15° a 75°):" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                    <TextBox x:Name="txt_ang_chevron" Text="45" Width="60" Height="26" VerticalContentAlignment="Center" Padding="6,0"/>
                                </WrapPanel>

                                <WrapPanel x:Name="pnl_sub_hex" Margin="105,0,0,8" Visibility="Collapsed">
                                    <TextBlock Text="Orientação:" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                    <ComboBox x:Name="cmb_orient_hex" Width="220" Height="26"/>
                                </WrapPanel>

                                <WrapPanel x:Name="pnl_sub_madeira" Margin="105,0,0,8" Visibility="Collapsed">
                                    <TextBlock Text="Comp. mín. / Barrote (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                    <TextBox x:Name="txt_comp_min_cm" Text="45" Width="58" Height="26" VerticalContentAlignment="Center" Padding="6,0" Margin="0,0,12,0"/>
                                    <TextBlock Text="Transpasse mín. (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                    <TextBox x:Name="txt_transp_min_cm" Text="20" Width="55" Height="26" VerticalContentAlignment="Center" Padding="6,0"/>
                                </WrapPanel>

                                <!-- Sub-opcoes para Pintura, Texturas de Parede (10 efeitos) e Cimento Queimado / Monolitico -->
                                <StackPanel x:Name="pnl_sub_solido_efeito" Margin="0,2,0,8" Visibility="Collapsed">
                                    <Grid Margin="0,0,0,6">
                                        <Grid.ColumnDefinitions>
                                            <ColumnDefinition Width="105"/>
                                            <ColumnDefinition Width="*"/>
                                        </Grid.ColumnDefinitions>
                                        <TextBlock Grid.Column="0" Text="Efeito textura" Style="{StaticResource FieldLabel}"/>
                                        <ComboBox x:Name="cmb_efeito_parede" Grid.Column="1" Height="27" VerticalContentAlignment="Center"/>
                                    </Grid>
                                    <Grid>
                                        <Grid.ColumnDefinitions>
                                            <ColumnDefinition Width="105"/>
                                            <ColumnDefinition Width="Auto"/>
                                            <ColumnDefinition Width="16"/>
                                            <ColumnDefinition Width="Auto"/>
                                            <ColumnDefinition Width="*"/>
                                        </Grid.ColumnDefinitions>
                                        <TextBlock Grid.Column="0" Text="Escala repet." Style="{StaticResource FieldLabel}"/>
                                        <Border Grid.Column="1" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="6,2">
                                            <StackPanel Orientation="Horizontal">
                                                <TextBox x:Name="txt_escala_parede_cm" Text="100" Width="52" Style="{x:Null}" BorderThickness="0" VerticalContentAlignment="Center" FontSize="12.5"/>
                                                <TextBlock Text="cm" Foreground="#94A3B8" VerticalAlignment="Center" FontSize="11"/>
                                            </StackPanel>
                                        </Border>
                                        <TextBlock Grid.Column="3" Text="Paleta Cimento:" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <ComboBox x:Name="cmb_paleta_cimento" Grid.Column="4" Height="27" VerticalContentAlignment="Center"/>
                                    </Grid>
                                </StackPanel>

                                <!-- Peca e Rejunte -->
                                <StackPanel x:Name="grd_medidas_peca">
                                    <Grid Margin="0,0,0,4">
                                        <Grid.ColumnDefinitions>
                                            <ColumnDefinition Width="105"/>
                                            <ColumnDefinition Width="*"/>
                                        </Grid.ColumnDefinitions>
                                        <TextBlock Grid.Column="0" Text="Peça" Style="{StaticResource FieldLabel}"/>
                                        <StackPanel Grid.Column="1">
                                            <WrapPanel>
                                                <Border Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="6,2" Margin="0,0,6,0">
                                                    <StackPanel Orientation="Horizontal">
                                                        <TextBox x:Name="txt_larg_cm" Text="60" Width="54" Style="{x:Null}" BorderThickness="0" VerticalContentAlignment="Center" FontSize="12.5"/>
                                                        <TextBlock Text="cm" Foreground="#94A3B8" VerticalAlignment="Center" FontSize="11"/>
                                                    </StackPanel>
                                                </Border>
                                                <TextBlock Text="×" Foreground="#64748B" VerticalAlignment="Center" Margin="2,0,8,0"/>
                                                <Border Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="6,2">
                                                    <StackPanel Orientation="Horizontal">
                                                        <TextBox x:Name="txt_alt_cm" Text="60" Width="54" Style="{x:Null}" BorderThickness="0" VerticalContentAlignment="Center" FontSize="12.5"/>
                                                        <TextBlock Text="cm" Foreground="#94A3B8" VerticalAlignment="Center" FontSize="11"/>
                                                    </StackPanel>
                                                </Border>
                                            </WrapPanel>

                                            <!-- Aviso inteligente de ajuste automatico ao trocar padrao -->
                                            <StackPanel x:Name="pnl_banner_preset" Margin="0,5,0,2" Visibility="Collapsed">
                                                <TextBlock x:Name="lbl_preset_msg" Text="" FontSize="11" Foreground="#475569" TextWrapping="Wrap"/>
                                                <Button x:Name="btn_voltar_peca" Content="Voltar à peça anterior" Style="{StaticResource LinkBtn}" Margin="0,2,0,0"/>
                                            </StackPanel>

                                            <!-- Medida nominal vs real -->
                                            <StackPanel Orientation="Horizontal" Margin="0,4,0,4">
                                                <TextBlock x:Name="lbl_peca_real_info" Text="Peça real: 60 × 60 cm" FontSize="11" Foreground="#64748B" VerticalAlignment="Center" Margin="0,0,10,0"/>
                                                <Button x:Name="btn_toggle_peca_real" Content="Usar medida nominal" Style="{StaticResource LinkBtn}"/>
                                            </StackPanel>
                                        </StackPanel>
                                    </Grid>

                                    <Grid Margin="0,2,0,6">
                                        <Grid.ColumnDefinitions>
                                            <ColumnDefinition Width="105"/>
                                            <ColumnDefinition Width="*"/>
                                        </Grid.ColumnDefinitions>
                                        <TextBlock Grid.Column="0" Text="Rejunte" Style="{StaticResource FieldLabel}"/>
                                        <WrapPanel Grid.Column="1">
                                            <Border Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="6,2" Margin="0,0,6,0">
                                                <StackPanel Orientation="Horizontal">
                                                    <TextBox x:Name="txt_junta_h_mm" Text="3" Width="46" Style="{x:Null}" BorderThickness="0" VerticalContentAlignment="Center" FontSize="12.5"/>
                                                    <TextBlock Text="mm" Foreground="#94A3B8" VerticalAlignment="Center" FontSize="11"/>
                                                </StackPanel>
                                            </Border>
                                            <Button x:Name="btn_travar_juntas" Content="H = V" Height="27" Padding="10,0" Background="#E0F2FE" Foreground="#0369A1" BorderBrush="#7DD3FC" BorderThickness="1" FontSize="11" FontWeight="SemiBold" Cursor="Hand" Margin="0,0,6,0" ToolTip="Clique para destravar juntas horizontal e vertical independentes"/>
                                            <Border x:Name="brd_junta_v" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="6,2" Visibility="Collapsed">
                                                <StackPanel Orientation="Horizontal">
                                                    <TextBlock Text="V:" Foreground="#64748B" VerticalAlignment="Center" FontSize="11" Margin="0,0,4,0"/>
                                                    <TextBox x:Name="txt_junta_v_mm" Text="3" Width="42" Style="{x:Null}" BorderThickness="0" VerticalContentAlignment="Center" FontSize="12.5"/>
                                                    <TextBlock Text="mm" Foreground="#94A3B8" VerticalAlignment="Center" FontSize="11"/>
                                                </StackPanel>
                                            </Border>
                                        </WrapPanel>
                                    </Grid>

                                    <Border x:Name="brd_aviso_encaixe" Background="#FEF3C7" BorderBrush="#F59E0B" BorderThickness="1" CornerRadius="6" Padding="10,6" Margin="105,2,0,6" Visibility="Collapsed">
                                        <TextBlock x:Name="lbl_aviso_encaixe" Text="" Foreground="#92400E" FontSize="11" TextWrapping="Wrap"/>
                                    </Border>
                                </StackPanel>

                                <!-- AJUSTES FINOS (Recolhivel para manter tela principal limpa) -->
                                <Expander x:Name="exp_ajustes_finos" Header="AJUSTES FINOS (Borda, Relevo, Padrão PBR e Camada do Elemento)" IsExpanded="False" Margin="0,6,0,6" FontSize="11.5" FontWeight="SemiBold" Foreground="#0369A1" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" Padding="10,8">
                                    <StackPanel Margin="0,6,0,0" TextElement.FontWeight="Normal" TextElement.Foreground="#1E293B">
                                        <WrapPanel Margin="0,2,0,6">
                                            <TextBlock Text="Borda:" Width="105" Style="{StaticResource FieldLabel}"/>
                                            <ComboBox x:Name="cmb_borda" Width="155" Height="24" Margin="0,0,14,0"/>
                                            <TextBlock Text="Relevo (0 a 1):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                            <TextBox x:Name="txt_relevo" Text="0,5" Width="48" Height="24" VerticalContentAlignment="Center" Padding="4,0"/>
                                        </WrapPanel>

                                        <WrapPanel Margin="0,0,0,6">
                                            <CheckBox x:Name="chk_clamp_pbr" Content="Correção física PBR (RGB 50–240)" IsChecked="True" VerticalAlignment="Center" Margin="105,0,0,0"/>
                                        </WrapPanel>

                                        <Grid Margin="0,0,0,6">
                                            <Grid.ColumnDefinitions>
                                                <ColumnDefinition Width="105"/>
                                                <ColumnDefinition Width="*"/>
                                            </Grid.ColumnDefinitions>
                                            <TextBlock Grid.Column="0" Text="Se não fechar:" Style="{StaticResource FieldLabel}"/>
                                            <ComboBox x:Name="cmb_modo_nao_fecha" Grid.Column="1" Height="24"/>
                                        </Grid>

                                        <Grid Margin="0,0,0,8">
                                            <Grid.ColumnDefinitions>
                                                <ColumnDefinition Width="105"/>
                                                <ColumnDefinition Width="*"/>
                                            </Grid.ColumnDefinitions>
                                            <TextBlock Grid.Column="0" Text="Hachura 2D:" Style="{StaticResource FieldLabel}"/>
                                            <StackPanel Grid.Column="1">
                                                <ComboBox x:Name="cmb_fonte_hachura" Height="24" Margin="0,0,0,4">
                                                    <ComboBoxItem Content="Gerar automaticamente da paginação (1:1)" IsSelected="True"/>
                                                    <ComboBoxItem Content="Usar hachura de Modelo existente no projeto"/>
                                                    <ComboBoxItem Content="Sem hachura de superfície"/>
                                                </ComboBox>
                                                <ComboBox x:Name="cmb_hachura_existente" Height="24" Visibility="Collapsed"/>
                                            </StackPanel>
                                        </Grid>

                                        <!-- Aplicar na camada do elemento selecionado -->
                                        <Border Background="#F8FAFC" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="6" Padding="8,6">
                                            <StackPanel>
                                                <CheckBox x:Name="chk_aplicar_elemento" Content="Aplicar material na camada do elemento selecionado" FontWeight="SemiBold"/>
                                                <TextBlock x:Name="lbl_elem_detectado" Text="" FontSize="11" Foreground="#64748B" Margin="20,2,0,4" TextWrapping="Wrap"/>
                                                <StackPanel x:Name="pnl_opcoes_camada" Margin="20,0,0,0" Visibility="Collapsed">
                                                    <Grid Margin="0,0,0,4">
                                                        <Grid.ColumnDefinitions>
                                                            <ColumnDefinition Width="95"/>
                                                            <ColumnDefinition Width="*"/>
                                                        </Grid.ColumnDefinitions>
                                                        <TextBlock Grid.Column="0" Text="Camada alvo:" Style="{StaticResource FieldLabel}"/>
                                                        <ComboBox x:Name="cmb_camada_alvo" Grid.Column="1" Height="24"/>
                                                    </Grid>
                                                    <Grid>
                                                        <Grid.ColumnDefinitions>
                                                            <ColumnDefinition Width="Auto"/>
                                                            <ColumnDefinition Width="*"/>
                                                        </Grid.ColumnDefinitions>
                                                        <CheckBox x:Name="chk_duplicar_tipo" Grid.Column="0" Content="Duplicar tipo:" IsChecked="True" VerticalAlignment="Center" Margin="0,0,8,0"/>
                                                        <TextBox x:Name="txt_novo_nome_tipo" Grid.Column="1" Height="24" VerticalContentAlignment="Center" Padding="4,0"/>
                                                    </Grid>
                                                </StackPanel>
                                            </StackPanel>
                                        </Border>
                                    </StackPanel>
                                </Expander>

                                <!-- Rejunte na hachura: Uma linha / Duas linhas -->
                                <Grid Margin="0,6,0,2">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="115"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Rejunte na hachura" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1">
                                        <WrapPanel>
                                            <Button x:Name="btn_linha_uma" Content="Uma linha" Style="{StaticResource PillBtn}"/>
                                            <Button x:Name="btn_linha_duas" Content="Duas linhas" Style="{StaticResource PillBtn}"/>
                                        </WrapPanel>
                                        <TextBlock Text="Só muda a hachura. A textura PBR sempre tem o rejunte preenchido." FontSize="10.5" Foreground="#64748B" Margin="0,-2,0,4"/>
                                    </StackPanel>
                                </Grid>

                                <Border Height="1" Background="#E2E8F0" Margin="0,6,0,2"/>

                            </StackPanel>
                        </Border>
                        <Border Background="White" BorderBrush="#E2E8F0" BorderThickness="1"
                                CornerRadius="8" Padding="14,12" Margin="0,0,0,10">
                            <StackPanel>
                                <!-- O QUE GERAR -->
                                <TextBlock Text="O QUE GERAR" Style="{StaticResource SecTitle}"/>
                                <WrapPanel Margin="0,0,0,6">
                                    <Button x:Name="btn_gen_hachura" Content="✓ Hachura (no projeto)" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_gen_desenho" Content="Hachura de desenho 1:50" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_gen_relevo" Content="✓ Relevo (PNG)" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_gen_cor" Content="✓ Cor (PNG)" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_gen_normal" Content="✓ Normal Map (PNG)" Style="{StaticResource PillBtn}"/>
                                    <Button x:Name="btn_importar_pat" Content="Importar .pat" Style="{StaticResource LinkBtn}" Margin="6,0,0,6"/>
                                </WrapPanel>

                                <!-- Resolucao das imagens -->
                                <Grid Margin="0,2,0,8">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="115"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Resolução" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1">
                                        <WrapPanel>
                                            <Button x:Name="btn_res_512" Content="512" Style="{StaticResource PillBtn}"/>
                                            <Button x:Name="btn_res_1024" Content="1024" Style="{StaticResource PillBtn}"/>
                                            <Button x:Name="btn_res_2048" Content="2048" Style="{StaticResource PillBtn}"/>
                                            <Button x:Name="btn_res_4096" Content="4096" Style="{StaticResource PillBtn}"/>
                                        </WrapPanel>
                                        <TextBlock x:Name="lbl_info_rejunte_px" Text="2048 px · calculando espessura do rejunte..." FontSize="10.8" Foreground="#64748B" Margin="0,-2,0,0"/>
                                    </StackPanel>
                                </Grid>

                                <!-- Salvar em -->
                                <Grid Margin="0,0,0,6">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="115"/>
                                        <ColumnDefinition Width="*"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Salvar em" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_pasta_saida" Grid.Column="1" Height="27" VerticalContentAlignment="Center" Padding="6,0" FontSize="11.5" Background="#FFFFFF" Margin="0,0,8,0"/>
                                    <Button x:Name="btn_pasta_saida" Grid.Column="2" Content="Alterar" Style="{StaticResource SecondaryCta}" Padding="14,4"/>
                                </Grid>

                            </StackPanel>
                        </Border>
                    </StackPanel>
                </ScrollViewer>

                <!-- MODO 2: Galeria Visual de Padroes ("Escolha o padrao") -->
                <Border x:Name="pnl_galeria_padroes" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="14" Visibility="Collapsed">
                    <Grid>
                        <Grid.RowDefinitions>
                            <RowDefinition Height="Auto"/>
                            <RowDefinition Height="Auto"/>
                            <RowDefinition Height="Auto"/>
                            <RowDefinition Height="*"/>
                        </Grid.RowDefinitions>

                        <Grid Grid.Row="0" Margin="0,0,0,10">
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <TextBlock Grid.Column="0" Text="Escolha o padrão" FontSize="15" FontWeight="Bold" Foreground="#0F172A" VerticalAlignment="Center"/>
                            <Button x:Name="btn_fechar_galeria" Grid.Column="1" Content="Fechar" Style="{StaticResource SecondaryCta}" Padding="14,5"/>
                        </Grid>

                        <Border Grid.Row="1" Background="#F8FAFC" BorderBrush="#0284C7" BorderThickness="1.5" CornerRadius="8" Padding="8,4" Margin="0,0,0,10">
                            <TextBox x:Name="txt_busca_padrao" Style="{x:Null}" BorderThickness="0" Background="Transparent" FontSize="12.5" VerticalContentAlignment="Center" ToolTip="Digite para filtrar os padrões pelo nome"/>
                        </Border>

                        <WrapPanel x:Name="pnl_filtros_cat" Grid.Row="2" Margin="0,0,0,8"/>

                        <ScrollViewer Grid.Row="3" VerticalScrollBarVisibility="Auto">
                            <StackPanel x:Name="pnl_cards_galeria"/>
                        </ScrollViewer>
                    </Grid>
                </Border>
            </Grid>

            <!-- COLUNA DIREITA: VAI SER CRIADO + PREVIA AO VIVO + FONTE DA COR (rolavel) -->
            <ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto" Padding="0,0,4,0">
                <StackPanel>
                    <!-- Card VAI SER CRIADO -->
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="14,12" Margin="0,0,0,12">
                        <StackPanel>
                            <TextBlock Text="VAI SER CRIADO" FontSize="11" FontWeight="Bold" Foreground="#64748B" Margin="0,0,0,8"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="72"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                </Grid.RowDefinitions>

                                <TextBlock Grid.Row="0" Grid.Column="0" Text="Material" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,5"/>
                                <TextBlock x:Name="lbl_resumo_mat" Grid.Row="0" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="11.5" FontWeight="SemiBold" Foreground="#0F172A" TextWrapping="Wrap" Margin="0,0,0,5"/>

                                <TextBlock Grid.Row="1" Grid.Column="0" Text="Hachura" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,4"/>
                                <TextBlock x:Name="lbl_resumo_hach" Grid.Row="1" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="11.5" Foreground="#1E293B" TextWrapping="Wrap" Margin="0,0,0,4"/>

                                <Border x:Name="brd_badge_hach" Grid.Row="2" Grid.Column="1" HorizontalAlignment="Left" Background="#DCFCE7" CornerRadius="8" Padding="8,2" Margin="0,0,0,6">
                                    <TextBlock x:Name="lbl_badge_hach" Text="Hachura exata" FontSize="10.5" FontWeight="SemiBold" Foreground="#166534"/>
                                </Border>

                                <TextBlock Grid.Row="3" Grid.Column="0" Text="Célula real" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,5"/>
                                <TextBlock x:Name="lbl_resumo_celula_dim" Grid.Row="3" Grid.Column="1" Text="60,3 × 60,3 cm" FontSize="11.5" FontWeight="SemiBold" Foreground="#0F172A" Margin="0,0,0,5"/>
                                <Button x:Name="btn_copiar_resumo" Grid.Row="3" Grid.Column="2" Content="Copiar" Style="{StaticResource LinkBtn}" Margin="6,0,0,5"/>

                                <TextBlock Grid.Row="4" Grid.Column="0" Text="Arquivos" FontSize="11.5" Foreground="#64748B"/>
                                <TextBlock x:Name="lbl_resumo_arquivos" Grid.Row="4" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="10.5" Foreground="#475569" TextTrimming="CharacterEllipsis"/>
                            </Grid>
                        </StackPanel>
                    </Border>

                    <!-- Card PREVIA + FONTE DA COR -->
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="14,12">
                        <StackPanel>
                            <Grid Margin="0,0,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="PRÉVIA" FontSize="11" FontWeight="Bold" Foreground="#64748B" VerticalAlignment="Center"/>
                                <CheckBox x:Name="chk_previa_2x2" Grid.Column="1" Content="Repetir 2×2" IsChecked="True" FontSize="11" Foreground="#475569" VerticalAlignment="Center"/>
                            </Grid>

                            <WrapPanel Margin="0,0,0,8">
                                <Button x:Name="btn_prev_imagem" Content="Imagem" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_hachura" Content="Hachura" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_luz45" Content="Com luz" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_luz15" Content="Luz 15°" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_atualizar_previa" Content="Atualizar" Style="{StaticResource LinkBtn}" Margin="6,0,0,6"/>
                            </WrapPanel>

                            <Border Background="#F1F5F9" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="6">
                                <Viewbox Stretch="Uniform" StretchDirection="DownOnly"><Image x:Name="img_previa" Width="380" Height="380" Stretch="Uniform" HorizontalAlignment="Center" VerticalAlignment="Center"/></Viewbox>
                            </Border>

                            <!-- FONTE DA COR (diretamente abaixo da Previa para feedback visual imediato) -->
                            <TextBlock Text="FONTE DA COR" Style="{StaticResource SecTitle}" Margin="0,14,0,6"/>
                            <Border Height="1" Background="#E2E8F0" Margin="0,0,0,10"/>

                            <WrapPanel Margin="0,0,0,8">
                                <Button x:Name="btn_fonte_cor_solida" Content="Cor sólida" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_fonte_imagens" Content="Imagens da peça" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_fonte_pintar" Content="Pintar à mão" Style="{StaticResource PillBtn}"/>
                            </WrapPanel>

                            <!-- Painel Cor da peça + Misturar cores -->
                            <StackPanel x:Name="pnl_cores_peca">
                                <WrapPanel Margin="0,0,0,8">
                                    <TextBlock Text="Cor da peça" Width="96" Style="{StaticResource FieldLabel}"/>
                                    <Border x:Name="sw_cor_1" Width="26" Height="26" CornerRadius="6" BorderBrush="#94A3B8" BorderThickness="1" Background="#D6D1C7" Cursor="Hand" Margin="0,0,6,0" ToolTip="Clique para escolher a cor"/>
                                    <TextBox x:Name="txt_cor_1" Text="#D6D1C7" Width="76" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,4,0"/>
                                    <Button x:Name="btn_cor_1" Content="..." Width="28" Height="26" Margin="0,0,10,0"/>
                                    <StackPanel x:Name="pnl_peso_cor_1" Orientation="Horizontal" Visibility="Collapsed">
                                        <TextBlock Text="Peso:" Style="{StaticResource FieldLabel}" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_pct_1" Text="50" Width="40" Height="26" VerticalContentAlignment="Center" Padding="4,0"/>
                                    </StackPanel>
                                </WrapPanel>

                                <Border x:Name="brd_chk_misturar" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" CornerRadius="8" Padding="10,4" HorizontalAlignment="Left" Margin="0,0,0,8">
                                    <CheckBox x:Name="chk_misturar_cores" Content="Misturar cores" VerticalAlignment="Center" FontSize="11.5" Cursor="Hand"/>
                                </Border>

                                <StackPanel x:Name="pnl_mistura_cores" Visibility="Collapsed" Margin="0,0,0,8">
                                    <WrapPanel Margin="0,0,0,4">
                                        <CheckBox x:Name="chk_cor_2" Content="Cor 2" IsChecked="True" Width="56" VerticalAlignment="Center"/>
                                        <Border x:Name="sw_cor_2" Width="18" Height="18" CornerRadius="4" BorderBrush="#94A3B8" BorderThickness="1" Background="#BFB8AC" Cursor="Hand" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_cor_2" Text="#BFB8AC" Width="64" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,3,0"/>
                                        <Button x:Name="btn_cor_2" Content="..." Width="22" Height="23" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_pct_2" Text="50" Width="34" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,8,0"/>

                                        <CheckBox x:Name="chk_cor_3" Content="Cor 3" Width="54" VerticalAlignment="Center"/>
                                        <Border x:Name="sw_cor_3" Width="18" Height="18" CornerRadius="4" BorderBrush="#94A3B8" BorderThickness="1" Background="#A39B8E" Cursor="Hand" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_cor_3" Text="#A39B8E" Width="64" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,3,0"/>
                                        <Button x:Name="btn_cor_3" Content="..." Width="22" Height="23" Margin="0,0,3,0"/>
                                        <TextBox x:Name="txt_pct_3" Text="25" Width="34" Height="23" VerticalContentAlignment="Center" Padding="3,0"/>
                                    </WrapPanel>
                                    <WrapPanel Margin="0,0,0,4">
                                        <CheckBox x:Name="chk_cor_4" Content="Cor 4" Width="56" VerticalAlignment="Center"/>
                                        <Border x:Name="sw_cor_4" Width="18" Height="18" CornerRadius="4" BorderBrush="#94A3B8" BorderThickness="1" Background="#8B8378" Cursor="Hand" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_cor_4" Text="#8B8378" Width="64" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,3,0"/>
                                        <Button x:Name="btn_cor_4" Content="..." Width="22" Height="23" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_pct_4" Text="20" Width="34" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,8,0"/>

                                        <CheckBox x:Name="chk_cor_5" Content="Cor 5" Width="54" VerticalAlignment="Center"/>
                                        <Border x:Name="sw_cor_5" Width="18" Height="18" CornerRadius="4" BorderBrush="#94A3B8" BorderThickness="1" Background="#C7B299" Cursor="Hand" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_cor_5" Text="#C7B299" Width="64" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,3,0"/>
                                        <Button x:Name="btn_cor_5" Content="..." Width="22" Height="23" Margin="0,0,3,0"/>
                                        <TextBox x:Name="txt_pct_5" Text="15" Width="34" Height="23" VerticalContentAlignment="Center" Padding="3,0"/>
                                    </WrapPanel>
                                    <WrapPanel Margin="0,0,0,4">
                                        <CheckBox x:Name="chk_cor_6" Content="Cor 6" Width="56" VerticalAlignment="Center"/>
                                        <Border x:Name="sw_cor_6" Width="18" Height="18" CornerRadius="4" BorderBrush="#94A3B8" BorderThickness="1" Background="#6E6A64" Cursor="Hand" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_cor_6" Text="#6E6A64" Width="64" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,3,0"/>
                                        <Button x:Name="btn_cor_6" Content="..." Width="22" Height="23" Margin="0,0,4,0"/>
                                        <TextBox x:Name="txt_pct_6" Text="10" Width="34" Height="23" VerticalContentAlignment="Center" Padding="3,0" Margin="0,0,8,0"/>

                                        <TextBlock Text="Regra:" Style="{StaticResource FieldLabel}" Margin="0,0,4,0"/>
                                        <ComboBox x:Name="cmb_regra_mistura" Width="125" Height="23" Margin="0,0,4,0"/>
                                        <TextBlock Text="N:" Style="{StaticResource FieldLabel}" Margin="0,0,3,0"/>
                                        <TextBox x:Name="txt_listelo_passo" Text="5" Width="28" Height="23" VerticalContentAlignment="Center" Padding="3,0"/>
                                    </WrapPanel>
                                </StackPanel>
                            </StackPanel>

                            <!-- Painel Imagens da peça -->
                            <StackPanel x:Name="pnl_fotos_peca" Visibility="Collapsed" Margin="0,0,0,8">
                                <WrapPanel Margin="0,0,0,4">
                                    <Button x:Name="btn_selecionar_fotos" Content="Selecionar Fotos (1 a 12)..." Width="190" Height="26" Margin="0,0,8,0"/>
                                    <Button x:Name="btn_limpar_fotos" Content="Limpar" Width="70" Height="26"/>
                                </WrapPanel>
                                <TextBlock x:Name="lbl_status_fotos" Text="Nenhuma foto selecionada." Foreground="#64748B" FontSize="11" TextWrapping="Wrap"/>
                            </StackPanel>

                            <!-- Painel Pintar à mão -->
                            <StackPanel x:Name="pnl_pintar_mao" Visibility="Collapsed" Margin="0,0,0,8">
                                <TextBlock Text="Clique numa peça da prévia para pintá-la com a cor do pincel, ou arraste para pintar várias. Clique de novo com a mesma cor para apagar." FontSize="11" Foreground="#475569" TextWrapping="Wrap" Margin="0,0,0,8"/>

                                <Grid Margin="0,0,0,8">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="96"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Cor do pincel" Style="{StaticResource FieldLabel}"/>
                                    <WrapPanel Grid.Column="1" VerticalAlignment="Center">
                                        <WrapPanel x:Name="pnl_amostras_pincel" VerticalAlignment="Center"/>
                                        <Button x:Name="btn_add_cor_pincel" Content="+" Width="28" Height="28" Margin="0,2,0,2" Background="#FFFFFF" BorderBrush="#94A3B8" BorderThickness="1" Foreground="#334155" FontWeight="Bold" FontSize="14" Cursor="Hand" ToolTip="Adicionar nova cor ao pincel (até 8 cores)"/>
                                    </WrapPanel>
                                </Grid>

                                <Grid Margin="0,0,0,6">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="96"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Tamanho do desenho" Style="{StaticResource FieldLabel}" TextWrapping="Wrap"/>
                                    <ComboBox x:Name="cmb_bloco_pintura" Grid.Column="1" Width="88" Height="27" VerticalContentAlignment="Center"/>
                                </Grid>

                                <TextBlock x:Name="lbl_repeticao_pintura" Text="O desenho se repete a cada 1,81 × 1,81 m: cada bloco desse tamanho leva uma cópia do que você pintou." FontSize="11" Foreground="#475569" TextWrapping="Wrap" Margin="0,0,0,4"/>
                                <TextBlock x:Name="lbl_contagem_pintura" Text="Nenhuma peça pintada ainda." FontSize="11" FontWeight="SemiBold" Foreground="#0F172A" Margin="0,0,0,8"/>

                                <WrapPanel>
                                    <Button x:Name="btn_desfazer_pintura" Content="Desfazer" Style="{StaticResource SecondaryCta}" Padding="14,5" Margin="0,0,8,0"/>
                                    <Button x:Name="btn_limpar_pintura" Content="Limpar a pintura" Style="{StaticResource SecondaryCta}" Padding="14,5"/>
                                </WrapPanel>
                            </StackPanel>

                            <!-- REPETIÇÃO DA PEÇA -->
                            <StackPanel x:Name="pnl_repeticao_peca" Margin="0,4,0,6">
                                <TextBlock Text="REPETIÇÃO DA PEÇA" Style="{StaticResource SecTitle}" Margin="0,6,0,6"/>
                                <Border Height="1" Background="#E2E8F0" Margin="0,0,0,8"/>

                                <Grid Margin="0,0,0,6">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="105"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Variação de tom" Style="{StaticResource FieldLabel}"/>
                                    <ComboBox x:Name="cmb_variacao_tom" Grid.Column="1" Height="27" VerticalContentAlignment="Center"/>
                                </Grid>

                                <Grid Margin="0,0,0,6">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="105"/>
                                        <ColumnDefinition Width="90"/>
                                        <ColumnDefinition Width="8"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Semente" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_semente" Grid.Column="1" Text="42" Height="27" VerticalContentAlignment="Center" Padding="6,0"/>
                                    <Button x:Name="btn_sortear_semente" Grid.Column="3" Content="Randomizar" Style="{StaticResource SecondaryCta}" Padding="14,4"/>
                                </Grid>

                                <TextBlock x:Name="lbl_repeticao_amostra" Text="A amostra se repete a cada 0,60 × 0,60 m." FontSize="11" Foreground="#475569" TextWrapping="Wrap" Margin="0,0,0,4"/>
                            </StackPanel>

                            <!-- Cor do rejunte -->
                            <WrapPanel x:Name="pnl_cor_rejunte" Margin="0,4,0,2">
                                <TextBlock Text="Cor do rejunte" Width="105" Style="{StaticResource FieldLabel}"/>
                                <Border x:Name="sw_rejunte" Width="26" Height="26" CornerRadius="6" BorderBrush="#94A3B8" BorderThickness="1" Background="#8C8A86" Cursor="Hand" Margin="0,0,6,0" ToolTip="Clique para escolher a cor do rejunte"/>
                                <TextBox x:Name="txt_cor_rejunte" Text="#8C8A86" Width="76" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,4,0"/>
                                <Button x:Name="btn_cor_rejunte" Content="..." Width="28" Height="26"/>
                            </WrapPanel>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>
        </Grid>

        <!-- Barra Inferior de Acoes -->
        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock x:Name="lbl_status_rodape" Grid.Column="0" Text="AutoBIM · Materiais PBR 1:1" FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                <StackPanel Grid.Column="1" Orientation="Horizontal">
                    <Button x:Name="btn_cancelar" Content="Cancelar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_exportar_pat" Content="Exportar .pat" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_so_hachura_texturas" Content="Criar hachura e exportar texturas" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_criar_material" Content="Criar material completo" Foreground="White" Style="{StaticResource PrimaryCta}"/>
                </StackPanel>
            </Grid>
        </Border>

        <!-- MODAL OVERLAY: Pronto! E agora? -->
        <Grid x:Name="pnl_modal_pronto" Grid.Row="0" Grid.RowSpan="3" Background="#660F172A" Visibility="Collapsed">
            <Border Width="450" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="24,20" HorizontalAlignment="Center" VerticalAlignment="Center">
                <StackPanel>
                    <Grid Margin="0,0,0,10">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="Auto"/>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="Auto"/>
                        </Grid.ColumnDefinitions>
                        <Border Grid.Column="0" Width="34" Height="34" CornerRadius="17" Background="#E0F2FE">
                            <TextBlock Text="✓" FontSize="16" FontWeight="Bold" Foreground="#0284C7" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                        <Button x:Name="btn_pronto_fechar" Grid.Column="2" Content="✕" Width="28" Height="28" Background="Transparent" BorderThickness="0" Foreground="#64748B" FontSize="14" FontWeight="Bold" Cursor="Hand" VerticalAlignment="Top"/>
                    </Grid>

                    <TextBlock Text="Pronto! E agora?" FontSize="18" FontWeight="Bold" Foreground="#0F172A" Margin="0,0,0,4"/>
                    <TextBlock x:Name="lbl_pronto_nome_mat" Text="" FontSize="13" FontWeight="SemiBold" Foreground="#0369A1" TextWrapping="Wrap" Margin="0,0,0,4"/>
                    <TextBlock x:Name="lbl_pronto_subtitulo" Text="O material entrou no projeto. Um Ctrl+Z desfaz tudo." FontSize="11.5" Foreground="#64748B" TextWrapping="Wrap" Margin="0,0,0,16"/>

                    <Button x:Name="btn_pronto_aplicar_face" Background="#F0F9FF" BorderBrush="#7DD3FC" BorderThickness="1" Padding="14,12" Margin="0,0,0,10" Cursor="Hand" HorizontalContentAlignment="Stretch">
                        <Grid>
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <StackPanel Grid.Column="0">
                                <TextBlock Text="Aplicar numa face" FontSize="13" FontWeight="SemiBold" Foreground="#0F172A"/>
                                <TextBlock Text="Abre a Pintura do Revit (atalho PT). Escolha o material e clique na parede ou no piso." FontSize="11" Foreground="#475569" TextWrapping="Wrap" Margin="0,2,0,0"/>
                            </StackPanel>
                            <TextBlock Grid.Column="1" Text="›" FontSize="18" FontWeight="Bold" Foreground="#0284C7" VerticalAlignment="Center" Margin="10,0,0,0"/>
                        </Grid>
                    </Button>

                    <Button x:Name="btn_pronto_navegador" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" Padding="14,12" Margin="0,0,0,10" Cursor="Hand" HorizontalContentAlignment="Stretch">
                        <Grid>
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <StackPanel Grid.Column="0">
                                <TextBlock Text="Ver no navegador de materiais" FontSize="13" FontWeight="SemiBold" Foreground="#0F172A"/>
                                <TextBlock Text="Abre o navegador de materiais do Revit. O nome já vai copiado para colar na busca." FontSize="11" Foreground="#64748B" TextWrapping="Wrap" Margin="0,2,0,0"/>
                            </StackPanel>
                            <TextBlock Grid.Column="1" Text="›" FontSize="18" FontWeight="Bold" Foreground="#64748B" VerticalAlignment="Center" Margin="10,0,0,0"/>
                        </Grid>
                    </Button>

                    <Button x:Name="btn_pronto_criar_outro" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" Padding="14,12" Cursor="Hand" HorizontalContentAlignment="Stretch">
                        <Grid>
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <StackPanel Grid.Column="0">
                                <TextBlock Text="Criar outro" FontSize="13" FontWeight="SemiBold" Foreground="#0F172A"/>
                                <TextBlock Text="Continue nesta janela e mude o padrão, a peça ou a cor. Este material fica no projeto." FontSize="11" Foreground="#64748B" TextWrapping="Wrap" Margin="0,2,0,0"/>
                            </StackPanel>
                            <TextBlock Grid.Column="1" Text="›" FontSize="18" FontWeight="Bold" Foreground="#64748B" VerticalAlignment="Center" Margin="10,0,0,0"/>
                        </Grid>
                    </Button>
                </StackPanel>
            </Border>
        </Grid>
    </Grid>
</Window>
"""

_BaseWPFWindow = forms.WPFWindow if (forms is not None and hasattr(forms, "WPFWindow")) else object


def _ler_float_ui(texto, padrao=0.0, minimo=None, maximo=None):
    s = unicode(texto or u"").strip().replace(u",", u".")
    try:
        v = float(s)
    except Exception:
        v = float(padrao)
    if minimo is not None:
        v = max(float(minimo), v)
    if maximo is not None:
        v = min(float(maximo), v)
    return v


def _bytes_png_para_bitmap_wpf(png_bytes):
    if BitmapImage is None or MemoryStream is None or not png_bytes:
        return None
    arr = Array[Byte](bytearray(png_bytes))
    ms = MemoryStream(arr)
    bi = BitmapImage()
    bi.BeginInit()
    bi.CacheOption = BitmapCacheOption.OnLoad
    bi.StreamSource = ms
    bi.EndInit()
    bi.Freeze()
    return bi


def _cor_hex_para_brush_wpf(cor_hex, fallback=(200, 196, 188)):
    if WpfColor is None or SolidColorBrush is None:
        return None
    r, g, b = parse_hex_cor(cor_hex, fallback=fallback)
    return SolidColorBrush(WpfColor.FromRgb(Byte(r), Byte(g), Byte(b)))


class CriadorMateriaisWindow(_BaseWPFWindow):
    def __init__(self, doc_alvo, uidoc_alvo, prefs):
        forms.WPFWindow.__init__(self, XAML_CRIADOR_MATERIAIS, literal_string=True, handle_esc=False)
        try:
            from Snippets._ui_theme import aplicar_cabecalho
            aplicar_cabecalho(self, os.path.join(
                os.path.dirname(__file__), "..", "..", "AutoBIM.tab", u"Criação e Biblioteca.panel",
                "CriadorMateriais.pushbutton", "icon.png"))
        except Exception:
            pass
        self.doc_alvo = doc_alvo
        self.uidoc_alvo = uidoc_alvo
        self.prefs = prefs or {}
        self.confirmado = False
        self.acao_final = "material"  # "material" ou "hachura_texturas"
        self.config_final = None
        self.acao_pos_fechar = None
        self.ultimo_resultado = None

        self._suspend_events = True
        self._padrao_atual = "alinhado"
        self._giro_90_passos = 0
        self._juntas_travadas = True
        self._eh_medida_real = True
        self._medida_anterior = None  # (w_txt, h_txt, jh_txt, jv_txt)
        self._hachura_duas_linhas = False
        self._gerar_hachura_mod = True
        self._gerar_hachura_des = False
        self._gerar_png_relevo = True
        self._gerar_png_cor = True
        self._gerar_png_normal = True
        self._resolucao_px = 2048
        self._modo_previa = "imagem"
        self._modo_superficie = 0  # 0=Cor solida, 1=Mistura, 2=Imagens, 3=Pintar a mao
        self._cores_pincel = list(CORES_INICIAIS_PINCEL)
        self._idx_cor_pincel = 0
        self._bloco_pintura = BLOCO_PINTURA_PADRAO
        self._pintura_pecas = {}
        self._pilha_undo_pintura = []
        self._pincelando = False
        self._modo_traco_atual = None
        self._ultima_peca_traco = None
        self._traco_salvou_undo = False
        self._ultima_celula_previa = None
        self._ultimo_enquadramento_previa = None
        self._cat_galeria = "todos"
        self._galeria_populada = False
        self._fotos_caminhos = []
        self._material_editar_id = None
        self._receitas_lista = []
        self._hachuras_existentes = []
        self._info_elem_sel = obter_elemento_camadas_selecionado(doc_alvo, uidoc_alvo)
        self._ultimo_resumo_copiar = u""

        self._popular_combos_iniciais()
        self._carregar_preferencias_iniciais()
        self._configurar_painel_elemento_selecionado()
        from Snippets._ui_guia import conectar_guia
        self._guia = conectar_guia(self, self._passos_guia)
        self._conectar_eventos()

        self._suspend_events = False
        self._renderizar_amostras_pincel()
        self._atualizar_estilos_pilulas()
        self._atualizar_cabecalho_padrao()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _aplicar_estilo_pilula(self, btn, ativo, texto_ativo=None, texto_inativo=None):
        if btn is None or WpfColor is None or SolidColorBrush is None:
            return
        if ativo:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
            if texto_ativo is not None:
                btn.Content = texto_ativo
        else:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
            if texto_inativo is not None:
                btn.Content = texto_inativo

    def _atualizar_estilos_pilulas(self):
        self._aplicar_estilo_pilula(self.btn_linha_uma, not self._hachura_duas_linhas)
        self._aplicar_estilo_pilula(self.btn_linha_duas, self._hachura_duas_linhas)

        self._aplicar_estilo_pilula(self.btn_gen_hachura, self._gerar_hachura_mod, u"✓ Hachura (no projeto)", u"Hachura (no projeto)")
        self._aplicar_estilo_pilula(self.btn_gen_desenho, self._gerar_hachura_des, u"✓ Hachura de desenho 1:50", u"Hachura de desenho 1:50")
        self._aplicar_estilo_pilula(self.btn_gen_relevo, self._gerar_png_relevo, u"✓ Relevo (PNG)", u"Relevo (PNG)")
        self._aplicar_estilo_pilula(self.btn_gen_cor, self._gerar_png_cor, u"✓ Cor (PNG)", u"Cor (PNG)")
        self._aplicar_estilo_pilula(self.btn_gen_normal, self._gerar_png_normal, u"✓ Normal Map (PNG)", u"Normal Map (PNG)")

        self._aplicar_estilo_pilula(self.btn_res_512, self._resolucao_px == 512)
        self._aplicar_estilo_pilula(self.btn_res_1024, self._resolucao_px == 1024)
        self._aplicar_estilo_pilula(self.btn_res_2048, self._resolucao_px == 2048)
        self._aplicar_estilo_pilula(self.btn_res_4096, self._resolucao_px == 4096)

        self._aplicar_estilo_pilula(self.btn_prev_imagem, self._modo_previa == "imagem")
        self._aplicar_estilo_pilula(self.btn_prev_hachura, self._modo_previa == "hachura")
        self._aplicar_estilo_pilula(self.btn_prev_luz45, self._modo_previa == "luz_45")
        self._aplicar_estilo_pilula(self.btn_prev_luz15, self._modo_previa == "luz_15")

        self._aplicar_estilo_pilula(self.btn_fonte_cor_solida, self._modo_superficie in (0, 1))
        self._aplicar_estilo_pilula(self.btn_fonte_imagens, self._modo_superficie == 2)
        self._aplicar_estilo_pilula(self.btn_fonte_pintar, self._modo_superficie == 3)

    def _popular_combos_iniciais(self):
        self._receitas_lista = listar_materiais_com_receita(self.doc_alvo)
        itens_rec = [u"[Criar novo material]"] + [nm_m for nm_m, _, _ in self._receitas_lista]
        if uis is not None:
            self._sc_receita = uis.SearchableCombo.attach_auto(
                self.cmb_receita_existente, itens_rec, placeholder=u"Pesquisar material salvo...", initial_index=0
            )
        else:
            self._sc_receita = None
            self.cmb_receita_existente.Items.Clear()
            for nm_it in itens_rec:
                self.cmb_receita_existente.Items.Add(nm_it)
            self.cmb_receita_existente.SelectedIndex = 0

        for nm_f, _, _ in FAMILIAS_MATERIAL:
            self.cmb_familia.Items.Add(nm_f)
        self.cmb_familia.SelectedIndex = 0

        for nm_a, _ in ACABAMENTOS_MATERIAL:
            self.cmb_acabamento.Items.Add(nm_a)
        self.cmb_acabamento.SelectedIndex = 0

        for _, lbl_r in MODOS_REPETICAO_ALINHADO:
            self.cmb_repeticao.Items.Add(lbl_r)
        self.cmb_repeticao.SelectedIndex = 0

        for _, lbl_f, _, _ in FRACOES_TRANSPASSE:
            self.cmb_transpasse_h.Items.Add(lbl_f)
            self.cmb_transpasse_v.Items.Add(lbl_f)
        self.cmb_transpasse_h.SelectedIndex = 0
        self.cmb_transpasse_v.SelectedIndex = 0

        for _, lbl_hx in ORIENTACOES_HEX:
            self.cmb_orient_hex.Items.Add(lbl_hx)
        self.cmb_orient_hex.SelectedIndex = 0

        for _, lbl_b in BORDAS_PECA:
            self.cmb_borda.Items.Add(lbl_b)
        self.cmb_borda.SelectedIndex = 0

        for _, lbl_nf in MODOS_NAO_FECHA:
            self.cmb_modo_nao_fecha.Items.Add(lbl_nf)
        self.cmb_modo_nao_fecha.SelectedIndex = 0

        for _, lbl_rm in REGRAS_MISTURA_CORES:
            self.cmb_regra_mistura.Items.Add(lbl_rm)
        self.cmb_regra_mistura.SelectedIndex = 0

        for _, lbl_ef, _ in EFEITOS_TEXTURA_PAREDE:
            self.cmb_efeito_parede.Items.Add(lbl_ef)
        self.cmb_efeito_parede.SelectedIndex = 0

        for nm_pc, hex_pc in PALETA_CIMENTO_MONOLITICO:
            rot_pc = u"{} ({})".format(nm_pc, hex_pc) if hex_pc else nm_pc
            self.cmb_paleta_cimento.Items.Add(rot_pc)
        self.cmb_paleta_cimento.SelectedIndex = 0

        self.cmb_bloco_pintura.Items.Clear()
        for b_num in range(BLOCO_PINTURA_MIN, BLOCO_PINTURA_MAX + 1):
            self.cmb_bloco_pintura.Items.Add(u"{}×{}".format(b_num, b_num))
        self.cmb_bloco_pintura.SelectedIndex = BLOCO_PINTURA_PADRAO - BLOCO_PINTURA_MIN

        self.cmb_variacao_tom.Items.Clear()
        for _, lbl_vt in OPCOES_VARIACAO_TOM:
            self.cmb_variacao_tom.Items.Add(lbl_vt)
        self.cmb_variacao_tom.SelectedIndex = 0

        self._recarregar_combo_hachuras_existentes()

    def _recarregar_combo_hachuras_existentes(self, selecionar_id=None):
        self._hachuras_existentes = listar_hachuras_modelo_projeto(self.doc_alvo)
        idx_sel = 0
        nomes_h = []
        for idx_h, (nm_h, id_h, _) in enumerate(self._hachuras_existentes):
            nomes_h.append(nm_h)
            if selecionar_id is not None and id_h == int(selecionar_id):
                idx_sel = idx_h
        if uis is not None:
            sc_h = getattr(self, "_sc_hachura", None)
            if sc_h is None:
                self._sc_hachura = uis.SearchableCombo.attach_auto(
                    self.cmb_hachura_existente, nomes_h, placeholder=u"Pesquisar hachura do projeto...", initial_index=idx_sel
                )
            else:
                if selecionar_id is not None:
                    sc_h.search_box.Text = u""
                sc_h.set_items(nomes_h, initial_index=idx_sel)
        else:
            self._sc_hachura = None
            self.cmb_hachura_existente.Items.Clear()
            for nm_h in nomes_h:
                self.cmb_hachura_existente.Items.Add(nm_h)
            if self._hachuras_existentes:
                self.cmb_hachura_existente.SelectedIndex = idx_sel

    def _carregar_preferencias_iniciais(self):
        pasta = unicode(self.prefs.get("pasta_saida") or _pasta_padrao_texturas())
        self.txt_pasta_saida.Text = pasta
        res_salva = int(self.prefs.get("resolucao_px") or 2048)
        if res_salva in RESOLUCOES_PBR:
            self._resolucao_px = res_salva

    def _configurar_painel_elemento_selecionado(self):
        if self._info_elem_sel is None:
            self.chk_aplicar_elemento.IsChecked = False
            self.chk_aplicar_elemento.IsEnabled = False
            self.lbl_elem_detectado.Text = u"Nenhum Piso, Parede, Forro ou Telhado pré-selecionado na vista."
            if WpfVisibility is not None:
                self.pnl_opcoes_camada.Visibility = WpfVisibility.Collapsed
            return

        info = self._info_elem_sel
        self.chk_aplicar_elemento.IsEnabled = True
        self.lbl_elem_detectado.Text = u"Selecionado: {} — Tipo atual: '{}'".format(
            info["categoria"], info["tipo_nome"]
        )
        self.cmb_camada_alvo.Items.Clear()
        for cam in info["camadas"]:
            self.cmb_camada_alvo.Items.Add(cam["rotulo"])
        self.cmb_camada_alvo.SelectedIndex = info["indice_padrao"]

    def _passos_guia(self):
        if self.pnl_galeria_padroes.IsVisible:
            return PASSOS_GALERIA
        if not self.grd_medidas_peca.IsVisible:
            passo = ("txt_escala_parede_cm", None, u"Ajuste a escala da textura",
                     u"Informe o tamanho da amostra em centímetros para dimensionar a textura monolítica.")
            return PASSOS_GUIA[:2] + (passo,) + PASSOS_GUIA[3:]
        return PASSOS_GUIA

    def _conectar_eventos(self):
        self.cmb_receita_existente.SelectionChanged += self._on_receita_existente_changed
        self.cmb_familia.SelectionChanged += self._on_familia_changed
        self.cmb_acabamento.SelectionChanged += self._on_campo_auto_changed
        self.txt_fabricante.TextChanged += self._on_texto_identidade_changed
        self.txt_modelo.TextChanged += self._on_texto_identidade_changed
        self.txt_cor_nome.TextChanged += self._on_texto_identidade_changed
        self.chk_nome_auto.Checked += self._on_campo_auto_changed
        self.chk_nome_auto.Unchecked += self._on_campo_auto_changed

        self.btn_abrir_galeria.Click += self._on_abrir_galeria_click
        self.btn_fechar_galeria.Click += self._on_fechar_galeria_click
        self.txt_busca_padrao.TextChanged += lambda s, e: self._renderizar_cards_galeria()
        self.btn_girar_90.Click += self._on_girar_90_click

        self.cmb_repeticao.SelectionChanged += self._on_param_visual_changed
        self.cmb_transpasse_h.SelectionChanged += self._on_campo_auto_changed
        self.cmb_transpasse_v.SelectionChanged += self._on_param_visual_changed
        self.chk_transpasse_v.Checked += self._on_transpasse_v_toggled
        self.chk_transpasse_v.Unchecked += self._on_transpasse_v_toggled
        self.cmb_orient_hex.SelectionChanged += self._on_param_visual_changed
        self.cmb_efeito_parede.SelectionChanged += self._on_efeito_parede_changed
        self.txt_escala_parede_cm.TextChanged += self._on_medida_digitada
        self.cmb_paleta_cimento.SelectionChanged += self._on_paleta_cimento_changed

        self.txt_larg_cm.TextChanged += self._on_medida_digitada
        self.txt_alt_cm.TextChanged += self._on_medida_digitada
        self.txt_junta_h_mm.TextChanged += self._on_junta_h_text_changed
        self.txt_junta_v_mm.TextChanged += self._on_medida_digitada
        self.btn_travar_juntas.Click += self._on_travar_juntas_click
        self.btn_voltar_peca.Click += self._on_voltar_peca_click
        self.btn_toggle_peca_real.Click += self._on_toggle_peca_real_click

        self.btn_sortear_semente.Click += self._on_sortear_semente_click
        self.cmb_borda.SelectionChanged += self._on_param_visual_changed
        self.cmb_modo_nao_fecha.SelectionChanged += self._on_param_visual_changed
        self.cmb_variacao_tom.SelectionChanged += self._on_param_visual_changed
        self.cmb_regra_mistura.SelectionChanged += self._on_param_visual_changed
        self.chk_clamp_pbr.Checked += self._on_param_visual_changed
        self.chk_clamp_pbr.Unchecked += self._on_param_visual_changed

        # Fonte da cor e Pintar a mao
        self.btn_fonte_cor_solida.Click += lambda s, e: self._definir_fonte_cor(0)
        self.btn_fonte_imagens.Click += lambda s, e: self._definir_fonte_cor(2)
        self.btn_fonte_pintar.Click += lambda s, e: self._definir_fonte_cor(3)
        self.chk_misturar_cores.Checked += self._on_misturar_cores_toggled
        self.chk_misturar_cores.Unchecked += self._on_misturar_cores_toggled

        self.btn_add_cor_pincel.Click += self._on_add_cor_pincel_click
        self.cmb_bloco_pintura.SelectionChanged += self._on_bloco_pintura_changed
        self.btn_desfazer_pintura.Click += self._on_desfazer_pintura_click
        self.btn_limpar_pintura.Click += self._on_limpar_pintura_click

        self.img_previa.MouseLeftButtonDown += self._on_previa_mouse_down
        self.img_previa.MouseMove += self._on_previa_mouse_move
        self.img_previa.MouseLeftButtonUp += self._on_previa_mouse_up
        self.img_previa.MouseLeave += self._on_previa_mouse_leave

        self.sw_rejunte.MouseLeftButtonUp += lambda s, e: self._escolher_cor_dialog(self.txt_cor_rejunte, self.sw_rejunte)
        self.btn_cor_rejunte.Click += lambda s, e: self._escolher_cor_dialog(self.txt_cor_rejunte, self.sw_rejunte)
        self.txt_cor_rejunte.TextChanged += self._criar_handler_hex_swatch(self.txt_cor_rejunte, self.sw_rejunte)

        pares_cor = [
            (self.btn_cor_1, self.txt_cor_1, self.sw_cor_1, None),
            (self.btn_cor_2, self.txt_cor_2, self.sw_cor_2, self.chk_cor_2),
            (self.btn_cor_3, self.txt_cor_3, self.sw_cor_3, self.chk_cor_3),
            (self.btn_cor_4, self.txt_cor_4, self.sw_cor_4, self.chk_cor_4),
            (self.btn_cor_5, self.txt_cor_5, self.sw_cor_5, self.chk_cor_5),
            (self.btn_cor_6, self.txt_cor_6, self.sw_cor_6, self.chk_cor_6),
        ]
        for btn_c, txt_c, sw_c, chk_c in pares_cor:
            self._vincular_controles_cor(btn_c, txt_c, sw_c, chk_c)

        self.btn_selecionar_fotos.Click += self._on_selecionar_fotos_click
        self.btn_limpar_fotos.Click += self._on_limpar_fotos_click
        self.btn_pasta_saida.Click += self._on_escolher_pasta_click
        self.cmb_fonte_hachura.SelectionChanged += self._on_fonte_hachura_changed

        self.chk_aplicar_elemento.Checked += self._on_aplicar_elem_toggled
        self.chk_aplicar_elemento.Unchecked += self._on_aplicar_elem_toggled
        self.chk_duplicar_tipo.Checked += self._on_duplicar_tipo_toggled
        self.chk_duplicar_tipo.Unchecked += self._on_duplicar_tipo_toggled

        # Pilulas de linha da hachura
        self.btn_linha_uma.Click += lambda s, e: self._definir_duas_linhas(False)
        self.btn_linha_duas.Click += lambda s, e: self._definir_duas_linhas(True)

        # Pilulas "O que gerar"
        self.btn_gen_hachura.Click += lambda s, e: self._toggle_gerar("hachura")
        self.btn_gen_desenho.Click += lambda s, e: self._toggle_gerar("desenho")
        self.btn_gen_relevo.Click += lambda s, e: self._toggle_gerar("relevo")
        self.btn_gen_cor.Click += lambda s, e: self._toggle_gerar("cor")
        self.btn_gen_normal.Click += lambda s, e: self._toggle_gerar("normal")

        # Pilulas Resolucao
        self.btn_res_512.Click += lambda s, e: self._definir_resolucao(512)
        self.btn_res_1024.Click += lambda s, e: self._definir_resolucao(1024)
        self.btn_res_2048.Click += lambda s, e: self._definir_resolucao(2048)
        self.btn_res_4096.Click += lambda s, e: self._definir_resolucao(4096)

        # Pilulas Previa
        self.btn_prev_imagem.Click += lambda s, e: self._definir_modo_previa("imagem")
        self.btn_prev_hachura.Click += lambda s, e: self._definir_modo_previa("hachura")
        self.btn_prev_luz45.Click += lambda s, e: self._definir_modo_previa("luz_45")
        self.btn_prev_luz15.Click += lambda s, e: self._definir_modo_previa("luz_15")
        self.chk_previa_2x2.Checked += self._on_param_visual_changed
        self.chk_previa_2x2.Unchecked += self._on_param_visual_changed
        self.btn_atualizar_previa.Click += lambda s, e: self._atualizar_previa()
        self.btn_copiar_resumo.Click += self._on_copiar_resumo_click

        # Rodape e Modal Pronto! E agora?
        self.btn_importar_pat.Click += self._on_importar_pat_click
        self.btn_exportar_pat.Click += self._on_exportar_pat_click
        self.btn_cancelar.Click += self._on_cancelar_click
        self.btn_so_hachura_texturas.Click += lambda s, e: self._finalizar_confirmacao("hachura_texturas")
        self.btn_criar_material.Click += lambda s, e: self._finalizar_confirmacao("material")

        self.btn_pronto_aplicar_face.Click += self._on_pronto_aplicar_face_click
        self.btn_pronto_navegador.Click += self._on_pronto_navegador_click
        self.btn_pronto_criar_outro.Click += self._on_pronto_criar_outro_click
        self.btn_pronto_fechar.Click += self._on_pronto_criar_outro_click
        self.PreviewKeyDown += self._on_window_preview_key_down

    def _criar_handler_hex_swatch(self, txt_c, sw_c):
        def _handler(sender, args):
            self._atualizar_swatch(txt_c, sw_c)
            if not self._suspend_events:
                s_limpo = unicode(txt_c.Text or u"").strip().lstrip(u"#")
                if len(s_limpo) == 6:
                    self._atualizar_previa()
        return _handler

    def _vincular_controles_cor(self, btn_c, txt_c, sw_c, chk_c):
        btn_c.Click += lambda s, e: self._escolher_cor_dialog(txt_c, sw_c)
        sw_c.MouseLeftButtonUp += lambda s, e: self._escolher_cor_dialog(txt_c, sw_c)
        txt_c.TextChanged += self._criar_handler_hex_swatch(txt_c, sw_c)
        if chk_c is not None:
            chk_c.Checked += self._on_param_visual_changed
            chk_c.Unchecked += self._on_param_visual_changed

    def _atualizar_swatch(self, txt_box, border_sw):
        br = _cor_hex_para_brush_wpf(txt_box.Text)
        if br is not None:
            border_sw.Background = br

    def _escolher_cor_dialog(self, txt_box, border_sw):
        if ColorDialog is None:
            return
        r0, g0, b0 = parse_hex_cor(txt_box.Text)
        dlg = ColorDialog()
        dlg.FullOpen = True
        if SD is not None:
            dlg.Color = SD.Color.FromArgb(r0, g0, b0)
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            novo_hex = rgb_para_hex((int(dlg.Color.R), int(dlg.Color.G), int(dlg.Color.B)))
            txt_box.Text = novo_hex
            self._atualizar_swatch(txt_box, border_sw)
            self._atualizar_previa()

    def _rotulo_completo_padrao(self, chave):
        for k, lbl, _ in CATALOGO_PAGINACOES:
            if k == chave:
                return lbl.split(u" (")[0]
        return unicode(chave)

    def _atualizar_cabecalho_padrao(self):
        self.lbl_padrao_atual.Text = self._rotulo_completo_padrao(self._padrao_atual)
        png_mini = gerar_miniatura_padrao_png(self._padrao_atual, tamanho_px=64)
        bi = _bytes_png_para_bitmap_wpf(png_mini)
        if bi is not None:
            self.img_padrao_atual.Source = bi

    def _on_abrir_galeria_click(self, sender, args):
        if WpfVisibility is None:
            return
        if not self._galeria_populada:
            self._construir_filtros_categoria()
            self._galeria_populada = True
        self._renderizar_cards_galeria()
        self.scr_formulario.Visibility = WpfVisibility.Collapsed
        self.pnl_galeria_padroes.Visibility = WpfVisibility.Visible

    def _on_fechar_galeria_click(self, sender, args):
        if WpfVisibility is None:
            return
        self.pnl_galeria_padroes.Visibility = WpfVisibility.Collapsed
        self.scr_formulario.Visibility = WpfVisibility.Visible

    def _construir_filtros_categoria(self):
        if WpfButton is None:
            return
        self.pnl_filtros_cat.Children.Clear()
        self._botoes_cat = {}
        for cod_c, lbl_c in CATEGORIAS_GALERIA:
            bt = WpfButton()
            bt.Content = lbl_c
            bt.Style = self.FindResource("PillBtn")
            bt.Click += self._criar_handler_cat(cod_c)
            self._botoes_cat[cod_c] = bt
            self.pnl_filtros_cat.Children.Add(bt)
        self._atualizar_estilo_filtros_cat()

    def _criar_handler_cat(self, cod_c):
        def _handler(sender, args):
            self._cat_galeria = cod_c
            self._atualizar_estilo_filtros_cat()
            self._renderizar_cards_galeria()
        return _handler

    def _atualizar_estilo_filtros_cat(self):
        for cod_c, bt in getattr(self, "_botoes_cat", {}).items():
            self._aplicar_estilo_pilula(bt, cod_c == self._cat_galeria)

    def _criar_card_padrao_ui(self, chave_pad):
        selecionado = (chave_pad == self._padrao_atual)
        brd = WpfBorder()
        brd.Width = 96
        brd.Margin = WpfThickness(0, 0, 8, 10)
        brd.Padding = WpfThickness(6, 6, 6, 6)
        brd.CornerRadius = WpfCornerRadius(8)
        brd.Cursor = WpfCursors.Hand
        if selecionado:
            brd.Background = SolidColorBrush(WpfColor.FromRgb(Byte(224), Byte(242), Byte(254)))
            brd.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
            brd.BorderThickness = WpfThickness(2)
        else:
            brd.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            brd.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            brd.BorderThickness = WpfThickness(1)

        sp = WpfStackPanel()
        img_box = WpfBorder()
        img_box.Width = 64
        img_box.Height = 64
        img_box.CornerRadius = WpfCornerRadius(6)
        img_box.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
        img_box.BorderThickness = WpfThickness(1)
        img_box.HorizontalAlignment = WpfHAlign.Center
        img_box.Margin = WpfThickness(0, 0, 0, 5)

        im = WpfImage()
        im.Stretch = WpfStretch.UniformToFill
        bi = _bytes_png_para_bitmap_wpf(gerar_miniatura_padrao_png(chave_pad, tamanho_px=64))
        if bi is not None:
            im.Source = bi
        img_box.Child = im
        sp.Children.Add(img_box)

        tb_nm = WpfTextBlock()
        tb_nm.Text = self._rotulo_completo_padrao(chave_pad)
        tb_nm.FontSize = 11
        tb_nm.FontWeight = WpfFontWeights.SemiBold if selecionado else WpfFontWeights.Medium
        tb_nm.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
        tb_nm.TextAlignment = WpfTextAlign.Center
        tb_nm.TextWrapping = WpfTextWrap.Wrap
        sp.Children.Add(tb_nm)

        tb_sub = WpfTextBlock()
        tb_sub.Text = u"Só textura" if chave_pad == "solido" else u"Hachura exata"
        tb_sub.FontSize = 9.5
        tb_sub.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
        tb_sub.TextAlignment = WpfTextAlign.Center
        tb_sub.Margin = WpfThickness(0, 2, 0, 0)
        sp.Children.Add(tb_sub)

        brd.Child = sp
        brd.MouseLeftButtonUp += self._criar_handler_escolher_padrao(chave_pad)
        return brd

    def _criar_handler_escolher_padrao(self, chave_pad):
        def _handler(sender, args):
            self._selecionar_padrao_com_preset(chave_pad)
            self._on_fechar_galeria_click(None, None)
        return _handler

    def _renderizar_cards_galeria(self):
        if WpfStackPanel is None or WpfWrapPanel is None:
            return
        self.pnl_cards_galeria.Children.Clear()
        termo = unicode(self.txt_busca_padrao.Text or u"").strip().lower()

        def _sem_acento(txt_u):
            mapa_ac = {
                u"á": u"a", u"à": u"a", u"ã": u"a", u"â": u"a",
                u"é": u"e", u"ê": u"e", u"í": u"i",
                u"ó": u"o", u"ô": u"o", u"õ": u"o",
                u"ú": u"u", u"ç": u"c",
            }
            return u"".join([mapa_ac.get(ch_u, ch_u) for ch_u in unicode(txt_u).lower()])

        termo_norm = _sem_acento(termo)

        def _casa_filtro(chave_p):
            if self._cat_galeria != "todos" and CATEGORIA_DE_PAGINACAO.get(chave_p) != self._cat_galeria:
                return False
            if termo_norm:
                nm_full = SINONIMOS_BUSCA_PAGINACAO.get(chave_p, u"")
                for k, lbl, grp in CATALOGO_PAGINACOES:
                    if k == chave_p:
                        nm_full = u"{} {} {} {}".format(k, lbl, grp, nm_full)
                        break
                return termo_norm in _sem_acento(nm_full)
            return True

        def _adicionar_secao(titulo, lista_chaves):
            visiveis = [k for k in lista_chaves if _casa_filtro(k)]
            if not visiveis:
                return
            hdr = WpfTextBlock()
            hdr.Text = titulo
            hdr.FontSize = 11.5
            hdr.FontWeight = WpfFontWeights.SemiBold
            hdr.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(71), Byte(85), Byte(105)))
            hdr.Margin = WpfThickness(0, 4, 0, 6)
            self.pnl_cards_galeria.Children.Add(hdr)

            wp = WpfWrapPanel()
            for k_p in visiveis:
                wp.Children.Add(self._criar_card_padrao_ui(k_p))
            self.pnl_cards_galeria.Children.Add(wp)

        if self._cat_galeria == "todos" and not termo:
            _adicionar_secao(u"Mais usados", MAIS_USADOS_PAGINACOES)

        for cod_c, lbl_c in CATEGORIAS_GALERIA:
            if cod_c == "todos":
                continue
            chaves_cat = [k for (k, _, _) in CATALOGO_PAGINACOES if CATEGORIA_DE_PAGINACAO.get(k) == cod_c]
            _adicionar_secao(lbl_c, chaves_cat)

    def _selecionar_padrao_com_preset(self, novo_padrao):
        if novo_padrao == self._padrao_atual:
            return
        # Salva medidas atuais para permitir 1 clique em "Voltar a peca anterior"
        self._medida_anterior = (
            unicode(self.txt_larg_cm.Text),
            unicode(self.txt_alt_cm.Text),
            unicode(self.txt_junta_h_mm.Text),
            unicode(self.txt_junta_v_mm.Text),
        )
        self._padrao_atual = novo_padrao
        self._pintura_pecas = {}
        self._pilha_undo_pintura = []
        if novo_padrao == "solido" and self._modo_superficie == 3:
            self._modo_superficie = 0

        w_cm, h_cm, j_mm = PRESETS_MEDIDA_PAGINACAO.get(novo_padrao, (60.0, 60.0, 2.0))
        self._suspend_events = True
        try:
            self.txt_larg_cm.Text = _fmt_medida_cm(w_cm)
            self.txt_alt_cm.Text = _fmt_medida_cm(h_cm)
            txt_j = _fmt_medida_cm(j_mm)
            self.txt_junta_h_mm.Text = txt_j
            self.txt_junta_v_mm.Text = txt_j
            if novo_padrao != "solido":
                self.lbl_preset_msg.Text = (
                    u"A peça agora é {} × {} cm, com rejunte de {} mm, a medida mais comum neste padrão. Mude quando quiser.".format(
                        _fmt_medida_cm(w_cm), _fmt_medida_cm(h_cm), txt_j
                    )
                )
                if WpfVisibility is not None:
                    self.pnl_banner_preset.Visibility = WpfVisibility.Visible
            elif WpfVisibility is not None:
                self.pnl_banner_preset.Visibility = WpfVisibility.Collapsed
        finally:
            self._suspend_events = False

        self._atualizar_estilos_pilulas()
        self._atualizar_cabecalho_padrao()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_voltar_peca_click(self, sender, args):
        if not self._medida_anterior:
            return
        w_t, h_t, jh_t, jv_t = self._medida_anterior
        self._suspend_events = True
        try:
            self.txt_larg_cm.Text = w_t
            self.txt_alt_cm.Text = h_t
            self.txt_junta_h_mm.Text = jh_t
            self.txt_junta_v_mm.Text = jv_t
            if WpfVisibility is not None:
                self.pnl_banner_preset.Visibility = WpfVisibility.Collapsed
        finally:
            self._suspend_events = False
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_toggle_peca_real_click(self, sender, args):
        self._eh_medida_real = not self._eh_medida_real
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _atualizar_visibilidade_subpaineis(self):
        if WpfVisibility is None:
            return
        vis_ok = WpfVisibility.Visible
        vis_no = WpfVisibility.Collapsed

        pad = self._padrao_atual
        self.pnl_sub_alinhado.Visibility = vis_ok if pad == "alinhado" else vis_no
        self.pnl_sub_transpasse.Visibility = vis_ok if pad == "transpassado" else vis_no
        self.pnl_sub_chevron.Visibility = vis_ok if pad == "chevron" else vis_no
        self.pnl_sub_hex.Visibility = vis_ok if pad == "hexagonal" else vis_no
        self.pnl_sub_madeira.Visibility = vis_ok if pad in ("tabua_corrida", "reguas", "deck", "paralelepipedo") else vis_no
        self.pnl_sub_solido_efeito.Visibility = vis_ok if pad == "solido" else vis_no
        self.grd_medidas_peca.Visibility = vis_no if pad == "solido" else vis_ok
        self.brd_junta_v.Visibility = vis_no if self._juntas_travadas else vis_ok

        eh_solido = (pad == "solido")
        self.btn_fonte_pintar.IsEnabled = not eh_solido
        self.btn_fonte_pintar.Opacity = 0.45 if eh_solido else 1.0
        if eh_solido and self._modo_superficie == 3:
            self._modo_superficie = 0

        modo_sup = int(self._modo_superficie)
        self.pnl_cores_peca.Visibility = vis_no if modo_sup == 2 else vis_ok
        self.brd_chk_misturar.Visibility = vis_ok if modo_sup in (0, 1) else vis_no
        self.pnl_peso_cor_1.Visibility = vis_ok if modo_sup == 1 else vis_no
        self.pnl_mistura_cores.Visibility = vis_ok if modo_sup == 1 else vis_no
        self.pnl_fotos_peca.Visibility = vis_ok if modo_sup == 2 else vis_no
        self.pnl_pintar_mao.Visibility = vis_ok if modo_sup == 3 else vis_no
        self.pnl_repeticao_peca.Visibility = vis_no if modo_sup == 3 else vis_ok
        self.pnl_cor_rejunte.Visibility = vis_no if eh_solido else vis_ok

        if WpfCursors is not None:
            self.img_previa.Cursor = WpfCursors.Cross if (modo_sup == 3 and not eh_solido) else WpfCursors.Arrow

        self.cmb_hachura_existente.Visibility = (
            vis_ok if int(self.cmb_fonte_hachura.SelectedIndex) == 1 else vis_no
        )

    def _coletar_config_atual(self):
        idx_fam = max(0, min(len(FAMILIAS_MATERIAL) - 1, int(self.cmb_familia.SelectedIndex)))
        idx_acab = max(0, min(len(ACABAMENTOS_MATERIAL) - 1, int(self.cmb_acabamento.SelectedIndex)))
        idx_rep = max(0, min(len(MODOS_REPETICAO_ALINHADO) - 1, int(self.cmb_repeticao.SelectedIndex)))
        idx_fh = max(0, min(len(FRACOES_TRANSPASSE) - 1, int(self.cmb_transpasse_h.SelectedIndex)))
        idx_fv = max(0, min(len(FRACOES_TRANSPASSE) - 1, int(self.cmb_transpasse_v.SelectedIndex)))
        idx_hx = max(0, min(len(ORIENTACOES_HEX) - 1, int(self.cmb_orient_hex.SelectedIndex)))
        idx_bd = max(0, min(len(BORDAS_PECA) - 1, int(self.cmb_borda.SelectedIndex)))
        idx_nf = max(0, min(len(MODOS_NAO_FECHA) - 1, int(self.cmb_modo_nao_fecha.SelectedIndex)))
        idx_rm = max(0, min(len(REGRAS_MISTURA_CORES) - 1, int(self.cmb_regra_mistura.SelectedIndex)))
        idx_vt = max(0, min(len(OPCOES_VARIACAO_TOM) - 1, int(self.cmb_variacao_tom.SelectedIndex)))
        idx_ef = max(0, min(len(EFEITOS_TEXTURA_PAREDE) - 1, int(self.cmb_efeito_parede.SelectedIndex)))
        efeito_parede = EFEITOS_TEXTURA_PAREDE[idx_ef][0]

        if self._padrao_atual == "solido":
            esc_cm = _ler_float_ui(self.txt_escala_parede_cm.Text, EFEITOS_TEXTURA_PAREDE[idx_ef][2], 20.0, 500.0)
            larg_cm = esc_cm
            alt_cm = esc_cm
            jh_mm = 0.0
            jv_mm = 0.0
            larg_mm = esc_cm * 10.0
            alt_mm = esc_cm * 10.0
        else:
            larg_cm = _ler_float_ui(self.txt_larg_cm.Text, 60.0, 1.0, 500.0)
            alt_cm = _ler_float_ui(self.txt_alt_cm.Text, 60.0, 1.0, 500.0)
            jh_mm = _ler_float_ui(self.txt_junta_h_mm.Text, 2.0, 0.0, 50.0)
            jv_mm = jh_mm if self._juntas_travadas else _ler_float_ui(self.txt_junta_v_mm.Text, jh_mm, 0.0, 50.0)
            larg_mm, alt_mm = calcular_medida_real_peca(larg_cm, alt_cm, jh_mm, jv_mm, eh_medida_real=self._eh_medida_real)

        modo_sup = int(self._modo_superficie)
        cores_hex = [rgb_para_hex(parse_hex_cor(self.txt_cor_1.Text, (214, 209, 199)))]
        pesos = [_ler_float_ui(self.txt_pct_1.Text, 50.0, 0.1, 1000.0)]

        if modo_sup == 1:
            extras_ui = [
                (self.chk_cor_2, self.txt_cor_2, self.txt_pct_2),
                (self.chk_cor_3, self.txt_cor_3, self.txt_pct_3),
                (self.chk_cor_4, self.txt_cor_4, self.txt_pct_4),
                (self.chk_cor_5, self.txt_cor_5, self.txt_pct_5),
                (self.chk_cor_6, self.txt_cor_6, self.txt_pct_6),
            ]
            for ck, tb_c, tb_p in extras_ui:
                if bool(ck.IsChecked):
                    cores_hex.append(rgb_para_hex(parse_hex_cor(tb_c.Text)))
                    pesos.append(_ler_float_ui(tb_p.Text, 25.0, 0.1, 1000.0))

        fotos_uso = list(self._fotos_caminhos) if modo_sup == 2 else []

        idx_f_hach = int(self.cmb_fonte_hachura.SelectedIndex)
        if not self._gerar_hachura_mod and idx_f_hach == 0:
            fonte_hach = "nenhuma"
        else:
            fonte_hach = "gerar" if idx_f_hach == 0 else ("existente" if idx_f_hach == 1 else "nenhuma")
        id_hach_ex = -1
        if fonte_hach == "existente" and self._hachuras_existentes:
            sc_h = getattr(self, "_sc_hachura", None)
            raw_he = sc_h.selected_index() if sc_h is not None else int(self.cmb_hachura_existente.SelectedIndex)
            if 0 <= raw_he < len(self._hachuras_existentes):
                id_hach_ex = self._hachuras_existentes[raw_he][1]

        cfg = {
            "material_editar_id": self._material_editar_id,
            "familia": FAMILIAS_MATERIAL[idx_fam][0],
            "acabamento": ACABAMENTOS_MATERIAL[idx_acab][0],
            "fabricante": unicode(self.txt_fabricante.Text or u"").strip(),
            "modelo": unicode(self.txt_modelo.Text or u"").strip(),
            "cor_nome": unicode(self.txt_cor_nome.Text or u"").strip(),
            "padrao": self._padrao_atual,
            "giro_90_passos": int(self._giro_90_passos) % 4,
            "repeticao_alinhado": MODOS_REPETICAO_ALINHADO[idx_rep][0],
            "fracao_h": FRACOES_TRANSPASSE[idx_fh][0],
            "fracao_v": FRACOES_TRANSPASSE[idx_fv][0] if bool(self.chk_transpasse_v.IsChecked) else None,
            "angulo_chevron_deg": _ler_float_ui(self.txt_ang_chevron.Text, 45.0, 15.0, 75.0),
            "orientacao_hex": ORIENTACOES_HEX[idx_hx][0],
            "comp_min_mm": _ler_float_ui(self.txt_comp_min_cm.Text, 45.0, 10.0, 400.0) * 10.0,
            "transpasse_min_mm": _ler_float_ui(self.txt_transp_min_cm.Text, 20.0, 2.0, 200.0) * 10.0,
            "largura_cm_digitada": larg_cm,
            "altura_cm_digitada": alt_cm,
            "eh_medida_real": self._eh_medida_real,
            "largura_mm": larg_mm,
            "altura_mm": alt_mm,
            "junta_h_mm": jh_mm,
            "junta_v_mm": jv_mm,
            "juntas_travadas": self._juntas_travadas,
            "semente": int(_ler_float_ui(self.txt_semente.Text, 42.0, 1.0, 9999999.0)),
            "cor_rejunte_hex": rgb_para_hex(parse_hex_cor(self.txt_cor_rejunte.Text, (140, 138, 134))),
            "borda": BORDAS_PECA[idx_bd][0],
            "efeito_parede": efeito_parede,
            "hachura_duas_linhas": self._hachura_duas_linhas,
            "modo_nao_fecha": MODOS_NAO_FECHA[idx_nf][0],
            "modo_superficie": modo_sup,
            "cores_hex_lista": cores_hex,
            "percentuais_mistura": pesos,
            "regra_mistura": REGRAS_MISTURA_CORES[idx_rm][0],
            "listelo_passo": int(_ler_float_ui(self.txt_listelo_passo.Text, 5.0, 2.0, 30.0)),
            "variacao_tom_pct": 0.0 if modo_sup == 3 else OPCOES_VARIACAO_TOM[idx_vt][0],
            "clamp_pbr": bool(self.chk_clamp_pbr.IsChecked),
            "fotos_caminhos": fotos_uso,
            "bloco_pintura": int(self._bloco_pintura),
            "cores_pincel": list(self._cores_pincel),
            "pintura_pecas": dict(self._pintura_pecas) if modo_sup == 3 else {},
            "pasta_saida": unicode(self.txt_pasta_saida.Text or _pasta_padrao_texturas()).strip(),
            "resolucao_px": self._resolucao_px,
            "intensidade_relevo": _ler_float_ui(self.txt_relevo.Text, 0.5, 0.0, 1.0),
            "criar_hachura_modelo": self._gerar_hachura_mod,
            "criar_hachura_desenho_1_50": self._gerar_hachura_des,
            "gerar_png_relevo": self._gerar_png_relevo,
            "gerar_png_cor": self._gerar_png_cor,
            "gerar_normal": self._gerar_png_normal,
            "fonte_hachura": fonte_hach,
            "hachura_existente_id": id_hach_ex,
            "exportar_pat": False,
        }

        if bool(self.chk_nome_auto.IsChecked) or not unicode(self.txt_nome_material.Text or u"").strip():
            cfg["nome_material"] = montar_nome_material(cfg)
        else:
            cfg["nome_material"] = _sanitizar_nome_revit(self.txt_nome_material.Text)
        return cfg

    def _atualizar_nome_automatico(self):
        if self._suspend_events:
            return
        cfg = self._coletar_config_atual()
        if bool(self.chk_nome_auto.IsChecked):
            self._suspend_events = True
            try:
                self.txt_nome_material.Text = montar_nome_material(cfg)
            finally:
                self._suspend_events = False
        if self._info_elem_sel is not None and bool(self.chk_duplicar_tipo.IsChecked):
            nm_sug = _sanitizar_nome_revit(
                u"{} - {}".format(self._info_elem_sel["tipo_nome"], self.txt_nome_material.Text)
            )
            self.txt_novo_nome_tipo.Text = nm_sug

    def _atualizar_previa(self):
        if self._suspend_events:
            return
        try:
            cfg = self._coletar_config_atual()

            # Atualiza texto de peca real / nominal
            self.lbl_peca_real_info.Text = u"Peça real: {} × {} cm".format(
                _fmt_medida_cm(cfg["largura_mm"] / 10.0), _fmt_medida_cm(cfg["altura_mm"] / 10.0)
            )
            self.btn_toggle_peca_real.Content = (
                u"Usar medida nominal" if self._eh_medida_real else u"Usar medida real"
            )

            celula = construir_paginacao(
                padrao=cfg["padrao"],
                largura_mm=cfg["largura_mm"],
                altura_mm=cfg["altura_mm"],
                junta_h_mm=cfg["junta_h_mm"],
                junta_v_mm=cfg["junta_v_mm"],
                repeticao_alinhado=cfg["repeticao_alinhado"],
                fracao_h=cfg["fracao_h"],
                fracao_v=cfg["fracao_v"],
                angulo_chevron_deg=cfg["angulo_chevron_deg"],
                orientacao_hex=cfg["orientacao_hex"],
                comp_min_mm=cfg["comp_min_mm"],
                transpasse_min_mm=cfg["transpasse_min_mm"],
                giro_90_passos=cfg["giro_90_passos"],
                modo_nao_fecha=cfg["modo_nao_fecha"],
                qtd_fotos=len(cfg["fotos_caminhos"]),
                semente=cfg["semente"],
            )

            if not celula["encaixa_hachura"] and celula["aviso_encaixe"]:
                self.lbl_aviso_encaixe.Text = celula["aviso_encaixe"]
                if WpfVisibility is not None:
                    self.brd_aviso_encaixe.Visibility = WpfVisibility.Visible
            elif WpfVisibility is not None:
                self.brd_aviso_encaixe.Visibility = WpfVisibility.Collapsed

            linhas_pat = converter_celula_para_linhas_pat(celula, duas_linhas=cfg["hachura_duas_linhas"])

            eh_pintura = (cfg["modo_superficie"] == 3 and not celula.get("sem_hachura"))
            if eh_pintura:
                celula_pbr = expandir_celula_bloco_pintura(celula, cfg["bloco_pintura"])
                b_ef = int(celula_pbr.get("bloco_pintura", 1))
                self._pintura_pecas = filtrar_pintura_ativa(
                    self._pintura_pecas, b_ef, len(celula.get("pecas") or [])
                )
                pintura_uso = self._pintura_pecas
            else:
                celula_pbr = celula
                pintura_uso = None

            self._ultima_celula_previa = celula_pbr
            rep_prev = True if eh_pintura else bool(self.chk_previa_2x2.IsChecked)
            self._ultimo_enquadramento_previa = calcular_enquadramento_previa(
                celula_pbr, repetir_2x2=rep_prev, tamanho_quadro_px=380
            )

            ang_luz = 15.0 if self._modo_previa == "luz_15" else 45.0
            res_pbr = gerar_mapas_pbr(
                celula=celula_pbr,
                cores_hex_lista=cfg["cores_hex_lista"],
                regra_mistura=cfg["regra_mistura"],
                percentuais_mistura=cfg["percentuais_mistura"],
                listelo_passo=cfg["listelo_passo"],
                variacao_tom_pct=cfg["variacao_tom_pct"],
                cor_rejunte_hex=cfg["cor_rejunte_hex"],
                fotos_caminhos=cfg["fotos_caminhos"],
                borda=cfg["borda"],
                efeito_parede=cfg["efeito_parede"],
                intensidade_relevo=cfg["intensidade_relevo"],
                resolucao_px=320,
                clamp_pbr=cfg["clamp_pbr"],
                gerar_normal=False,
                ang_luz_previa_deg=ang_luz,
                gravar_arquivos=False,
                semente=cfg["semente"],
                pintura_pecas=pintura_uso,
                gerar_luz=(self._modo_previa in ("luz_45", "luz_15")),
            )

            png_ui = gerar_png_previa_ui(
                celula=celula_pbr,
                res_pbr=res_pbr,
                modo_previa=self._modo_previa,
                repetir_2x2=rep_prev,
                duas_linhas_hachura=cfg["hachura_duas_linhas"],
                mostrar_borda_bloco=eh_pintura,
            )
            bi = _bytes_png_para_bitmap_wpf(png_ui)
            if bi is not None:
                self.img_previa.Source = bi

            # Atualiza card VAI SER CRIADO e frases de repeticao
            nm_mat = cfg["nome_material"]
            slug = _slug_arquivo(nm_mat)
            cw_cm = celula_pbr["cell_w_mm"] / 10.0
            ch_cm = celula_pbr["cell_h_mm"] / 10.0
            cw_m_str = u"{:.2f}".format(cw_cm / 100.0).replace(u".", u",")
            ch_m_str = u"{:.2f}".format(ch_cm / 100.0).replace(u".", u",")
            self.lbl_repeticao_amostra.Text = u"A amostra se repete a cada {} × {} m.".format(cw_m_str, ch_m_str)
            self.lbl_repeticao_pintura.Text = (
                u"O desenho se repete a cada {} × {} m: cada bloco desse tamanho leva uma cópia do que você pintou.".format(
                    cw_m_str, ch_m_str
                )
            )
            qtd_pint = len(self._pintura_pecas)
            if qtd_pint == 0:
                self.lbl_contagem_pintura.Text = u"Nenhuma peça pintada ainda."
            elif qtd_pint == 1:
                self.lbl_contagem_pintura.Text = u"1 peça pintada."
            else:
                self.lbl_contagem_pintura.Text = u"{} peças pintadas.".format(qtd_pint)
            self.btn_desfazer_pintura.IsEnabled = bool(self._pilha_undo_pintura)
            self.btn_limpar_pintura.IsEnabled = bool(self._pintura_pecas)

            self.lbl_resumo_mat.Text = nm_mat
            if celula.get("sem_hachura") or cfg["fonte_hachura"] == "nenhuma":
                self.lbl_resumo_hach.Text = u"Sem hachura de superfície"
                self.lbl_badge_hach.Text = u"Só textura"
                if WpfColor is not None and SolidColorBrush is not None:
                    self.brd_badge_hach.Background = SolidColorBrush(WpfColor.FromRgb(Byte(241), Byte(245), Byte(249)))
                    self.lbl_badge_hach.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(71), Byte(85), Byte(105)))
            elif not celula["encaixa_hachura"]:
                self.lbl_resumo_hach.Text = nm_mat
                self.lbl_badge_hach.Text = u"Hachura ajustada"
                if WpfColor is not None and SolidColorBrush is not None:
                    self.brd_badge_hach.Background = SolidColorBrush(WpfColor.FromRgb(Byte(254), Byte(243), Byte(199)))
                    self.lbl_badge_hach.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(146), Byte(64), Byte(14)))
            else:
                self.lbl_resumo_hach.Text = nm_mat
                self.lbl_badge_hach.Text = u"Hachura exata ({} famílias)".format(len(linhas_pat))
                if WpfColor is not None and SolidColorBrush is not None:
                    self.brd_badge_hach.Background = SolidColorBrush(WpfColor.FromRgb(Byte(220), Byte(252), Byte(231)))
                    self.lbl_badge_hach.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(22), Byte(101), Byte(52)))

            dim_cel_str = u"{:.1f} × {:.1f} cm".format(cw_cm, ch_cm).replace(u".", u",")
            self.lbl_resumo_celula_dim.Text = dim_cel_str
            self.lbl_resumo_arquivos.Text = u"{}_cor.png  ·  _relevo.png  ·  _normal.png".format(slug[:32])
            self._ultimo_resumo_copiar = u"{} | Célula real: {} | {} peças".format(
                nm_mat, dim_cel_str, len(celula_pbr.get("pecas") or [])
            )

            # Espessura do rejunte em pixels na resolucao escolhida
            rej_px = calcular_rejunte_em_pixels(celula_pbr, max(cfg["junta_h_mm"], cfg["junta_v_mm"]), self._resolucao_px)
            if rej_px > 0.0:
                nota_rec = u" · recomendado para render" if self._resolucao_px == 2048 else u""
                self.lbl_info_rejunte_px.Text = u"{} px · rejunte com {:.1f} px{}".format(
                    self._resolucao_px, rej_px, nota_rec
                ).replace(u".", u",")
            else:
                self.lbl_info_rejunte_px.Text = u"{} px · junta seca (0 mm)".format(self._resolucao_px)
        except Exception as ex:
            self.lbl_status_rodape.Text = u"Aviso na prévia: {}".format(unicode(ex))

    def _on_copiar_resumo_click(self, sender, args):
        if WpfClipboard is not None and self._ultimo_resumo_copiar:
            try:
                WpfClipboard.SetText(self._ultimo_resumo_copiar)
                self.lbl_status_rodape.Text = u"Dimensão da célula copiada para a área de transferência."
            except Exception:
                pass

    def _definir_duas_linhas(self, duas):
        self._hachura_duas_linhas = bool(duas)
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _toggle_gerar(self, chave):
        if chave == "hachura":
            self._gerar_hachura_mod = not self._gerar_hachura_mod
        elif chave == "desenho":
            self._gerar_hachura_des = not self._gerar_hachura_des
        elif chave == "relevo":
            self._gerar_png_relevo = not self._gerar_png_relevo
        elif chave == "cor":
            self._gerar_png_cor = not self._gerar_png_cor
        elif chave == "normal":
            self._gerar_png_normal = not self._gerar_png_normal
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _definir_resolucao(self, res_px):
        self._resolucao_px = int(res_px)
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _definir_modo_previa(self, modo):
        self._modo_previa = modo
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _on_travar_juntas_click(self, sender, args):
        self._juntas_travadas = not self._juntas_travadas
        self.btn_travar_juntas.Content = u"H = V" if self._juntas_travadas else u"H ≠ V"
        if self._juntas_travadas:
            self.txt_junta_v_mm.Text = self.txt_junta_h_mm.Text
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_previa()

    def _on_medida_digitada(self, sender, args):
        if self._suspend_events:
            return
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_junta_h_text_changed(self, sender, args):
        if self._suspend_events:
            return
        if self._juntas_travadas:
            self._suspend_events = True
            try:
                self.txt_junta_v_mm.Text = self.txt_junta_h_mm.Text
            finally:
                self._suspend_events = False
        self._atualizar_previa()

    def _carregar_receita_na_ui(self, mat_elem, rec):
        self._suspend_events = True
        try:
            self._material_editar_id = _eid_int(mat_elem.Id) if mat_elem is not None else None
            nomes_fam = [f[0] for f in FAMILIAS_MATERIAL]
            if rec.get("familia") in nomes_fam:
                self.cmb_familia.SelectedIndex = nomes_fam.index(rec["familia"])
            nomes_acab = [a[0] for a in ACABAMENTOS_MATERIAL]
            if rec.get("acabamento") in nomes_acab:
                self.cmb_acabamento.SelectedIndex = nomes_acab.index(rec["acabamento"])

            self.txt_fabricante.Text = unicode(rec.get("fabricante") or u"")
            self.txt_modelo.Text = unicode(rec.get("modelo") or u"")
            self.txt_cor_nome.Text = unicode(rec.get("cor_nome") or u"")
            self.chk_nome_auto.IsChecked = False
            self.txt_nome_material.Text = unicode(rec.get("nome_material") or _nome_elemento(mat_elem))

            self._padrao_atual = unicode(rec.get("padrao") or "alinhado")
            self._giro_90_passos = int(rec.get("giro_90_passos") or 0) % 4
            self.btn_girar_90.Content = u"↻ {}°".format(self._giro_90_passos * 90)
            self._eh_medida_real = bool(rec.get("eh_medida_real", True))

            w_cm_show = float(rec.get("largura_cm_digitada") or (float(rec.get("largura_mm", 600.0)) / 10.0))
            h_cm_show = float(rec.get("altura_cm_digitada") or (float(rec.get("altura_mm", 600.0)) / 10.0))
            self.txt_larg_cm.Text = _fmt_medida_cm(w_cm_show)
            self.txt_alt_cm.Text = _fmt_medida_cm(h_cm_show)

            jh = float(rec.get("junta_h_mm", 2.0))
            jv = float(rec.get("junta_v_mm", jh))
            self._juntas_travadas = bool(rec.get("juntas_travadas", abs(jh - jv) < 1e-3))
            self.btn_travar_juntas.Content = u"H = V" if self._juntas_travadas else u"H ≠ V"
            self.txt_junta_h_mm.Text = _fmt_medida_cm(jh)
            self.txt_junta_v_mm.Text = _fmt_medida_cm(jv)

            self.txt_semente.Text = unicode(int(rec.get("semente") or 42))
            self.txt_cor_rejunte.Text = unicode(rec.get("cor_rejunte_hex") or u"#8C8A86")
            self._atualizar_swatch(self.txt_cor_rejunte, self.sw_rejunte)

            chaves_bd = [b[0] for b in BORDAS_PECA]
            if rec.get("borda") in chaves_bd:
                self.cmb_borda.SelectedIndex = chaves_bd.index(rec["borda"])

            chaves_ef = [ef[0] for ef in EFEITOS_TEXTURA_PAREDE]
            if rec.get("efeito_parede") in chaves_ef:
                self.cmb_efeito_parede.SelectedIndex = chaves_ef.index(rec["efeito_parede"])
            if self._padrao_atual == "solido":
                self.txt_escala_parede_cm.Text = _fmt_medida_cm(float(rec.get("largura_mm", 1000.0)) / 10.0)

            self._hachura_duas_linhas = bool(rec.get("hachura_duas_linhas", False))
            self._resolucao_px = int(rec.get("resolucao_px") or 2048)

            modo_rec = max(0, min(3, int(rec.get("modo_superficie") or 0)))
            self._modo_superficie = modo_rec
            self.chk_misturar_cores.IsChecked = (modo_rec == 1)

            cores_rec = list(rec.get("cores_hex_lista") or [u"#D6D1C7"])
            pesos_rec = list(rec.get("percentuais_mistura") or [50.0])
            controles_cores = [
                (None, self.txt_cor_1, self.sw_cor_1, self.txt_pct_1),
                (self.chk_cor_2, self.txt_cor_2, self.sw_cor_2, self.txt_pct_2),
                (self.chk_cor_3, self.txt_cor_3, self.sw_cor_3, self.txt_pct_3),
                (self.chk_cor_4, self.txt_cor_4, self.sw_cor_4, self.txt_pct_4),
                (self.chk_cor_5, self.txt_cor_5, self.sw_cor_5, self.txt_pct_5),
                (self.chk_cor_6, self.txt_cor_6, self.sw_cor_6, self.txt_pct_6),
            ]
            for idx_cc, (ck_c, tb_c, sw_c, tp_c) in enumerate(controles_cores):
                if idx_cc < len(cores_rec):
                    if ck_c is not None:
                        ck_c.IsChecked = True
                    tb_c.Text = unicode(cores_rec[idx_cc])
                    self._atualizar_swatch(tb_c, sw_c)
                    if idx_cc < len(pesos_rec):
                        tp_c.Text = _fmt_medida_cm(float(pesos_rec[idx_cc]))
                elif ck_c is not None:
                    ck_c.IsChecked = False

            chaves_rm = [r[0] for r in REGRAS_MISTURA_CORES]
            if rec.get("regra_mistura") in chaves_rm:
                self.cmb_regra_mistura.SelectedIndex = chaves_rm.index(rec["regra_mistura"])
            if rec.get("listelo_passo"):
                self.txt_listelo_passo.Text = unicode(int(rec["listelo_passo"]))

            vt_rec = float(rec.get("variacao_tom_pct") or 0.0)
            melhor_vt = min(range(len(OPCOES_VARIACAO_TOM)), key=lambda ii: abs(OPCOES_VARIACAO_TOM[ii][0] - vt_rec))
            self.cmb_variacao_tom.SelectedIndex = melhor_vt

            self._bloco_pintura = max(BLOCO_PINTURA_MIN, min(BLOCO_PINTURA_MAX, int(rec.get("bloco_pintura") or BLOCO_PINTURA_PADRAO)))
            self.cmb_bloco_pintura.SelectedIndex = self._bloco_pintura - BLOCO_PINTURA_MIN
            pincel_rec = [rgb_para_hex(parse_hex_cor(c_p)) for c_p in (rec.get("cores_pincel") or CORES_INICIAIS_PINCEL)][:MAX_CORES_PINCEL]
            self._cores_pincel = pincel_rec or list(CORES_INICIAIS_PINCEL)
            self._idx_cor_pincel = 0
            self._pintura_pecas = dict(rec.get("pintura_pecas") or {})
            self._pilha_undo_pintura = []

            self._fotos_caminhos = [p for p in (rec.get("fotos_caminhos") or []) if p and os.path.isfile(p)]
            self._atualizar_texto_fotos()
            if rec.get("pasta_saida"):
                self.txt_pasta_saida.Text = unicode(rec["pasta_saida"])
        finally:
            self._suspend_events = False

        self._renderizar_amostras_pincel()
        self._atualizar_estilos_pilulas()
        self._atualizar_cabecalho_padrao()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_previa()

    def _on_receita_existente_changed(self, sender, args):
        if self._suspend_events:
            return
        sc_r = getattr(self, "_sc_receita", None)
        idx = int(sc_r.selected_index()) if sc_r is not None else int(self.cmb_receita_existente.SelectedIndex)
        if idx < 0:
            return
        if idx == 0:
            self._material_editar_id = None
            self.chk_nome_auto.IsChecked = True
            self._atualizar_nome_automatico()
            self._atualizar_previa()
            return
        pos = idx - 1
        if 0 <= pos < len(self._receitas_lista):
            _, mat_el, rec = self._receitas_lista[pos]
            self._carregar_receita_na_ui(mat_el, rec)

    def _on_efeito_parede_changed(self, sender, args):
        if self._suspend_events:
            return
        idx_ef = max(0, min(len(EFEITOS_TEXTURA_PAREDE) - 1, int(self.cmb_efeito_parede.SelectedIndex)))
        cod_ef, _, esc_sug = EFEITOS_TEXTURA_PAREDE[idx_ef]
        self._suspend_events = True
        try:
            self.txt_escala_parede_cm.Text = _fmt_medida_cm(esc_sug)
            if cod_ef != "liso" and self._modo_previa == "imagem" and cod_ef in ("grafiato", "ranhura", "riscado", "chapiscado", "bico_de_jaca", "espatulado"):
                self._modo_previa = "luz_45"
        finally:
            self._suspend_events = False
        self._atualizar_estilos_pilulas()
        self._atualizar_previa()

    def _on_paleta_cimento_changed(self, sender, args):
        if self._suspend_events:
            return
        idx_pc = int(self.cmb_paleta_cimento.SelectedIndex)
        if 1 <= idx_pc < len(PALETA_CIMENTO_MONOLITICO):
            nm_pc, hex_pc = PALETA_CIMENTO_MONOLITICO[idx_pc]
            if hex_pc:
                self._suspend_events = True
                try:
                    self.txt_cor_1.Text = hex_pc
                    self._atualizar_swatch(self.txt_cor_1, self.sw_cor_1)
                    self.txt_cor_nome.Text = nm_pc
                finally:
                    self._suspend_events = False
                self._atualizar_nome_automatico()
                self._atualizar_previa()

    def _on_familia_changed(self, sender, args):
        if self._suspend_events:
            return
        idx = max(0, min(len(FAMILIAS_MATERIAL) - 1, int(self.cmb_familia.SelectedIndex)))
        nm_fam, _, junta_sug = FAMILIAS_MATERIAL[idx]
        chaves_ef = [ef[0] for ef in EFEITOS_TEXTURA_PAREDE]
        self._suspend_events = True
        try:
            txt_j = _fmt_medida_cm(junta_sug)
            self.txt_junta_h_mm.Text = txt_j
            if self._juntas_travadas:
                self.txt_junta_v_mm.Text = txt_j
            if u"Pintura" in nm_fam:
                self._padrao_atual = "solido"
                self.cmb_efeito_parede.SelectedIndex = chaves_ef.index("liso")
                self.txt_escala_parede_cm.Text = u"100"
            elif u"Textura Acrílica" in nm_fam:
                self._padrao_atual = "solido"
                self.cmb_efeito_parede.SelectedIndex = chaves_ef.index("grafiato")
                self.txt_escala_parede_cm.Text = u"50"
                self._modo_previa = "luz_45"
            elif u"Microcimento" in nm_fam:
                self._padrao_atual = "solido"
                self.cmb_efeito_parede.SelectedIndex = chaves_ef.index("cimento_queimado")
                self.txt_escala_parede_cm.Text = u"150"
            elif u"Pedra Natural" in nm_fam:
                chaves_bd = [b[0] for b in BORDAS_PECA]
                if "natural" in chaves_bd:
                    self.cmb_borda.SelectedIndex = chaves_bd.index("natural")
        finally:
            self._suspend_events = False
        self._atualizar_estilos_pilulas()
        self._atualizar_cabecalho_padrao()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_girar_90_click(self, sender, args):
        self._giro_90_passos = (self._giro_90_passos + 1) % 4
        self.btn_girar_90.Content = u"↻ {}°".format(self._giro_90_passos * 90)
        self._atualizar_previa()

    def _on_transpasse_v_toggled(self, sender, args):
        self.cmb_transpasse_v.IsEnabled = bool(self.chk_transpasse_v.IsChecked)
        self._atualizar_previa()

    def _on_sortear_semente_click(self, sender, args):
        self.txt_semente.Text = unicode(random.randint(10, 99999))
        self._atualizar_previa()

    def _definir_fonte_cor(self, modo_base):
        if modo_base == 3 and self._padrao_atual == "solido":
            return
        if modo_base == 0:
            self._modo_superficie = 1 if bool(self.chk_misturar_cores.IsChecked) else 0
        else:
            self._modo_superficie = int(modo_base)
        if self._modo_superficie in (1, 2, 3) and self._modo_previa == "hachura":
            self._modo_previa = "imagem"
        self._atualizar_estilos_pilulas()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_previa()

    def _on_misturar_cores_toggled(self, sender, args):
        if self._suspend_events:
            return
        self._modo_superficie = 1 if bool(self.chk_misturar_cores.IsChecked) else 0
        if self._modo_superficie == 1 and self._modo_previa == "hachura":
            self._modo_previa = "imagem"
        self._atualizar_estilos_pilulas()
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_previa()

    def _renderizar_amostras_pincel(self):
        if WpfButton is None or WpfBorder is None:
            return
        self.pnl_amostras_pincel.Children.Clear()
        for idx_c, cor_hex in enumerate(self._cores_pincel):
            ativo = (idx_c == self._idx_cor_pincel)
            bt = WpfButton()
            bt.Width = 28
            bt.Height = 28
            bt.Margin = WpfThickness(0, 2, 6, 2)
            bt.Padding = WpfThickness(0)
            bt.Cursor = WpfCursors.Hand if WpfCursors is not None else None
            bt.Background = _cor_hex_para_brush_wpf(cor_hex)
            if ativo:
                bt.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
                bt.BorderThickness = WpfThickness(3)
                bt.ToolTip = u"Cor escolhida ({}). Clique de novo para trocar esta cor.".format(cor_hex)
            else:
                bt.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
                bt.BorderThickness = WpfThickness(1)
                bt.ToolTip = u"Clique para escolher esta cor ({})".format(cor_hex)
            bt.Click += self._criar_handler_amostra_pincel(idx_c)
            self.pnl_amostras_pincel.Children.Add(bt)

        pode_mais = len(self._cores_pincel) < MAX_CORES_PINCEL
        self.btn_add_cor_pincel.IsEnabled = pode_mais
        self.btn_add_cor_pincel.Opacity = 1.0 if pode_mais else 0.4
        self.btn_add_cor_pincel.ToolTip = (
            u"Adicionar uma cor sua ao pincel (até 8)"
            if pode_mais
            else u"Limite de 8 cores atingido. Clique numa cor escolhida para trocá-la."
        )

    def _criar_handler_amostra_pincel(self, idx_c):
        def _handler(sender, args):
            if idx_c == self._idx_cor_pincel:
                if ColorDialog is None:
                    return
                r0, g0, b0 = parse_hex_cor(self._cores_pincel[idx_c])
                dlg = ColorDialog()
                dlg.FullOpen = True
                if SD is not None:
                    dlg.Color = SD.Color.FromArgb(r0, g0, b0)
                if dlg.ShowDialog() == WinFormsDialogResult.OK:
                    self._cores_pincel[idx_c] = rgb_para_hex((int(dlg.Color.R), int(dlg.Color.G), int(dlg.Color.B)))
                    self._renderizar_amostras_pincel()
            else:
                self._idx_cor_pincel = idx_c
                self._renderizar_amostras_pincel()
        return _handler

    def _on_add_cor_pincel_click(self, sender, args):
        if len(self._cores_pincel) >= MAX_CORES_PINCEL or ColorDialog is None:
            return
        cor_ref = self._cores_pincel[self._idx_cor_pincel] if self._cores_pincel else u"#A63D2A"
        r0, g0, b0 = parse_hex_cor(cor_ref)
        dlg = ColorDialog()
        dlg.FullOpen = True
        if SD is not None:
            dlg.Color = SD.Color.FromArgb(r0, g0, b0)
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            novo_hex = rgb_para_hex((int(dlg.Color.R), int(dlg.Color.G), int(dlg.Color.B)))
            self._cores_pincel.append(novo_hex)
            self._idx_cor_pincel = len(self._cores_pincel) - 1
            self._renderizar_amostras_pincel()

    def _on_bloco_pintura_changed(self, sender, args):
        if self._suspend_events:
            return
        novo_b = max(BLOCO_PINTURA_MIN, min(BLOCO_PINTURA_MAX, int(self.cmb_bloco_pintura.SelectedIndex) + BLOCO_PINTURA_MIN))
        if novo_b != self._bloco_pintura:
            if self._pintura_pecas:
                self._pilha_undo_pintura.append(dict(self._pintura_pecas))
            self._bloco_pintura = novo_b
            self._atualizar_previa()

    def _on_desfazer_pintura_click(self, sender, args):
        if not self._pilha_undo_pintura:
            return
        self._pintura_pecas = self._pilha_undo_pintura.pop()
        self._atualizar_previa()

    def _on_limpar_pintura_click(self, sender, args):
        if not self._pintura_pecas:
            return
        self._pilha_undo_pintura.append(dict(self._pintura_pecas))
        self._pintura_pecas = {}
        self._atualizar_previa()

    def _ponto_mouse_para_mm(self, args):
        enq = self._ultimo_enquadramento_previa
        cel = self._ultima_celula_previa
        if not enq or not cel:
            return None
        w_img = float(getattr(self.img_previa, "ActualWidth", 0.0) or 380.0)
        h_img = float(getattr(self.img_previa, "ActualHeight", 0.0) or 380.0)
        if w_img <= 1.0 or h_img <= 1.0:
            return None
        pt = args.GetPosition(self.img_previa)
        u_norm = float(pt.X) / w_img
        v_norm = 1.0 - (float(pt.Y) / h_img)
        if u_norm < 0.0 or u_norm > 1.0 or v_norm < 0.0 or v_norm > 1.0:
            return None
        alvo_mm = float(enq["alvo_mm"])
        return (u_norm * alvo_mm, v_norm * alvo_mm)

    def _aplicar_pincel_na_posicao(self, args, eh_inicio=False):
        if self._modo_superficie != 3 or self._padrao_atual == "solido" or not self._ultima_celula_previa:
            return
        coord = self._ponto_mouse_para_mm(args)
        if coord is None:
            return
        pk = identificar_peca_pintura_em_mm(self._ultima_celula_previa, coord[0], coord[1], tol_junta_mm=3.5)
        if not pk:
            return
        if not eh_inicio and pk == self._ultima_peca_traco:
            return
        cor_p = self._cores_pincel[self._idx_cor_pincel] if self._cores_pincel else u"#A63D2A"
        snapshot_antes = dict(self._pintura_pecas)
        novo_mapa, acao_usada, mudou = aplicar_pincelada_em_mapa(
            self._pintura_pecas, pk, cor_p, modo_traco=(None if eh_inicio else self._modo_traco_atual)
        )
        if eh_inicio:
            self._modo_traco_atual = acao_usada
        self._ultima_peca_traco = pk
        if mudou:
            if not self._traco_salvou_undo:
                self._pilha_undo_pintura.append(snapshot_antes)
                if len(self._pilha_undo_pintura) > 40:
                    self._pilha_undo_pintura.pop(0)
                self._traco_salvou_undo = True
            self._pintura_pecas = novo_mapa
            self._atualizar_previa()

    def _on_previa_mouse_down(self, sender, args):
        if self._modo_superficie != 3 or self._padrao_atual == "solido":
            return
        if self._modo_previa == "hachura":
            self._modo_previa = "imagem"
            self._atualizar_estilos_pilulas()
        self._pincelando = True
        self._modo_traco_atual = None
        self._ultima_peca_traco = None
        self._traco_salvou_undo = False
        try:
            self.img_previa.CaptureMouse()
        except Exception:
            pass
        self._aplicar_pincel_na_posicao(args, eh_inicio=True)

    def _on_previa_mouse_move(self, sender, args):
        if not self._pincelando:
            return
        if WpfMouseBtnState is not None and args.LeftButton != WpfMouseBtnState.Pressed:
            self._on_previa_mouse_up(sender, args)
            return
        self._aplicar_pincel_na_posicao(args, eh_inicio=False)

    def _on_previa_mouse_up(self, sender, args):
        if not self._pincelando:
            return
        self._pincelando = False
        self._modo_traco_atual = None
        self._ultima_peca_traco = None
        self._traco_salvou_undo = False
        try:
            self.img_previa.ReleaseMouseCapture()
        except Exception:
            pass

    def _on_previa_mouse_leave(self, sender, args):
        if not self._pincelando:
            return
        if WpfMouseBtnState is not None and args.LeftButton != WpfMouseBtnState.Pressed:
            self._on_previa_mouse_up(sender, args)

    def _on_fonte_hachura_changed(self, sender, args):
        if self._suspend_events:
            return
        self._atualizar_visibilidade_subpaineis()
        self._atualizar_previa()

    def _on_campo_auto_changed(self, sender, args):
        if self._suspend_events:
            return
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_texto_identidade_changed(self, sender, args):
        if self._suspend_events:
            return
        self._atualizar_nome_automatico()
        self._atualizar_previa()

    def _on_param_visual_changed(self, sender, args):
        if self._suspend_events:
            return
        self._atualizar_previa()

    def _on_aplicar_elem_toggled(self, sender, args):
        if WpfVisibility is not None:
            self.pnl_opcoes_camada.Visibility = (
                WpfVisibility.Visible if bool(self.chk_aplicar_elemento.IsChecked) else WpfVisibility.Collapsed
            )
        self._atualizar_nome_automatico()

    def _on_duplicar_tipo_toggled(self, sender, args):
        self.txt_novo_nome_tipo.IsEnabled = bool(self.chk_duplicar_tipo.IsChecked)
        self._atualizar_nome_automatico()

    def _atualizar_texto_fotos(self):
        if not self._fotos_caminhos:
            self.lbl_status_fotos.Text = u"Nenhuma foto selecionada."
        else:
            nomes = [os.path.basename(p) for p in self._fotos_caminhos]
            self.lbl_status_fotos.Text = u"{} foto(s) ativa(s): {}".format(
                len(nomes), u", ".join(nomes[:6]) + (u"..." if len(nomes) > 6 else u"")
            )

    def _on_selecionar_fotos_click(self, sender, args):
        if OpenFileDialog is None:
            return
        dlg = OpenFileDialog()
        dlg.Title = u"Selecionar de 1 a 12 fotos da peça (JPG ou PNG)"
        dlg.Filter = u"Imagens (*.jpg;*.jpeg;*.png)|*.jpg;*.jpeg;*.png"
        dlg.Multiselect = True
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            self._fotos_caminhos = list(dlg.FileNames)[:12]
            self._atualizar_texto_fotos()
            self._atualizar_previa()

    def _on_limpar_fotos_click(self, sender, args):
        self._fotos_caminhos = []
        self._atualizar_texto_fotos()
        self._atualizar_previa()

    def _on_escolher_pasta_click(self, sender, args):
        if FolderBrowserDialog is None:
            return
        dlg = FolderBrowserDialog()
        dlg.Description = u"Selecione a pasta para salvar as texturas PBR e arquivos .pat"
        if os.path.isdir(self.txt_pasta_saida.Text):
            dlg.SelectedPath = self.txt_pasta_saida.Text
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            self.txt_pasta_saida.Text = dlg.SelectedPath

    def _on_exportar_pat_click(self, sender, args):
        try:
            cfg = self._coletar_config_atual()
            celula = construir_paginacao(
                padrao=cfg["padrao"],
                largura_mm=cfg["largura_mm"],
                altura_mm=cfg["altura_mm"],
                junta_h_mm=cfg["junta_h_mm"],
                junta_v_mm=cfg["junta_v_mm"],
                repeticao_alinhado=cfg["repeticao_alinhado"],
                fracao_h=cfg["fracao_h"],
                fracao_v=cfg["fracao_v"],
                angulo_chevron_deg=cfg["angulo_chevron_deg"],
                orientacao_hex=cfg["orientacao_hex"],
                comp_min_mm=cfg["comp_min_mm"],
                transpasse_min_mm=cfg["transpasse_min_mm"],
                giro_90_passos=cfg["giro_90_passos"],
                modo_nao_fecha=cfg["modo_nao_fecha"],
                semente=cfg["semente"],
            )
            linhas_pat = converter_celula_para_linhas_pat(celula, duas_linhas=cfg["hachura_duas_linhas"])
            if not linhas_pat:
                forms.alert(u"A paginação atual não possui linhas de hachura para exportar.", title=u"Exportar .pat")
                return
            p_mod, p_des = exportar_arquivos_pat(
                cfg["pasta_saida"], _slug_arquivo(cfg["nome_material"]), cfg["nome_material"], linhas_pat
            )
            forms.alert(
                u"Arquivos .pat exportados com sucesso:\n\n• Modelo (1:1):\n{}\n\n• Desenho (1:50):\n{}".format(
                    p_mod, p_des
                ),
                title=u"AutoBIM - Exportar .pat",
            )
        except Exception as ex:
            forms.alert(u"Erro ao exportar .pat:\n{}".format(unicode(ex)), title=u"Erro")

    def _on_importar_pat_click(self, sender, args):
        if OpenFileDialog is None:
            return
        dlg = OpenFileDialog()
        dlg.Title = u"Importar Arquivo de Hachura (.pat)"
        dlg.Filter = u"Arquivos de Hachura (*.pat)|*.pat"
        if dlg.ShowDialog() != WinFormsDialogResult.OK:
            return
        try:
            texto = ler_arquivo_pat_disco(dlg.FileName)
            parsed = parse_texto_pat(texto)
            padroes = parsed.get("patterns") or []
            if not padroes:
                forms.alert(u"Nenhum padrão válido (*Nome) foi encontrado no arquivo .pat.", title=u"Importar .pat")
                return

            selecionados = padroes
            if len(padroes) > 1:
                op_todos = u"[Importar todos os {} padrões]".format(len(padroes))
                opcoes = [op_todos] + [p["name"] for p in padroes]
                esc_p = forms.SelectFromList.show(
                    opcoes, title=u"Escolher padrão do arquivo .pat", button_name=u"Continuar", multiselect=False
                )
                if not esc_p:
                    return
                if esc_p != op_todos:
                    selecionados = [p for p in padroes if p["name"] == esc_p]

            un_forcada = None
            if any(p.get("units") is None for p in selecionados):
                esc_u = forms.SelectFromList.show(
                    [u"Milímetros (MM)", u"Polegadas (INCH - 25,4 mm)"],
                    title=u"Unidade do arquivo .pat",
                    button_name=u"Confirmar",
                    multiselect=False,
                )
                if not esc_u:
                    return
                un_forcada = "INCH" if u"INCH" in esc_u else "MM"

            tp_forcado = None
            if any(p.get("type") is None for p in selecionados):
                esc_t = forms.SelectFromList.show(
                    [u"Hachura de Modelo (escala real 1:1)", u"Hachura de Desenho (escala da vista)"],
                    title=u"Tipo de Hachura no Revit",
                    button_name=u"Importar",
                    multiselect=False,
                )
                if not esc_t:
                    return
                tp_forcado = "MODEL" if u"Modelo" in esc_t else "DRAFTING"

            criadas = []
            ultimo_id_modelo = None
            tx = _iniciar_transacao_silenciosa(self.doc_alvo, u"AutoBIM - Importar Hachura .pat")
            try:
                for p_raw in selecionados:
                    norm = normalizar_padrao_pat_para_mm(p_raw, unidade_forcada=un_forcada, tipo_forcado=tp_forcado)
                    if norm["muito_densa"]:
                        resp = forms.alert(
                            u"Padrão '{}':\n{}\n\nDeseja converter automaticamente para Hachura de Desenho?".format(
                                norm["name"], norm["motivo_densidade"]
                            ),
                            title=u"Verificação de Densidade (.pat)",
                            yes=True,
                            no=True,
                            cancel=True,
                        )
                        if resp is None:
                            tx.RollBack()
                            return
                        if resp:
                            norm["type"] = "DRAFTING"
                    fpe = importar_pat_no_projeto(self.doc_alvo, norm, usar_transacao=False)
                    if fpe is not None:
                        criadas.append(u"{} ({})".format(norm["name"], norm["type"]))
                        if norm["type"] == "MODEL":
                            ultimo_id_modelo = _eid_int(fpe.Id)
                tx.Commit()
            except Exception:
                tx.RollBack()
                raise

            if ultimo_id_modelo is not None:
                self._recarregar_combo_hachuras_existentes(selecionar_id=ultimo_id_modelo)
                self.cmb_fonte_hachura.SelectedIndex = 1

            forms.alert(
                u"{} hachura(s) importada(s) no projeto:\n• {}".format(len(criadas), u"\n• ".join(criadas)),
                title=u"AutoBIM - Importar .pat",
            )
        except Exception as ex:
            forms.alert(u"Erro ao importar arquivo .pat:\n{}".format(unicode(ex)), title=u"Erro")

    def _on_cancelar_click(self, sender, args):
        self.confirmado = False
        self.Close()

    def _on_window_preview_key_down(self, sender, args):
        if WpfKey is None or args.Key != WpfKey.Escape:
            return
        if WpfVisibility is not None and self.pnl_modal_pronto.Visibility == WpfVisibility.Visible:
            self._on_pronto_criar_outro_click(None, None)
            args.Handled = True
        elif WpfVisibility is not None and self.pnl_galeria_padroes.Visibility == WpfVisibility.Visible:
            self._on_fechar_galeria_click(None, None)
            args.Handled = True

    def _recarregar_combo_receitas_apos_criacao(self, nome_mat_sel):
        self._suspend_events = True
        try:
            self._receitas_lista = listar_materiais_com_receita(self.doc_alvo)
            itens_rec = [u"[Criar novo material]"] + [nm_m for nm_m, _, _ in self._receitas_lista]
            sc_r = getattr(self, "_sc_receita", None)
            if sc_r is not None:
                sc_r.search_box.Text = u""
                sc_r.set_items(itens_rec, initial_index=0)
            else:
                self.cmb_receita_existente.Items.Clear()
                for nm_it in itens_rec:
                    self.cmb_receita_existente.Items.Add(nm_it)
                self.cmb_receita_existente.SelectedIndex = 0
            self._material_editar_id = None
            self.chk_nome_auto.IsChecked = True
        finally:
            self._suspend_events = False
        self._atualizar_nome_automatico()

    def _on_pronto_aplicar_face_click(self, sender, args):
        if WpfClipboard is not None and self.ultimo_resultado:
            try:
                WpfClipboard.SetText(self.ultimo_resultado["nome_material"])
            except Exception:
                pass
        self.acao_pos_fechar = "aplicar_face"
        self.confirmado = True
        self.Close()

    def _on_pronto_navegador_click(self, sender, args):
        if WpfClipboard is not None and self.ultimo_resultado:
            try:
                WpfClipboard.SetText(self.ultimo_resultado["nome_material"])
            except Exception:
                pass
        self.acao_pos_fechar = "ver_navegador"
        self.confirmado = True
        self.Close()

    def _on_pronto_criar_outro_click(self, sender, args):
        if WpfVisibility is not None:
            self.pnl_modal_pronto.Visibility = WpfVisibility.Collapsed
        if self.ultimo_resultado:
            self._recarregar_combo_receitas_apos_criacao(self.ultimo_resultado.get("nome_material"))
            self.lbl_status_rodape.Text = u"Material '{}' salvo no projeto. Configure o próximo!".format(
                self.ultimo_resultado.get("nome_material") or u""
            )

    def _finalizar_confirmacao(self, acao):
        sc_r = getattr(self, "_sc_receita", None)
        if acao == "material" and sc_r is not None and sc_r.sem_selecao():
            forms.alert(u"Selecione uma receita ou a opção de criar novo material.")
            return
        cfg = self._coletar_config_atual()
        if acao == "material" and cfg["fonte_hachura"] == "existente" and cfg["hachura_existente_id"] < 0:
            forms.alert(u"Selecione uma hachura existente ou escolha outra fonte de hachura.")
            return
        if cfg["modo_superficie"] == 2 and not cfg["fotos_caminhos"]:
            forms.alert(
                u"Selecione ao menos 1 foto da peça (JPG/PNG) na Fonte da Cor ou altere para Cor sólida.",
                title=u"Fotos ausentes",
            )
            return

        cfg["aplicar_no_elemento"] = bool(
            acao == "material" and self._info_elem_sel is not None and self.chk_aplicar_elemento.IsChecked
        )
        if cfg["aplicar_no_elemento"]:
            cfg["indice_camada_alvo"] = max(0, int(self.cmb_camada_alvo.SelectedIndex))
            cfg["duplicar_tipo_elemento"] = bool(self.chk_duplicar_tipo.IsChecked)
            cfg["novo_nome_tipo_elemento"] = unicode(self.txt_novo_nome_tipo.Text or u"").strip()

        _salvar_prefs({
            "pasta_saida": cfg["pasta_saida"],
            "resolucao_px": cfg["resolucao_px"],
        })
        self.acao_final = acao
        self.config_final = cfg
        self.confirmado = True

        # Se estiver rodando dentro do Revit com documento aberto e for "Criar material completo",
        # cria/atualiza imediatamente e abre o modal "Pronto! E agora?".
        if acao == "material" and self.doc_alvo is not None and WpfVisibility is not None:
            tx = _iniciar_transacao_silenciosa(self.doc_alvo, u"AutoBIM - Criador de Materiais")
            try:
                res_mat = criar_ou_atualizar_material_completo(self.doc_alvo, cfg, usar_transacao=False)
                res_camada = None
                if cfg.get("aplicar_no_elemento") and self._info_elem_sel is not None:
                    res_camada = aplicar_material_em_elemento(
                        doc_alvo=self.doc_alvo,
                        elem=self._info_elem_sel["elemento"],
                        mat_id=res_mat["material"].Id,
                        indice_camada=cfg.get("indice_camada_alvo"),
                        nome_novo_tipo=cfg.get("novo_nome_tipo_elemento"),
                        duplicar_tipo=bool(cfg.get("duplicar_tipo_elemento", True)),
                        usar_transacao=False,
                    )
                tx.Commit()
            except Exception as ex_mat:
                try:
                    tx.RollBack()
                except Exception:
                    pass
                forms.alert(u"Erro ao criar/atualizar material:\n{}".format(unicode(ex_mat)), title=u"Erro")
                return

            res_mat["camada_aplicada"] = res_camada
            self.ultimo_resultado = res_mat
            self.lbl_pronto_nome_mat.Text = res_mat["nome_material"]
            if res_camada is not None:
                self.lbl_pronto_subtitulo.Text = u"Material criado e aplicado na camada [{}] de '{}'. Um Ctrl+Z desfaz tudo.".format(
                    res_camada["indice_camada"] + 1, res_camada["tipo_nome"]
                )
            else:
                self.lbl_pronto_subtitulo.Text = u"O material entrou no projeto. Um Ctrl+Z desfaz tudo."
            self.pnl_modal_pronto.Visibility = WpfVisibility.Visible
            return

        self.Close()


def run_criador_materiais():
    """Ponto de entrada do botao Criador de Materiais na faixa AutoBIM."""
    _init_ctx()
    prefs = _carregar_prefs()
    janela = CriadorMateriaisWindow(doc, uidoc, prefs)
    janela.ShowDialog()

    if janela.ultimo_resultado is not None:
        if janela.acao_pos_fechar in ("aplicar_face", "ver_navegador"):
            disparar_comando_pos_criacao_revit(uidoc, janela.acao_pos_fechar)
        return janela.ultimo_resultado

    if not janela.confirmado or not janela.config_final:
        return None

    cfg = janela.config_final
    if janela.acao_final == "hachura_texturas":
        res = criar_hachura_e_texturas_sem_material(doc, cfg, usar_transacao=True)
        linhas_msg = [
            u"Hachura e texturas geradas com sucesso:",
            u"• Nome: {}".format(res["nome_material"]),
            u"• Célula 1:1: {:.1f} × {:.1f} cm".format(
                res["celula"]["cell_w_mm"] / 10.0, res["celula"]["cell_h_mm"] / 10.0
            ),
        ]
        if res["texturas"] and res["texturas"].get("path_cor"):
            linhas_msg.append(u"• Textura Cor: {}".format(res["texturas"]["path_cor"]))
        if res["fill_pattern_modelo"] is not None:
            linhas_msg.append(u"• Hachura de Modelo (1:1): criada no projeto")
        if res["fill_pattern_desenho"] is not None:
            linhas_msg.append(u"• Hachura de Desenho (1:50): criada no projeto")
        forms.alert(u"\n".join(linhas_msg), title=u"AutoBIM - Criador de Materiais")
        return res
    return None

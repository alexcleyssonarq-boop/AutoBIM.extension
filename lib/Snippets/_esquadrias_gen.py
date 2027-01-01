# -*- coding: utf-8 -*-
"""Gerador Parametrico de Esquadrias (Portas e Janelas) - AutoBIM:
Arquitetura modular por subfamilias aninhadas (nao compartilhadas):
- Porta Hospedeira (OST_Doors):
  * Marco 3,0 cm em perfil L com rebaixo 1,0 cm (giro) ou marco liso (pivotante/correr),
    unido e parametrizado via Extrusion Start/End ligados a Largura da Forra, Espessura da Folha e Folga.
  * Parametros construtivos visiveis nas Propriedades de Tipo de TODAS as familias:
    Largura (folha), Altura (folha), Largura bruta, Altura bruta, Largura da Forra,
    Espessura da Folha, Altura da Macaneta, Espessura do Marco, Rebaixo do Marco,
    Largura da Guarnicao, Espessura da Guarnicao, Folga Inferior, Folga de Instalacao,
    alem de parametros especificos do Visor / Frisos / Pivo.
  * Projecao de abertura ABNT tracejada em Cortes/Elevacoes ('V' ou duplo 'V' no eixo do pivo).
- Subfamilia 1 (Painel/Folha): modelos Lisa, Frisada (baixo-relevo horizontal), Visor
  (abertura superior centralizada com moldura suave em chanfro 45 graus nos dois lados),
  Pivotante e Correr, 100% oculta em Planta.
- Subfamilia 2 (Guarnicao Interior / Exterior): chanfro 45 graus nos cantos superiores,
  visivel em Planta e 3D apenas no nivel de detalhe Alto (Fine) com controle booleano independente.
- Subfamilia 3 (Fechadura / Puxador Barra): 2 tipos intercambiaveis via <Tipo de familia>
  (Macaneta Quadrada/Redonda ou Puxador Barra Quadrado/Tubular na Pivotante) na Altura da Macaneta.
- Subfamilia 4 (Abertura em Planta 2D): MaskingRegion branca + arcos tracejados (simples ou duplo na Pivotante).
"""

import codecs
import glob
import json
import math
import os
import re
import unicodedata
import clr

clr.AddReference("System")
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("System.Windows.Forms")

try:
    unicode
except NameError:
    unicode = str

try:
    from System import Byte, Array, TimeSpan
    from System.Collections.Generic import List as NetList
except Exception:
    Byte = None
    Array = None
    TimeSpan = None
    NetList = None

try:
    clr.AddReference("WindowsBase")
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
    )
    from System.Windows.Controls import (
        Border as WpfBorder,
        StackPanel as WpfStackPanel,
        TextBlock as WpfTextBlock,
        Image as WpfImage,
        Button as WpfButton,
        WrapPanel as WpfWrapPanel,
    )
    from System.Windows.Input import Cursors as WpfCursors
    from System.Windows.Threading import DispatcherTimer
    from System.IO import MemoryStream
except Exception:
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
    WpfBorder = None
    WpfStackPanel = None
    WpfTextBlock = None
    WpfImage = None
    WpfButton = None
    WpfWrapPanel = None
    WpfCursors = None
    DispatcherTimer = None
    MemoryStream = None

from System.Windows.Forms import FolderBrowserDialog, DialogResult as WinFormsDialogResult
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB.Structure import StructuralType
from pyrevit import forms, script


doc = None
uidoc = None
view = None

FT = 1.0 / 0.3048
CM = 1.0 / 30.48
MM = 1.0 / 304.8
EXT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_OUT_DIR = os.path.join(EXT_ROOT, "generated_families")
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_esquadrias_gen_settings.json")

SUBCAT_GIRO_NOME = u"Arco de Giro"
LINEPAT_GIRO_NOME = u"AutoBIM_Tracejado_Giro"
SUBCAT_PROJ_NOME = u"Projeção de Abertura"
LINEPAT_PROJ_NOME = u"AutoBIM_Tracejado_Projecao"

ACABAMENTOS_COR = [
    ("madeira_nat", u"AutoBIM - Madeira Nogueira", (165, 118, 84)),
    ("branco", u"AutoBIM - Pintura Branca", (244, 244, 240)),
    ("mogno", u"AutoBIM - Mogno Fosco", (135, 78, 52)),
    ("grafite", u"AutoBIM - Metal Grafite", (68, 72, 78)),
]

FECHADURA_TIPOS = [
    ("quadrada", u"Maçaneta e rosetas quadradas - Chave - Cromado"),
    ("redonda", u"Maçaneta e rosetas redondas - Chave - Cromado"),
]

PUXADOR_TIPOS = [
    ("quadrada", u"Puxador Barra Quadrada Inox - Chave - Cromado"),
    ("redonda", u"Puxador Barra Tubular Redonda Inox - Chave - Cromado"),
]

CONCHA_TIPOS = [
    ("quadrada", u"Fechadura Bico de Papagaio e Concha Retangular - Inox"),
    ("redonda", u"Fechadura Bico de Papagaio e Concha Oval - Inox"),
]


def _init_ctx():
    global doc, uidoc, view
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView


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


# ==============================================================================
# HELPERS PUROS (TESTAVEIS SEM REVIT)
# ==============================================================================

def _parse_float_br(texto, default=0.0):
    s = unicode(texto or u"").strip().replace(u",", u".")
    try:
        return float(s)
    except Exception:
        return default


def _migrar_para_cm_texto(val_raw, default_cm_str=u"110"):
    """Converte preferencias legadas em metros (ex.: '1,10') para centimetros ('110')."""
    if val_raw is None or not unicode(val_raw).strip():
        return unicode(default_cm_str)
    v = _parse_float_br(val_raw, -1.0)
    if v <= 0.0:
        return unicode(default_cm_str)
    if v < 10.0:
        v = v * 100.0
    if abs(v - round(v)) < 1e-4:
        return unicode(int(round(v)))
    return u"{:.1f}".format(v).replace(u".", u",")


NOMES_FAMILIA_PORTA = {
    "lisa": u"AutoBIM_PORTA MADEIRA - Giro - 1 Folha Lisa",
    "frisada": u"AutoBIM_PORTA MADEIRA - Giro - 1 Folha Frisada",
    "visor": u"AutoBIM_PORTA MADEIRA - Giro - 1 Folha com Visor",
    "pivotante": u"AutoBIM_PORTA MADEIRA - Pivotante - 1 Folha",
    "correr": u"AutoBIM_PORTA MADEIRA - Correr - 1 Folha",
    "correr_2f": u"AutoBIM_PORTA - Correr - 2 Folhas",
    "camarao_2f": u"AutoBIM_PORTA MADEIRA - Camarão - 2 Folhas",
    "camarao_4f": u"AutoBIM_PORTA MADEIRA - Camarão - 4 Folhas",
    "balcao_giro_2f": u"AutoBIM_PORTA MADEIRA - Balcão Giro - 2 Folhas",
    "balcao_correr_2f": u"AutoBIM_PORTA MADEIRA - Balcão Correr - 2 Folhas",
}

ORDEM_MODELOS_JANELA = [
    # Correr (7)
    "correr_2f",
    "correr_2f_veneziana",
    "correr_3f",
    "correr_3f_2vias_lat",
    "correr_4f_2vias",
    "correr_4f_veneziana_2vias",
    "correr_5f",
    # Maxim-ar (5)
    "maxim_ar",
    "maxim_ar_2f",
    "maxim_ar_3f",
    "maxim_ar_4f",
    "maxim_ar_band_inf_1f",
    # Giro (4)
    "giro_2f",
    "giro_band_sup_2f_veneziana",
    "giro_band_sup_3f",
    "giro_band_sup_4f_veneziana",
    # Outras (5)
    "fixa",
    "guilhotina_2f",
    "pivotante_1f",
    "oscilobatente_1f",
    "basculante",
]

ESPEC_JANELAS = {
    # --- Correr (7) ---
    "correr_2f": {
        "nome": u"AutoBIM_JANELA - Correr - 2 Folhas",
        "rotulo": u"Correr - 2 Folhas",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 2,
        "vias": 2,
        "trilhos": (0, 1),
        "moveis": (True, True),
        "sentidos": (1, -1),
        "painel": "vidro",
        "prof_marco_cm": 10.0,
        "moldura_cm": 6.0,
        "sobreposicao_cm": 6.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.50,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.20, 1.00), (1.50, 1.20), (2.00, 1.20)),
    },
    "correr_2f_veneziana": {
        "nome": u"AutoBIM_JANELA - Correr - 2 Folhas Madeira com Veneziana",
        "rotulo": u"Correr - 2 Folhas Madeira Veneziana",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 2,
        "vias": 2,
        "trilhos": (0, 1),
        "moveis": (True, True),
        "sentidos": (1, -1),
        "painel": "veneziana",
        "prof_marco_cm": 10.0,
        "moldura_cm": 8.0,
        "sobreposicao_cm": 8.0,
        "coef_ilum": 0.00,
        "coef_vent": 0.50,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.20, 1.00), (1.50, 1.20), (1.80, 1.20)),
    },
    "correr_3f": {
        "nome": u"AutoBIM_JANELA - Correr - 3 Folhas",
        "rotulo": u"Correr - 3 Folhas",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 3,
        "vias": 3,
        "trilhos": (0, 1, 2),
        "moveis": (True, True, True),
        "sentidos": (1, 2, -1),
        "painel": "vidro",
        "prof_marco_cm": 14.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 6.5,
        "coef_ilum": 0.90,
        "coef_vent": 0.67,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.80, 1.20), (2.40, 1.20), (2.40, 1.60)),
    },
    "correr_3f_2vias_lat": {
        "nome": u"AutoBIM_JANELA - Correr - 3 Folhas - 2 Vias Laterais",
        "rotulo": u"Correr - 3 Folhas (2 Vias Laterais)",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 3,
        "vias": 2,
        "trilhos": (1, 0, 1),
        "moveis": (True, False, True),
        "sentidos": (1, 0, -1),
        "painel": "vidro",
        "prof_marco_cm": 10.0,
        "moldura_cm": 6.0,
        "sobreposicao_cm": 6.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.50,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": True,
        "catalogo_padrao": ((1.80, 0.50), (1.80, 1.20), (2.40, 1.20)),
    },
    "correr_4f_2vias": {
        "nome": u"AutoBIM_JANELA - Correr - 4 Folhas - 2 Vias",
        "rotulo": u"Correr - 4 Folhas (2 Vias)",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 4,
        "vias": 2,
        "trilhos": (0, 1, 1, 0),
        "moveis": (False, True, True, False),
        "sentidos": (0, -1, 1, 0),
        "painel": "vidro",
        "prof_marco_cm": 10.0,
        "moldura_cm": 6.0,
        "sobreposicao_cm": 6.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.50,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((2.00, 1.20), (2.40, 1.20), (3.20, 1.60)),
    },
    "correr_4f_veneziana_2vias": {
        "nome": u"AutoBIM_JANELA - Correr - 4 Folhas Madeira com Veneziana - 2 Vias",
        "rotulo": u"Correr - 4 Folhas Madeira Veneziana (2 Vias)",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 4,
        "vias": 2,
        "trilhos": (0, 1, 1, 0),
        "moveis": (False, True, True, False),
        "sentidos": (0, -1, 1, 0),
        "painel": "veneziana",
        "prof_marco_cm": 10.0,
        "moldura_cm": 8.0,
        "sobreposicao_cm": 8.0,
        "coef_ilum": 0.00,
        "coef_vent": 0.50,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.60, 1.05), (2.00, 1.05), (2.40, 1.20)),
    },
    "correr_5f": {
        "nome": u"AutoBIM_JANELA - Correr - 5 Folhas",
        "rotulo": u"Correr - 5 Folhas",
        "tipo_abertura": "correr",
        "texto_abertura": u"Correr",
        "n_folhas": 5,
        "vias": 2,
        "trilhos": (0, 1, 0, 1, 0),
        "moveis": (False, True, False, True, False),
        "sentidos": (0, -1, 0, 1, 0),
        "painel": "vidro",
        "prof_marco_cm": 10.0,
        "moldura_cm": 6.0,
        "sobreposicao_cm": 6.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.40,
        "puxador": "concha_lat",
        "bandeira": None,
        "pingadeira_padrao": True,
        "catalogo_padrao": ((2.50, 0.50), (2.80, 0.50), (3.00, 1.20)),
    },
    # --- Maxim-ar (5) ---
    "maxim_ar": {
        "nome": u"AutoBIM_JANELA - Maxim-ar - 1 Folha",
        "rotulo": u"Maxim-ar - 1 Folha",
        "tipo_abertura": "maxim_ar",
        "texto_abertura": u"Maxim-ar",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (True,),
        "sentidos": (0,),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_inf",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.60, 0.60), (0.80, 0.80), (0.80, 1.60)),
    },
    "maxim_ar_2f": {
        "nome": u"AutoBIM_JANELA - Maxim-ar - 2 Folhas",
        "rotulo": u"Maxim-ar - 2 Folhas",
        "tipo_abertura": "maxim_ar",
        "texto_abertura": u"Maxim-ar",
        "n_folhas": 2,
        "vias": 1,
        "trilhos": (0, 0),
        "moveis": (True, True),
        "sentidos": (0, 0),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_inf",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.20, 0.80), (1.60, 1.20), (1.60, 1.60)),
    },
    "maxim_ar_3f": {
        "nome": u"AutoBIM_JANELA - Maxim-ar - 3 Folhas",
        "rotulo": u"Maxim-ar - 3 Folhas",
        "tipo_abertura": "maxim_ar",
        "texto_abertura": u"Maxim-ar",
        "n_folhas": 3,
        "vias": 1,
        "trilhos": (0, 0, 0),
        "moveis": (True, True, True),
        "sentidos": (0, 0, 0),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_inf",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.80, 0.80), (2.40, 1.20), (2.40, 1.60)),
    },
    "maxim_ar_4f": {
        "nome": u"AutoBIM_JANELA - Maxim-ar - 4 Folhas",
        "rotulo": u"Maxim-ar - 4 Folhas",
        "tipo_abertura": "maxim_ar",
        "texto_abertura": u"Maxim-ar",
        "n_folhas": 4,
        "vias": 1,
        "trilhos": (0, 0, 0, 0),
        "moveis": (True, True, True, True),
        "sentidos": (0, 0, 0, 0),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_inf",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((2.40, 0.80), (3.20, 1.10), (3.20, 1.60)),
    },
    "maxim_ar_band_inf_1f": {
        "nome": u"AutoBIM_JANELA - Maxim-ar - Bandeira Inferior - 1 Folha",
        "rotulo": u"Maxim-ar - Bandeira Inferior - 1 Folha",
        "tipo_abertura": "maxim_ar",
        "texto_abertura": u"Maxim-ar",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (True,),
        "sentidos": (0,),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.65,
        "puxador": "alavanca_inf",
        "bandeira": "inferior",
        "bandeira_alt_cm": 40.0,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.80, 1.40), (0.80, 1.60), (1.00, 1.60)),
    },
    # --- Giro (4) ---
    "giro_2f": {
        "nome": u"AutoBIM_JANELA - Giro - 2 Folhas",
        "rotulo": u"Giro - 2 Folhas",
        "tipo_abertura": "giro",
        "texto_abertura": u"Abrir",
        "n_folhas": 2,
        "vias": 1,
        "trilhos": (0, 0),
        "moveis": (True, True),
        "sentidos": (1, -1),
        "painel": "veneziana",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.00,
        "coef_vent": 0.90,
        "puxador": "alavanca_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.20, 1.20), (1.60, 1.60)),
    },
    "giro_band_sup_2f_veneziana": {
        "nome": u"AutoBIM_JANELA - Giro - Bandeira Superior - 2 Folhas com Veneziana",
        "rotulo": u"Giro - Bandeira Superior - 2 Folhas Veneziana",
        "tipo_abertura": "giro",
        "texto_abertura": u"Abrir",
        "n_folhas": 2,
        "vias": 1,
        "trilhos": (0, 0),
        "moveis": (True, True),
        "sentidos": (1, -1),
        "painel": "veneziana",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.25,
        "coef_vent": 0.70,
        "puxador": "alavanca_lat",
        "bandeira": "superior",
        "bandeira_alt_cm": 40.0,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.20, 1.60), (1.60, 1.60)),
    },
    "giro_band_sup_3f": {
        "nome": u"AutoBIM_JANELA - Giro - Bandeira Superior - 3 Folhas",
        "rotulo": u"Giro - Bandeira Superior - 3 Folhas",
        "tipo_abertura": "giro",
        "texto_abertura": u"Abrir",
        "n_folhas": 3,
        "vias": 1,
        "trilhos": (0, 0, 0),
        "moveis": (True, True, True),
        "sentidos": (1, 1, -1),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.70,
        "puxador": "alavanca_lat",
        "bandeira": "superior",
        "bandeira_alt_cm": 40.0,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((1.80, 1.50), (2.40, 1.50)),
    },
    "giro_band_sup_4f_veneziana": {
        "nome": u"AutoBIM_JANELA - Giro - Bandeira Superior - 4 Folhas com Veneziana",
        "rotulo": u"Giro - Bandeira Superior - 4 Folhas Veneziana",
        "tipo_abertura": "giro",
        "texto_abertura": u"Abrir",
        "n_folhas": 4,
        "vias": 1,
        "trilhos": (0, 0, 0, 0),
        "moveis": (True, True, True, True),
        "sentidos": (1, -1, 1, -1),
        "painel": "veneziana",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.25,
        "coef_vent": 0.70,
        "puxador": "alavanca_lat",
        "bandeira": "superior",
        "bandeira_alt_cm": 40.0,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((2.40, 1.60), (3.20, 1.60)),
    },
    # --- Outras Tipologias (5) ---
    "fixa": {
        "nome": u"AutoBIM_JANELA - Fixa - 1 Folha",
        "rotulo": u"Fixa - 1 Folha",
        "tipo_abertura": "fixa",
        "texto_abertura": u"Fixo",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (False,),
        "sentidos": (0,),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.00,
        "puxador": "nenhum",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.80, 1.60), (1.20, 1.20), (1.50, 1.20)),
    },
    "guilhotina_2f": {
        "nome": u"AutoBIM_JANELA - Guilhotina - 2 Folhas",
        "rotulo": u"Guilhotina - 2 Folhas",
        "tipo_abertura": "guilhotina",
        "texto_abertura": u"Guilhotina",
        "n_folhas": 2,
        "vias": 2,
        "trilhos": (0, 1),
        "moveis": (False, True),
        "sentidos": (0, 1),
        "painel": "vidro",
        "prof_marco_cm": 10.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 6.5,
        "coef_ilum": 0.90,
        "coef_vent": 0.50,
        "puxador": "embutido_inf",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.80, 1.40), (0.80, 1.60), (1.00, 1.60)),
    },
    "pivotante_1f": {
        "nome": u"AutoBIM_JANELA - Pivotante - 1 Folha",
        "rotulo": u"Pivotante - 1 Folha",
        "tipo_abertura": "pivotante",
        "texto_abertura": u"Pivotante",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (True,),
        "sentidos": (0,),
        "painel": "vidro",
        "prof_marco_cm": 6.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.80, 1.60), (1.00, 1.60), (1.20, 1.60)),
    },
    "oscilobatente_1f": {
        "nome": u"AutoBIM_JANELA - Oscilobatente - 1 Folha",
        "rotulo": u"Oscilobatente - 1 Folha",
        "tipo_abertura": "oscilobatente",
        "texto_abertura": u"Oscilobatente",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (True,),
        "sentidos": (1,),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.85,
        "puxador": "alavanca_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.80, 1.20), (0.80, 1.60), (1.00, 1.60)),
    },
    "basculante": {
        "nome": u"AutoBIM_JANELA - Basculante - 1 Folha",
        "rotulo": u"Basculante - 1 Folha",
        "tipo_abertura": "basculante",
        "texto_abertura": u"Basculante",
        "n_folhas": 1,
        "vias": 1,
        "trilhos": (0,),
        "moveis": (True,),
        "sentidos": (0,),
        "painel": "vidro",
        "prof_marco_cm": 5.0,
        "moldura_cm": 6.5,
        "sobreposicao_cm": 0.0,
        "coef_ilum": 0.90,
        "coef_vent": 0.80,
        "puxador": "alavanca_lat",
        "bandeira": None,
        "pingadeira_padrao": False,
        "catalogo_padrao": ((0.60, 0.60), (0.80, 0.60), (0.80, 0.80)),
    },
}

NOMES_FAMILIA_JANELA = dict([(k, ESPEC_JANELAS[k]["nome"]) for k in ORDEM_MODELOS_JANELA])


def _obter_espec_janela(modelo):
    return ESPEC_JANELAS.get(modelo) or ESPEC_JANELAS["correr_2f"]


def _fator_deslocamento_folha_lote2(modelo, tipo_ab, idx_f, f_esp, espec):
    """Retorna o multiplicador inteiro (-1, 0, +1, +2) do deslocamento Desl_Abertura para cada folha do Lote 2."""
    if f_esp.get("eh_bandeira") or not f_esp.get("movel"):
        return 0
    idx = int(idx_f)
    if tipo_ab == "guilhotina":
        return 1 if idx == 1 else 0
    if tipo_ab != "correr":
        return 0
    n_f = int(espec.get("n_folhas", 2))
    vias = int(espec.get("vias", 2))
    if n_f == 2:
        return 1 if idx == 0 else 0
    if n_f == 3 and vias == 3:
        if idx == 0:
            return 2
        if idx == 1:
            return 1
        return 0
    if n_f == 3 and vias == 2:
        if idx == 0:
            return 1
        if idx == 2:
            return -1
        return 0
    if n_f == 4:
        if idx == 1:
            return -1
        if idx == 2:
            return 1
        return 0
    if n_f == 5:
        if idx == 1:
            return -1
        if idx == 3:
            return 1
        return 0
    return 0


def _nome_tipo_esquadria(w_m, h_m):
    return u"{:02d}x{:02d} cm".format(int(round(w_m * 100.0)), int(round(h_m * 100.0)))


def _slug_tipo_esquadria(w_m, h_m):
    return u"{:02d}x{:02d}cm".format(int(round(w_m * 100.0)), int(round(h_m * 100.0)))


def _nome_familia_esquadria(categoria, modelo):
    if categoria == "porta":
        return NOMES_FAMILIA_PORTA.get(modelo, u"AutoBIM_PORTA - " + unicode(modelo))
    return NOMES_FAMILIA_JANELA.get(modelo, u"AutoBIM_JANELA - " + unicode(modelo))


def _poligono_chanfrado_xz(cx, cz, w, h, chanfro):
    """Retorna lista de 8 pontos (x, z) de um retangulo centrado em (cx, cz) com cantos chanfrados."""
    hw = float(w) * 0.5
    hh = float(h) * 0.5
    c = min(float(chanfro), hw * 0.45, hh * 0.45)
    x0, x1 = cx - hw, cx + hw
    z0, z1 = cz - hh, cz + hh
    return [
        (x0 + c, z0),
        (x1 - c, z0),
        (x1, z0 + c),
        (x1, z1 - c),
        (x1 - c, z1),
        (x0 + c, z1),
        (x0, z1 - c),
        (x0, z0 + c),
    ]


def _calcular_metricas_porta_giro(
    w_livre_m,
    h_livre_m,
    folha_cm=3.5,
    batente_cm=3.0,
    rebaixo_cm=1.0,
    folga_inst_cm=0.20,
    folga_inf_cm=0.70,
    guarn_larg_cm=4.0,
    guarn_esp_cm=1.0,
    prof_batente_cm=15.0,
    modelo="lisa",
    recuo_pivo_cm=15.0,
    grid_cols=2,
    grid_rows=5,
    balcao_mold_cm=10.0,
    balcao_trav_cm=4.0,
):
    """Calcula todas as dimensoes em pes (FT) separando Vao Livre, Vao Bruto e Folha."""
    w_livre_ft = float(w_livre_m) * FT
    h_livre_ft = float(h_livre_m) * FT
    bw_ft = max(2.0, float(batente_cm)) * CM
    bd_ft = max(6.0, float(prof_batente_cm)) * CM
    ft_ft = max(2.5, float(folha_cm)) * CM

    eh_correr_1f = (modelo == "correr")
    eh_correr_2f = (modelo == "correr_2f")
    eh_balcao_giro = (modelo == "balcao_giro_2f")
    eh_balcao_correr = (modelo == "balcao_correr_2f")
    eh_balcao = (eh_balcao_giro or eh_balcao_correr)
    eh_camarao_2f = (modelo == "camarao_2f")
    eh_camarao_4f = (modelo == "camarao_4f")
    eh_camarao = (eh_camarao_2f or eh_camarao_4f)
    eh_pivot = (modelo == "pivotante")
    sem_rebaixo_fixo = (eh_correr_1f or eh_correr_2f or eh_balcao_correr or eh_camarao or eh_pivot)

    reb_x = 0.0 if sem_rebaixo_fixo else min(float(rebaixo_cm) * CM, bw_ft * 0.45)
    folga_inst = max(0.0, float(folga_inst_cm)) * CM
    folga_inf = max(0.0, float(folga_inf_cm)) * CM
    gw_ft = max(2.0, float(guarn_larg_cm)) * CM
    ge_ft = max(0.5, float(guarn_esp_cm)) * CM

    w_bruto_ft = w_livre_ft + 2.0 * bw_ft
    h_bruto_ft = h_livre_ft + bw_ft
    rebaixo_prof_ft = ft_ft + folga_inst

    n_cols = max(1, int(grid_cols)) if eh_balcao else 1
    n_rows = max(1, int(grid_rows)) if eh_balcao else 1
    if eh_balcao:
        mold_folha_ft = min(max(4.0, float(balcao_mold_cm)) * CM, w_livre_ft * 0.20)
    elif eh_correr_2f:
        mold_folha_ft = min(7.0 * CM, w_livre_ft * 0.20)
    else:
        mold_folha_ft = min(max(4.0, float(balcao_mold_cm)) * CM, w_livre_ft * 0.28)
    trav_grid_ft = min(max(1.5, float(balcao_trav_cm)) * CM, w_livre_ft * 0.15)

    transpasse_ft = mold_folha_ft if (eh_correr_2f or eh_balcao_correr) else 0.0
    fresta_ft = 0.20 * CM if (eh_camarao or eh_balcao_giro) else 0.0
    n_folhas = 4 if eh_camarao_4f else (2 if (eh_camarao_2f or eh_correr_2f or eh_balcao) else 1)

    if eh_correr_1f:
        folha_w_ft = min(w_livre_ft + 5.0 * CM, w_bruto_ft - 1.0 * CM)
        folha_h_ft = h_livre_ft + min(2.0 * CM, max(0.0, bw_ft - folga_inf - 0.3 * CM))
    elif eh_correr_2f or eh_balcao_correr:
        folha_w_ft = 0.5 * (w_livre_ft + transpasse_ft)
        folha_h_ft = h_livre_ft - folga_inf - folga_inst
    elif eh_balcao_giro:
        folha_w_ft = 0.5 * (w_livre_ft + 2.0 * reb_x - 2.0 * folga_inst - fresta_ft)
        folha_h_ft = h_livre_ft + reb_x - folga_inf - folga_inst
    elif eh_camarao_2f:
        folha_w_ft = (w_livre_ft - 2.0 * folga_inst - fresta_ft) * 0.5
        folha_h_ft = h_livre_ft - folga_inf - folga_inst
    elif eh_camarao_4f:
        folha_w_ft = (w_livre_ft - 2.0 * folga_inst - 3.0 * fresta_ft) * 0.25
        folha_h_ft = h_livre_ft - folga_inf - folga_inst
    elif eh_pivot:
        folha_w_ft = w_livre_ft - 2.0 * folga_inst
        folha_h_ft = h_livre_ft - folga_inf - folga_inst
    else:
        folha_w_ft = w_livre_ft + 2.0 * reb_x - 2.0 * folga_inst
        folha_h_ft = h_livre_ft + reb_x - folga_inf - folga_inst

    recuo_pivo_ft = min(max(6.0 * CM, float(recuo_pivo_cm) * CM), folha_w_ft * 0.35) if eh_pivot else 0.0

    # Vaos de instalacao das guarnicoes ancorados no Vao Bruto para manter recobrimento sobre a parede
    if sem_rebaixo_fixo:
        guarn_ext_w_ft = w_bruto_ft - 2.0 * (1.75 * CM)
        guarn_ext_h_ft = h_bruto_ft - 1.75 * CM
        guarn_int_w_ft = guarn_ext_w_ft
        guarn_int_h_ft = guarn_ext_h_ft
    else:
        guarn_ext_w_ft = w_bruto_ft - 2.0 * (2.25 * CM)
        guarn_ext_h_ft = h_bruto_ft - 2.25 * CM
        guarn_int_w_ft = w_bruto_ft - 2.0 * (1.25 * CM)
        guarn_int_h_ft = h_bruto_ft - 1.25 * CM

    return {
        "w_livre_ft": w_livre_ft,
        "h_livre_ft": h_livre_ft,
        "w_bruto_ft": w_bruto_ft,
        "h_bruto_ft": h_bruto_ft,
        "bw_ft": bw_ft,
        "bd_ft": bd_ft,
        "ft_ft": ft_ft,
        "reb_x": reb_x,
        "rebaixo_prof_ft": rebaixo_prof_ft,
        "folga_inst": folga_inst,
        "folga_inf": folga_inf,
        "folha_w_ft": folha_w_ft,
        "folha_h_ft": folha_h_ft,
        "n_folhas": n_folhas,
        "transpasse_ft": transpasse_ft,
        "fresta_ft": fresta_ft,
        "recuo_pivo_ft": recuo_pivo_ft,
        "grid_cols": n_cols,
        "grid_rows": n_rows,
        "mold_folha_ft": mold_folha_ft,
        "trav_grid_ft": trav_grid_ft,
        "gw_ft": gw_ft,
        "ge_ft": ge_ft,
        "guarn_ext_w_ft": guarn_ext_w_ft,
        "guarn_ext_h_ft": guarn_ext_h_ft,
        "guarn_int_w_ft": guarn_int_w_ft,
        "guarn_int_h_ft": guarn_int_h_ft,
    }


def _poligonos_marco_rebaixo_xy(w_bruto_ft, bw_ft, bd_ft, rebaixo_prof_ft, reb_x, com_rebaixo=True):
    """Retorna (pts_esq, pts_dir, y_reb) no plano XY dentro de [-w_bruto_ft/2, +w_bruto_ft/2]."""
    by0 = -bd_ft * 0.5
    by1 = bd_ft * 0.5
    xL0 = -w_bruto_ft * 0.5
    xR1 = w_bruto_ft * 0.5

    if not com_rebaixo or reb_x <= 1e-6:
        pts_esq = [(xL0, by0), (xL0 + bw_ft, by0), (xL0 + bw_ft, by1), (xL0, by1)]
        pts_dir = [(xR1 - bw_ft, by0), (xR1, by0), (xR1, by1), (xR1 - bw_ft, by1)]
        return pts_esq, pts_dir, by1

    y_reb = max(by0 + 1.5 * CM, by1 - rebaixo_prof_ft)
    xL_stop = xL0 + bw_ft
    xL_reb = xL_stop - reb_x
    xR_stop = xR1 - bw_ft
    xR_reb = xR_stop + reb_x

    pts_esq = [
        (xL0, by0),
        (xL_stop, by0),
        (xL_stop, y_reb),
        (xL_reb, y_reb),
        (xL_reb, by1),
        (xL0, by1),
    ]
    pts_dir = [
        (xR_stop, by0),
        (xR1, by0),
        (xR1, by1),
        (xR_reb, by1),
        (xR_reb, y_reb),
        (xR_stop, y_reb),
    ]
    return pts_esq, pts_dir, y_reb


def _planejar_guarnicao_local(vao_w_ft, vao_h_ft, gw_ft=4.0 * CM, ge_ft=1.0 * CM):
    """Calcula os 3 elementos retangulares da guarnicao no plano XY/XZ local."""
    hw = float(vao_w_ft) * 0.5
    vh = float(vao_h_ft)
    gw = max(1.0 * CM, float(gw_ft))
    ge = max(0.3 * CM, float(ge_ft))

    montantes = [
        (-hw - gw, -hw, 0.0, ge, 0.0, vh + gw),
        (hw, hw + gw, 0.0, ge, 0.0, vh + gw),
    ]
    travessa = [
        (-hw, hw, 0.0, ge, vh, vh + gw),
    ]
    return {"montantes": montantes, "travessa": travessa}


def _planejar_guarnicao_chanfro_45(vao_w_ft, vao_h_ft, gw_ft=4.0 * CM, ge_ft=1.0 * CM):
    """Calcula 3 poligonos trapezoidais no plano XZ com encaixe em meia-esquadria de 45 graus
    nos dois cantos superiores (montante esquerdo, montante direito e travessa superior).
    """
    hw = float(vao_w_ft) * 0.5
    vh = float(vao_h_ft)
    gw = max(1.0 * CM, float(gw_ft))
    ge = max(0.3 * CM, float(ge_ft))

    mont_esq = [
        (-hw - gw, 0.0),
        (-hw, 0.0),
        (-hw, vh),
        (-hw - gw, vh + gw),
    ]
    mont_dir = [
        (hw, 0.0),
        (hw + gw, 0.0),
        (hw + gw, vh + gw),
        (hw, vh),
    ]
    travessa = [
        (-hw, vh),
        (hw, vh),
        (hw + gw, vh + gw),
        (-hw - gw, vh + gw),
    ]
    return [
        {"peca": "vert", "pts_xz": mont_esq, "esp_y": ge, "rect_xy": (-hw - gw, 0.0, -hw, ge)},
        {"peca": "vert", "pts_xz": mont_dir, "esp_y": ge, "rect_xy": (hw, 0.0, hw + gw, ge)},
        {"peca": "topo", "pts_xz": travessa, "esp_y": ge, "rect_xy": None},
    ]


def _planejar_moldura_visor_45(vx0, vx1, vz0, vz1, mw_ft, proj_ft, fy0, fy1):
    """Gera anel escalonado de moldura suave em meia-esquadria 45 graus nos dois lados do visor."""
    mw = max(0.8 * CM, float(mw_ft))
    proj = max(0.08 * CM, float(proj_ft))
    mw_in = mw * 0.45
    proj_in = proj * 0.55

    anel_ext = [
        [(vx0 - mw, vz0 - mw), (vx0, vz0), (vx0, vz1), (vx0 - mw, vz1 + mw)],
        [(vx1, vz0), (vx1 + mw, vz0 - mw), (vx1 + mw, vz1 + mw), (vx1, vz1)],
        [(vx0 - mw, vz0 - mw), (vx1 + mw, vz0 - mw), (vx1, vz0), (vx0, vz0)],
        [(vx0, vz1), (vx1, vz1), (vx1 + mw, vz1 + mw), (vx0 - mw, vz1 + mw)],
    ]
    anel_int = [
        [(vx0 - mw_in, vz0 - mw_in), (vx0, vz0), (vx0, vz1), (vx0 - mw_in, vz1 + mw_in)],
        [(vx1, vz0), (vx1 + mw_in, vz0 - mw_in), (vx1 + mw_in, vz1 + mw_in), (vx1, vz1)],
        [(vx0 - mw_in, vz0 - mw_in), (vx1 + mw_in, vz0 - mw_in), (vx1, vz0), (vx0, vz0)],
        [(vx0, vz1), (vx1, vz1), (vx1 + mw_in, vz1 + mw_in), (vx0 - mw_in, vz1 + mw_in)],
    ]

    pecas = []
    for lado_sinal in (1.0, -1.0):
        yf = fy1 if lado_sinal > 0 else fy0
        y_base0, y_base1 = (yf, yf + proj * 0.6) if lado_sinal > 0 else (yf - proj * 0.6, yf)
        y_deg0, y_deg1 = (y_base1, y_base1 + proj_in) if lado_sinal > 0 else (y_base0 - proj_in, y_base0)
        for poly in anel_ext:
            pecas.append({"pts_xz": poly, "y0": y_base0, "y1": y_base1})
        for poly in anel_int:
            pecas.append({"pts_xz": poly, "y0": y_deg0, "y1": y_deg1})
    return pecas


def _planejar_ferragens_porta(x_borda, fy0, fy1, z_eixo, formato="quadrada"):
    """Gera o conjunto completo de fechadura e macaneta (SEM dobradicas):
    - Distancia de broca: 5,50 cm da borda
    - Entre-eixos macaneta -> cilindro: 7,00 cm
    - Suporta formato 'quadrada' (roseta 5,2x5,2 cm chanfrada) e 'redonda' (roseta D=5,2 cm)
    - Inclui testa metalica da maquina (largura 1,40 cm) e lingueta na borda da folha.
    """
    pecas = []
    hz = float(z_eixo)
    kz = hz - 7.0 * CM
    hx = float(x_borda) - 5.5 * CM

    ros_t = 0.6 * CM
    neck_l = 2.8 * CM
    lev_l = 12.2 * CM
    lev_h = 1.7 * CM
    lev_d = 0.9 * CM

    for sinal in (1.0, -1.0):
        y_face = fy1 if sinal > 0 else fy0
        ry0 = y_face if sinal > 0 else (y_face - ros_t)
        ry1 = (y_face + ros_t) if sinal > 0 else y_face
        ny0 = ry1 if sinal > 0 else (ry0 - neck_l)
        ny1 = (ry1 + neck_l) if sinal > 0 else ry0
        ly0 = (ny1 - lev_d) if sinal > 0 else ny0
        ly1 = ny1 if sinal > 0 else (ny0 + lev_d)

        if formato == "redonda":
            pecas.append({"tipo": "cilindro_y", "cx": hx, "cz": hz, "r": 2.6 * CM, "y0": ry0, "y1": ry1})
            pecas.append({"tipo": "cilindro_y", "cx": hx, "cz": hz, "r": 0.85 * CM, "y0": ny0, "y1": ny1})
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx - lev_l * 0.5 + 0.8 * CM, hz, lev_l, 1.5 * CM, 0.45 * CM),
                "y0": ly0,
                "y1": ly1,
            })
            pecas.append({"tipo": "cilindro_y", "cx": hx, "cz": kz, "r": 2.6 * CM, "y0": ry0, "y1": ry1})
        else:
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx, hz, 5.2 * CM, 5.2 * CM, 0.35 * CM),
                "y0": ry0,
                "y1": ry1,
            })
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx, hz, 1.65 * CM, 1.65 * CM, 0.35 * CM),
                "y0": ny0,
                "y1": ny1,
            })
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx - lev_l * 0.5 + 0.8 * CM, hz, lev_l, lev_h, 0.18 * CM),
                "y0": ly0,
                "y1": ly1,
            })
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx, kz, 5.2 * CM, 5.2 * CM, 0.35 * CM),
                "y0": ry0,
                "y1": ry1,
            })

        cy0 = ry1 if sinal > 0 else (ry0 - 0.22 * CM)
        cy1 = (ry1 + 0.22 * CM) if sinal > 0 else ry0
        pecas.append({
            "tipo": "poly",
            "pts_xz": _poligono_chanfrado_xz(hx, kz, 1.5 * CM, 2.6 * CM, 0.55 * CM),
            "y0": cy0,
            "y1": cy1,
        })
        sy0 = cy1 if sinal > 0 else (cy0 - 0.08 * CM)
        sy1 = (cy1 + 0.08 * CM) if sinal > 0 else cy0
        pecas.append({
            "tipo": "box",
            "box": (hx - 0.12 * CM, hx + 0.12 * CM, sy0, sy1, kz - 0.55 * CM, kz + 0.55 * CM),
        })

    ym = 0.5 * (fy0 + fy1)
    pecas.append({
        "tipo": "box",
        "box": (x_borda - 0.20 * CM, x_borda + 0.02 * CM, ym - 0.70 * CM, ym + 0.70 * CM, kz - 3.5 * CM, hz + 5.0 * CM),
    })
    pecas.append({
        "tipo": "box",
        "box": (x_borda + 0.02 * CM, x_borda + 0.85 * CM, ym - 0.45 * CM, ym + 0.45 * CM, hz - 1.1 * CM, hz + 1.1 * CM),
    })

    return pecas


def _planejar_puxador_barra_pivotante(
    x_borda,
    fy0,
    fy1,
    z_eixo,
    comp_barra_ft=100.0 * CM,
    formato="quadrada",
):
    """Gera puxador barra vertical deslocado para o interior da folha + fechadura rolete na borda."""
    pecas = []
    x_chave = float(x_borda) - 4.0 * CM
    x_barra = float(x_borda) - 11.5 * CM
    comp = max(40.0 * CM, float(comp_barra_ft))
    z_m = float(z_eixo)
    z_b0 = z_m - comp * 0.5
    z_b1 = z_m + comp * 0.5
    kz = z_m - 10.0 * CM

    sup_proj = 3.2 * CM
    bar_w = 3.5 * CM if formato == "quadrada" else 3.0 * CM
    bar_d = 1.5 * CM if formato == "quadrada" else 2.2 * CM
    bar_ch = 0.20 * CM if formato == "quadrada" else 1.10 * CM
    sup_off = min(10.0 * CM, comp * 0.22)
    ros_t = 0.5 * CM

    for sinal in (1.0, -1.0):
        y_face = fy1 if sinal > 0 else fy0
        sy0 = y_face if sinal > 0 else (y_face - sup_proj)
        sy1 = (y_face + sup_proj) if sinal > 0 else y_face
        by0_p = sy1 if sinal > 0 else (sy0 - bar_d)
        by1_p = (sy1 + bar_d) if sinal > 0 else sy0

        for z_sup in (z_b0 + sup_off, z_b1 - sup_off):
            if formato == "redonda":
                pecas.append({"tipo": "cilindro_y", "cx": x_barra, "cz": z_sup, "r": 1.1 * CM, "y0": sy0, "y1": sy1})
            else:
                pecas.append({
                    "tipo": "poly",
                    "pts_xz": _poligono_chanfrado_xz(x_barra, z_sup, 2.2 * CM, 2.2 * CM, 0.25 * CM),
                    "y0": sy0,
                    "y1": sy1,
                })

        pecas.append({
            "tipo": "poly",
            "pts_xz": _poligono_chanfrado_xz(x_barra, z_m, bar_w, comp, bar_ch),
            "y0": by0_p,
            "y1": by1_p,
        })

        ry0 = y_face if sinal > 0 else (y_face - ros_t)
        ry1 = (y_face + ros_t) if sinal > 0 else y_face
        if formato == "redonda":
            pecas.append({"tipo": "cilindro_y", "cx": x_chave, "cz": kz, "r": 1.6 * CM, "y0": ry0, "y1": ry1})
        else:
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(x_chave, kz, 3.2 * CM, 3.2 * CM, 0.25 * CM),
                "y0": ry0,
                "y1": ry1,
            })

        cy0 = ry1 if sinal > 0 else (ry0 - 0.22 * CM)
        cy1 = (ry1 + 0.22 * CM) if sinal > 0 else ry0
        pecas.append({
            "tipo": "poly",
            "pts_xz": _poligono_chanfrado_xz(x_chave, kz, 1.4 * CM, 2.4 * CM, 0.50 * CM),
            "y0": cy0,
            "y1": cy1,
        })
        ky0 = cy1 if sinal > 0 else (cy0 - 0.08 * CM)
        ky1 = (cy1 + 0.08 * CM) if sinal > 0 else cy0
        pecas.append({
            "tipo": "box",
            "box": (x_chave - 0.12 * CM, x_chave + 0.12 * CM, ky0, ky1, kz - 0.50 * CM, kz + 0.50 * CM),
        })

    ym = 0.5 * (fy0 + fy1)
    pecas.append({
        "tipo": "box",
        "box": (x_borda - 0.20 * CM, x_borda + 0.02 * CM, ym - 0.70 * CM, ym + 0.70 * CM, kz - 4.0 * CM, kz + 8.0 * CM),
    })
    pecas.append({
        "tipo": "box",
        "box": (x_borda + 0.02 * CM, x_borda + 0.55 * CM, ym - 0.45 * CM, ym + 0.45 * CM, kz + 3.5 * CM, kz + 5.5 * CM),
    })
    return pecas


def _planejar_fechadura_concha_correr(x_borda, fy0, fy1, z_eixo, formato="quadrada"):
    """Gera conjunto de fechadura bico de papagaio + puxador concha 22x5,5 cm em ambas as faces."""
    pecas = []
    hx = float(x_borda) - 4.0 * CM
    hz = float(z_eixo)
    kz = hz - 6.5 * CM
    esp_t = 0.25 * CM
    ch_ext = 2.4 * CM if formato == "redonda" else 0.25 * CM
    ch_int = 1.1 * CM if formato == "redonda" else 0.18 * CM

    for sinal in (1.0, -1.0):
        y_face = fy1 if sinal > 0 else fy0
        ry0 = y_face if sinal > 0 else (y_face - esp_t)
        ry1 = (y_face + esp_t) if sinal > 0 else y_face
        pecas.append({
            "tipo": "poly",
            "pts_xz": _poligono_chanfrado_xz(hx, hz, 5.5 * CM, 22.0 * CM, ch_ext),
            "y0": ry0,
            "y1": ry1,
        })
        gy0 = ry1 if sinal > 0 else (ry0 - 0.15 * CM)
        gy1 = (ry1 + 0.15 * CM) if sinal > 0 else ry0
        pecas.append({
            "tipo": "poly",
            "pts_xz": _poligono_chanfrado_xz(hx, hz + 2.5 * CM, 2.6 * CM, 12.5 * CM, ch_int),
            "y0": gy0,
            "y1": gy1,
        })
        if formato == "redonda":
            pecas.append({"tipo": "cilindro_y", "cx": hx, "cz": kz, "r": 0.9 * CM, "y0": gy0, "y1": gy1})
        else:
            pecas.append({
                "tipo": "poly",
                "pts_xz": _poligono_chanfrado_xz(hx, kz, 1.8 * CM, 1.8 * CM, 0.20 * CM),
                "y0": gy0,
                "y1": gy1,
            })
        ky0 = gy1 if sinal > 0 else (gy0 - 0.08 * CM)
        ky1 = (gy1 + 0.08 * CM) if sinal > 0 else gy0
        pecas.append({
            "tipo": "box",
            "box": (hx - 0.11 * CM, hx + 0.11 * CM, ky0, ky1, kz - 0.45 * CM, kz + 0.45 * CM),
        })

    ym = 0.5 * (fy0 + fy1)
    pecas.append({
        "tipo": "box",
        "box": (x_borda - 0.20 * CM, x_borda + 0.02 * CM, ym - 0.80 * CM, ym + 0.80 * CM, hz - 11.0 * CM, hz + 11.0 * CM),
    })
    pecas.append({
        "tipo": "box",
        "box": (x_borda + 0.02 * CM, x_borda + 0.65 * CM, ym - 0.40 * CM, ym + 0.40 * CM, hz - 1.5 * CM, hz + 1.5 * CM),
    })
    return pecas


def _retangulo_segmento_2d(ax, ay, bx, by, esp):
    """Retorna poligono de 4 vertices (x, y) centrado no segmento A->B com espessura esp."""
    dx = float(bx) - float(ax)
    dy = float(by) - float(ay)
    comp = math.hypot(dx, dy)
    if comp <= 1e-6:
        return [(ax, ay), (ax + esp, ay), (ax + esp, ay + esp), (ax, ay + esp)]
    nx = (-dy / comp) * (float(esp) * 0.5)
    ny = (dx / comp) * (float(esp) * 0.5)
    return [
        (ax - nx, ay - ny),
        (bx - nx, by - ny),
        (bx + nx, by + ny),
        (ax + nx, ay + ny),
    ]


def _par_camarao_polys_2d(x_ancora, direcao_x, w_folha, ft, y_eixo=0.0, ang_graus=45.0):
    """Calcula os 2 poligonos inclinados em V articulados na quina traseira sem cruzamento ou invasao lateral."""
    rad = math.radians(float(ang_graus))
    ca = math.cos(rad)
    sa = math.sin(rad)
    wf = float(w_folha)
    dx = float(direcao_x)
    t = float(ft)
    x0 = float(x_ancora)
    y_back = float(y_eixo) - 0.5 * t
    p1_a = (x0 + dx * (t * sa), y_back)
    p1_b = (x0 + dx * (wf * ca + t * sa), y_back + wf * sa)
    p1_c = (x0 + dx * (wf * ca), y_back + wf * sa + t * ca)
    p1_d = (x0, y_back + t * ca)
    p2_a = p1_b
    p2_b = (x0 + dx * (2.0 * wf * ca + t * sa), y_back)
    p2_c = (x0 + dx * (2.0 * wf * ca + 2.0 * t * sa), y_back + t * ca)
    p2_d = (x0 + dx * (wf * ca + 2.0 * t * sa), y_back + wf * sa + t * ca)
    polys = [
        [p1_a, p1_b, p1_c, p1_d],
        [p2_a, p2_b, p2_c, p2_d],
    ]
    return polys, None


def _planejar_simbologia_2d_porta(
    x_l0,
    x_l1,
    by1,
    ft_ft,
    modelo="lisa",
    z_l0=0.0,
    z_l1=2.10 * FT,
    recuo_pivo_ft=0.0,
    y_pivo=0.0,
    w_livre_ft=None,
    by0=None,
    transpasse_ft=7.0 * CM,
    n_folhas=1,
    fresta_ft=0.20 * CM,
    folha_w_ft=None,
):
    """Calcula geometria 2D de planta (folha aberta com mascara + arcos/trilhos sem sobreposicao)
    e simbologia de elevacao/corte ('V' ABNT, duplo 'V' na pivotante/camarao ou setas de correr).
    """
    lw = max(0.30, float(x_l1 - x_l0))
    w_livre = float(w_livre_ft) if w_livre_ft is not None else lw
    ft = max(0.05, float(ft_ft))
    zm = 0.5 * (float(z_l0) + float(z_l1))
    linhas_planta_tracejadas = []

    if modelo == "correr":
        y0_c = float(by1) + 2.0 * CM
        y_bando_out = y0_c + ft + 3.0 * CM
        folha_rect = (x_l0, y0_c, x_l1, y0_c + ft)
        folhas_polys = [[
            (x_l0, y0_c),
            (x_l1, y0_c),
            (x_l1, y0_c + ft),
            (x_l0, y0_c + ft),
        ]]
        x_tr_fim = x_l0 + 2.0 * lw - 3.0 * CM
        linhas_planta_tracejadas.append(((x_l0, y_bando_out), (x_tr_fim, y_bando_out)))
        linhas_planta_tracejadas.append(((x_tr_fim, y_bando_out), (x_tr_fim, float(by1))))
        y_seta = y_bando_out + 4.0 * CM
        s0 = (x_l0 + lw * 0.22, y_seta)
        s1 = (x_l0 + lw * 0.78, y_seta)
        xm = 0.5 * (x_l0 + x_l1)
        d = 2.0 * CM * math.cos(math.pi * 0.25)
        linhas_elev = [
            ((xm - 6.0 * CM, zm), (xm + 6.0 * CM, zm)),
            ((xm + 6.0 * CM, zm), (xm + 6.0 * CM - d, zm + d)),
            ((xm + 6.0 * CM, zm), (xm + 6.0 * CM - d, zm - d)),
        ]
        return {
            "tipo": "correr",
            "folha_rect": folha_rect,
            "folhas_polys": folhas_polys,
            "linhas_planta_tracejadas": linhas_planta_tracejadas,
            "arco": None,
            "arcos": [],
            "seta": (s0, s1),
            "linhas_elevacao": linhas_elev,
        }

    if modelo in ("correr_2f", "balcao_correr_2f"):
        x_esq = -w_livre * 0.5
        x_dir = w_livre * 0.5
        trans = float(transpasse_ft)
        w_f = float(folha_w_ft) if folha_w_ft is not None else 0.5 * (w_livre + trans)
        y1_c = -2.2 * CM
        y2_c = 2.2 * CM
        x1_1 = 0.5 * trans
        x2_0 = -0.5 * trans
        poly1 = [
            (x_esq, y1_c - ft * 0.5),
            (x1_1, y1_c - ft * 0.5),
            (x1_1, y1_c + ft * 0.5),
            (x_esq, y1_c + ft * 0.5),
        ]
        poly2 = [
            (x2_0, y2_c - ft * 0.5),
            (x_dir, y2_c - ft * 0.5),
            (x_dir, y2_c + ft * 0.5),
            (x2_0, y2_c + ft * 0.5),
        ]
        y_seta2 = y1_c - ft * 0.5 - 1.5 * CM
        s0 = (x_esq + 0.12 * w_livre, y_seta2)
        s1 = (x_esq + 0.35 * w_livre, y_seta2)
        xm_d = x_dir * 0.5
        d = 2.0 * CM * math.cos(math.pi * 0.25)
        linhas_elev = [
            ((xm_d + 6.0 * CM, zm), (xm_d - 6.0 * CM, zm)),
            ((xm_d - 6.0 * CM, zm), (xm_d - 6.0 * CM + d, zm + d)),
            ((xm_d - 6.0 * CM, zm), (xm_d - 6.0 * CM + d, zm - d)),
        ]
        return {
            "tipo": modelo,
            "folha_rect": (x_esq, y1_c - ft * 0.5, x1_1, y1_c + ft * 0.5),
            "folhas_polys": [poly1, poly2],
            "linhas_planta_tracejadas": linhas_planta_tracejadas,
            "arco": None,
            "arcos": [],
            "seta": (s0, s1),
            "linhas_elevacao": linhas_elev,
        }

    if modelo == "balcao_giro_2f":
        w_f = max(0.20, float(folha_w_ft) if folha_w_ft is not None else 0.5 * (w_livre - float(fresta_ft)))
        fresta_h = 0.5 * float(fresta_ft)
        x_e0 = -fresta_h - w_f
        x_d1 = fresta_h + w_f
        y_base = float(by1)
        poly_esq = [
            (x_e0, y_base),
            (x_e0 + ft, y_base),
            (x_e0 + ft, y_base + w_f),
            (x_e0, y_base + w_f),
        ]
        poly_dir = [
            (x_d1 - ft, y_base),
            (x_d1, y_base),
            (x_d1, y_base + w_f),
            (x_d1 - ft, y_base + w_f),
        ]
        razao = min(0.45, ft / w_f)
        th_end = math.acos(razao)
        th_mid = 0.5 * th_end
        arc_esq = (
            (x_e0 + w_f, y_base),
            (x_e0 + ft, y_base + math.sqrt(max(1e-6, w_f * w_f - ft * ft))),
            (x_e0 + w_f * math.cos(th_mid), y_base + w_f * math.sin(th_mid)),
        )
        arc_dir = (
            (x_d1 - w_f, y_base),
            (x_d1 - ft, y_base + math.sqrt(max(1e-6, w_f * w_f - ft * ft))),
            (x_d1 - w_f * math.cos(th_mid), y_base + w_f * math.sin(th_mid)),
        )
        linhas_elev = [
            ((x_e0, float(z_l0)), (0.0, zm)),
            ((x_e0, float(z_l1)), (0.0, zm)),
            ((x_d1, float(z_l0)), (0.0, zm)),
            ((x_d1, float(z_l1)), (0.0, zm)),
        ]
        return {
            "tipo": "balcao_giro_2f",
            "folha_rect": (x_e0, y_base, x_e0 + ft, y_base + w_f),
            "folhas_polys": [poly_esq, poly_dir],
            "linhas_planta_tracejadas": [],
            "arco": arc_esq,
            "arcos": [arc_esq, arc_dir],
            "seta": None,
            "linhas_elevacao": linhas_elev,
        }

    if modelo in ("camarao_2f", "camarao_4f"):
        x_esq = -w_livre * 0.5
        x_dir = w_livre * 0.5
        n_f = 4 if modelo == "camarao_4f" else 2
        wf = float(folha_w_ft) if folha_w_ft is not None else ((w_livre - (n_f - 1) * float(fresta_ft)) / float(n_f))
        folhas_polys = []
        linhas_elev = []
        linhas_elev_solidas = []

        def _seta_cam_elev(xc_s, sinal_s):
            dx_m = 2.5 * CM
            dx_a = 1.3 * CM
            dz_p = 0.8 * CM
            xp = xc_s + sinal_s * dx_m
            xc = xc_s - sinal_s * dx_m
            xa = xc_s + sinal_s * dx_a
            return [
                ((xc, zm), (xp, zm)),
                ((xa, zm + dz_p), (xp, zm)),
                ((xa, zm - dz_p), (xp, zm)),
            ]

        polys_esq, _ = _par_camarao_polys_2d(x_esq, 1.0, wf, ft, y_eixo=0.0, ang_graus=45.0)
        folhas_polys.extend(polys_esq)

        if modelo == "camarao_2f":
            linhas_elev.extend([
                ((x_esq, float(z_l0)), (0.0, zm)),
                ((x_esq, float(z_l1)), (0.0, zm)),
                ((0.0, float(z_l0)), (x_dir, zm)),
                ((0.0, float(z_l1)), (x_dir, zm)),
            ])
            linhas_elev_solidas.extend(_seta_cam_elev(-0.25 * w_livre, -1.0))
            linhas_elev_solidas.extend(_seta_cam_elev(0.25 * w_livre, -1.0))
        else:
            polys_dir, _ = _par_camarao_polys_2d(x_dir, -1.0, wf, ft, y_eixo=0.0, ang_graus=45.0)
            folhas_polys.extend(polys_dir)
            x_j_esq = -0.25 * w_livre
            x_j_dir = 0.25 * w_livre
            linhas_elev.extend([
                ((x_esq, float(z_l0)), (x_j_esq, zm)),
                ((x_esq, float(z_l1)), (x_j_esq, zm)),
                ((x_j_esq, float(z_l0)), (0.0, zm)),
                ((x_j_esq, float(z_l1)), (0.0, zm)),
                ((x_j_dir, float(z_l0)), (0.0, zm)),
                ((x_j_dir, float(z_l1)), (0.0, zm)),
                ((x_dir, float(z_l0)), (x_j_dir, zm)),
                ((x_dir, float(z_l1)), (x_j_dir, zm)),
            ])
            linhas_elev_solidas.extend(_seta_cam_elev(-0.375 * w_livre, -1.0))
            linhas_elev_solidas.extend(_seta_cam_elev(-0.125 * w_livre, -1.0))
            linhas_elev_solidas.extend(_seta_cam_elev(0.125 * w_livre, 1.0))
            linhas_elev_solidas.extend(_seta_cam_elev(0.375 * w_livre, 1.0))

        return {
            "tipo": modelo,
            "folha_rect": (x_esq, 0.0, x_esq + ft, wf),
            "folhas_polys": folhas_polys,
            "linhas_planta_tracejadas": [],
            "arco": None,
            "arcos": [],
            "seta": None,
            "linhas_elevacao": linhas_elev,
            "linhas_elevacao_solidas": linhas_elev_solidas,
        }

    if modelo == "pivotante":
        xp = float(x_l0) + max(4.0 * CM, float(recuo_pivo_ft))
        yp = float(y_pivo)
        r_maior = max(0.20, float(x_l1) - xp)
        r_menor = max(0.05, xp - float(x_l0))
        folha_rect = (xp - ft * 0.5, yp - r_menor, xp + ft * 0.5, yp + r_maior)

        dx_h = ft * 0.5
        # Arco principal (+Y) do nariz da porta ate a borda interna da folha aberta
        th_end1 = math.acos(min(0.45, dx_h / r_maior))
        th_mid1 = 0.5 * th_end1
        arc_maior = (
            (xp + r_maior, yp),
            (xp + dx_h, yp + math.sqrt(max(1e-6, r_maior * r_maior - dx_h * dx_h))),
            (xp + r_maior * math.cos(th_mid1), yp + r_maior * math.sin(th_mid1)),
        )

        # Arco secundario (-Y) do calcanhar da porta ate a borda externa da folha aberta
        th_end2 = math.acos(min(0.65, dx_h / r_menor))
        th_mid2 = math.pi + 0.5 * th_end2
        arc_menor = (
            (xp - r_menor, yp),
            (xp - dx_h, yp - math.sqrt(max(1e-6, r_menor * r_menor - dx_h * dx_h))),
            (xp + r_menor * math.cos(th_mid2), yp + r_menor * math.sin(th_mid2)),
        )

        # Elevacao/Corte: duplo 'V' assimetrico convergindo no eixo do pivo (sem linha vertical central)
        linhas_elev = [
            ((xp, float(z_l0)), (x_l1, zm)),
            ((xp, float(z_l1)), (x_l1, zm)),
            ((xp, float(z_l0)), (x_l0, zm)),
            ((xp, float(z_l1)), (x_l0, zm)),
        ]
        return {
            "tipo": "pivotante",
            "folha_rect": folha_rect,
            "folhas_polys": [],
            "linhas_planta_tracejadas": [],
            "arco": arc_maior,
            "arcos": [arc_maior, arc_menor],
            "seta": None,
            "linhas_elevacao": linhas_elev,
        }

    hx = float(x_l0)
    y_base = float(by1)
    folha_rect = (hx, y_base, hx + ft, y_base + lw)

    razao = min(0.45, ft / lw)
    theta_end = math.acos(razao)
    theta_mid = 0.5 * theta_end

    p_start = (hx + lw, y_base)
    p_end = (hx + ft, y_base + math.sqrt(max(1e-6, lw * lw - ft * ft)))
    p_mid = (hx + lw * math.cos(theta_mid), y_base + lw * math.sin(theta_mid))
    arc_giro = (p_start, p_end, p_mid)

    linhas_elev = [
        ((x_l0, float(z_l0)), (x_l1, zm)),
        ((x_l0, float(z_l1)), (x_l1, zm)),
    ]

    return {
        "tipo": "giro",
        "folha_rect": folha_rect,
        "folhas_polys": [],
        "linhas_planta_tracejadas": [],
        "arco": arc_giro,
        "arcos": [arc_giro],
        "seta": None,
        "linhas_elevacao": linhas_elev,
    }


def _planejar_caixas_porta(
    w_m,
    h_m,
    modelo="lisa",
    folha_cm=3.5,
    batente_cm=3.0,
    prof_batente_cm=15.0,
    guarnicao=True,
    guarn_larg_cm=4.0,
    guarn_esp_cm=1.0,
    formato_macaneta="quadrada",
    alt_macaneta_m=1.10,
    visor_larg_cm=45.0,
    visor_alt_cm=55.0,
    visor_peit_cm=135.0,
    visor_mold_cm=2.0,
    frisos_qtd=5,
    friso_larg_cm=1.0,
    recuo_pivo_cm=15.0,
    puxador_comp_cm=100.0,
    grid_cols=2,
    grid_rows=5,
    balcao_mold_cm=10.0,
    balcao_trav_cm=4.0,
    **kwargs
):
    """Calcula toda a geometria 3D e 2D em pes para porta centrada em X=0, Y=0, Z=[0, H_bruto]."""
    met = _calcular_metricas_porta_giro(
        w_m,
        h_m,
        folha_cm=folha_cm,
        batente_cm=batente_cm,
        rebaixo_cm=1.0,
        folga_inst_cm=0.20,
        folga_inf_cm=0.70,
        guarn_larg_cm=guarn_larg_cm,
        guarn_esp_cm=guarn_esp_cm,
        prof_batente_cm=prof_batente_cm,
        modelo=modelo,
        recuo_pivo_cm=recuo_pivo_cm,
        grid_cols=grid_cols,
        grid_rows=grid_rows,
        balcao_mold_cm=balcao_mold_cm,
        balcao_trav_cm=balcao_trav_cm,
    )
    W_bruto = met["w_bruto_ft"]
    H_bruto = met["h_bruto_ft"]
    bw = met["bw_ft"]
    bd = met["bd_ft"]
    ft = met["ft_ft"]
    reb_x = met["reb_x"]
    folga_inf = met["folga_inf"]
    folga_inst = met["folga_inst"]
    eh_correr_1f = (modelo == "correr")
    eh_correr_2f = (modelo == "correr_2f")
    eh_balcao_giro = (modelo == "balcao_giro_2f")
    eh_balcao_correr = (modelo == "balcao_correr_2f")
    eh_balcao = (eh_balcao_giro or eh_balcao_correr)
    eh_correr_duplo = (eh_correr_2f or eh_balcao_correr)
    eh_camarao = (modelo in ("camarao_2f", "camarao_4f"))
    eh_pivot = (modelo == "pivotante")
    com_rebaixo = not (eh_correr_1f or eh_correr_duplo or eh_camarao or eh_pivot)

    by0, by1 = -bd * 0.5, bd * 0.5
    reb_2f_x = min(0.8 * CM, bw * 0.35) if eh_correr_duplo else 0.0
    if eh_correr_duplo:
        xL_stop = -met["w_livre_ft"] * 0.5
        xR_stop = met["w_livre_ft"] * 0.5
        xL0 = -W_bruto * 0.5
        xR1 = W_bruto * 0.5
        xL_rec = xL_stop - reb_2f_x
        xR_rec = xR_stop + reb_2f_x
        pts_esq = [
            (xL0, by0),
            (xL_rec, by0),
            (xL_rec, 0.0),
            (xL_stop, 0.0),
            (xL_stop, by1),
            (xL0, by1),
        ]
        pts_dir = [
            (xR_stop, by0),
            (xR1, by0),
            (xR1, by1),
            (xR_rec, by1),
            (xR_rec, 0.0),
            (xR_stop, 0.0),
        ]
        y_reb = 0.0
    else:
        pts_esq, pts_dir, y_reb = _poligonos_marco_rebaixo_xy(
            W_bruto, bw, bd, met["rebaixo_prof_ft"], reb_x, com_rebaixo=com_rebaixo
        )
    batente_montantes_xy = [
        {"pts_xy": pts_esq, "z0": 0.0, "z1": H_bruto},
        {"pts_xy": pts_dir, "z0": 0.0, "z1": H_bruto},
    ]

    xL0 = -W_bruto * 0.5
    xR1 = W_bruto * 0.5
    xL_stop = -met["w_livre_ft"] * 0.5
    xR_stop = met["w_livre_ft"] * 0.5
    xL_reb = xL_stop - reb_x
    xR_reb = xR_stop + reb_x

    # Partes parametricas em XZ (base Forra_Meia_Neg..y_reb + aba rebaixo y_reb..Forra_Meia_Pos)
    batente_partes_param = []
    if not com_rebaixo:
        batente_partes_param.append({"peca": "vert", "lado": "esq", "x0": xL0, "x1": xL_stop, "y_mode": "forra_full", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "vert", "lado": "dir", "x0": xR_stop, "x1": xR1, "y_mode": "forra_full", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "topo", "lado": "top", "x0": xL_stop, "x1": xR_stop, "y_mode": "forra_full", "z0": met["h_livre_ft"], "z1": H_bruto})
        batente_travessa = [
            (xL_stop, xR_stop, by0, by1, met["h_livre_ft"], H_bruto, None, None, None, "top"),
        ]
    else:
        batente_partes_param.append({"peca": "vert", "lado": "esq_base", "x0": xL0, "x1": xL_stop, "y_mode": "forra_base", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "vert", "lado": "esq_reb", "x0": xL0, "x1": xL_reb, "y_mode": "forra_reb", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "vert", "lado": "dir_base", "x0": xR_stop, "x1": xR1, "y_mode": "forra_base", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "vert", "lado": "dir_reb", "x0": xR_reb, "x1": xR1, "y_mode": "forra_reb", "z0": 0.0, "z1": H_bruto})
        batente_partes_param.append({"peca": "topo", "lado": "top_base", "x0": xL_stop, "x1": xR_stop, "y_mode": "forra_base", "z0": met["h_livre_ft"], "z1": H_bruto})
        batente_partes_param.append({"peca": "topo", "lado": "top_reb", "x0": xL_reb, "x1": xR_reb, "y_mode": "forra_reb", "z0": met["h_livre_ft"] + reb_x, "z1": H_bruto})
        batente_travessa = [
            (xL_stop, xR_stop, by0, y_reb, met["h_livre_ft"], H_bruto, None, None, None, "top"),
            (xL_reb, xR_reb, y_reb, by1, met["h_livre_ft"] + reb_x, H_bruto, None, None, None, "top"),
        ]

    batente = [
        (xL0, xL_stop, by0, by1, 0.0, H_bruto, "left", "in_left", "bot", "top"),
        (xR_stop, xR1, by0, by1, 0.0, H_bruto, "in_right", "right", "bot", "top"),
    ] + list(batente_travessa)

    # Guarnicoes (Alisar) 4x1 cm na face interna (+Y) e externa (-Y) com chanfro 45 graus nos cantos
    guarnicoes_int_vert = []
    guarnicoes_int_topo = []
    guarnicoes_ext_vert = []
    guarnicoes_ext_topo = []
    guarnicoes_chanfro_45 = []
    guarnicoes_int_local = []
    guarnicoes_ext_local = []
    if guarnicao:
        g_int = _planejar_guarnicao_local(met["guarn_int_w_ft"], met["guarn_int_h_ft"], met["gw_ft"], met["ge_ft"])
        for x0, x1, _, ge, z0, z1 in g_int["montantes"]:
            guarnicoes_int_vert.append((x0, x1, by1, by1 + ge, z0, z1, None, None, "bot", None))
        for x0, x1, _, ge, z0, z1 in g_int["travessa"]:
            guarnicoes_int_topo.append((x0, x1, by1, by1 + ge, z0, z1, None, None, None, None))
        guarnicoes_int_local = _planejar_guarnicao_chanfro_45(
            met["guarn_int_w_ft"], met["guarn_int_h_ft"], met["gw_ft"], met["ge_ft"]
        )
        for item_c in guarnicoes_int_local:
            guarnicoes_chanfro_45.append({
                "lado": "int",
                "peca": item_c["peca"],
                "pts_xz": item_c["pts_xz"],
                "y0": by1,
                "y1": by1 + item_c["esp_y"],
                "rect_xy": item_c.get("rect_xy"),
            })

        g_ext = _planejar_guarnicao_local(met["guarn_ext_w_ft"], met["guarn_ext_h_ft"], met["gw_ft"], met["ge_ft"])
        for x0, x1, _, ge, z0, z1 in g_ext["montantes"]:
            guarnicoes_ext_vert.append((x0, x1, by0 - ge, by0, z0, z1, None, None, "bot", None))
        for x0, x1, _, ge, z0, z1 in g_ext["travessa"]:
            guarnicoes_ext_topo.append((x0, x1, by0 - ge, by0, z0, z1, None, None, None, None))
        guarnicoes_ext_local = _planejar_guarnicao_chanfro_45(
            met["guarn_ext_w_ft"], met["guarn_ext_h_ft"], met["gw_ft"], met["ge_ft"]
        )
        for item_c in guarnicoes_ext_local:
            guarnicoes_chanfro_45.append({
                "lado": "ext",
                "peca": item_c["peca"],
                "pts_xz": item_c["pts_xz"],
                "y0": by0 - item_c["esp_y"],
                "y1": by0,
                "rect_xy": item_c.get("rect_xy"),
            })

    guarnicoes_vert = list(guarnicoes_int_vert) + list(guarnicoes_ext_vert)
    guarnicoes_topo = list(guarnicoes_int_topo) + list(guarnicoes_ext_topo)
    guarnicoes = list(guarnicoes_vert) + list(guarnicoes_topo)

    x_l0 = -met["folha_w_ft"] * 0.5
    x_l1 = met["folha_w_ft"] * 0.5
    z_l0 = folga_inf
    z_l1 = folga_inf + met["folha_h_ft"]

    if eh_correr_1f:
        fy0 = by1 + 2.0 * CM
        fy1 = fy0 + ft
        folha_y_mode = "correr"
    elif eh_correr_duplo:
        fy0 = -2.2 * CM - ft * 0.5
        fy1 = 2.2 * CM + ft * 0.5
        folha_y_mode = "dupla_correr"
    elif eh_pivot or eh_camarao:
        fy0 = -ft * 0.5
        fy1 = ft * 0.5
        folha_y_mode = "pivot"
    else:
        fy0 = y_reb
        fy1 = by1 - folga_inst
        folha_y_mode = "giro"

    ym_folha = 0.5 * (fy0 + fy1)
    folha = []
    folha_com_furo = None
    folhas_com_furo = []
    vidro = []
    molduras_visor = []
    visor_bounds = None
    batedores_pivotante = []
    trilho_sistema = []
    travessas_grid = []

    if eh_pivot:
        bat_esp = min(1.0 * CM, bw * 0.45)
        bat_prof = min(2.5 * CM, max(1.2 * CM, (bd - ft) * 0.45))
        folga_bat = 0.05 * CM
        xp = x_l0 + met["recuo_pivo_ft"]
        batedores_pivotante = [
            {
                "box": (xL_stop, xL_stop + bat_esp, fy1 + folga_bat, fy1 + folga_bat + bat_prof, 0.0, met["h_livre_ft"]),
                "peca": "vert",
                "grupo_join": "esq",
            },
            {
                "box": (xL_stop + bat_esp, xp - 0.2 * CM, fy1 + folga_bat, fy1 + folga_bat + bat_prof, met["h_livre_ft"] - bat_esp, met["h_livre_ft"]),
                "peca": "topo",
                "grupo_join": "esq",
            },
            {
                "box": (xR_stop - bat_esp, xR_stop, fy0 - folga_bat - bat_prof, fy0 - folga_bat, 0.0, met["h_livre_ft"]),
                "peca": "vert",
                "grupo_join": "dir",
            },
            {
                "box": (xp + 0.2 * CM, xR_stop - bat_esp, fy0 - folga_bat - bat_prof, fy0 - folga_bat, met["h_livre_ft"] - bat_esp, met["h_livre_ft"]),
                "peca": "topo",
                "grupo_join": "dir",
            },
        ]

    if modelo == "frisada":
        n_f = max(2, int(frisos_qtd))
        hf = max(0.5, float(friso_larg_cm)) * CM
        pf = min(0.30 * CM, ft * 0.15)
        z_ini_f = z_l0 + 22.0 * CM
        z_fim_f = z_l1 - 22.0 * CM
        span = max(10.0 * CM, z_fim_f - z_ini_f)
        passo = span / float(max(1, n_f - 1)) if n_f > 1 else span
        z_cur = z_l0
        for idx_f in range(n_f):
            zf_c = z_ini_f + idx_f * passo
            zf0 = max(z_cur + 2.0 * CM, zf_c - hf * 0.5)
            zf1 = min(z_l1 - 5.0 * CM, zf0 + hf)
            if zf0 > z_cur + 1e-4:
                folha.append((x_l0, x_l1, fy0, fy1, z_cur, zf0, None, None, None, None, "cheia"))
            if zf1 > zf0 + 1e-4:
                folha.append((x_l0, x_l1, fy0 + pf, fy1 - pf, zf0, zf1, None, None, None, None, "friso"))
            z_cur = zf1
        if z_l1 > z_cur + 1e-4:
            folha.append((x_l0, x_l1, fy0, fy1, z_cur, z_l1, None, None, None, None, "cheia"))

    elif modelo == "visor":
        xm_v = 0.5 * (x_l0 + x_l1)
        vw = min(max(18.0 * CM, float(visor_larg_cm) * CM), (x_l1 - x_l0) - 24.0 * CM)
        vh = min(max(20.0 * CM, float(visor_alt_cm) * CM), (z_l1 - z_l0) - 45.0 * CM)
        vz0 = min(max(z_l0 + 25.0 * CM, float(visor_peit_cm) * CM), z_l1 - vh - 14.0 * CM)
        vz1 = vz0 + vh
        vx0, vx1 = xm_v - vw * 0.5, xm_v + vw * 0.5
        visor_bounds = (vx0, vx1, vz0, vz1)

        folha_com_furo = (x_l0, x_l1, fy0, fy1, z_l0, z_l1, vx0, vx1, vz0, vz1)
        folhas_com_furo = [folha_com_furo]
        folha.append((x_l0, vx0, fy0, fy1, z_l0, z_l1, None, None, None, None, "cheia"))
        folha.append((vx1, x_l1, fy0, fy1, z_l0, z_l1, None, None, None, None, "cheia"))
        folha.append((vx0, vx1, fy0, fy1, z_l0, vz0, None, None, None, None, "cheia"))
        folha.append((vx0, vx1, fy0, fy1, vz1, z_l1, None, None, None, None, "cheia"))
        vidro.append((vx0, vx1, ym_folha - 3.0 * MM, ym_folha + 3.0 * MM, vz0, vz1, None, None, None, None))
        molduras_visor = _planejar_moldura_visor_45(
            vx0, vx1, vz0, vz1, float(visor_mold_cm) * CM, 0.25 * CM, fy0, fy1
        )

    elif eh_correr_duplo or eh_balcao_giro:
        if eh_balcao_giro:
            fresta_g = met["fresta_ft"]
            wf_g = met["folha_w_ft"]
            pares_folhas_g = (
                (-0.5 * fresta_g - wf_g, -0.5 * fresta_g, fy0, fy1),
                (0.5 * fresta_g, 0.5 * fresta_g + wf_g, fy0, fy1),
            )
            mw = met["mold_folha_ft"]
        else:
            trans = met["transpasse_ft"]
            y1_0, y1_1 = -2.2 * CM - ft * 0.5, -2.2 * CM + ft * 0.5
            y2_0, y2_1 = 2.2 * CM - ft * 0.5, 2.2 * CM + ft * 0.5
            x1_0, x1_1 = xL_stop, 0.5 * trans
            x2_0, x2_1 = -0.5 * trans, xR_stop
            pares_folhas_g = ((x1_0, x1_1, y1_0, y1_1), (x2_0, x2_1, y2_0, y2_1))
            mw = met["mold_folha_ft"] if eh_balcao_correr else min(7.0 * CM, (x1_1 - x1_0) * 0.25)

        tw = met["trav_grid_ft"]
        n_cols = met["grid_cols"] if eh_balcao else 1
        n_rows = met["grid_rows"] if eh_balcao else 1

        for fx0, fx1, l_y0, l_y1 in pares_folhas_g:
            vx0, vx1 = fx0 + mw, fx1 - mw
            vz0, vz1 = z_l0 + mw, z_l1 - mw
            folhas_com_furo.append((fx0, fx1, l_y0, l_y1, z_l0, z_l1, vx0, vx1, vz0, vz1))
            folha.append((fx0, vx0, l_y0, l_y1, z_l0, z_l1, None, None, None, None, "cheia"))
            folha.append((vx1, fx1, l_y0, l_y1, z_l0, z_l1, None, None, None, None, "cheia"))
            folha.append((vx0, vx1, l_y0, l_y1, z_l0, vz0, None, None, None, None, "cheia"))
            folha.append((vx0, vx1, l_y0, l_y1, vz1, z_l1, None, None, None, None, "cheia"))
            ly_m = 0.5 * (l_y0 + l_y1)
            vidro.append((vx0, vx1, ly_m - 3.0 * MM, ly_m + 3.0 * MM, vz0, vz1, None, None, None, None))
            if n_cols >= 2 and (vx1 - vx0) > (n_cols - 1) * tw + 2.0 * CM:
                step_x = (vx1 - vx0 - (n_cols - 1) * tw) / float(n_cols)
                for ic in range(1, n_cols):
                    mx0 = vx0 + ic * step_x + (ic - 1) * tw
                    mx1 = mx0 + tw
                    folha.append((mx0, mx1, l_y0, l_y1, vz0, vz1, None, None, None, None, "travessa_v"))
                    travessas_grid.append(("v", mx0, mx1, l_y0, l_y1, vz0, vz1))
            if n_rows >= 2 and (vz1 - vz0) > (n_rows - 1) * tw + 2.0 * CM:
                step_z = (vz1 - vz0 - (n_rows - 1) * tw) / float(n_rows)
                for ir in range(1, n_rows):
                    mz0 = vz0 + ir * step_z + (ir - 1) * tw
                    mz1 = mz0 + tw
                    folha.append((vx0, vx1, l_y0, l_y1, mz0, mz1, None, None, None, None, "travessa_h"))
                    travessas_grid.append(("h", vx0, vx1, l_y0, l_y1, mz0, mz1))

        if eh_correr_duplo:
            trilho_sistema.append({"box": (xL_stop, xR_stop, -4.2 * CM, 4.2 * CM, 0.0, 0.5 * CM), "mat": "metal", "grupo_join": "soleira"})

    elif eh_camarao:
        n_f = met["n_folhas"]
        fresta = met["fresta_ft"]
        wf = met["folha_w_ft"]
        x_cur = xL_stop + folga_inst
        for _ in range(n_f):
            folha.append((x_cur, x_cur + wf, fy0, fy1, z_l0, z_l1, None, None, None, None, "cheia"))
            x_cur += wf + fresta

    else:
        # 'lisa', 'pivotante' ou 'correr' (1 folha)
        folha.append((x_l0, x_l1, fy0, fy1, z_l0, z_l1, "in_left", "in_right", None, "in_top", "cheia"))
        if eh_correr_1f:
            x_t0 = x_l0 - bw
            x_t1 = x_t0 + 2.0 * met["folha_w_ft"]
            z_tr_0 = z_l1 + 1.5 * CM
            z_tr_1 = z_tr_0 + 3.5 * CM
            y_bando_end = fy1 + 1.5 * CM
            b_esp = 1.5 * CM
            z_bando_top = z_tr_1 + 2.5 * CM
            z_bando_bot = max(z_l1 - 1.5 * CM, z_bando_top - 8.0 * CM)
            trilho_sistema.append({"box": (x_t0, x_t1, by1, fy0 + 0.5 * CM, z_tr_0, z_tr_1), "mat": "metal", "grupo_join": "trilho"})
            trilho_sistema.append({"box": (x_l0 + 8.0 * CM, x_l0 + 12.0 * CM, fy0, fy1, z_l1, z_tr_0), "mat": "metal", "grupo_join": "roldana"})
            trilho_sistema.append({"box": (x_l1 - 12.0 * CM, x_l1 - 8.0 * CM, fy0, fy1, z_l1, z_tr_0), "mat": "metal", "grupo_join": "roldana"})
            trilho_sistema.append({"box": (x_t0, x_t1, by1, y_bando_end + b_esp, z_bando_top - b_esp, z_bando_top), "mat": "estrutura", "grupo_join": "bando"})
            trilho_sistema.append({"box": (x_t0, x_t1, y_bando_end, y_bando_end + b_esp, z_bando_bot, z_bando_top - b_esp), "mat": "estrutura", "grupo_join": "bando"})
            trilho_sistema.append({"box": (x_t0, x_t0 + b_esp, by1, y_bando_end, z_bando_bot, z_bando_top - b_esp), "mat": "estrutura", "grupo_join": "bando"})
            trilho_sistema.append({"box": (x_t1 - b_esp, x_t1, by1, y_bando_end, z_bando_bot, z_bando_top - b_esp), "mat": "estrutura", "grupo_join": "bando"})
            # Peca lateral vertical em L na extremidade de fechamento (visivel em Planta e 3D ate o topo do bando)
            pts_lat_xy = [
                (x_t0, by1),
                (x_l0, by1),
                (x_l0, y_bando_end),
                (x_l0 + b_esp, y_bando_end),
                (x_l0 + b_esp, y_bando_end + b_esp),
                (x_t0, y_bando_end + b_esp),
            ]
            trilho_sistema.append({
                "box": (x_t0, x_l0 + b_esp, by1, y_bando_end + b_esp, 0.0, z_bando_top),
                "pts_xy": pts_lat_xy,
                "z0": 0.0,
                "z1": z_bando_top,
                "mat": "estrutura",
                "grupo_join": "bando",
                "peca": "lateral_correr",
            })

    alt_max_mac = z_l1 - 15.0 * CM
    hz_fech = min(max(0.75 * FT, float(alt_macaneta_m) * FT), alt_max_mac)
    pux_comp_ft = 0.0
    ferragem_rot_z = 0.0
    ferragem_pos_esq = None

    if eh_pivot:
        pux_comp_ft = max(40.0 * CM, float(puxador_comp_cm) * CM)
        ferragem_pos = (x_l1, ym_folha, hz_fech)
        ferragem = _planejar_puxador_barra_pivotante(
            x_l1, fy0, fy1, hz_fech, comp_barra_ft=pux_comp_ft, formato=formato_macaneta
        )
    elif eh_correr_1f:
        ferragem_pos = (x_l0, ym_folha, hz_fech)
        ferragem_rot_z = math.pi
        ferragem = _planejar_fechadura_concha_correr(x_l0 + 8.0 * CM, fy0, fy1, hz_fech, formato=formato_macaneta)
    elif eh_correr_duplo:
        ferragem_pos = (xR_stop, 2.2 * CM, hz_fech)
        ferragem_pos_esq = (xL_stop, -2.2 * CM, hz_fech)
        ferragem = (
            _planejar_fechadura_concha_correr(xR_stop, 2.2 * CM - ft * 0.5, 2.2 * CM + ft * 0.5, hz_fech, formato=formato_macaneta)
            + _planejar_fechadura_concha_correr(xL_stop + 8.0 * CM, -2.2 * CM - ft * 0.5, -2.2 * CM + ft * 0.5, hz_fech, formato=formato_macaneta)
        )
    elif eh_balcao_giro:
        ferragem_pos = (0.0, ym_folha, hz_fech)
        ferragem = _planejar_ferragens_porta(-0.5 * met["fresta_ft"], fy0, fy1, hz_fech, formato=formato_macaneta)
    elif eh_camarao:
        x_fech_cam = xL_stop + folga_inst + 2.0 * met["folha_w_ft"] + met["fresta_ft"]
        ferragem_pos = (x_fech_cam, 0.0, hz_fech)
        ferragem = _planejar_fechadura_concha_correr(x_fech_cam, fy0, fy1, hz_fech, formato=formato_macaneta)
    else:
        ferragem_pos = (x_l1, ym_folha, hz_fech)
        ferragem = _planejar_ferragens_porta(x_l1, fy0, fy1, hz_fech, formato=formato_macaneta)

    simbologia_2d = _planejar_simbologia_2d_porta(
        x_l0,
        x_l1,
        by1,
        ft,
        modelo=modelo,
        z_l0=z_l0,
        z_l1=z_l1,
        recuo_pivo_ft=met["recuo_pivo_ft"],
        y_pivo=0.0,
        w_livre_ft=met["w_livre_ft"],
        by0=by0,
        transpasse_ft=met["transpasse_ft"],
        n_folhas=met["n_folhas"],
        fresta_ft=met["fresta_ft"],
        folha_w_ft=met["folha_w_ft"],
    )

    return {
        "modelo": modelo,
        "metricas": met,
        "batente": batente,
        "batente_montantes_xy": batente_montantes_xy,
        "batente_travessa": batente_travessa,
        "batente_partes_param": batente_partes_param,
        "batedores_pivotante": batedores_pivotante,
        "trilho_sistema": trilho_sistema,
        "guarnicoes": guarnicoes,
        "guarnicoes_vert": guarnicoes_vert,
        "guarnicoes_topo": guarnicoes_topo,
        "guarnicoes_int_vert": guarnicoes_int_vert,
        "guarnicoes_int_topo": guarnicoes_int_topo,
        "guarnicoes_ext_vert": guarnicoes_ext_vert,
        "guarnicoes_ext_topo": guarnicoes_ext_topo,
        "guarnicoes_chanfro_45": guarnicoes_chanfro_45,
        "guarnicoes_int_local": guarnicoes_int_local,
        "guarnicoes_ext_local": guarnicoes_ext_local,
        "folha": folha,
        "folha_com_furo": folha_com_furo,
        "folhas_com_furo": folhas_com_furo,
        "folha_y_mode": folha_y_mode,
        "vidro": vidro,
        "travessas_grid": travessas_grid,
        "molduras_visor": molduras_visor,
        "visor_bounds": visor_bounds,
        "ferragem": ferragem,
        "ferragem_pos": ferragem_pos,
        "ferragem_pos_esq": ferragem_pos_esq,
        "ferragem_rot_z": ferragem_rot_z,
        "pux_comp_ft": pux_comp_ft,
        "simbologia_2d": simbologia_2d,
        "w_ft": W_bruto,
        "w_livre_ft": met["w_livre_ft"],
        "h_ft": H_bruto,
        "h_livre_ft": met["h_livre_ft"],
        "bw_ft": bw,
        "bd_ft": bd,
        "ft_ft": ft,
        "reb_x": reb_x,
        "reb_2f_x": reb_2f_x,
        "y_reb": y_reb,
        "x_l0": x_l0,
        "x_l1": x_l1,
        "z_l0": z_l0,
        "z_l1": z_l1,
        "by0": by0,
        "by1": by1,
        "ym_folha": ym_folha,
        "hz_fech": hz_fech,
    }


def _calcular_metricas_janela(
    w_m,
    h_m,
    sill_m=1.00,
    modelo="correr_2f",
    perfil_cm=3.0,
    prof_marco_cm=None,
    rebaixo_cm=0.7,
    moldura_cm=None,
    sobreposicao_cm=None,
    bandeira_alt_cm=None,
    guarn_larg_cm=4.2,
    guarn_esp_cm=0.9,
    ping_proj_cm=3.5,
    ping_esp_cm=2.0,
    ping_off_lat_cm=2.0,
):
    """Calcula todas as dimensoes em pes (FT) e metricas BIM de uma janela."""
    espec = _obter_espec_janela(modelo)
    w_bruto_ft = max(0.20, float(w_m)) * FT
    h_bruto_ft = max(0.20, float(h_m)) * FT
    z0_ft = float(sill_m) * FT
    z1_ft = z0_ft + h_bruto_ft
    bw_ft = min(max(2.0, float(perfil_cm)) * CM, min(w_bruto_ft, h_bruto_ft) * 0.20)
    prof_base = espec["prof_marco_cm"] if prof_marco_cm is None else float(prof_marco_cm)
    bd_ft = max(4.5, float(prof_base)) * CM
    reb_ft = max(0.0, min(float(rebaixo_cm) * CM, bw_ft * 0.45))

    w_luz_ft = max(6.0 * CM, w_bruto_ft - 2.0 * bw_ft)
    h_luz_ft = max(6.0 * CM, h_bruto_ft - 2.0 * bw_ft)
    area_luz_ft2 = w_luz_ft * h_luz_ft
    area_luz_m2 = (w_luz_ft / FT) * (h_luz_ft / FT)

    mold_base = espec["moldura_cm"] if moldura_cm is None else float(moldura_cm)
    mold_ft = min(max(3.0, float(mold_base)) * CM, min(w_luz_ft, h_luz_ft) * 0.22)

    tipo_ab = espec["tipo_abertura"]
    if tipo_ab in ("correr", "guilhotina"):
        sob_base = espec["sobreposicao_cm"] if sobreposicao_cm is None else float(sobreposicao_cm)
        sobrep_ft = min(max(2.5, float(sob_base)) * CM, mold_ft)
    else:
        sobrep_ft = 0.0

    vias = int(espec["vias"])
    if vias == 2:
        folha_esp_ft = min(3.6 * CM, max(2.0 * CM, (bd_ft - 1.2 * CM) * 0.42))
        entre_eixos_ft = min(4.6 * CM, folha_esp_ft + 0.6 * CM)
    elif vias == 3:
        folha_esp_ft = min(3.4 * CM, max(2.0 * CM, (bd_ft - 1.2 * CM) / 3.2))
        entre_eixos_ft = folha_esp_ft + 0.35 * CM
    else:
        folha_esp_ft = min(3.2 * CM, max(1.6 * CM, bd_ft - 1.0 * CM))
        entre_eixos_ft = 0.0

    z_in0 = z0_ft + bw_ft
    z_in1 = z1_ft - bw_ft
    bandeira = espec.get("bandeira")
    if bandeira in ("superior", "inferior"):
        trav_band_ft = bw_ft
        alt_band_base = espec.get("bandeira_alt_cm", 40.0) if bandeira_alt_cm is None else float(bandeira_alt_cm)
        band_max = max(6.0 * CM, h_luz_ft * 0.42)
        bandeira_alt_ft = min(max(12.0 * CM, float(alt_band_base) * CM), band_max)
        if h_luz_ft - bandeira_alt_ft - trav_band_ft < 6.0 * CM:
            bandeira_alt_ft = max(4.0 * CM, (h_luz_ft - trav_band_ft) * 0.35)
        if bandeira == "superior":
            zb1 = z_in1
            zb0 = zb1 - bandeira_alt_ft
            zf0 = z_in0
            zf1 = zb0 - trav_band_ft
        else:
            zb0 = z_in0
            zb1 = zb0 + bandeira_alt_ft
            zf0 = zb1 + trav_band_ft
            zf1 = z_in1
    else:
        trav_band_ft = 0.0
        bandeira_alt_ft = 0.0
        zb0 = zb1 = None
        zf0 = z_in0
        zf1 = z_in1

    return {
        "modelo": modelo,
        "espec": espec,
        "w_bruto_ft": w_bruto_ft,
        "h_bruto_ft": h_bruto_ft,
        "z0_ft": z0_ft,
        "z1_ft": z1_ft,
        "bw_ft": bw_ft,
        "bd_ft": bd_ft,
        "reb_ft": reb_ft,
        "w_luz_ft": w_luz_ft,
        "h_luz_ft": h_luz_ft,
        "area_luz_ft2": area_luz_ft2,
        "area_luz_m2": area_luz_m2,
        "mold_ft": mold_ft,
        "sobrep_ft": sobrep_ft,
        "vias": vias,
        "folha_esp_ft": folha_esp_ft,
        "entre_eixos_ft": entre_eixos_ft,
        "bandeira": bandeira,
        "bandeira_alt_ft": bandeira_alt_ft,
        "trav_band_ft": trav_band_ft,
        "zf0": zf0,
        "zf1": zf1,
        "zb0": zb0,
        "zb1": zb1,
        "gw_ft": max(2.0, float(guarn_larg_cm)) * CM,
        "ge_ft": max(0.5, float(guarn_esp_cm)) * CM,
        "ping_proj_ft": max(1.0, float(ping_proj_cm)) * CM,
        "ping_esp_ft": max(1.0, float(ping_esp_cm)) * CM,
        "ping_off_lat_ft": max(0.0, float(ping_off_lat_cm)) * CM,
        "coef_ilum": float(espec["coef_ilum"]),
        "coef_vent": float(espec["coef_vent"]),
        "texto_abertura": espec["texto_abertura"],
    }


def _planejar_ferragem_janela(folhas_espec, tipo_puxador):
    """Planeja pecas 3D de puxador/fecho para folhas moveis da janela."""
    if not tipo_puxador or tipo_puxador == "nenhum":
        return []
    pecas = []
    for f in folhas_espec:
        if f.get("eh_bandeira") or not f.get("movel"):
            continue
        fx0, fx1 = f["fx0"], f["fx1"]
        fy0, fy1 = f["fy0"], f["fy1"]
        fz0, fz1 = f["fz0"], f["fz1"]
        mold = f["mold_ft"]
        ym_int = fy1 + 0.6 * CM
        y0_p = fy1
        y1_p = ym_int + 0.6 * CM
        xm = 0.5 * (fx0 + fx1)
        zm = 0.5 * (fz0 + fz1)
        sent = int(f.get("sentido", 0))

        if tipo_puxador == "concha_lat":
            off_lat = mold * 0.5
            px = (fx1 - off_lat) if sent < 0 else (fx0 + off_lat)
            alt_p = min(14.0 * CM, max(6.0 * CM, (fz1 - fz0) * 0.25))
            pecas.append({
                "tipo": "concha_lat",
                "folha_idx": f["idx"],
                "pos_xyz": (px, fy1, zm),
                "box": (px - 1.0 * CM, px + 1.0 * CM, fy1, fy1 + 0.8 * CM, zm - alt_p * 0.5, zm + alt_p * 0.5),
            })
        elif tipo_puxador == "alavanca_inf":
            pz = fz0 + min(mold * 0.5, 3.0 * CM)
            pecas.append({
                "tipo": "alavanca_inf",
                "folha_idx": f["idx"],
                "pos_xyz": (xm, fy1, pz),
                "box": (xm - 4.5 * CM, xm + 4.5 * CM, y0_p, y1_p + 1.2 * CM, pz - 1.0 * CM, pz + 1.0 * CM),
            })
        elif tipo_puxador == "alavanca_lat":
            off_lat = min(mold * 0.5, 2.5 * CM)
            px = (fx1 - off_lat) if sent >= 0 else (fx0 + off_lat)
            pecas.append({
                "tipo": "alavanca_lat",
                "folha_idx": f["idx"],
                "pos_xyz": (px, fy1, zm),
                "box": (px - 1.2 * CM, px + 1.2 * CM, y0_p, y1_p + 1.2 * CM, zm - 4.5 * CM, zm + 4.5 * CM),
            })
        elif tipo_puxador == "embutido_inf":
            pz = fz0 + min(mold * 0.5, 3.5 * CM)
            pecas.append({
                "tipo": "embutido_inf",
                "folha_idx": f["idx"],
                "pos_xyz": (xm, fy1, pz),
                "box": (xm - 5.0 * CM, xm + 5.0 * CM, fy1, fy1 + 0.8 * CM, pz - 1.2 * CM, pz + 1.2 * CM),
            })
    return pecas


def _planejar_simbologia_janela(met, folhas_espec):
    """Planeja simbologia 2D ABNT em elevacao e planta para todos os 21 modelos de janela."""
    espec = met["espec"]
    tipo_ab = espec["tipo_abertura"]
    hw = met["w_bruto_ft"] * 0.5
    z0, z1 = met["z0_ft"], met["z1_ft"]
    linhas_elev = []
    linhas_planta = []
    linhas_trilho_planta = []
    folhas_abertas_planta = []
    setas_planta = []
    arcos_planta = []
    y_max_folhas = max([float(f["fy1"]) for f in folhas_espec if not f.get("eh_bandeira")] or [0.0])
    y_seta = max(y_max_folhas + 1.8 * CM, 0.5 * met["bd_ft"] + 0.5 * CM)

    if tipo_ab == "correr" and int(met.get("vias", 1)) >= 2:
        x_in0_tr = -hw + float(met["bw_ft"])
        x_in1_tr = hw - float(met["bw_ft"])
        ys_via = sorted(set([(round(float(f["fy0"]), 5), round(float(f["fy1"]), 5)) for f in folhas_espec if not f.get("eh_bandeira")]))
        for y0_v, y1_v in ys_via:
            linhas_trilho_planta.append((x_in0_tr, y0_v, x_in1_tr, y0_v))
            linhas_trilho_planta.append((x_in0_tr, y1_v, x_in1_tr, y1_v))

    proj_vao = [
        (-hw, z0, hw, z0),
        (hw, z0, hw, z1),
        (hw, z1, -hw, z1),
        (-hw, z1, -hw, z0),
    ]

    for f in folhas_espec:
        if f.get("eh_bandeira"):
            continue
        fx0, fx1 = f["fx0"], f["fx1"]
        fz0, fz1 = f["fz0"], f["fz1"]
        fy0, fy1 = f["fy0"], f["fy1"]
        xm = 0.5 * (fx0 + fx1)
        zm = 0.5 * (fz0 + fz1)
        ym = 0.5 * (fy0 + fy1)
        movel = bool(f.get("movel"))
        sent = int(f.get("sentido", 0))

        linhas_planta.append(((fx0, ym), (fx1, ym)))

        if not movel or tipo_ab == "fixa":
            continue

        if tipo_ab == "correr":
            w_f = max(4.0 * CM, fx1 - fx0)
            meia_seta = min(w_f * 0.11, 6.5 * CM)
            cab = min(w_f * 0.032, 1.8 * CM)
            if sent == 2:
                # Seta dupla horizontal (<->) para folha central bidirecional
                ax = xm - meia_seta
                bx = xm + meia_seta
                linhas_elev.append((ax, zm, bx, zm))
                linhas_elev.append((ax, zm, ax + cab, zm + cab * 0.55))
                linhas_elev.append((ax, zm, ax + cab, zm - cab * 0.55))
                linhas_elev.append((bx, zm, bx - cab, zm + cab * 0.55))
                linhas_elev.append((bx, zm, bx - cab, zm - cab * 0.55))
                setas_planta.append((ax, y_seta, bx, y_seta))
                setas_planta.append((ax, y_seta, ax + cab, y_seta + cab * 0.55))
                setas_planta.append((ax, y_seta, ax + cab, y_seta - cab * 0.55))
                setas_planta.append((bx, y_seta, bx - cab, y_seta + cab * 0.55))
                setas_planta.append((bx, y_seta, bx - cab, y_seta - cab * 0.55))
            else:
                dir_x = -1.0 if sent < 0 else 1.0
                ax = xm - dir_x * meia_seta
                bx = xm + dir_x * meia_seta
                linhas_elev.append((ax, zm, bx, zm))
                linhas_elev.append((bx, zm, bx - dir_x * cab, zm + cab * 0.55))
                linhas_elev.append((bx, zm, bx - dir_x * cab, zm - cab * 0.55))
                setas_planta.append((ax, y_seta, bx, y_seta))
                setas_planta.append((bx, y_seta, bx - dir_x * cab, y_seta + cab * 0.55))
                setas_planta.append((bx, y_seta, bx - dir_x * cab, y_seta - cab * 0.55))
        elif tipo_ab == "guilhotina":
            h_f = max(4.0 * CM, fz1 - fz0)
            meia_seta = min(h_f * 0.11, 6.5 * CM)
            cab = min(h_f * 0.032, 1.8 * CM)
            az, bz = zm - meia_seta, zm + meia_seta
            linhas_elev.append((xm, az, xm, bz))
            linhas_elev.append((xm, bz, xm - cab * 0.55, bz - cab))
            linhas_elev.append((xm, bz, xm + cab * 0.55, bz - cab))
        elif tipo_ab == "maxim_ar":
            # ABNT: dobradica no topo (fz1), vertice de abertura para baixo (xm, fz0)
            linhas_elev.append((fx0, fz1, xm, fz0))
            linhas_elev.append((fx1, fz1, xm, fz0))
        elif tipo_ab == "basculante":
            linhas_elev.append((fx0, zm, xm, fz1))
            linhas_elev.append((fx1, zm, xm, fz1))
            linhas_elev.append((fx0, zm, xm, fz0))
            linhas_elev.append((fx1, zm, xm, fz0))
        elif tipo_ab == "pivotante":
            # Duplo V simetrico a partir do eixo vertical central
            linhas_elev.append((xm, fz0, fx1, zm))
            linhas_elev.append((xm, fz1, fx1, zm))
            linhas_elev.append((xm, fz0, fx0, zm))
            linhas_elev.append((xm, fz1, fx0, zm))
            raio = max(4.0 * CM, (fx1 - fx0) * 0.5)
            arcos_planta.append({"cx": xm, "cy": ym, "raio": raio, "ang0": 0.0, "ang1": math.pi * 0.5})
            arcos_planta.append({"cx": xm, "cy": ym, "raio": raio, "ang0": math.pi, "ang1": math.pi * 1.5})
            f_esp_ab = max(2.0 * CM, fy1 - fy0)
            rx0, rx1 = xm - f_esp_ab * 0.5, xm + f_esp_ab * 0.5
            ry0, ry1 = ym - raio, ym + raio
            folhas_abertas_planta.extend([(rx0, ry0, rx1, ry0), (rx1, ry0, rx1, ry1), (rx1, ry1, rx0, ry1), (rx0, ry1, rx0, ry0)])
        elif tipo_ab == "giro":
            raio_g = max(4.0 * CM, fx1 - fx0)
            f_esp_ab = max(2.0 * CM, fy1 - fy0)
            if sent >= 0:
                # Dobradica a esquerda
                linhas_elev.append((fx0, fz0, fx1, zm))
                linhas_elev.append((fx0, fz1, fx1, zm))
                cx_h = fx0
                ang0, ang1 = 0.0, math.pi * 0.5
                rx0, rx1 = fx0, fx0 + f_esp_ab
            else:
                # Dobradica a direita
                linhas_elev.append((fx1, fz0, fx0, zm))
                linhas_elev.append((fx1, fz1, fx0, zm))
                cx_h = fx1
                ang0, ang1 = math.pi * 0.5, math.pi
                rx0, rx1 = fx1 - f_esp_ab, fx1
            y_h = float(met["bd_ft"]) * 0.5
            arcos_planta.append({"cx": cx_h, "cy": y_h, "raio": raio_g, "ang0": ang0, "ang1": ang1})
            ry0, ry1 = y_h, y_h + raio_g
            folhas_abertas_planta.extend([(rx0, ry0, rx1, ry0), (rx1, ry0, rx1, ry1), (rx1, ry1, rx0, ry1), (rx0, ry1, rx0, ry0)])
        elif tipo_ab == "oscilobatente":
            # Giro lateral (dobradica a esquerda) + tombamento inferior
            linhas_elev.append((fx0, fz0, fx1, zm))
            linhas_elev.append((fx0, fz1, fx1, zm))
            linhas_elev.append((fx0, fz0, xm, fz1))
            linhas_elev.append((fx1, fz0, xm, fz1))
            raio_o = max(4.0 * CM, fx1 - fx0)
            f_esp_ab = max(2.0 * CM, fy1 - fy0)
            y_h = float(met["bd_ft"]) * 0.5
            arcos_planta.append({"cx": fx0, "cy": y_h, "raio": raio_o, "ang0": 0.0, "ang1": math.pi * 0.5})
            rx0, rx1 = fx0, fx0 + f_esp_ab
            ry0, ry1 = y_h, y_h + raio_o
            folhas_abertas_planta.extend([(rx0, ry0, rx1, ry0), (rx1, ry0, rx1, ry1), (rx1, ry1, rx0, ry1), (rx0, ry1, rx0, ry0)])

    return {
        "tipo": tipo_ab,
        "linhas_elevacao": linhas_elev,
        "projecao_vao_bruto": proj_vao,
        "linhas_planta": linhas_planta,
        "linhas_trilho_planta": linhas_trilho_planta,
        "folhas_abertas_planta": folhas_abertas_planta,
        "setas_planta": setas_planta,
        "arcos_planta": arcos_planta,
    }


def _planejar_caixas_janela(
    w_m,
    h_m,
    sill_m=1.10,
    modelo="correr_2f",
    perfil_cm=3.0,
    prof_marco_cm=None,
    rebaixo_cm=0.7,
    moldura_cm=None,
    sobreposicao_cm=None,
    bandeira_alt_cm=None,
    guarnicao=True,
    guarn_larg_cm=4.2,
    guarn_esp_cm=0.9,
    tem_pingadeira=None,
    ping_proj_cm=3.5,
    ping_esp_cm=2.0,
    ping_off_lat_cm=2.0,
):
    """Calcula caixas 3D em pes para todos os 21 modelos de janela centrada em X=0, Z=[sill, sill+H]."""
    met = _calcular_metricas_janela(
        w_m,
        h_m,
        sill_m=sill_m,
        modelo=modelo,
        perfil_cm=perfil_cm,
        prof_marco_cm=prof_marco_cm,
        rebaixo_cm=rebaixo_cm,
        moldura_cm=moldura_cm,
        sobreposicao_cm=sobreposicao_cm,
        bandeira_alt_cm=bandeira_alt_cm,
        guarn_larg_cm=guarn_larg_cm,
        guarn_esp_cm=guarn_esp_cm,
        ping_proj_cm=ping_proj_cm,
        ping_esp_cm=ping_esp_cm,
        ping_off_lat_cm=ping_off_lat_cm,
    )
    espec = met["espec"]
    W = met["w_bruto_ft"]
    H = met["h_bruto_ft"]
    Z0 = met["z0_ft"]
    Z1 = met["z1_ft"]
    bw = met["bw_ft"]
    bd = met["bd_ft"]
    by0, by1 = -bd * 0.5, bd * 0.5

    batente = [
        (-W * 0.5, -W * 0.5 + bw, by0, by1, Z0, Z1, "left", "in_left", "bot", "top"),
        (W * 0.5 - bw, W * 0.5, by0, by1, Z0, Z1, "in_right", "right", "bot", "top"),
        (-W * 0.5 + bw, W * 0.5 - bw, by0, by1, Z1 - bw, Z1, "in_left", "in_right", "in_top", "top"),
        (-W * 0.5 + bw, W * 0.5 - bw, by0, by1, Z0, Z0 + bw, "in_left", "in_right", "bot", "in_bot"),
    ]

    x_in0 = -W * 0.5 + bw
    x_in1 = W * 0.5 - bw
    zf0 = met["zf0"]
    zf1 = met["zf1"]
    zb0 = met["zb0"]
    zb1 = met["zb1"]
    travessa_bandeira = None

    if met["bandeira"] == "superior" and zb0 is not None:
        travessa_bandeira = (x_in0, x_in1, by0, by1, zf1, zb0, "in_left", "in_right", None, None)
        batente.append(travessa_bandeira)
    elif met["bandeira"] == "inferior" and zb1 is not None:
        travessa_bandeira = (x_in0, x_in1, by0, by1, zb1, zf0, "in_left", "in_right", None, None)
        batente.append(travessa_bandeira)

    folha = []
    vidro = []
    aletas_veneziana = []
    folhas_espec = []

    def _adicionar_folha_caixas(fx0, fx1, fy0, fy1, fz0, fz1, mold_l, painel_tipo, ax0=None, ax1=None):
        cxs_mold = []
        cxs_alet = []
        cxs_vid = []
        mw = min(mold_l, (fx1 - fx0) * 0.30, (fz1 - fz0) * 0.30)
        for cx_m in (
            (fx0, fx0 + mw, fy0, fy1, fz0, fz1, ax0, None, None, None),
            (fx1 - mw, fx1, fy0, fy1, fz0, fz1, None, ax1, None, None),
        ):
            folha.append(cx_m)
            cxs_mold.append(cx_m)
        if fx1 - mw > fx0 + mw + 1e-5:
            for cx_m in (
                (fx0 + mw, fx1 - mw, fy0, fy1, fz0, fz0 + mw, None, None, None, None),
                (fx0 + mw, fx1 - mw, fy0, fy1, fz1 - mw, fz1, None, None, None, None),
            ):
                folha.append(cx_m)
                cxs_mold.append(cx_m)
        mx0, mx1 = fx0 + mw, fx1 - mw
        mz0, mz1 = fz0 + mw, fz1 - mw
        ym = 0.5 * (fy0 + fy1)
        if mx1 <= mx0 + 1e-5 or mz1 <= mz0 + 1e-5:
            return (cxs_mold, cxs_alet, cxs_vid)
        if painel_tipo == "veneziana":
            passo_z = 3.0 * CM
            esp_a = min(0.6 * CM, (fy1 - fy0) * 0.5)
            alt_a = min(2.2 * CM, passo_z * 0.78)
            zc = mz0 + alt_a * 0.5 + 0.2 * CM
            while zc + alt_a * 0.5 <= mz1 - 1e-5:
                az0 = max(mz0, zc - alt_a * 0.5)
                az1 = min(mz1, zc + alt_a * 0.5)
                if az1 > az0 + 1e-5:
                    cx_a = (mx0, mx1, ym - esp_a * 0.5, ym + esp_a * 0.5, az0, az1, None, None, None, None)
                    folha.append(cx_a)
                    aletas_veneziana.append(cx_a)
                    cxs_alet.append(cx_a)
                zc += passo_z
        else:
            ev = min(3.5 * MM, (fy1 - fy0) * 0.35)
            cx_v = (mx0, mx1, ym - ev, ym + ev, mz0, mz1, None, None, None, None)
            vidro.append(cx_v)
            cxs_vid.append(cx_v)
        return (cxs_mold, cxs_alet, cxs_vid)

    # Posicao Y de cada via/trilho
    vias = met["vias"]
    ee = met["entre_eixos_ft"]
    f_esp = met["folha_esp_ft"]
    if vias == 2:
        y_centros = (-ee * 0.5, ee * 0.5)
    elif vias == 3:
        y_centros = (-ee, 0.0, ee)
    else:
        y_centros = (0.0,)

    tipo_ab = espec["tipo_abertura"]
    n_f = int(espec["n_folhas"])
    trilhos = espec["trilhos"]
    moveis = espec["moveis"]
    sentidos = espec["sentidos"]
    painel_p = espec["painel"]
    mold_ft = met["mold_ft"]
    sobrep_ft = met["sobrep_ft"]

    if tipo_ab == "guilhotina":
        fh_g = 0.5 * ((zf1 - zf0) + sobrep_ft)
        # Folha 0 = superior (trilho 0), Folha 1 = inferior movel (trilho 1)
        faixas_g = [
            (max(zf0, zf1 - fh_g), zf1),
            (zf0, min(zf1, zf0 + fh_g)),
        ]
        for idx_f in range(2):
            yc = y_centros[trilhos[idx_f]]
            fy0 = max(by0, yc - f_esp * 0.5)
            fy1 = min(by1, yc + f_esp * 0.5)
            gz0, gz1 = faixas_g[idx_f]
            cxs_mold, cxs_alet, cxs_vid = _adicionar_folha_caixas(x_in0, x_in1, fy0, fy1, gz0, gz1, mold_ft, painel_p, "in_left", "in_right")
            folhas_espec.append({
                "idx": idx_f,
                "fx0": x_in0, "fx1": x_in1,
                "fy0": fy0, "fy1": fy1,
                "fz0": gz0, "fz1": gz1,
                "mold_ft": mold_ft,
                "painel": painel_p,
                "movel": bool(moveis[idx_f]),
                "sentido": int(sentidos[idx_f]),
                "via": int(trilhos[idx_f]),
                "eh_bandeira": False,
                "caixas_moldura": cxs_mold,
                "caixas_aletas": cxs_alet,
                "caixas_vidro": cxs_vid,
            })
    elif tipo_ab == "correr":
        w_luz = x_in1 - x_in0
        eh_4f_centrais = (n_f == 4 and tuple(trilhos) == (0, 1, 1, 0))
        if eh_4f_centrais:
            # 2 folhas centrais moveis na mesma via 1 encontrando-se em X=0 sem colisao
            fw_c = (w_luz + 2.0 * sobrep_ft) / 4.0
            faixas_x = (
                (x_in0, x_in0 + fw_c),
                (-fw_c, 0.0),
                (0.0, fw_c),
                (x_in1 - fw_c, x_in1),
            )
        else:
            fw_c = (w_luz + float(n_f - 1) * sobrep_ft) / float(n_f)
            passo_x = fw_c - sobrep_ft
            faixas_x = []
            for idx_f in range(n_f):
                fx0_i = max(x_in0, x_in0 + idx_f * passo_x)
                fx1_i = min(x_in1, fx0_i + fw_c)
                faixas_x.append((fx0_i, fx1_i))
        for idx_f in range(n_f):
            fx0, fx1 = faixas_x[idx_f]
            yc = y_centros[trilhos[idx_f]]
            fy0 = max(by0, yc - f_esp * 0.5)
            fy1 = min(by1, yc + f_esp * 0.5)
            ax0 = "in_left" if idx_f == 0 else None
            ax1 = "in_right" if idx_f == n_f - 1 else None
            cxs_mold, cxs_alet, cxs_vid = _adicionar_folha_caixas(fx0, fx1, fy0, fy1, zf0, zf1, mold_ft, painel_p, ax0, ax1)
            folhas_espec.append({
                "idx": idx_f,
                "fx0": fx0, "fx1": fx1,
                "fy0": fy0, "fy1": fy1,
                "fz0": zf0, "fz1": zf1,
                "mold_ft": mold_ft,
                "painel": painel_p,
                "movel": bool(moveis[idx_f]),
                "sentido": int(sentidos[idx_f]),
                "via": int(trilhos[idx_f]),
                "eh_bandeira": False,
                "caixas_moldura": cxs_mold,
                "caixas_aletas": cxs_alet,
                "caixas_vidro": cxs_vid,
            })
    else:
        # 1 via: fixa, maxim_ar (1F-4F), giro (2F-4F), pivotante, oscilobatente, basculante
        w_luz = x_in1 - x_in0
        mont_w = (bw * 0.65) if (n_f > 1 and tipo_ab == "maxim_ar") else 0.0
        larg_vao = (w_luz - float(n_f - 1) * mont_w) / float(n_f)
        fy0 = max(by0, -f_esp * 0.5)
        fy1 = min(by1, f_esp * 0.5)
        for idx_f in range(n_f):
            fx0 = x_in0 + idx_f * (larg_vao + mont_w)
            fx1 = min(x_in1, fx0 + larg_vao)
            if idx_f > 0 and mont_w > 1e-4:
                batente.append((fx0 - mont_w, fx0, by0, by1, zf0, zf1, None, None, None, None))
            ax0 = "in_left" if idx_f == 0 else None
            ax1 = "in_right" if idx_f == n_f - 1 else None
            if tipo_ab == "fixa":
                cx_v_fix = (fx0, fx1, -4.0 * MM, 4.0 * MM, zf0, zf1, ax0, ax1, "in_bot", "in_top")
                vidro.append(cx_v_fix)
                cxs_mold, cxs_alet, cxs_vid = [], [], [cx_v_fix]
            else:
                cxs_mold, cxs_alet, cxs_vid = _adicionar_folha_caixas(fx0, fx1, fy0, fy1, zf0, zf1, mold_ft, painel_p, ax0, ax1)
            folhas_espec.append({
                "idx": idx_f,
                "fx0": fx0, "fx1": fx1,
                "fy0": fy0, "fy1": fy1,
                "fz0": zf0, "fz1": zf1,
                "mold_ft": mold_ft,
                "painel": painel_p,
                "movel": bool(moveis[idx_f]),
                "sentido": int(sentidos[idx_f]),
                "via": 0,
                "eh_bandeira": False,
                "caixas_moldura": cxs_mold,
                "caixas_aletas": cxs_alet,
                "caixas_vidro": cxs_vid,
            })

    # Bandeira fixa (sempre vidro com moldura para iluminacao natural)
    if met["bandeira"] in ("superior", "inferior") and zb0 is not None and zb1 is not None and zb1 > zb0 + 1e-4:
        fy0_b = max(by0, -f_esp * 0.5)
        fy1_b = min(by1, f_esp * 0.5)
        mold_b = min(mold_ft, (zb1 - zb0) * 0.25)
        cxs_mold_b, cxs_alet_b, cxs_vid_b = _adicionar_folha_caixas(x_in0, x_in1, fy0_b, fy1_b, zb0, zb1, mold_b, "vidro", "in_left", "in_right")
        folhas_espec.append({
            "idx": len(folhas_espec),
            "fx0": x_in0, "fx1": x_in1,
            "fy0": fy0_b, "fy1": fy1_b,
            "fz0": zb0, "fz1": zb1,
            "mold_ft": mold_b,
            "painel": "vidro",
            "movel": False,
            "sentido": 0,
            "via": 0,
            "eh_bandeira": True,
            "caixas_moldura": cxs_mold_b,
            "caixas_aletas": cxs_alet_b,
            "caixas_vidro": cxs_vid_b,
        })

    # Guarnicao Interior (4 lados na face interna +Y)
    guarnicoes = []
    if guarnicao:
        gw = met["gw_ft"]
        ge = met["ge_ft"]
        gy0, gy1 = by1, by1 + ge
        guarnicoes = [
            (-W * 0.5 - gw, -W * 0.5, gy0, gy1, Z0 - gw, Z1 + gw),
            (W * 0.5, W * 0.5 + gw, gy0, gy1, Z0 - gw, Z1 + gw),
            (-W * 0.5, W * 0.5, gy0, gy1, Z1, Z1 + gw),
            (-W * 0.5, W * 0.5, gy0, gy1, Z0 - gw, Z0),
        ]

    # Pingadeira Externa (sob Z0, projetando para -Y)
    usar_ping = espec.get("pingadeira_padrao", False) if tem_pingadeira is None else bool(tem_pingadeira)
    pingadeira = []
    if usar_ping:
        off_l = met["ping_off_lat_ft"]
        p_esp = met["ping_esp_ft"]
        p_proj = met["ping_proj_ft"]
        pingadeira.append((-W * 0.5 - off_l, W * 0.5 + off_l, by0 - p_proj, by1, Z0 - p_esp, Z0))

    ferragem = _planejar_ferragem_janela(folhas_espec, espec.get("puxador", "nenhum"))
    simbologia = _planejar_simbologia_janela(met, folhas_espec)

    return {
        "batente": batente,
        "guarnicoes": guarnicoes,
        "pingadeira": pingadeira,
        "folha": folha,
        "vidro": vidro,
        "aletas_veneziana": aletas_veneziana,
        "ferragem": ferragem,
        "folhas_espec": folhas_espec,
        "travessa_bandeira": travessa_bandeira,
        "simbologia": simbologia,
        "metricas": met,
        "espec": espec,
        "w_ft": W,
        "h_ft": H,
        "z0_ft": Z0,
        "z1_ft": Z1,
        "bw_ft": bw,
        "bd_ft": bd,
    }


# ==============================================================================
# HELPERS REVIT FAMILY API
# ==============================================================================

def _sem_acentos_lower(texto):
    s = unicode(texto or u"")
    nkfd = unicodedata.normalize("NFKD", s)
    return u"".join([c for c in nkfd if not unicodedata.combining(c)]).lower()


def _extrair_ano_rft(caminho):
    m = re.search(r"\br[vl]t[\s_-]*(\d{4})", unicode(caminho or u"").lower())
    if m:
        try:
            return int(m.group(1))
        except Exception:
            pass
    return 0


def _selecionar_melhor_rft(candidatos, versao_revit=None, pasta_preferida=None):
    """Seleciona o melhor arquivo .rft entre os candidatos."""
    validos = []
    v_int = None
    try:
        if versao_revit is not None:
            v_int = int(versao_revit)
    except Exception:
        v_int = None

    for p in candidatos or []:
        if not p:
            continue
        ano = _extrair_ano_rft(p)
        if v_int and v_int > 0 and ano > v_int:
            continue
        validos.append(p)

    if not validos:
        return u""

    pref_norm = None
    if pasta_preferida:
        try:
            pref_norm = os.path.normcase(os.path.abspath(unicode(pasta_preferida)))
        except Exception:
            pref_norm = None

    def _score(p):
        pl = unicode(p).lower()
        ano = _extrair_ano_rft(p)
        in_pref = 0
        if pref_norm:
            try:
                p_norm = os.path.normcase(os.path.abspath(unicode(p)))
                if p_norm.startswith(pref_norm):
                    in_pref = 1
            except Exception:
                pass
        exact_ver = 1 if (v_int and v_int > 0 and ano == v_int) else 0
        not_backup = 0 if "backup" in pl else 1
        is_pt = 1 if "portug" in pl else 0
        return (in_pref, exact_ver, not_backup, is_pt, ano, pl)

    validos.sort(key=_score, reverse=True)
    return validos[0]


def _encontrar_rft(categoria="porta", app=None, pastas_extras=None):
    """Localiza o template .rft adequado consultando app.FamilyTemplatePath e unidades locais."""
    if categoria == "porta":
        nomes_alvo = set([u"porta metrica.rft", u"metric door.rft"])
    elif categoria == "janela":
        nomes_alvo = set([u"janela metrica.rft", u"metric window.rft"])
    else:
        nomes_alvo = set([u"modelo generico metrico.rft", u"metric generic model.rft"])

    versao_revit = None
    pasta_app = None
    if app is not None:
        try:
            versao_revit = int(getattr(app, "VersionNumber", 0) or 0) or None
        except Exception:
            versao_revit = None
        try:
            pasta_app = getattr(app, "FamilyTemplatePath", None)
        except Exception:
            pasta_app = None

    raizes = []
    visto = set()

    def _add_raiz(d):
        if not d:
            return
        try:
            nd = os.path.normcase(os.path.abspath(unicode(d)))
        except Exception:
            return
        if nd not in visto and os.path.isdir(d):
            visto.add(nd)
            raizes.append(d)

    for px in (pastas_extras or []):
        _add_raiz(px)

    if pasta_app:
        _add_raiz(pasta_app)
        try:
            _add_raiz(os.path.dirname(unicode(pasta_app)))
        except Exception:
            pass

    for env_var in ("PROGRAMDATA", "ALLUSERSPROFILE"):
        pd = os.environ.get(env_var)
        if pd:
            autodesk_dir = os.path.join(pd, "Autodesk")
            if os.path.isdir(autodesk_dir):
                for pat in ("RVT *", "RLT *"):
                    for bdir in glob.glob(os.path.join(autodesk_dir, pat, "Family Templates")):
                        _add_raiz(bdir)

    for letra in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        autodesk_dir = letra + ":\\ProgramData\\Autodesk"
        if os.path.isdir(autodesk_dir):
            for pat in ("RVT *", "RLT *"):
                for bdir in glob.glob(os.path.join(autodesk_dir, pat, "Family Templates")):
                    _add_raiz(bdir)

    candidatos = []
    vistos_arq = set()
    for bdir in raizes:
        for root, _, files in os.walk(bdir):
            for fn in files:
                if _sem_acentos_lower(fn) in nomes_alvo:
                    full_p = os.path.join(root, fn)
                    norm_p = os.path.normcase(os.path.abspath(full_p))
                    if norm_p not in vistos_arq:
                        vistos_arq.add(norm_p)
                        candidatos.append(full_p)

    return _selecionar_melhor_rft(candidatos, versao_revit=versao_revit, pasta_preferida=pasta_app)


def _limpar_geometria_nativa_rft(fdoc):
    """Remove extrusoes 3D nativas, SymbolicCurves e FilledRegions antigas do .rft."""
    ids_apagar = []
    try:
        for gf in FilteredElementCollector(fdoc).OfClass(GenericForm).ToElements():
            ids_apagar.append(gf.Id)
    except Exception:
        pass
    try:
        for ce in FilteredElementCollector(fdoc).OfClass(CurveElement).ToElements():
            if isinstance(ce, SymbolicCurve):
                ids_apagar.append(ce.Id)
    except Exception:
        pass
    try:
        for fr in FilteredElementCollector(fdoc).OfClass(FilledRegion).ToElements():
            ids_apagar.append(fr.Id)
    except Exception:
        pass
    for eid in ids_apagar:
        try:
            fdoc.Delete(eid)
        except Exception:
            pass


def _garantir_nao_compartilhada(sub_doc):
    """Define a subfamilia como nao compartilhada (FAMILY_SHARED = 0) para nao poluir quantitativos."""
    try:
        fam = sub_doc.OwnerFamily
        if fam is not None:
            ps = fam.get_Parameter(BuiltInParameter.FAMILY_SHARED)
            if ps is not None and not ps.IsReadOnly:
                ps.Set(0)
    except Exception:
        pass


def _criar_extrusao_xz(fdoc, x0, x1, y0, y1, z0, z1, ancorar_y_zero=False):
    """Cria extrusao retangular no plano XZ. Quando ancorar_y_zero=True, usa SketchPlane em Y=0
    e define EXTRUSION_START_PARAM=y0 / EXTRUSION_END_PARAM=y1 para associacao parametrica direta.
    """
    if (x1 - x0) <= 1e-4 or (y1 - y0) <= 1e-4 or (z1 - z0) <= 1e-4:
        return None
    y_sp = 0.0 if ancorar_y_zero else float(y0)
    ca = CurveArray()
    p0 = XYZ(x0, y_sp, z0)
    p1 = XYZ(x1, y_sp, z0)
    p2 = XYZ(x1, y_sp, z1)
    p3 = XYZ(x0, y_sp, z1)
    ca.Append(Line.CreateBound(p0, p1))
    ca.Append(Line.CreateBound(p1, p2))
    ca.Append(Line.CreateBound(p2, p3))
    ca.Append(Line.CreateBound(p3, p0))
    caa = CurveArrArray()
    caa.Append(ca)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, y_sp, 0.0)))
    prof_init = max(1.0 * MM, float(y1 - y0))
    ex = fdoc.FamilyCreate.NewExtrusion(True, caa, sp, prof_init)
    if ex is not None and ancorar_y_zero:
        try:
            ps = ex.get_Parameter(BuiltInParameter.EXTRUSION_START_PARAM)
            pe = ex.get_Parameter(BuiltInParameter.EXTRUSION_END_PARAM)
            if ps is not None and not ps.IsReadOnly:
                ps.Set(float(y0))
            if pe is not None and not pe.IsReadOnly:
                pe.Set(float(y1))
        except Exception:
            pass
    return ex


def _criar_extrusao_xz_com_furo(fdoc, x0, x1, z0, z1, fx0, fx1, fz0, fz1, y0, y1, ancorar_y_zero=False):
    """Cria extrusao retangular monolitica no plano XZ com abertura retangular interna (2 loops),
    evitando linhas de emenda na face da folha com visor.
    """
    if (x1 - x0) <= 1e-4 or (z1 - z0) <= 1e-4 or (y1 - y0) <= 1e-4 or (fx1 - fx0) <= 1e-4 or (fz1 - fz0) <= 1e-4:
        return None
    if not (fx0 > x0 + 1e-4 and fx1 < x1 - 1e-4 and fz0 > z0 + 1e-4 and fz1 < z1 - 1e-4):
        return _criar_extrusao_xz(fdoc, x0, x1, y0, y1, z0, z1, ancorar_y_zero=ancorar_y_zero)
    y_sp = 0.0 if ancorar_y_zero else float(y0)

    ca_ext = CurveArray()
    pe0 = XYZ(x0, y_sp, z0)
    pe1 = XYZ(x1, y_sp, z0)
    pe2 = XYZ(x1, y_sp, z1)
    pe3 = XYZ(x0, y_sp, z1)
    ca_ext.Append(Line.CreateBound(pe0, pe1))
    ca_ext.Append(Line.CreateBound(pe1, pe2))
    ca_ext.Append(Line.CreateBound(pe2, pe3))
    ca_ext.Append(Line.CreateBound(pe3, pe0))

    ca_int = CurveArray()
    pi0 = XYZ(fx0, y_sp, fz0)
    pi1 = XYZ(fx0, y_sp, fz1)
    pi2 = XYZ(fx1, y_sp, fz1)
    pi3 = XYZ(fx1, y_sp, fz0)
    ca_int.Append(Line.CreateBound(pi0, pi1))
    ca_int.Append(Line.CreateBound(pi1, pi2))
    ca_int.Append(Line.CreateBound(pi2, pi3))
    ca_int.Append(Line.CreateBound(pi3, pi0))

    caa = CurveArrArray()
    caa.Append(ca_ext)
    caa.Append(ca_int)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, y_sp, 0.0)))
    prof_init = max(1.0 * MM, float(y1 - y0))
    ex = fdoc.FamilyCreate.NewExtrusion(True, caa, sp, prof_init)
    if ex is not None and ancorar_y_zero:
        try:
            ps = ex.get_Parameter(BuiltInParameter.EXTRUSION_START_PARAM)
            pe = ex.get_Parameter(BuiltInParameter.EXTRUSION_END_PARAM)
            if ps is not None and not ps.IsReadOnly:
                ps.Set(float(y0))
            if pe is not None and not pe.IsReadOnly:
                pe.Set(float(y1))
        except Exception:
            pass
    return ex


def _criar_extrusao_capsula_xz(fdoc, hw, hh, y0, y1, furo_hw=None, furo_hh=None):
    """Cria extrusao em formato capsula/estadio no plano XZ (2 retas + 2 semicirculos),
    com furo interno opcional em formato capsula para puxador concha embutido.
    """
    r = float(hw)
    hf = float(hh)
    if r <= 1e-4 or hf <= 1e-4 or (y1 - y0) <= 1e-4:
        return None
    if hf <= r + 1e-4:
        if (
            furo_hw is not None
            and furo_hh is not None
            and float(furo_hw) > 1e-4
            and float(furo_hw) < r - 1e-4
            and float(furo_hh) < hf - 1e-4
        ):
            return _criar_extrusao_xz_com_furo(
                fdoc, -r, r, -hf, hf, -float(furo_hw), float(furo_hw), -float(furo_hh), float(furo_hh), y0, y1
            )
        return _criar_extrusao_xz(fdoc, -r, r, y0, y1, -hf, hf)

    y_sp = float(y0)
    h_reta = hf - r
    ca_ext = CurveArray()
    pe_tl = XYZ(-r, y_sp, h_reta)
    pe_bl = XYZ(-r, y_sp, -h_reta)
    pe_br = XYZ(r, y_sp, -h_reta)
    pe_tr = XYZ(r, y_sp, h_reta)
    ca_ext.Append(Line.CreateBound(pe_tl, pe_bl))
    ca_ext.Append(Arc.Create(pe_bl, pe_br, XYZ(0.0, y_sp, -hf)))
    ca_ext.Append(Line.CreateBound(pe_br, pe_tr))
    ca_ext.Append(Arc.Create(pe_tr, pe_tl, XYZ(0.0, y_sp, hf)))

    caa = CurveArrArray()
    caa.Append(ca_ext)

    if (
        furo_hw is not None
        and furo_hh is not None
        and float(furo_hw) > 1e-4
        and float(furo_hw) < r - 1e-4
        and float(furo_hh) < hf - 1e-4
    ):
        ri = float(furo_hw)
        hi = float(furo_hh)
        if hi > ri + 1e-4:
            hi_reta = hi - ri
            ca_int = CurveArray()
            pi_bl = XYZ(-ri, y_sp, -hi_reta)
            pi_tl = XYZ(-ri, y_sp, hi_reta)
            pi_tr = XYZ(ri, y_sp, hi_reta)
            pi_br = XYZ(ri, y_sp, -hi_reta)
            ca_int.Append(Line.CreateBound(pi_bl, pi_tl))
            ca_int.Append(Arc.Create(pi_tl, pi_tr, XYZ(0.0, y_sp, hi)))
            ca_int.Append(Line.CreateBound(pi_tr, pi_br))
            ca_int.Append(Arc.Create(pi_br, pi_bl, XYZ(0.0, y_sp, -hi)))
            caa.Append(ca_int)

    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, y_sp, 0.0)))
    prof_init = max(1.0 * MM, float(y1 - y0))
    return fdoc.FamilyCreate.NewExtrusion(True, caa, sp, prof_init)


def _criar_extrusao_poligono_xz(fdoc, pts_xz, y0, y1, ancorar_y_zero=False):
    if len(pts_xz) < 3 or (y1 - y0) <= 1e-4:
        return None
    y_sp = 0.0 if ancorar_y_zero else float(y0)
    ca = CurveArray()
    n = len(pts_xz)
    for i in range(n):
        xa, za = pts_xz[i]
        xb, zb = pts_xz[(i + 1) % n]
        pa = XYZ(float(xa), y_sp, float(za))
        pb = XYZ(float(xb), y_sp, float(zb))
        if pa.DistanceTo(pb) > 1e-4:
            ca.Append(Line.CreateBound(pa, pb))
    caa = CurveArrArray()
    caa.Append(ca)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, y_sp, 0.0)))
    prof_init = max(1.0 * MM, float(y1 - y0))
    ex = fdoc.FamilyCreate.NewExtrusion(True, caa, sp, prof_init)
    if ex is not None and ancorar_y_zero:
        try:
            ps = ex.get_Parameter(BuiltInParameter.EXTRUSION_START_PARAM)
            pe = ex.get_Parameter(BuiltInParameter.EXTRUSION_END_PARAM)
            if ps is not None and not ps.IsReadOnly:
                ps.Set(float(y0))
            if pe is not None and not pe.IsReadOnly:
                pe.Set(float(y1))
        except Exception:
            pass
    return ex


def _criar_extrusao_cilindro_xz(fdoc, cx, cz, raio, y0, y1):
    """Cria cilindro circular no plano XZ extrudado ao longo de +Y (rosetas e suportes redondos)."""
    r = float(raio)
    if r <= 1e-4 or (y1 - y0) <= 1e-4:
        return None
    ca = CurveArray()
    p_esq = XYZ(float(cx) - r, float(y0), float(cz))
    p_dir = XYZ(float(cx) + r, float(y0), float(cz))
    p_sup = XYZ(float(cx), float(y0), float(cz) + r)
    p_inf = XYZ(float(cx), float(y0), float(cz) - r)
    ca.Append(Arc.Create(p_esq, p_dir, p_sup))
    ca.Append(Arc.Create(p_dir, p_esq, p_inf))
    caa = CurveArrArray()
    caa.Append(ca)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, float(y0), 0.0)))
    return fdoc.FamilyCreate.NewExtrusion(True, caa, sp, float(y1 - y0))


def _criar_extrusao_poligono_xy(fdoc, pts_xy, z0, z1):
    """Extruda um poligono fechado no plano XY ao longo de +Z (respeitando profundidade minima > 1/32 pol.)."""
    dz = float(z1 - z0)
    if len(pts_xy) < 3 or dz <= 1e-4:
        return None
    if dz < 1.0 * MM:
        dz = 1.0 * MM
    ca = CurveArray()
    n = len(pts_xy)
    for i in range(n):
        xa, ya = pts_xy[i]
        xb, yb = pts_xy[(i + 1) % n]
        pa = XYZ(float(xa), float(ya), float(z0))
        pb = XYZ(float(xb), float(yb), float(z0))
        if pa.DistanceTo(pb) > 1e-4:
            ca.Append(Line.CreateBound(pa, pb))
    caa = CurveArrArray()
    caa.Append(ca)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0.0, 0.0, float(z0))))
    return fdoc.FamilyCreate.NewExtrusion(True, caa, sp, dz)


def _unir_geometrias_lista(target_doc, lista_extrusoes):
    """Une todos os pares de solidos adjacentes via JoinGeometryUtils para eliminar linhas de emenda."""
    validas = [e for e in (lista_extrusoes or []) if e is not None]
    n = len(validas)
    if n < 2:
        return
    for i in range(n):
        for j in range(i + 1, n):
            try:
                if not JoinGeometryUtils.AreElementsJoined(target_doc, validas[i], validas[j]):
                    JoinGeometryUtils.JoinGeometry(target_doc, validas[i], validas[j])
            except Exception:
                pass


def _nome_elemento(el):
    """Obtem o nome de qualquer Element/ElementType/FamilySymbol/Category com seguranca no IronPython."""
    if el is None:
        return u""
    try:
        nm = el.Name
        if nm is not None:
            return unicode(nm)
    except Exception:
        pass
    try:
        nm = Element.Name.__get__(el)
        if nm is not None:
            return unicode(nm)
    except Exception:
        pass
    for bip_attr in ("SYMBOL_NAME_PARAM", "ALL_MODEL_TYPE_NAME", "DATUM_TEXT"):
        try:
            bip = getattr(BuiltInParameter, bip_attr, None)
            if bip is not None:
                p = el.get_Parameter(bip)
                if p is not None and p.AsString():
                    return unicode(p.AsString())
        except Exception:
            pass
    return u""


def _obter_ou_criar_material(fdoc, nome, rgb, transp=0, smooth=50):
    mat = None
    for m in FilteredElementCollector(fdoc).OfClass(Material).ToElements():
        if _nome_elemento(m).lower() == unicode(nome).lower():
            mat = m
            break
    if mat is None:
        try:
            mid = Material.Create(fdoc, nome)
            mat = fdoc.GetElement(mid)
        except Exception:
            return None
    if mat is not None:
        try:
            col = Color(int(rgb[0]), int(rgb[1]), int(rgb[2]))
            mat.Color = col
            mat.Transparency = max(0, min(100, int(transp)))
            mat.Smoothness = max(0, min(100, int(smooth)))
            for fp in FilteredElementCollector(fdoc).OfClass(FillPatternElement).ToElements():
                pat = fp.GetFillPattern()
                if pat is not None and pat.IsSolidFill:
                    if transp == 0:
                        try:
                            mat.CutBackgroundPatternId = fp.Id
                            mat.CutBackgroundPatternColor = col
                        except Exception:
                            pass
                        try:
                            mat.CutForegroundPatternId = ElementId.InvalidElementId
                        except Exception:
                            pass
                    break
        except Exception:
            pass
    return mat


def _garantir_padrao_linha_tracejado(target_doc, nome_padrao=LINEPAT_GIRO_NOME, dash_mm=2.0, space_mm=1.4):
    """Localiza ou cria/atualiza um LinePatternElement tracejado no documento (em mm na escala do papel)."""
    lp_novo = None
    try:
        segs = NetList[LinePatternSegment]()
        segs.Add(LinePatternSegment(LinePatternSegmentType.Dash, float(dash_mm) * MM))
        segs.Add(LinePatternSegment(LinePatternSegmentType.Space, float(space_mm) * MM))
        lp_novo = LinePattern(nome_padrao)
        lp_novo.SetSegments(segs)
    except Exception:
        lp_novo = None

    for lpe in FilteredElementCollector(target_doc).OfClass(LinePatternElement).ToElements():
        if _nome_elemento(lpe).lower() == unicode(nome_padrao).lower():
            if lp_novo is not None:
                try:
                    lpe.SetLinePattern(lp_novo)
                except Exception:
                    pass
            return lpe
    if lp_novo is not None:
        try:
            return LinePatternElement.Create(target_doc, lp_novo)
        except Exception:
            pass
    for lpe in FilteredElementCollector(target_doc).OfClass(LinePatternElement).ToElements():
        nm = _nome_elemento(lpe).lower()
        if "dash" in nm or "tracejad" in nm or "ocult" in nm or "hidden" in nm:
            return lpe
    return None


def _garantir_subcategoria_tracejada(target_doc, nome_subcat, nome_padrao, cor_rgb=(55, 55, 55), cat_pai=None, dash_mm=2.0, space_mm=1.4):
    """Cria/configura uma subcategoria de linhas tracejadas com espessura 1."""
    try:
        if cat_pai is None:
            if target_doc.IsFamilyDocument:
                cat_pai = target_doc.OwnerFamily.FamilyCategory
            else:
                cat_pai = target_doc.Settings.Categories.get_Item(BuiltInCategory.OST_Doors)
        if cat_pai is None:
            return None
        sub = None
        for s in cat_pai.SubCategories:
            if _nome_elemento(s).lower() == unicode(nome_subcat).lower():
                sub = s
                break
        if sub is None:
            sub = target_doc.Settings.Categories.NewSubcategory(cat_pai, nome_subcat)
        if sub is not None:
            try:
                sub.LineColor = Color(int(cor_rgb[0]), int(cor_rgb[1]), int(cor_rgb[2]))
            except Exception:
                pass
            try:
                sub.SetLineWeight(1, GraphicsStyleType.Projection)
            except Exception:
                pass
            lpe = _garantir_padrao_linha_tracejado(target_doc, nome_padrao=nome_padrao, dash_mm=dash_mm, space_mm=space_mm)
            if lpe is not None:
                try:
                    sub.SetLinePatternId(lpe.Id, GraphicsStyleType.Projection)
                except Exception:
                    pass
        return sub
    except Exception:
        return None


def _garantir_subcategoria_giro_tracejada(target_doc, cat_pai=None):
    return _garantir_subcategoria_tracejada(
        target_doc, SUBCAT_GIRO_NOME, LINEPAT_GIRO_NOME, cor_rgb=(55, 55, 55), cat_pai=cat_pai, dash_mm=2.0, space_mm=1.4
    )


def _garantir_subcategoria_giro_tracejado_curto(target_doc, cat_pai=None):
    """Linha fina continua (peso 1) para os tracos geometricos curtos do arco 2D das janelas."""
    try:
        if cat_pai is None:
            if target_doc.IsFamilyDocument:
                cat_pai = target_doc.OwnerFamily.FamilyCategory
            else:
                cat_pai = target_doc.Settings.Categories.get_Item(BuiltInCategory.OST_Windows)
        if cat_pai is None:
            return None
        nome_subcat = u"AutoBIM - Giro Tracejado Curto"
        sub = None
        for s in cat_pai.SubCategories:
            if _nome_elemento(s).lower() == nome_subcat.lower():
                sub = s
                break
        if sub is None:
            sub = target_doc.Settings.Categories.NewSubcategory(cat_pai, nome_subcat)
        if sub is not None:
            try:
                sub.LineColor = Color(55, 55, 55)
            except Exception:
                pass
            try:
                sub.SetLineWeight(1, GraphicsStyleType.Projection)
            except Exception:
                pass
            try:
                solid_id = LinePatternElement.GetSolidPatternId()
                if solid_id is not None:
                    sub.SetLinePatternId(solid_id, GraphicsStyleType.Projection)
            except Exception:
                pass
        return sub
    except Exception:
        return None


def _garantir_subcategoria_proj_abertura_tracejada(target_doc, cat_pai=None):
    return _garantir_subcategoria_tracejada(
        target_doc, SUBCAT_PROJ_NOME, LINEPAT_PROJ_NOME, cor_rgb=(70, 70, 70), cat_pai=cat_pai, dash_mm=2.2, space_mm=1.6
    )


def _garantir_subcategoria_seta_solida(target_doc, cat_pai=None):
    """Cria/configura subcategoria de linha continua fina (peso 1) para setas de abertura."""
    try:
        if cat_pai is None:
            if target_doc.IsFamilyDocument:
                cat_pai = target_doc.OwnerFamily.FamilyCategory
            else:
                cat_pai = target_doc.Settings.Categories.get_Item(BuiltInCategory.OST_Windows)
        if cat_pai is None:
            return None
        nome_subcat = u"AutoBIM - Seta Abertura"
        sub = None
        for s in cat_pai.SubCategories:
            if _nome_elemento(s).lower() == nome_subcat.lower():
                sub = s
                break
        if sub is None:
            sub = target_doc.Settings.Categories.NewSubcategory(cat_pai, nome_subcat)
        if sub is not None:
            try:
                sub.LineColor = Color(55, 55, 55)
            except Exception:
                pass
            try:
                sub.SetLineWeight(1, GraphicsStyleType.Projection)
            except Exception:
                pass
            try:
                solid_id = LinePatternElement.GetSolidPatternId()
                if solid_id is not None:
                    sub.SetLinePatternId(solid_id, GraphicsStyleType.Projection)
            except Exception:
                pass
        return sub
    except Exception:
        return None


def _obter_subcategoria(fdoc, nomes_possiveis):
    try:
        cat = fdoc.OwnerFamily.FamilyCategory
        if cat is None:
            return None
        alvos = [unicode(n).lower() for n in nomes_possiveis]
        for sub in cat.SubCategories:
            sn = _nome_elemento(sub).lower()
            for a in alvos:
                if a in sn:
                    return sub
    except Exception:
        pass
    return None


def _criar_param_material(fdoc, nome, mat_default=None, is_instance=False):
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        try:
            fp = fm.AddParameter(nome, GroupTypeId.Materials, SpecTypeId.Reference.Material, bool(is_instance))
        except Exception:
            try:
                fp = fm.AddParameter(nome, BuiltInParameterGroup.PG_MATERIALS, ParameterType.Material, bool(is_instance))
            except Exception:
                fp = None
    if fp is not None and mat_default is not None:
        try:
            fm.Set(fp, mat_default.Id)
        except Exception:
            pass
    return fp


def _obter_grupo_forge(grupo_tipo="geometry"):
    """Mapeia nomes logicos de grupo de parametro para ForgeTypeId (Revit 2022-2026).
    Para 'other' ('Outros'), retorna ForgeTypeId(u'') evitando cair em Cotas (Geometry).
    """
    if grupo_tipo == "other":
        ft_cls = globals().get("ForgeTypeId", None)
        if ft_cls is not None and callable(ft_cls):
            try:
                return ft_cls(u"")
            except Exception:
                pass
        return getattr(GroupTypeId, "Other", GroupTypeId.Geometry)
    if grupo_tipo == "construction":
        return GroupTypeId.Construction
    if grupo_tipo == "constraints":
        return getattr(GroupTypeId, "Constraints", GroupTypeId.Geometry)
    if grupo_tipo == "graphics":
        return GroupTypeId.Graphics
    if grupo_tipo == "visibility":
        return getattr(GroupTypeId, "Visibility", GroupTypeId.Graphics)
    if grupo_tipo == "data":
        return getattr(GroupTypeId, "Data", GroupTypeId.Geometry)
    if grupo_tipo == "text":
        return getattr(GroupTypeId, "Text", GroupTypeId.Geometry)
    return GroupTypeId.Geometry


def _obter_grupo_legado(grupo_tipo="geometry"):
    mapa = {
        "geometry": "PG_GEOMETRY",
        "construction": "PG_CONSTRUCTION",
        "constraints": "PG_CONSTRAINTS",
        "graphics": "PG_GRAPHICS",
        "visibility": "PG_VISIBILITY",
        "data": "PG_DATA",
        "text": "PG_TEXT",
        "other": "INVALID",
    }
    attr_old = mapa.get(grupo_tipo, "PG_GEOMETRY")
    return getattr(BuiltInParameterGroup, attr_old, BuiltInParameterGroup.PG_GEOMETRY)


def _criar_param_comprimento(fdoc, nome, valor_ft, grupo_tipo="geometry", is_instance=False, formula_str=None):
    """Cria parametro de Comprimento editavel e aplica valor + formula opcional."""
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        for tentativa in range(3):
            try:
                if tentativa == 0:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, SpecTypeId.Length, inst_flag)
                    break
                elif tentativa == 1:
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Length, inst_flag)
                    break
                else:
                    fp = fm.AddParameter(nome, GroupTypeId.Geometry, SpecTypeId.Length, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, float(valor_ft))
        except Exception:
            pass
        if formula_str:
            try:
                fm.SetFormula(fp, unicode(formula_str))
            except Exception:
                pass
    return fp


def _criar_param_angulo(fdoc, nome, valor_rad, grupo_tipo="graphics", is_instance=True, formula_str=None):
    """Cria parametro de Angulo (radianos internos) e aplica valor + formula opcional."""
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        spec_ang = getattr(SpecTypeId, "Angle", None) if "SpecTypeId" in globals() else None
        for tentativa in range(3):
            try:
                if tentativa == 0 and spec_ang is not None:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, spec_ang, inst_flag)
                    break
                elif tentativa == 1 and "ParameterType" in globals():
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Angle, inst_flag)
                    break
                elif spec_ang is not None:
                    fp = fm.AddParameter(nome, GroupTypeId.Geometry, spec_ang, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, float(valor_rad))
        except Exception:
            pass
        if formula_str:
            try:
                fm.SetFormula(fp, unicode(formula_str))
            except Exception:
                pass
    return fp


def _criar_param_inteiro(fdoc, nome, valor_int, is_instance=False, grupo_tipo="construction"):
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        for tentativa in range(3):
            try:
                if tentativa == 0:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, SpecTypeId.Int.Integer, inst_flag)
                    break
                elif tentativa == 1:
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Integer, inst_flag)
                    break
                else:
                    fp = fm.AddParameter(nome, GroupTypeId.Construction, SpecTypeId.Int.Integer, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, int(valor_int))
        except Exception:
            pass
    return fp


def _criar_param_booleano(fdoc, nome, grupo_tipo="construction", valor_padrao=True, is_instance=False):
    fm = fdoc.FamilyManager
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            return p
    fp = None
    inst_flag = bool(is_instance)
    for tentativa in range(3):
        try:
            if tentativa == 0:
                grp = _obter_grupo_forge(grupo_tipo)
                fp = fm.AddParameter(nome, grp, SpecTypeId.Boolean.YesNo, inst_flag)
                break
            elif tentativa == 1:
                grp_old = _obter_grupo_legado(grupo_tipo)
                fp = fm.AddParameter(nome, grp_old, ParameterType.YesNo, inst_flag)
                break
            else:
                fp = fm.AddParameter(nome, GroupTypeId.Construction, SpecTypeId.Boolean.YesNo, inst_flag)
                break
        except Exception:
            continue
    if fp is not None:
        try:
            fm.Set(fp, 1 if valor_padrao else 0)
        except Exception:
            pass
    return fp


def _criar_param_area(fdoc, nome, valor_ft2=0.0, grupo_tipo="geometry", is_instance=False, formula_str=None):
    """Cria parametro de Area (SpecTypeId.Area / ParameterType.Area) e aplica valor + formula opcional."""
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        spec_area = getattr(SpecTypeId, "Area", None) if "SpecTypeId" in globals() else None
        for tentativa in range(3):
            try:
                if tentativa == 0 and spec_area is not None:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, spec_area, inst_flag)
                    break
                elif tentativa == 1 and "ParameterType" in globals():
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Area, inst_flag)
                    break
                elif spec_area is not None:
                    fp = fm.AddParameter(nome, GroupTypeId.Geometry, spec_area, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, float(valor_ft2))
        except Exception:
            pass
        if formula_str:
            try:
                fm.SetFormula(fp, unicode(formula_str))
            except Exception:
                pass
    return fp


def _criar_param_numero(fdoc, nome, valor_num=0.0, grupo_tipo="data", is_instance=False, formula_str=None):
    """Cria parametro Numerico (SpecTypeId.Number / ParameterType.Number) e aplica valor + formula opcional."""
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        spec_num = getattr(SpecTypeId, "Number", None) if "SpecTypeId" in globals() else None
        for tentativa in range(3):
            try:
                if tentativa == 0 and spec_num is not None:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, spec_num, inst_flag)
                    break
                elif tentativa == 1 and "ParameterType" in globals():
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Number, inst_flag)
                    break
                elif spec_num is not None:
                    fp = fm.AddParameter(nome, GroupTypeId.Geometry, spec_num, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, float(valor_num))
        except Exception:
            pass
        if formula_str:
            try:
                fm.SetFormula(fp, unicode(formula_str))
            except Exception:
                pass
    return fp


def _criar_param_texto(fdoc, nome, valor_txt=u"", grupo_tipo="text", is_instance=False):
    """Cria parametro de Texto (SpecTypeId.String.Text / ParameterType.Text) e aplica valor."""
    fm = fdoc.FamilyManager
    fp = None
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            fp = p
            break
    if fp is None:
        inst_flag = bool(is_instance)
        spec_str = getattr(SpecTypeId, "String", None) if "SpecTypeId" in globals() else None
        spec_txt = getattr(spec_str, "Text", None) if spec_str is not None else None
        for tentativa in range(3):
            try:
                if tentativa == 0 and spec_txt is not None:
                    grp = _obter_grupo_forge(grupo_tipo)
                    fp = fm.AddParameter(nome, grp, spec_txt, inst_flag)
                    break
                elif tentativa == 1 and "ParameterType" in globals():
                    grp_l = _obter_grupo_legado(grupo_tipo)
                    fp = fm.AddParameter(nome, grp_l, ParameterType.Text, inst_flag)
                    break
                elif spec_txt is not None:
                    fp = fm.AddParameter(nome, GroupTypeId.Geometry, spec_txt, inst_flag)
                    break
            except Exception:
                continue
    if fp is not None:
        try:
            fm.Set(fp, unicode(valor_txt))
        except Exception:
            pass
    return fp


def _criar_param_visibilidade(fdoc, nome):
    fm = fdoc.FamilyManager
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            return p
    try:
        return fm.AddParameter(nome, GroupTypeId.Visibility, SpecTypeId.Boolean.YesNo, False)
    except Exception:
        try:
            return fm.AddParameter(nome, BuiltInParameterGroup.PG_VISIBILITY, ParameterType.YesNo, False)
        except Exception:
            return None


def _criar_param_tipo_familia(fdoc, nome, cat_alvo, is_instance=False):
    """Cria parametro de tipo de familia aninhada (Category) compativel com Revit 2021-2026."""
    fm = fdoc.FamilyManager
    for p in fm.Parameters:
        if p.Definition.Name == nome:
            return p
    if cat_alvo is None:
        return None
    inst_flag = bool(is_instance)
    try:
        return fm.AddParameter(nome, GroupTypeId.Construction, cat_alvo, inst_flag)
    except Exception:
        pass
    try:
        return fm.AddParameter(nome, GroupTypeId.Construction, cat_alvo.Id, inst_flag)
    except Exception:
        pass
    try:
        return fm.AddParameter(nome, GroupTypeId.Data, cat_alvo, inst_flag)
    except Exception:
        pass
    try:
        return fm.AddParameter(nome, BuiltInParameterGroup.PG_CONSTRUCTION, cat_alvo, inst_flag)
    except Exception:
        return None


def _inserir_instancia_aninhada(fdoc, pt, sym, v_plan=None):
    """Insere FamilyInstance aninhada com fallback de GenLevel caso o template exija nivel."""
    if sym is None:
        return None
    try:
        if not sym.IsActive:
            sym.Activate()
    except Exception:
        pass
    try:
        return fdoc.FamilyCreate.NewFamilyInstance(pt, sym, StructuralType.NonStructural)
    except Exception:
        pass
    try:
        lvl = getattr(v_plan, "GenLevel", None) if v_plan is not None else None
        if lvl is not None:
            return fdoc.FamilyCreate.NewFamilyInstance(pt, sym, lvl, StructuralType.NonStructural)
    except Exception:
        pass
    return None


def _associar_param_elemento(fdoc, elem, param_elem_ou_bip, fam_param):
    if elem is None or fam_param is None:
        return False
    try:
        if isinstance(param_elem_ou_bip, Parameter):
            p = param_elem_ou_bip
        elif isinstance(param_elem_ou_bip, (type(u""), str)):
            p = elem.LookupParameter(unicode(param_elem_ou_bip))
            if p is None and hasattr(elem, "get_Parameter"):
                try:
                    p = elem.get_Parameter(param_elem_ou_bip)
                except Exception:
                    p = None
        else:
            p = elem.get_Parameter(param_elem_ou_bip)
        if p is not None and not p.IsReadOnly:
            if not hasattr(fdoc.FamilyManager, "CanElementParameterBeAssociated") or fdoc.FamilyManager.CanElementParameterBeAssociated(p):
                fdoc.FamilyManager.AssociateElementParameterToFamilyParameter(p, fam_param)
                return True
    except Exception:
        pass
    return False


def _associar_tipo_instancia_aninhada(fdoc, inst, fam_param):
    """Associa o parametro de tipo de uma FamilyInstance aninhada ao parametro de familia."""
    if inst is None or fam_param is None:
        return False
    for bip_name in ("ELEM_FAMILY_AND_TYPE_PARAM", "ELEM_TYPE_PARAM"):
        bip = getattr(BuiltInParameter, bip_name, None)
        if bip is not None and _associar_param_elemento(fdoc, inst, bip, fam_param):
            return True
    return False


def _associar_extrusao_y(fdoc, extr, p_y0, p_y1):
    """Associa EXTRUSION_START_PARAM e EXTRUSION_END_PARAM aos parametros de profundidade."""
    if extr is None:
        return
    if p_y0 is not None:
        _associar_param_elemento(fdoc, extr, BuiltInParameter.EXTRUSION_START_PARAM, p_y0)
    if p_y1 is not None:
        _associar_param_elemento(fdoc, extr, BuiltInParameter.EXTRUSION_END_PARAM, p_y1)


def _associar_visibilidade(fdoc, elem, p_vis):
    if elem is None or p_vis is None:
        return
    _associar_param_elemento(fdoc, elem, BuiltInParameter.IS_VISIBLE_PARAM, p_vis)


def _ocultar_total_em_planta(extr):
    """Oculta solido 3D da porta na vista de Planta (projecao e plano de corte a 1,20 m)."""
    if extr is None:
        return
    try:
        vis = extr.GetVisibility()
        vis.IsShownInTopBottom = False
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = False
        except Exception:
            pass
        extr.SetVisibility(vis)
    except Exception:
        pass


def _marcar_familia_compartilhada(fdoc):
    """Define a subfamilia como compartilhada (FAMILY_SHARED = 1) para usar o plano de corte real da planta do projeto."""
    try:
        fam = fdoc.OwnerFamily
        if fam is not None:
            ps = fam.get_Parameter(BuiltInParameter.FAMILY_SHARED)
            if ps is not None and not ps.IsReadOnly:
                ps.Set(1)
    except Exception:
        pass


def _definir_visibilidade_apenas_corte_yz(elem):
    """Exibe curva simbolica apenas em Cortes/Elevacoes Laterais (Left/Right)."""
    if elem is None:
        return
    try:
        vis = elem.GetVisibility()
        vis.IsShownInTopBottom = False
        vis.IsShownInFrontBack = False
        vis.IsShownInLeftRight = True
        if hasattr(vis, "IsShownInPlanRCPCut"):
            vis.IsShownInPlanRCPCut = False
        elem.SetVisibility(vis)
    except Exception:
        pass


def _mostrar_apenas_corte_em_planta(extr):
    """Mantem montantes verticais do marco visiveis em 3D/Elevacoes e cortados em Planta."""
    if extr is None:
        return
    try:
        vis = extr.GetVisibility()
        vis.IsShownInTopBottom = False
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = True
        except Exception:
            pass
        extr.SetVisibility(vis)
    except Exception:
        pass


def _mostrar_corte_apenas_nivel_alto(extr):
    """Guarnicoes verticais em Planta/3D: ocultas nos niveis Baixo/Medio e visiveis apenas no Alto."""
    if extr is None:
        return
    try:
        vis = extr.GetVisibility()
        vis.IsShownInTopBottom = False
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = True
        except Exception:
            pass
        vis.IsShownInCoarse = False
        vis.IsShownInMedium = False
        vis.IsShownInFine = True
        extr.SetVisibility(vis)
    except Exception:
        pass


def _mostrar_planta_projecao_nivel_alto(elem):
    """Guarnicoes verticais em subfamilia aninhada: projecao visivel em Planta e 3D apenas no Alto."""
    if elem is None:
        return
    try:
        vis = elem.GetVisibility()
        vis.IsShownInTopBottom = True
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = True
        except Exception:
            pass
        vis.IsShownInCoarse = False
        vis.IsShownInMedium = False
        vis.IsShownInFine = True
        elem.SetVisibility(vis)
    except Exception:
        pass


def _ocultar_planta_apenas_nivel_alto(extr):
    """Travessa superior da guarnicao: oculta em Planta e visivel em 3D/Elevacao apenas no Alto."""
    if extr is None:
        return
    try:
        vis = extr.GetVisibility()
        vis.IsShownInTopBottom = False
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = False
        except Exception:
            pass
        vis.IsShownInCoarse = False
        vis.IsShownInMedium = False
        vis.IsShownInFine = True
        extr.SetVisibility(vis)
    except Exception:
        pass


def _definir_visibilidade_apenas_elevacao_xz(elem):
    """Configura linhas simbolicas verticais para aparecer apenas em vistas frontais/posteriores."""
    if elem is None:
        return
    try:
        vis = elem.GetVisibility()
        vis.IsShownInTopBottom = False
        vis.IsShownInFrontBack = True
        vis.IsShownInLeftRight = False
        vis.IsShownInCoarse = True
        vis.IsShownInMedium = True
        vis.IsShownInFine = True
        elem.SetVisibility(vis)
    except Exception:
        pass


def _aplicar_mat_e_subcat(fdoc, elem, fam_param, mat_default=None, subcat=None, modo_planta="normal"):
    if elem is None:
        return
    if subcat is not None:
        try:
            elem.Subcategory = subcat
        except Exception:
            pass
    if modo_planta == "ocultar_total":
        _ocultar_total_em_planta(elem)
    elif modo_planta == "apenas_corte":
        _mostrar_apenas_corte_em_planta(elem)
    elif modo_planta == "corte_alto":
        _mostrar_corte_apenas_nivel_alto(elem)
    elif modo_planta == "projecao_alto":
        _mostrar_planta_projecao_nivel_alto(elem)
    elif modo_planta == "ocultar_planta_alto":
        _ocultar_planta_apenas_nivel_alto(elem)
    try:
        p = elem.get_Parameter(BuiltInParameter.MATERIAL_ID_PARAM)
        if p is not None and not p.IsReadOnly:
            if mat_default is not None:
                try:
                    p.Set(mat_default.Id)
                except Exception:
                    pass
            if fam_param is not None:
                fdoc.FamilyManager.AssociateElementParameterToFamilyParameter(p, fam_param)
    except Exception:
        pass


def _encontrar_vistas_alinhamento(fdoc):
    """Retorna (v_plan, v_elev_frontal) garantindo elevacao perpendicular a parede (Normal Y)."""
    v_plan = None
    v_elev_y = None
    v_elev_any = None
    for v in FilteredElementCollector(fdoc).OfClass(View).ToElements():
        if getattr(v, "IsTemplate", False):
            continue
        if v.ViewType == ViewType.FloorPlan and v_plan is None:
            v_plan = v
        elif v.ViewType == ViewType.Elevation:
            if v_elev_any is None:
                v_elev_any = v
            vdir = getattr(v, "ViewDirection", None)
            if vdir is not None and abs(abs(vdir.Y) - 1.0) < 0.05 and v_elev_y is None:
                v_elev_y = v
    return (v_plan, v_elev_y if v_elev_y is not None else v_elev_any)


def _encontrar_vista_lateral_x(fdoc):
    """Retorna elevacao lateral (Left/Right, Normal X) para alinhamento de extrusoes no plano YZ."""
    for v in FilteredElementCollector(fdoc).OfClass(View).ToElements():
        if getattr(v, "IsTemplate", False):
            continue
        if v.ViewType == ViewType.Elevation:
            vdir = getattr(v, "ViewDirection", None)
            if vdir is not None and abs(abs(vdir.X) - 1.0) < 0.05:
                try:
                    dl = getattr(ViewDetailLevel, "Fine", None)
                    if dl is not None and hasattr(v, "DetailLevel"):
                        v.DetailLevel = dl
                except Exception:
                    pass
                return v
    return None


def _obter_sketch_plane_planta(fdoc, v_plan):
    sp = getattr(v_plan, "SketchPlane", None) if v_plan is not None else None
    if sp is not None:
        return sp
    try:
        for s in FilteredElementCollector(fdoc).OfClass(SketchPlane).ToElements():
            pl = s.GetPlane()
            if abs(pl.Normal.Z) > 0.99 and abs(pl.Origin.Z) < 1e-3:
                return s
    except Exception:
        pass
    try:
        if v_plan is not None and getattr(v_plan, "GenLevel", None) is not None:
            return SketchPlane.Create(fdoc, v_plan.GenLevel.GetPlaneReference())
    except Exception:
        pass
    try:
        return SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
    except Exception:
        return None


def _obter_sketch_plane_elevacao_frontal(fdoc):
    """Localiza o ReferencePlane central paralelo a parede (Y=0) para linhas simbolicas em Cortes/Elevacoes."""
    try:
        for rp in FilteredElementCollector(fdoc).OfClass(ReferencePlane).ToElements():
            n = rp.Normal
            b = rp.BubbleEnd
            if abs(abs(n.Y) - 1.0) < 0.05 and abs(b.Y) < 0.05:
                return SketchPlane.Create(fdoc, rp.GetReference())
    except Exception:
        pass
    try:
        return SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ.Zero))
    except Exception:
        return None


def _criar_regiao_mascara_poligono_2d(fdoc, sp, v_plan, pts_xy, sub_panel=None):
    """Cria uma MaskingRegion 2D branca no plano XY para qualquer poligono fechado."""
    if NetList is None or not pts_xy or len(pts_xy) < 3:
        return None
    cl = CurveLoop()
    n = len(pts_xy)
    for i in range(n):
        xa, ya = pts_xy[i]
        xb, yb = pts_xy[(i + 1) % n]
        pa = XYZ(float(xa), float(ya), 0.0)
        pb = XYZ(float(xb), float(yb), 0.0)
        if pa.DistanceTo(pb) > 1e-4:
            cl.Append(Line.CreateBound(pa, pb))
    loops = NetList[CurveLoop]()
    loops.Add(cl)

    reg = None
    if hasattr(FilledRegion, "CreateMaskingRegion"):
        try:
            reg = FilledRegion.CreateMaskingRegion(fdoc, sp, loops)
        except Exception:
            reg = None
        if reg is None and v_plan is not None:
            try:
                reg = FilledRegion.CreateMaskingRegion(fdoc, v_plan.Id, loops)
            except Exception:
                reg = None

    if reg is not None:
        try:
            vis = reg.GetVisibility()
            vis.IsShownInTopBottom = True
            vis.IsShownInFrontBack = False
            vis.IsShownInLeftRight = False
            reg.SetVisibility(vis)
        except Exception:
            pass
        if sub_panel is not None:
            try:
                gs = sub_panel.GetGraphicsStyle(GraphicsStyleType.Projection)
                if gs is not None:
                    reg.SetLineStyleId(gs.Id)
            except Exception:
                pass
    return reg


def _criar_regiao_mascara_folha_2d(fdoc, sp, v_plan, rect_xy, sub_panel=None):
    """Cria uma MaskingRegion 2D branca no plano XY para vistas em Planta."""
    x0, y0, x1, y1 = rect_xy
    return _criar_regiao_mascara_poligono_2d(
        fdoc, sp, v_plan, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], sub_panel=sub_panel
    )


def _aplicar_subcat_curva(el, subcat):
    """Aplica o GraphicsStyle de projecao da subcategoria em SymbolicCurve/CurveElement."""
    if el is None or subcat is None:
        return False
    gs = None
    try:
        gs = subcat.GetGraphicsStyle(GraphicsStyleType.Projection)
    except Exception:
        gs = None
    if gs is not None:
        try:
            el.Subcategory = gs
            return True
        except Exception:
            pass
        try:
            el.LineStyle = gs
            return True
        except Exception:
            pass
    try:
        el.Subcategory = subcat
        return True
    except Exception:
        return False


def _desenhar_simbologia_planta_2d(fdoc, v_plan, simb_2d, sub_panel, sub_swing_dashed, p_vis_planta=None):
    """Desenha apenas a simbologia 2D de Planta (MaskingRegion + arcos/trilhos/setas tracejadas)."""
    sp = _obter_sketch_plane_planta(fdoc, v_plan)
    if sp is None or not simb_2d:
        return

    def _sc(crv, subcat=None):
        try:
            el = fdoc.FamilyCreate.NewSymbolicCurve(crv, sp)
            if el is not None and subcat is not None:
                _aplicar_subcat_curva(el, subcat)
            return el
        except Exception:
            return None

    polys = simb_2d.get("folhas_polys") or []
    if polys:
        for pts_xy in polys:
            reg = _criar_regiao_mascara_poligono_2d(fdoc, sp, v_plan, pts_xy, sub_panel)
            if reg is not None:
                _associar_visibilidade(fdoc, reg, p_vis_planta)
            else:
                n = len(pts_xy)
                for i in range(n):
                    xa, ya = pts_xy[i]
                    xb, yb = pts_xy[(i + 1) % n]
                    el_b = _sc(Line.CreateBound(XYZ(xa, ya, 0.0), XYZ(xb, yb, 0.0)), sub_panel)
                    _associar_visibilidade(fdoc, el_b, p_vis_planta)
    else:
        rect = simb_2d["folha_rect"]
        reg = _criar_regiao_mascara_folha_2d(fdoc, sp, v_plan, rect, sub_panel)
        if reg is not None:
            _associar_visibilidade(fdoc, reg, p_vis_planta)
        else:
            x0, y0, x1, y1 = rect
            p0, p1, p2, p3 = XYZ(x0, y0, 0.0), XYZ(x1, y0, 0.0), XYZ(x1, y1, 0.0), XYZ(x0, y1, 0.0)
            for seg in (
                Line.CreateBound(p0, p1),
                Line.CreateBound(p1, p2),
                Line.CreateBound(p2, p3),
                Line.CreateBound(p3, p0),
            ):
                el_b = _sc(seg, sub_panel)
                _associar_visibilidade(fdoc, el_b, p_vis_planta)

    for pa_t, pb_t in simb_2d.get("linhas_planta_tracejadas") or []:
        pa_xyz = XYZ(float(pa_t[0]), float(pa_t[1]), 0.0)
        pb_xyz = XYZ(float(pb_t[0]), float(pb_t[1]), 0.0)
        if pa_xyz.DistanceTo(pb_xyz) > 1e-4:
            el_t = _sc(Line.CreateBound(pa_xyz, pb_xyz), sub_swing_dashed)
            _associar_visibilidade(fdoc, el_t, p_vis_planta)

    arcos = simb_2d.get("arcos") or ([simb_2d["arco"]] if simb_2d.get("arco") is not None else [])
    for pa, pb, pm in arcos:
        arc = Arc.Create(XYZ(pa[0], pa[1], 0.0), XYZ(pb[0], pb[1], 0.0), XYZ(pm[0], pm[1], 0.0))
        el_arc = _sc(arc, sub_swing_dashed)
        _associar_visibilidade(fdoc, el_arc, p_vis_planta)

    if simb_2d.get("seta") is not None:
        sa, sb = simb_2d["seta"]
        el_s = _sc(Line.CreateBound(XYZ(sa[0], sa[1], 0.0), XYZ(sb[0], sb[1], 0.0)), sub_swing_dashed)
        _associar_visibilidade(fdoc, el_s, p_vis_planta)
        dx_s = float(sb[0]) - float(sa[0])
        dy_s = float(sb[1]) - float(sa[1])
        comp_s = math.hypot(dx_s, dy_s)
        if comp_s > 1e-4:
            ux, uy = dx_s / comp_s, dy_s / comp_s
            tam_p = 2.0 * CM
            for sgn in (1.0, -1.0):
                px = float(sb[0]) - tam_p * (ux * 0.7071 - sgn * uy * 0.7071)
                py = float(sb[1]) - tam_p * (uy * 0.7071 + sgn * ux * 0.7071)
                el_p = _sc(Line.CreateBound(XYZ(float(sb[0]), float(sb[1]), 0.0), XYZ(px, py, 0.0)), sub_swing_dashed)
                _associar_visibilidade(fdoc, el_p, p_vis_planta)


def _desenhar_projecao_elevacao_porta(fdoc, simb_2d, sub_proj_elev, p_vis_elev=None):
    """Desenha as linhas tracejadas de projecao de abertura ('V' ABNT) no SketchPlane frontal Y=0 da hospedeira."""
    linhas_elev = (simb_2d or {}).get("linhas_elevacao") or []
    if not linhas_elev:
        return
    sp_xz = _obter_sketch_plane_elevacao_frontal(fdoc)
    if sp_xz is None:
        return
    for (xa, za), (xb, zb) in linhas_elev:
        pa_e = XYZ(float(xa), 0.0, float(za))
        pb_e = XYZ(float(xb), 0.0, float(zb))
        if pa_e.DistanceTo(pb_e) > 1e-4:
            try:
                el_v = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa_e, pb_e), sp_xz)
                if el_v is not None:
                    _aplicar_subcat_curva(el_v, sub_proj_elev)
                    _definir_visibilidade_apenas_elevacao_xz(el_v)
                    _associar_visibilidade(fdoc, el_v, p_vis_elev)
            except Exception:
                pass


def _desenhar_simbologia_2d_porta(
    fdoc,
    v_plan,
    simb_2d,
    sub_panel,
    sub_swing_dashed,
    sub_proj_elev=None,
    p_vis_planta=None,
    p_vis_elev=None,
):
    _desenhar_simbologia_planta_2d(fdoc, v_plan, simb_2d, sub_panel, sub_swing_dashed, p_vis_planta=p_vis_planta)
    _desenhar_projecao_elevacao_porta(
        fdoc, simb_2d, sub_proj_elev if sub_proj_elev is not None else sub_swing_dashed, p_vis_elev=p_vis_elev
    )


def _definir_dimensoes_tipo(fdoc, categoria, w_m_ou_ft, h_m_ou_ft, sill_m=None, em_pes=False, w_bruto_ft=None, h_bruto_ft=None):
    fm = fdoc.FamilyManager
    bips_w = [BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH]
    bips_h = [BuiltInParameter.DOOR_HEIGHT, BuiltInParameter.WINDOW_HEIGHT]
    bips_rw = [BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM]
    bips_rh = [BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM]

    w_val = float(w_m_ou_ft) if em_pes else (float(w_m_ou_ft) * FT)
    h_val = float(h_m_ou_ft) if em_pes else (float(h_m_ou_ft) * FT)

    for p in fm.Parameters:
        try:
            bip = p.Definition.BuiltInParameter
        except Exception:
            bip = None
        pname = p.Definition.Name.lower()
        try:
            if bip in bips_w or pname in ("width", "largura"):
                fm.Set(p, w_val)
            elif bip in bips_h or pname in ("height", "altura"):
                fm.Set(p, h_val)
            elif w_bruto_ft is not None and (bip in bips_rw or "rough width" in pname or "largura bruta" in pname):
                fm.Set(p, float(w_bruto_ft))
            elif h_bruto_ft is not None and (bip in bips_rh or "rough height" in pname or "altura bruta" in pname):
                fm.Set(p, float(h_bruto_ft))
            elif sill_m is not None and (bip == BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM or "peitoril" in pname or "sill" in pname):
                fm.Set(p, float(sill_m) * FT)
        except Exception:
            pass


# ==============================================================================
# ESQUELETO PARAMETRICO (PLANOS DE REFERENCIA, COTAS E ALINHAMENTOS)
# ==============================================================================

def _preparar_vistas_alinhamento(target_doc, v_plan, v_elev):
    """Garante nivel de detalhe Alto e SketchPlane ativo nas vistas antes de alinhar elementos."""
    for v in (v_plan, v_elev):
        if v is None:
            continue
        try:
            dl = getattr(ViewDetailLevel, "Fine", None)
            if dl is not None and hasattr(v, "DetailLevel"):
                v.DetailLevel = dl
        except Exception:
            pass
    if v_elev is not None:
        try:
            if getattr(v_elev, "SketchPlane", None) is None:
                sp_e = _obter_sketch_plane_elevacao_frontal(target_doc)
                if sp_e is not None:
                    v_elev.SketchPlane = sp_e
        except Exception:
            pass


def _obter_planos_origem(target_doc, v_plan, v_elev):
    """Localiza/fixa os ReferencePlanes centrais (X=0, Y=0) e cria/localiza o plano base Z=0."""
    _preparar_vistas_alinhamento(target_doc, v_plan, v_elev)
    rp_cx = None
    rp_cy = None
    rp_cz = None
    for rp in FilteredElementCollector(target_doc).OfClass(ReferencePlane).ToElements():
        try:
            n = rp.Normal
            b = rp.BubbleEnd
            if rp_cx is None and abs(abs(n.X) - 1.0) < 0.05 and abs(b.X) < 1e-3:
                rp_cx = rp
            elif rp_cy is None and abs(abs(n.Y) - 1.0) < 0.05 and abs(b.Y) < 1e-3:
                rp_cy = rp
            elif rp_cz is None and abs(abs(n.Z) - 1.0) < 0.05 and abs(b.Z) < 1e-3:
                rp_cz = rp
        except Exception:
            pass

    criou_novo = False
    if rp_cx is None and v_plan is not None:
        try:
            rp_cx = target_doc.FamilyCreate.NewReferencePlane(
                XYZ(0.0, -5.0, 0.0), XYZ(0.0, 5.0, 0.0), XYZ.BasisZ, v_plan
            )
            criou_novo = True
        except Exception:
            rp_cx = None
    if rp_cy is None and v_plan is not None:
        try:
            rp_cy = target_doc.FamilyCreate.NewReferencePlane(
                XYZ(-5.0, 0.0, 0.0), XYZ(5.0, 0.0, 0.0), XYZ.BasisZ, v_plan
            )
            criou_novo = True
        except Exception:
            rp_cy = None
    if rp_cz is None and v_elev is not None:
        try:
            cut_e = getattr(v_elev, "ViewDirection", None) or XYZ.BasisY
            if abs(cut_e.Y) < 0.1:
                cut_e = XYZ.BasisY
            rp_cz = target_doc.FamilyCreate.NewReferencePlane(
                XYZ(-6.0, 0.0, 0.0), XYZ(6.0, 0.0, 0.0), cut_e, v_elev
            )
            criou_novo = True
        except Exception:
            rp_cz = None

    if criou_novo and hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass

    for rp in (rp_cx, rp_cy, rp_cz):
        if rp is not None:
            try:
                rp.Pinned = True
            except Exception:
                pass
    return rp_cx, rp_cy, rp_cz


def _encontrar_planos_nativos_porta(fdoc, x_bruto_h, h_bruto_v):
    """Localiza os planos de abertura nativos do .rft (Esquerda, Direita, Topo) para evitar duplicidade."""
    rp_left = None
    rp_right = None
    rp_top = None
    for rp in FilteredElementCollector(fdoc).OfClass(ReferencePlane).ToElements():
        try:
            n = rp.Normal
            b = rp.BubbleEnd
            if abs(abs(n.X) - 1.0) < 0.05:
                if abs(b.X + float(x_bruto_h)) < 5e-3 and rp_left is None:
                    rp_left = rp
                elif abs(b.X - float(x_bruto_h)) < 5e-3 and rp_right is None:
                    rp_right = rp
            elif abs(abs(n.Z) - 1.0) < 0.05:
                if abs(b.Z - float(h_bruto_v)) < 5e-3 and rp_top is None:
                    rp_top = rp
        except Exception:
            pass
    return rp_left, rp_right, rp_top


def _encontrar_planos_nativos_janela(fdoc, meia_w_ft, z0_ft, z1_ft):
    """Localiza os planos de abertura nativos do Metric Window.rft (Esquerda, Direita, Peitoril, Topo)."""
    rp_xe = None
    rp_xd = None
    rp_zb = None
    rp_zt = None
    try:
        planos = FilteredElementCollector(fdoc).OfClass(ReferencePlane).ToElements()
    except Exception:
        return None, None, None, None
    for rp in planos:
        try:
            n = rp.Normal
            b = rp.BubbleEnd
            if abs(n.X) > 0.9:
                if abs(b.X + float(meia_w_ft)) < 0.05 and rp_xe is None:
                    rp_xe = rp
                elif abs(b.X - float(meia_w_ft)) < 0.05 and rp_xd is None:
                    rp_xd = rp
            elif abs(n.Z) > 0.9:
                if abs(b.Z - float(z0_ft)) < 0.05 and rp_zb is None:
                    rp_zb = rp
                elif abs(b.Z - float(z1_ft)) < 0.05 and rp_zt is None:
                    rp_zt = rp
        except Exception:
            pass
    return rp_xe, rp_xd, rp_zb, rp_zt


def _encontrar_face_interior_parede_janela(fdoc, bd_ft):
    """Localiza o ReferencePlane ou face Interior (-Y) da parede hospedeira do Metric Window.rft."""
    melhor_nome = None
    melhor_y = None
    try:
        planos = FilteredElementCollector(fdoc).OfClass(ReferencePlane).ToElements()
    except Exception:
        planos = []
    for rp in planos:
        try:
            n = rp.Normal
            b = rp.BubbleEnd
            if abs(n.Y) > 0.9 and float(b.Y) < -0.05:
                nm = _nome_elemento(rp).lower()
                if u"interior" in nm or u"intern" in nm:
                    if melhor_nome is None or float(b.Y) < float(melhor_nome.BubbleEnd.Y):
                        melhor_nome = rp
                elif melhor_y is None or float(b.Y) < float(melhor_y.BubbleEnd.Y):
                    melhor_y = rp
        except Exception:
            pass
    rp_int = melhor_nome if melhor_nome is not None else melhor_y
    if rp_int is not None:
        ref_rp = None
        try:
            ref_rp = rp_int.GetReference()
        except Exception:
            pass
        return ref_rp, float(rp_int.BubbleEnd.Y), rp_int

    try:
        paredes = FilteredElementCollector(fdoc).OfClass(Wall).ToElements()
        if paredes:
            wall = paredes[0]
            y_int = -0.5 * float(wall.Width)
            ref_face = None
            try:
                refs = HostObjectUtils.GetSideFaces(wall, ShellLayerType.Interior)
                if refs and len(refs) > 0:
                    ref_face = refs[0]
            except Exception:
                pass
            return ref_face, y_int, None
    except Exception:
        pass
    return None, -float(bd_ft) * 0.5, None


def _encontrar_face_exterior_parede_janela(fdoc, bd_ft):
    """Localiza o ReferencePlane ou face Exterior (+Y) da parede hospedeira do Metric Window.rft."""
    melhor_nome = None
    melhor_y = None
    try:
        planos = FilteredElementCollector(fdoc).OfClass(ReferencePlane).ToElements()
    except Exception:
        planos = []
    for rp in planos:
        try:
            n = rp.Normal
            b = rp.BubbleEnd
            if abs(n.Y) > 0.9 and float(b.Y) > 0.05:
                nm = _nome_elemento(rp).lower()
                if u"exterior" in nm or u"extern" in nm:
                    if melhor_nome is None or float(b.Y) > float(melhor_nome.BubbleEnd.Y):
                        melhor_nome = rp
                elif melhor_y is None or float(b.Y) > float(melhor_y.BubbleEnd.Y):
                    melhor_y = rp
        except Exception:
            pass
    rp_ext = melhor_nome if melhor_nome is not None else melhor_y
    if rp_ext is not None:
        ref_rp = None
        try:
            ref_rp = rp_ext.GetReference()
        except Exception:
            pass
        return ref_rp, float(rp_ext.BubbleEnd.Y), rp_ext

    try:
        paredes = FilteredElementCollector(fdoc).OfClass(Wall).ToElements()
        if paredes:
            wall = paredes[0]
            y_ext = 0.5 * float(wall.Width)
            ref_face = None
            try:
                refs = HostObjectUtils.GetSideFaces(wall, ShellLayerType.Exterior)
                if refs and len(refs) > 0:
                    ref_face = refs[0]
            except Exception:
                pass
            return ref_face, y_ext, None
    except Exception:
        pass
    return None, float(bd_ft) * 0.5, None


def _achar_rp_proximo(mapa_coord_rp, coord, tol=3e-3):
    melhor = None
    melhor_d = tol
    for c_ref, rp in (mapa_coord_rp or []):
        if rp is None:
            continue
        d = abs(float(coord) - float(c_ref))
        if d < melhor_d:
            melhor_d = d
            melhor = rp
    return melhor


_BaseFailuresPreprocessor = globals().get("IFailuresPreprocessor", object)


class _SilenciadorAvisos(_BaseFailuresPreprocessor):
    """Remove avisos nao-fatais de transacao para evitar popups em serie no Revit."""

    def PreprocessFailures(self, failuresAccessor):
        f_proc = globals().get("FailureProcessingResult", None)
        res_cont = getattr(f_proc, "Continue", 0) if f_proc is not None else 0
        f_sev = globals().get("FailureSeverity", None)
        sev_warn = getattr(f_sev, "Warning", None) if f_sev is not None else None
        try:
            msgs = list(failuresAccessor.GetFailureMessages())
            for fm_acc in msgs:
                try:
                    if sev_warn is None or fm_acc.GetSeverity() == sev_warn:
                        failuresAccessor.DeleteWarning(fm_acc)
                except Exception:
                    pass
        except Exception:
            pass
        return res_cont


def _configurar_silenciador_avisos(tx):
    """Registra _SilenciadorAvisos nas FailureHandlingOptions da transacao antes de Start()."""
    if tx is None or not hasattr(tx, "GetFailureHandlingOptions"):
        return
    try:
        fho = tx.GetFailureHandlingOptions()
        if fho is not None:
            fho.SetFailuresPreprocessor(_SilenciadorAvisos())
            tx.SetFailureHandlingOptions(fho)
    except Exception:
        pass


def _criar_rp_x(target_doc, v_elev, v_plan, rp_ref_x, x_coord, fp_dist=None, x_ref=0.0, lote_cotas=None):
    """Cria ReferencePlane vertical em X=x_coord em Planta (corta Planta e Elevacao),
    regenera o documento e cota a distancia positiva ate rp_ref_x (ou registra em lote_cotas).
    """
    xc = float(x_coord)
    xr = float(x_ref)
    if abs(xc - xr) <= 1e-4:
        return rp_ref_x
    v_uso = v_plan if v_plan is not None else v_elev
    if v_uso is None or rp_ref_x is None:
        return None
    rp = None
    try:
        if v_uso == v_plan:
            rp = target_doc.FamilyCreate.NewReferencePlane(
                XYZ(xc, -5.0, 0.0), XYZ(xc, 5.0, 0.0), XYZ.BasisZ, v_plan
            )
            dim_line = Line.CreateBound(XYZ(xr, -3.0, 0.0), XYZ(xc, -3.0, 0.0))
        else:
            cut_e = getattr(v_elev, "ViewDirection", None) or XYZ.BasisY
            if abs(cut_e.Y) < 0.1:
                cut_e = XYZ.BasisY
            rp = target_doc.FamilyCreate.NewReferencePlane(
                XYZ(xc, 0.0, -0.5), XYZ(xc, 0.0, 9.0), cut_e, v_elev
            )
            dim_line = Line.CreateBound(XYZ(xr, 0.0, 4.0), XYZ(xc, 0.0, 4.0))
    except Exception:
        return None
    if rp is None:
        return None

    if lote_cotas is not None:
        if fp_dist is not None:
            lote_cotas.append((v_uso, dim_line, rp_ref_x, rp, fp_dist))
        return rp

    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass

    if fp_dist is not None:
        try:
            ra = ReferenceArray()
            ra.Append(rp_ref_x.GetReference())
            ra.Append(rp.GetReference())
            dim = target_doc.FamilyCreate.NewLinearDimension(v_uso, dim_line, ra)
            if dim is not None:
                dim.FamilyLabel = fp_dist
        except Exception:
            pass
    return rp


def _criar_rp_y(target_doc, v_plan, rp_ref_y, y_coord, fp_dist=None, y_ref=0.0, lote_cotas=None):
    """Cria ReferencePlane horizontal em Planta (Y=y_coord), regenera e cota ate rp_ref_y (ou registra em lote_cotas)."""
    yc = float(y_coord)
    yr = float(y_ref)
    if abs(yc - yr) <= 1e-4:
        return rp_ref_y
    if v_plan is None or rp_ref_y is None:
        return None
    rp = None
    try:
        rp = target_doc.FamilyCreate.NewReferencePlane(
            XYZ(-5.0, yc, 0.0), XYZ(5.0, yc, 0.0), XYZ.BasisZ, v_plan
        )
    except Exception:
        return None
    if rp is None:
        return None

    if lote_cotas is not None:
        if fp_dist is not None:
            try:
                dim_line = Line.CreateBound(XYZ(-4.0, yr, 0.0), XYZ(-4.0, yc, 0.0))
                lote_cotas.append((v_plan, dim_line, rp_ref_y, rp, fp_dist))
            except Exception:
                pass
        return rp

    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass

    if fp_dist is not None:
        try:
            dim_line = Line.CreateBound(XYZ(-4.0, yr, 0.0), XYZ(-4.0, yc, 0.0))
            ra = ReferenceArray()
            ra.Append(rp_ref_y.GetReference())
            ra.Append(rp.GetReference())
            dim = target_doc.FamilyCreate.NewLinearDimension(v_plan, dim_line, ra)
            if dim is not None:
                dim.FamilyLabel = fp_dist
        except Exception:
            pass
    return rp


def _finalizar_lote_cotas(target_doc, lote_cotas):
    """Regenera o documento uma unica vez e cria todas as cotas acumuladas em lote_cotas."""
    if not lote_cotas:
        return
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    for v_uso, dim_line, rp_ref, rp, fp_dist in lote_cotas:
        if v_uso is None or rp_ref is None or rp is None or fp_dist is None:
            continue
        try:
            ra = ReferenceArray()
            ra.Append(rp_ref.GetReference())
            ra.Append(rp.GetReference())
            dim = target_doc.FamilyCreate.NewLinearDimension(v_uso, dim_line, ra)
            if dim is not None:
                dim.FamilyLabel = fp_dist
        except Exception:
            pass
    del lote_cotas[:]


def _criar_rp_z(target_doc, v_elev, rp_ref_z, z_coord, fp_dist=None, z_ref=0.0, lote_cotas=None):
    """Cria ReferencePlane horizontal em Elevacao (Z=z_coord), regenera e cota ate rp_ref_z."""
    zc = float(z_coord)
    zr = float(z_ref)
    if abs(zc - zr) <= 1e-4:
        return rp_ref_z
    if v_elev is None or rp_ref_z is None:
        return None
    rp = None
    try:
        cut_e = getattr(v_elev, "ViewDirection", None) or XYZ.BasisY
        if abs(cut_e.Y) < 0.1 and abs(cut_e.X) < 0.1:
            cut_e = XYZ.BasisY
        rp = target_doc.FamilyCreate.NewReferencePlane(
            XYZ(-6.0, 0.0, zc), XYZ(6.0, 0.0, zc), cut_e, v_elev
        )
    except Exception:
        return None
    if rp is None:
        return None

    if lote_cotas is not None:
        if fp_dist is not None:
            lote_cotas.append((v_elev, Line.CreateBound(XYZ(-5.0, 0.0, zr), XYZ(-5.0, 0.0, zc)), rp_ref_z, rp, fp_dist))
        return rp

    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass

    if fp_dist is not None:
        try:
            dim_line = Line.CreateBound(XYZ(-5.0, 0.0, zr), XYZ(-5.0, 0.0, zc))
            ra = ReferenceArray()
            ra.Append(rp_ref_z.GetReference())
            ra.Append(rp.GetReference())
            dim = target_doc.FamilyCreate.NewLinearDimension(v_elev, dim_line, ra)
            if dim is not None:
                dim.FamilyLabel = fp_dist
        except Exception:
            pass
    return rp


def _criar_rp_x_formula_diferida(
    target_doc,
    v_elev,
    v_plan,
    rp_ref_x,
    x_coord,
    nome_param,
    formula_str,
    x_ref,
    lista_formulas,
    grupo_tipo="other",
    is_instance=True,
    lote_cotas=None,
):
    """Cria ReferencePlane em X e parametro sem formula; registra (fp, formula_str) para aplicar apos todas as cotas."""
    val_dist = abs(float(x_coord) - float(x_ref))
    fp = _criar_param_comprimento(
        target_doc, nome_param, val_dist, grupo_tipo=grupo_tipo, is_instance=is_instance, formula_str=None
    )
    rp = _criar_rp_x(target_doc, v_elev, v_plan, rp_ref_x, x_coord, fp, x_ref, lote_cotas=lote_cotas)
    if fp is not None and formula_str:
        lista_formulas.append((fp, formula_str))
    return rp, fp


def _criar_rp_z_formula_diferida(
    target_doc,
    v_elev,
    rp_ref_z,
    z_coord,
    nome_param,
    formula_str,
    z_ref,
    lista_formulas,
    grupo_tipo="other",
    is_instance=True,
    lote_cotas=None,
):
    """Cria ReferencePlane em Z e parametro sem formula; registra (fp, formula_str) para aplicar apos todas as cotas."""
    val_dist = abs(float(z_coord) - float(z_ref))
    fp = _criar_param_comprimento(
        target_doc, nome_param, val_dist, grupo_tipo=grupo_tipo, is_instance=is_instance, formula_str=None
    )
    rp = _criar_rp_z(target_doc, v_elev, rp_ref_z, z_coord, fp, z_ref, lote_cotas=lote_cotas)
    if fp is not None and formula_str:
        lista_formulas.append((fp, formula_str))
    return rp, fp


def _criar_rp_y_formula_diferida(
    target_doc,
    v_plan,
    rp_ref_y,
    y_coord,
    nome_param,
    formula_str,
    y_ref,
    lista_formulas,
    grupo_tipo="other",
    is_instance=True,
    lote_cotas=None,
):
    """Cria ReferencePlane em Y e parametro sem formula; registra (fp, formula_str) para aplicar apos todas as cotas."""
    val_dist = abs(float(y_coord) - float(y_ref))
    fp = _criar_param_comprimento(
        target_doc, nome_param, val_dist, grupo_tipo=grupo_tipo, is_instance=is_instance, formula_str=None
    )
    rp = _criar_rp_y(target_doc, v_plan, rp_ref_y, y_coord, fp, y_ref, lote_cotas=lote_cotas)
    if fp is not None and formula_str:
        lista_formulas.append((fp, formula_str))
    return rp, fp


def _criar_rp_z_formula_diferida(
    target_doc,
    v_elev,
    rp_ref_z,
    z_coord,
    nome_param,
    formula_str,
    z_ref,
    lista_formulas,
    grupo_tipo="other",
    is_instance=True,
    lote_cotas=None,
):
    """Cria ReferencePlane em Z e parametro sem formula; registra (fp, formula_str) para aplicar apos todas as cotas."""
    val_dist = abs(float(z_coord) - float(z_ref))
    fp = _criar_param_comprimento(
        target_doc, nome_param, val_dist, grupo_tipo=grupo_tipo, is_instance=is_instance, formula_str=None
    )
    rp = _criar_rp_z(target_doc, v_elev, rp_ref_z, z_coord, fp, z_ref, lote_cotas=lote_cotas)
    if fp is not None and formula_str:
        lista_formulas.append((fp, formula_str))
    return rp, fp


def _criar_params_angulo_efetivo(
    target_doc,
    nome_usuario,
    valor_init_rad,
    grupo_usuario="constraints",
    max_graus=175,
    min_zero_seguro=True,
    nome_efetivo=u"Ang_3D_Efet",
    sufixo=u"3D",
    valor_efet_init_rad=None,
):
    """Cria parametro angular editavel + auxiliar efetivo com snap exato em 0 e 90 graus (sem faixa off-axis)."""
    p_usr = _criar_param_angulo(
        target_doc, nome_usuario, float(valor_init_rad), grupo_tipo=grupo_usuario, is_instance=True
    )
    val_ef = float(valor_init_rad if valor_efet_init_rad is None else valor_efet_init_rad)
    max_expr = u"{}°".format(int(max_graus))
    nm_bruto = u"Ang_Bruto_{}".format(sufixo)
    if min_zero_seguro:
        f_bruto = u"if({0} < 1°, 0°, if({0} > {1}, {1}, {0}))".format(nome_usuario, max_expr)
    else:
        f_bruto = u"if({0} < 5°, 5°, if({0} > {1}, {1}, {0}))".format(nome_usuario, max_expr)
    _criar_param_angulo(
        target_doc, nm_bruto, val_ef, grupo_tipo="other", is_instance=True, formula_str=f_bruto
    )
    if int(max_graus) > 90:
        f_efet = u"if(and({0} > 89°, {0} < 91°), 90°, {0})".format(nm_bruto)
    else:
        f_efet = nm_bruto
    p_efet = _criar_param_angulo(
        target_doc, nome_efetivo, val_ef, grupo_tipo="other", is_instance=True, formula_str=f_efet
    )
    return p_usr, p_efet, f_efet


def _alinhar_sketch_retangulo_rot_xy(target_doc, v_plan, v_elev, ex, pts_xy_4, rps_x_4, rps_y_4, z0, z1, rp_z0, rp_z1):
    """Trava os 4 vertices do Sketch de uma extrusao retangular rotacionada nos ReferencePlanes XY (e Z se houver)."""
    sk = getattr(ex, "Sketch", None)
    if sk is not None and v_plan is not None:
        for ca_p in sk.Profile:
            for crv in ca_p:
                for idx_pt in (0, 1):
                    try:
                        pt = crv.GetEndPoint(idx_pt)
                        ref_ep = crv.GetEndPointReference(idx_pt)
                        if ref_ep is None:
                            continue
                        melhor_i = 0
                        melhor_d = 1e9
                        for v_idx, (vx, vy) in enumerate(pts_xy_4):
                            d_v = math.hypot(pt.X - float(vx), pt.Y - float(vy))
                            if d_v < melhor_d:
                                melhor_d = d_v
                                melhor_i = v_idx
                        rpx = rps_x_4[melhor_i]
                        rpy = rps_y_4[melhor_i]
                        if rpx is not None:
                            target_doc.FamilyCreate.NewAlignment(v_plan, rpx.GetReference(), ref_ep)
                        if rpy is not None:
                            target_doc.FamilyCreate.NewAlignment(v_plan, rpy.GetReference(), ref_ep)
                    except Exception:
                        pass
    if v_elev is not None and (rp_z0 is not None or rp_z1 is not None):
        _travar_extrusao_xz(
            target_doc, None, v_elev, ex, [], [(float(z0), rp_z0), (float(z1), rp_z1)]
        )


def _finalizar_lote_alinhamentos_rot_xy(target_doc, v_plan, v_elev, lote_alinhamentos):
    """Regenera o documento uma unica vez e alinha todos os sketches acumulados em lote_alinhamentos."""
    if not lote_alinhamentos:
        return
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    for ex, pts_xy_4, rps_x_4, rps_y_4, z0, z1, rp_z0, rp_z1 in lote_alinhamentos:
        _alinhar_sketch_retangulo_rot_xy(
            target_doc, v_plan, v_elev, ex, pts_xy_4, rps_x_4, rps_y_4, z0, z1, rp_z0, rp_z1
        )
    del lote_alinhamentos[:]


def _criar_extrusao_retangulo_rot_xy(
    target_doc,
    v_plan,
    v_elev,
    pts_xy_4,
    rps_x_4,
    rps_y_4,
    z0,
    z1,
    p_z0,
    p_z1,
    p_mat,
    mat_obj,
    rp_z0=None,
    rp_z1=None,
    sp_xy=None,
    lote_alinhamentos=None,
    is_solid=True,
):
    """Cria extrusao retangular rotacionada no plano XY (solido ou void) e trava os 4 vertices."""
    dz = float(z1) - float(z0)
    if len(pts_xy_4) != 4 or dz <= 1e-4:
        return None
    ca = CurveArray()
    for idx_v in range(4):
        xa, ya = pts_xy_4[idx_v]
        xb, yb = pts_xy_4[(idx_v + 1) % 4]
        pa = XYZ(float(xa), float(ya), 0.0)
        pb = XYZ(float(xb), float(yb), 0.0)
        if pa.DistanceTo(pb) <= 1e-4:
            return None
        ca.Append(Line.CreateBound(pa, pb))
    caa = CurveArrArray()
    caa.Append(ca)
    sp_uso = sp_xy if sp_xy is not None else SketchPlane.Create(target_doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
    dz_init = max(1.0 * MM, dz)
    ex = target_doc.FamilyCreate.NewExtrusion(bool(is_solid), caa, sp_uso, dz_init)
    if ex is None:
        return None
    try:
        ps = ex.get_Parameter(BuiltInParameter.EXTRUSION_START_PARAM)
        pe = ex.get_Parameter(BuiltInParameter.EXTRUSION_END_PARAM)
        if ps is not None and not ps.IsReadOnly:
            ps.Set(float(z0))
        if pe is not None and not pe.IsReadOnly:
            pe.Set(float(z1))
    except Exception:
        pass
    if is_solid:
        _aplicar_mat_e_subcat(target_doc, ex, p_mat, mat_obj, None, modo_planta="normal")
    _associar_extrusao_y(target_doc, ex, p_z0, p_z1)
    if lote_alinhamentos is not None:
        lote_alinhamentos.append((ex, pts_xy_4, rps_x_4, rps_y_4, z0, z1, rp_z0, rp_z1))
        return ex
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    _alinhar_sketch_retangulo_rot_xy(
        target_doc, v_plan, v_elev, ex, pts_xy_4, rps_x_4, rps_y_4, z0, z1, rp_z0, rp_z1
    )
    return ex


def _alinhar_sketch_retangulo_rot_yz(target_doc, v_side, ex, pts_yz_4, rps_y_4, rps_z_4):
    """Trava os 4 vertices do Sketch de uma extrusao retangular rotacionada no plano YZ nos ReferencePlanes."""
    sk = getattr(ex, "Sketch", None)
    if sk is None or v_side is None:
        return
    for ca_p in sk.Profile:
        for crv in ca_p:
            for idx_pt in (0, 1):
                try:
                    pt = crv.GetEndPoint(idx_pt)
                    ref_ep = crv.GetEndPointReference(idx_pt)
                    if ref_ep is None:
                        continue
                    melhor_i = 0
                    melhor_d = 1e9
                    for v_idx, (vy, vz) in enumerate(pts_yz_4):
                        d_v = math.hypot(pt.Y - float(vy), pt.Z - float(vz))
                        if d_v < melhor_d:
                            melhor_d = d_v
                            melhor_i = v_idx
                    rpy = rps_y_4[melhor_i]
                    rpz = rps_z_4[melhor_i]
                    if rpy is not None:
                        target_doc.FamilyCreate.NewAlignment(v_side, rpy.GetReference(), ref_ep)
                    if rpz is not None:
                        target_doc.FamilyCreate.NewAlignment(v_side, rpz.GetReference(), ref_ep)
                except Exception:
                    pass


def _finalizar_lote_alinhamentos_rot_yz(target_doc, v_side, lote_alinhamentos):
    """Regenera uma unica vez e alinha todos os sketches YZ acumulados em lote_alinhamentos."""
    if not lote_alinhamentos:
        return
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    for ex, pts_yz_4, rps_y_4, rps_z_4 in lote_alinhamentos:
        _alinhar_sketch_retangulo_rot_yz(target_doc, v_side, ex, pts_yz_4, rps_y_4, rps_z_4)
    del lote_alinhamentos[:]


def _criar_extrusao_retangulo_rot_yz(
    target_doc,
    v_side,
    pts_yz_4,
    rps_y_4,
    rps_z_4,
    x0,
    x1,
    p_x0,
    p_x1,
    p_mat,
    mat_obj,
    sp_yz=None,
    lote_alinhamentos=None,
    is_solid=True,
):
    """Cria extrusao retangular rotacionada no plano YZ (normal +X) e trava os 4 vertices."""
    dx = float(x1) - float(x0)
    if len(pts_yz_4) != 4 or dx <= 1e-4:
        return None
    ca = CurveArray()
    for idx_v in range(4):
        ya, za = pts_yz_4[idx_v]
        yb, zb = pts_yz_4[(idx_v + 1) % 4]
        pa = XYZ(0.0, float(ya), float(za))
        pb = XYZ(0.0, float(yb), float(zb))
        if pa.DistanceTo(pb) <= 1e-4:
            return None
        ca.Append(Line.CreateBound(pa, pb))
    caa = CurveArrArray()
    caa.Append(ca)
    sp_uso = sp_yz if sp_yz is not None else SketchPlane.Create(target_doc, Plane.CreateByNormalAndOrigin(XYZ.BasisX, XYZ.Zero))
    dx_init = max(1.0 * MM, dx)
    ex = target_doc.FamilyCreate.NewExtrusion(bool(is_solid), caa, sp_uso, dx_init)
    if ex is None:
        return None
    try:
        ps = ex.get_Parameter(BuiltInParameter.EXTRUSION_START_PARAM)
        pe = ex.get_Parameter(BuiltInParameter.EXTRUSION_END_PARAM)
        if ps is not None and not ps.IsReadOnly:
            ps.Set(float(x0))
        if pe is not None and not pe.IsReadOnly:
            pe.Set(float(x1))
    except Exception:
        pass
    if is_solid:
        _aplicar_mat_e_subcat(target_doc, ex, p_mat, mat_obj, None, modo_planta="normal")
    _associar_extrusao_y(target_doc, ex, p_x0, p_x1)
    if lote_alinhamentos is not None:
        lote_alinhamentos.append((ex, pts_yz_4, rps_y_4, rps_z_4))
        return ex
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    _alinhar_sketch_retangulo_rot_yz(target_doc, v_side, ex, pts_yz_4, rps_y_4, rps_z_4)
    return ex


def _aplicar_formulas_diferidas(fm, lista_formulas):
    """Aplica SetFormula somente apos todos os ReferencePlanes e cotas estarem criados."""
    for fp, f_str in (lista_formulas or []):
        if fp is not None and f_str:
            try:
                fm.SetFormula(fp, unicode(f_str))
            except Exception:
                pass


def _aplicar_modo_planta(elem, modo_planta="normal"):
    """Aplica configuracao de visibilidade em Planta somente APOS travar os alinhamentos."""
    if elem is None:
        return
    if modo_planta == "ocultar_total":
        _ocultar_total_em_planta(elem)
    elif modo_planta == "apenas_corte":
        _mostrar_apenas_corte_em_planta(elem)
    elif modo_planta == "corte_alto":
        _mostrar_corte_apenas_nivel_alto(elem)
    elif modo_planta == "projecao_alto":
        _mostrar_planta_projecao_nivel_alto(elem)
    elif modo_planta == "ocultar_planta_alto":
        _ocultar_planta_apenas_nivel_alto(elem)


def _travar_extrusao_xz(target_doc, v_plan, v_elev, extr, mapa_x, mapa_z):
    """Trava faces PlanarFace (+/-X em Planta e +/-Z em Elevacao) e completa arestas do Sketch."""
    if extr is None:
        return 0
    travadas_x = []
    travadas_z = []
    v_x = v_plan if v_plan is not None else v_elev
    v_z = v_elev

    try:
        opts = Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = True
        geom = extr.get_Geometry(opts)
        if geom is not None:
            for gobj in geom:
                faces = getattr(gobj, "Faces", None)
                if faces is None:
                    continue
                for face in faces:
                    f_ref = getattr(face, "Reference", None)
                    fn = getattr(face, "FaceNormal", None)
                    fo = getattr(face, "Origin", None)
                    if f_ref is None or fn is None or fo is None:
                        continue
                    if abs(abs(fn.X) - 1.0) < 1e-3 and v_x is not None:
                        rp_x = _achar_rp_proximo(mapa_x, fo.X)
                        if rp_x is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_x, rp_x.GetReference(), f_ref)
                                travadas_x.append(float(fo.X))
                            except Exception:
                                pass
                    elif abs(abs(fn.Z) - 1.0) < 1e-3 and v_z is not None:
                        rp_z = _achar_rp_proximo(mapa_z, fo.Z)
                        if rp_z is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_z, rp_z.GetReference(), f_ref)
                                travadas_z.append(float(fo.Z))
                            except Exception:
                                pass
    except Exception:
        pass

    sk = getattr(extr, "Sketch", None)
    if sk is not None and v_elev is not None:
        for ca in sk.Profile:
            for crv in ca:
                try:
                    ref_c = getattr(crv, "Reference", None)
                    if ref_c is None:
                        continue
                    p0 = crv.GetEndPoint(0)
                    p1 = crv.GetEndPoint(1)
                    if abs(p0.X - p1.X) < 1e-4:
                        if not any(abs(p0.X - tx) < 1e-3 for tx in travadas_x):
                            rp_x = _achar_rp_proximo(mapa_x, p0.X)
                            if rp_x is not None:
                                target_doc.FamilyCreate.NewAlignment(v_elev, rp_x.GetReference(), ref_c)
                                travadas_x.append(float(p0.X))
                    elif abs(p0.Z - p1.Z) < 1e-4:
                        if not any(abs(p0.Z - tz) < 1e-3 for tz in travadas_z):
                            rp_z = _achar_rp_proximo(mapa_z, p0.Z)
                            if rp_z is not None:
                                target_doc.FamilyCreate.NewAlignment(v_elev, rp_z.GetReference(), ref_c)
                                travadas_z.append(float(p0.Z))
                except Exception:
                    pass
    return len(travadas_x) + len(travadas_z)


def _travar_extrusao_xy(target_doc, v_plan, extr, mapa_x, mapa_y):
    """Trava faces PlanarFace (+/-X e +/-Y) de uma extrusao em Planta nos ReferencePlanes."""
    if extr is None or v_plan is None:
        return 0
    travadas = 0
    try:
        opts = Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = True
        geom = extr.get_Geometry(opts)
        if geom is not None:
            for gobj in geom:
                faces = getattr(gobj, "Faces", None)
                if faces is None:
                    continue
                for face in faces:
                    f_ref = getattr(face, "Reference", None)
                    fn = getattr(face, "FaceNormal", None)
                    fo = getattr(face, "Origin", None)
                    if f_ref is None or fn is None or fo is None:
                        continue
                    if abs(abs(fn.X) - 1.0) < 1e-3:
                        rp_x = _achar_rp_proximo(mapa_x, fo.X)
                        if rp_x is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_plan, rp_x.GetReference(), f_ref)
                                travadas += 1
                            except Exception:
                                pass
                    elif abs(abs(fn.Y) - 1.0) < 1e-3:
                        rp_y = _achar_rp_proximo(mapa_y, fo.Y)
                        if rp_y is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_plan, rp_y.GetReference(), f_ref)
                                travadas += 1
                            except Exception:
                                pass
    except Exception:
        pass
    if travadas == 0:
        _travar_sketch_xy(target_doc, v_plan, extr, mapa_x, mapa_y)
    return travadas


def _travar_extrusao_xyz(target_doc, v_plan, v_elev, extr, mapa_x, mapa_y, mapa_z):
    """Trava faces PlanarFace em Planta (+/-X, +/-Y) e Elevacao (+/-Z) sem tocar Sketch."""
    if extr is None:
        return 0
    travadas = 0
    try:
        opts = Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = True
        geom = extr.get_Geometry(opts)
        if geom is not None:
            for gobj in geom:
                faces = getattr(gobj, "Faces", None)
                if faces is None:
                    continue
                for face in faces:
                    f_ref = getattr(face, "Reference", None)
                    fn = getattr(face, "FaceNormal", None)
                    fo = getattr(face, "Origin", None)
                    if f_ref is None or fn is None or fo is None:
                        continue
                    if abs(abs(fn.X) - 1.0) < 1e-3 and v_plan is not None:
                        rp_x = _achar_rp_proximo(mapa_x, fo.X)
                        if rp_x is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_plan, rp_x.GetReference(), f_ref)
                                travadas += 1
                            except Exception:
                                pass
                    elif abs(abs(fn.Y) - 1.0) < 1e-3 and v_plan is not None:
                        rp_y = _achar_rp_proximo(mapa_y, fo.Y)
                        if rp_y is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_plan, rp_y.GetReference(), f_ref)
                                travadas += 1
                            except Exception:
                                pass
                    elif abs(abs(fn.Z) - 1.0) < 1e-3 and v_elev is not None:
                        rp_z = _achar_rp_proximo(mapa_z, fo.Z)
                        if rp_z is not None:
                            try:
                                target_doc.FamilyCreate.NewAlignment(v_elev, rp_z.GetReference(), f_ref)
                                travadas += 1
                            except Exception:
                                pass
    except Exception:
        pass
    return travadas


def _travar_sketch_xz(target_doc, v_elev, extr, mapa_x, mapa_z):
    """Trava arestas ortogonais do Sketch XZ e usa PlanarFace quando disponivel."""
    if extr is None:
        return
    sk = getattr(extr, "Sketch", None)
    if sk is None or v_elev is None:
        return
    for ca in sk.Profile:
        for crv in ca:
            try:
                ref_c = getattr(crv, "Reference", None)
                if ref_c is None:
                    continue
                p0 = crv.GetEndPoint(0)
                p1 = crv.GetEndPoint(1)
                if abs(p0.X - p1.X) < 1e-4:
                    rp_x = _achar_rp_proximo(mapa_x, p0.X)
                    if rp_x is not None:
                        target_doc.FamilyCreate.NewAlignment(v_elev, rp_x.GetReference(), ref_c)
                elif abs(p0.Z - p1.Z) < 1e-4:
                    rp_z = _achar_rp_proximo(mapa_z, p0.Z)
                    if rp_z is not None:
                        target_doc.FamilyCreate.NewAlignment(v_elev, rp_z.GetReference(), ref_c)
            except Exception:
                pass


def _obter_sketch_filled_region(target_doc, reg):
    if reg is None:
        return None
    try:
        sid = getattr(reg, "SketchId", None)
        if sid is not None and sid != ElementId.InvalidElementId:
            sk = target_doc.GetElement(sid)
            if sk is not None:
                return sk
    except Exception:
        pass
    try:
        dep_ids = reg.GetDependentElements(ElementClassFilter(Sketch))
        if dep_ids:
            return target_doc.GetElement(dep_ids[0])
    except Exception:
        pass
    return None


def _travar_sketch_xy(target_doc, v_plan, elem, mapa_x, mapa_y):
    """Trava arestas ortogonais do Sketch XY de FilledRegion ou Extrusion nos ReferencePlanes."""
    if elem is None or v_plan is None:
        return
    sk = getattr(elem, "Sketch", None) or _obter_sketch_filled_region(target_doc, elem)
    if sk is None:
        return
    for ca in sk.Profile:
        for crv in ca:
            try:
                ref_c = getattr(crv, "Reference", None)
                if ref_c is None:
                    continue
                p0 = crv.GetEndPoint(0)
                p1 = crv.GetEndPoint(1)
                if abs(p0.X - p1.X) < 1e-4:
                    rp_x = _achar_rp_proximo(mapa_x, p0.X)
                    if rp_x is not None:
                        target_doc.FamilyCreate.NewAlignment(v_plan, rp_x.GetReference(), ref_c)
                elif abs(p0.Y - p1.Y) < 1e-4:
                    rp_y = _achar_rp_proximo(mapa_y, p0.Y)
                    if rp_y is not None:
                        target_doc.FamilyCreate.NewAlignment(v_plan, rp_y.GetReference(), ref_c)
            except Exception:
                pass


def _alinhar_pontos_curva(target_doc, v_view, crv_elem, mapa_u, mapa_v, modo="xz"):
    """Alinha as extremidades de uma SymbolicCurve (linha reta) em 'xz' ou 'xy' aos planos dados."""
    if crv_elem is None or v_view is None:
        return
    try:
        opts = Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = True
        opts.View = v_view
        geom = crv_elem.get_Geometry(opts)
        if geom is None:
            return
        for gobj in geom:
            if not isinstance(gobj, Curve):
                continue
            for idx_pt in (0, 1):
                try:
                    pt = gobj.GetEndPoint(idx_pt)
                    ref_pt = gobj.GetEndPointReference(idx_pt)
                    if ref_pt is None:
                        continue
                    u_val = pt.X
                    v_val = pt.Z if modo == "xz" else pt.Y
                    rp_u = _achar_rp_proximo(mapa_u, u_val)
                    rp_v = _achar_rp_proximo(mapa_v, v_val)
                    if rp_u is not None:
                        target_doc.FamilyCreate.NewAlignment(v_view, rp_u.GetReference(), ref_pt)
                    if rp_v is not None:
                        target_doc.FamilyCreate.NewAlignment(v_view, rp_v.GetReference(), ref_pt)
                except Exception:
                    pass
            break
    except Exception:
        pass


def _configurar_arco_radial_2d(
    target_doc, v_plan, el_arc, rp_cen_x, rp_cen_y, rp_end_a, rp_end_b, fp_raio, text_pos, travar_pontas=True
):
    """Ativa CenterMarkVisible no arco 2D, regenera, alinha centro/extremidades e aplica cota radial."""
    if el_arc is None or v_plan is None:
        return
    try:
        bip_cm = getattr(BuiltInParameter, "ARC_CURVE_CNTR_MRK_VISIBLE", None)
        if bip_cm is not None:
            pcm = el_arc.get_Parameter(bip_cm)
            if pcm is not None and not pcm.IsReadOnly:
                pcm.Set(1)
    except Exception:
        pass
    if hasattr(target_doc, "Regenerate"):
        try:
            target_doc.Regenerate()
        except Exception:
            pass
    try:
        cref = getattr(el_arc, "CenterPointReference", None)
        if cref is not None:
            if rp_cen_x is not None:
                target_doc.FamilyCreate.NewAlignment(v_plan, rp_cen_x.GetReference(), cref)
            if rp_cen_y is not None:
                target_doc.FamilyCreate.NewAlignment(v_plan, rp_cen_y.GetReference(), cref)
    except Exception:
        pass
    try:
        opts = Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = True
        opts.View = v_plan
        geom = el_arc.get_Geometry(opts)
        arc_ref = None
        gobj_arc = None
        if geom is not None:
            for gobj in geom:
                if isinstance(gobj, Curve):
                    gobj_arc = gobj
                    arc_ref = getattr(gobj, "Reference", None)
                    break
        if arc_ref is None:
            try:
                arc_ref = el_arc.GeometryCurve.Reference
            except Exception:
                arc_ref = None
        if arc_ref is not None and fp_raio is not None and hasattr(target_doc.FamilyCreate, "NewRadialDimension"):
            try:
                rdim = target_doc.FamilyCreate.NewRadialDimension(v_plan, arc_ref, text_pos)
                if rdim is not None:
                    rdim.FamilyLabel = fp_raio
            except Exception:
                pass
        if travar_pontas and gobj_arc is not None:
            for idx_pt, rp_alvo in ((0, rp_end_a), (1, rp_end_b)):
                if rp_alvo is not None:
                    try:
                        ref_ep = gobj_arc.GetEndPointReference(idx_pt)
                        ref_alvo = (
                            rp_alvo.GetReference()
                            if hasattr(rp_alvo, "GetReference")
                            else getattr(getattr(rp_alvo, "GeometryCurve", None), "Reference", None)
                        )
                        if ref_ep is not None and ref_alvo is not None:
                            target_doc.FamilyCreate.NewAlignment(v_plan, ref_alvo, ref_ep)
                    except Exception:
                        pass
    except Exception:
        pass


def _alinhar_instancia_xy(fdoc, v_plan, inst, rp_x, rp_y):
    """Trava uma FamilyInstance aninhada aos ReferencePlanes X e Y da hospedeira em Planta."""
    if inst is None or v_plan is None:
        return
    try:
        if rp_x is not None:
            refs_lr = inst.GetReferences(FamilyInstanceReferenceType.CenterLeftRight)
            if refs_lr and len(refs_lr) > 0:
                fdoc.FamilyCreate.NewAlignment(v_plan, rp_x.GetReference(), refs_lr[0])
    except Exception:
        pass
    try:
        if rp_y is not None:
            refs_fb = inst.GetReferences(FamilyInstanceReferenceType.CenterFrontBack)
            if refs_fb and len(refs_fb) > 0:
                fdoc.FamilyCreate.NewAlignment(v_plan, rp_y.GetReference(), refs_fb[0])
    except Exception:
        pass


def _criar_reference_line_xy(target_doc, v_plan, sp_plan, p0_xy, p1_xy, rp_x0, rp_y0, rp_x1, rp_y1):
    """Cria ReferenceLine real no plano XY (ModelCurve convertido via ChangeToReferenceLine) e trava pontas."""
    if sp_plan is None or v_plan is None:
        return None
    pa = XYZ(float(p0_xy[0]), float(p0_xy[1]), 0.0)
    pb = XYZ(float(p1_xy[0]), float(p1_xy[1]), 0.0)
    if pa.DistanceTo(pb) <= 1e-4:
        return None
    try:
        mc = target_doc.FamilyCreate.NewModelCurve(Line.CreateBound(pa, pb), sp_plan)
    except Exception:
        return None
    if mc is None:
        return None
    try:
        if hasattr(mc, "ChangeToReferenceLine"):
            mc.ChangeToReferenceLine()
    except Exception:
        pass
    if not getattr(mc, "IsReferenceLine", False):
        try:
            target_doc.Delete(mc.Id)
        except Exception:
            pass
        return None
    try:
        target_doc.Regenerate()
    except Exception:
        pass
    try:
        crv = mc.GeometryCurve
        for idx_pt, rpx, rpy in ((0, rp_x0, rp_y0), (1, rp_x1, rp_y1)):
            ref_ep = crv.GetEndPointReference(idx_pt)
            if ref_ep is None:
                continue
            if rpx is not None:
                try:
                    target_doc.FamilyCreate.NewAlignment(v_plan, rpx.GetReference(), ref_ep)
                except Exception:
                    pass
            if rpy is not None:
                try:
                    target_doc.FamilyCreate.NewAlignment(v_plan, rpy.GetReference(), ref_ep)
                except Exception:
                    pass
    except Exception:
        pass
    return mc


def _alinhar_instancia_reference_line(target_doc, v_plan, inst, rl, fim_idx=0):
    """Alinha CenterFrontBack de inst a ReferenceLine e CenterLeftRight a extremidade fim_idx (0=pivo, 1=ponta)."""
    if inst is None or rl is None or v_plan is None:
        return False
    ok_fb = False
    ok_lr = False
    try:
        crv = rl.GeometryCurve
        ref_line = getattr(crv, "Reference", None)
        ref_ep = crv.GetEndPointReference(int(fim_idx))
        refs_fb = inst.GetReferences(FamilyInstanceReferenceType.CenterFrontBack)
        if ref_line is not None and refs_fb and len(refs_fb) > 0:
            target_doc.FamilyCreate.NewAlignment(v_plan, ref_line, refs_fb[0])
            ok_fb = True
        refs_lr = inst.GetReferences(FamilyInstanceReferenceType.CenterLeftRight)
        if ref_ep is not None and refs_lr and len(refs_lr) > 0:
            target_doc.FamilyCreate.NewAlignment(v_plan, ref_ep, refs_lr[0])
            ok_lr = True
    except Exception:
        pass
    return ok_fb and ok_lr


# ==============================================================================
# CONSTRUTORES DAS SUBFAMILIAS ANINHADAS (NAO COMPARTILHADAS)
# ==============================================================================

def _construir_pecas_ferragem(sub_doc, pecas, p_mat, mat_obj):
    out = []
    for item_f in pecas:
        t = item_f["tipo"]
        if t == "poly":
            ex = _criar_extrusao_poligono_xz(sub_doc, item_f["pts_xz"], item_f["y0"], item_f["y1"])
        elif t == "cilindro_y":
            ex = _criar_extrusao_cilindro_xz(sub_doc, item_f["cx"], item_f["cz"], item_f["r"], item_f["y0"], item_f["y1"])
        else:
            ex = _criar_extrusao_xz(sub_doc, *item_f["box"])
        if ex is not None:
            _aplicar_mat_e_subcat(sub_doc, ex, p_mat, mat_obj, None, modo_planta="ocultar_total")
            out.append(ex)
    return out


def _construir_subfamilia_fechadura_formato(
    app, rft_gen, out_path, ft_ft, formato, nome_tipo, modelo="lisa", pux_comp_ft=100.0 * CM, mat_rgb=(212, 216, 220)
):
    """Subfamilia limpa de Ferragem (Macaneta, Puxador Barra na Pivotante ou Concha) com rotacao 3D quando aplicavel."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Ferragem") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            mat_cromado = _obter_ou_criar_material(sdoc, u"AutoBIM - Metal Cromado", mat_rgb, transp=0, smooth=90)
            p_mat_fer = _criar_param_material(sdoc, u"Material da Ferragem", mat_default=mat_cromado, is_instance=True)

            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            fy0, fy1 = -ft_ft * 0.5, ft_ft * 0.5
            if modelo == "pivotante":
                pecas = _planejar_puxador_barra_pivotante(
                    0.0, fy0, fy1, 0.0, comp_barra_ft=pux_comp_ft, formato=formato
                )
            elif modelo in ("correr", "correr_2f", "balcao_correr_2f", "camarao_2f", "camarao_4f"):
                pecas = _planejar_fechadura_concha_correr(0.0, fy0, fy1, 0.0, formato=formato)
            else:
                pecas = _planejar_ferragens_porta(0.0, fy0, fy1, 0.0, formato=formato)

            if modelo in ("lisa", "frisada", "visor", "pivotante", "balcao_giro_2f", "camarao_2f", "camarao_4f"):
                eh_cam = modelo in ("camarao_2f", "camarao_4f")
                ang_init = math.radians(45.0)
                c45 = math.cos(ang_init)
                s45 = math.sin(ang_init)
                v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
                rp_cx, rp_cy, _ = _obter_planos_origem(sdoc, v_plan, v_elev)
                p_ang3d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 3D", ang_init, grupo_usuario="constraints",
                    max_graus=(85 if eh_cam else 175), min_zero_seguro=True,
                    nome_efetivo=u"Ang_3D_Efet", sufixo=u"3D", valor_efet_init_rad=ang_init,
                )
                base_f = 10.0 * FT
                p_bf = _criar_param_comprimento(sdoc, u"Base_Off_F", base_f, "other", is_instance=False)
                lote_cotas_fer = []
                rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_f, p_bf, 0.0, lote_cotas=lote_cotas_fer)
                rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_f, p_bf, 0.0, lote_cotas=lote_cotas_fer)

                def _ajustar_intervalo_min(a, b, min_d=1.5 * MM):
                    a_f, b_f = float(a), float(b)
                    if b_f < a_f:
                        a_f, b_f = b_f, a_f
                    if (b_f - a_f) < min_d:
                        m = 0.5 * (a_f + b_f)
                        return (m - 0.5 * min_d, m + 0.5 * min_d)
                    return (a_f, b_f)

                caixas_f = []
                for item_f in pecas:
                    tf = item_f["tipo"]
                    if tf == "poly":
                        xs = [pt[0] for pt in item_f["pts_xz"]]
                        zs = [pt[1] for pt in item_f["pts_xz"]]
                        u0, u1 = min(xs), max(xs)
                        v0_raw, v1_raw = float(item_f["y0"]), float(item_f["y1"])
                        z0, z1 = min(zs), max(zs)
                    elif tf == "cilindro_y":
                        rf = float(item_f["r"])
                        u0, u1 = float(item_f["cx"]) - rf, float(item_f["cx"]) + rf
                        v0_raw, v1_raw = float(item_f["y0"]), float(item_f["y1"])
                        z0, z1 = float(item_f["cz"]) - rf, float(item_f["cz"]) + rf
                    else:
                        u0, u1, v0_raw, v1_raw, z0, z1 = item_f["box"]
                        v0_raw, v1_raw = float(v0_raw), float(v1_raw)
                    if abs(v1_raw - v0_raw) < 1.2 * MM:
                        continue
                    u0, u1 = _ajustar_intervalo_min(u0, u1)
                    v0, v1 = _ajustar_intervalo_min(v0_raw, v1_raw)
                    z0, z1 = _ajustar_intervalo_min(z0, z1)
                    caixas_f.append((u0, u1, v0, v1, z0, z1))

                u_params = {}
                v_params = {}
                uv_rps = {}
                formulas_fer = []

                def _key_mm(val):
                    return int(round(float(val) / (0.1 * MM)))

                def _obter_param_uv(mapa, val, prefixo):
                    k = _key_mm(val)
                    if k not in mapa:
                        idx_p = len(mapa) + 1
                        nm_p = u"{}_{}".format(prefixo, idx_p)
                        _criar_param_comprimento(sdoc, nm_p, float(val), "other", is_instance=False)
                        mapa[k] = (float(val), nm_p)
                    return k, mapa[k][0], mapa[k][1]

                def _obter_rp_fer(u_val, v_val):
                    uk, uv, u_nm = _obter_param_uv(u_params, u_val, u"Ferr_U")
                    vk, vv, v_nm = _obter_param_uv(v_params, v_val, u"Ferr_V")
                    if eh_cam:
                        x_rot = uv * c45 + vv * s45
                        y_rot = -uv * s45 + vv * c45
                        fx_s = u"Base_Off_F + ({0} * cos(Ang_3D_Efet)) + ({1} * sin(Ang_3D_Efet))".format(u_nm, v_nm)
                        fy_s = u"Base_Off_F - ({0} * sin(Ang_3D_Efet)) + ({1} * cos(Ang_3D_Efet))".format(u_nm, v_nm)
                    else:
                        x_rot = uv * c45 - vv * s45
                        y_rot = uv * s45 + vv * c45
                        fx_s = u"Base_Off_F + ({0} * cos(Ang_3D_Efet)) - ({1} * sin(Ang_3D_Efet))".format(u_nm, v_nm)
                        fy_s = u"Base_Off_F + ({0} * sin(Ang_3D_Efet)) + ({1} * cos(Ang_3D_Efet))".format(u_nm, v_nm)
                    uv_k = (uk, vk)
                    if uv_k not in uv_rps:
                        idx_c = len(uv_rps) + 1
                        rpx, _ = _criar_rp_x_formula_diferida(
                            sdoc, None, v_plan, rp_bx, x_rot, u"FX_{}".format(idx_c), fx_s, -base_f,
                            formulas_fer, lote_cotas=lote_cotas_fer
                        )
                        rpy, _ = _criar_rp_y_formula_diferida(
                            sdoc, v_plan, rp_by, y_rot, u"FY_{}".format(idx_c), fy_s, -base_f,
                            formulas_fer, lote_cotas=lote_cotas_fer
                        )
                        uv_rps[uv_k] = (x_rot, y_rot, rpx, rpy)
                    return uv_rps[uv_k]

                sp_xy_fer = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
                lote_alin_fer = []
                exs_fer = []
                cantos_por_caixa = []
                for u0, u1, v0, v1, z0, z1 in caixas_f:
                    cantos_uv = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                    pts_4 = []
                    rps_x4 = []
                    rps_y4 = []
                    for uc, vc in cantos_uv:
                        xr, yr, rpx, rpy = _obter_rp_fer(uc, vc)
                        pts_4.append((xr, yr))
                        rps_x4.append(rpx)
                        rps_y4.append(rpy)
                    cantos_por_caixa.append((pts_4, rps_x4, rps_y4, z0, z1))

                _finalizar_lote_cotas(sdoc, lote_cotas_fer)
                for pts_4, rps_x4, rps_y4, z0, z1 in cantos_por_caixa:
                    ex_f = _criar_extrusao_retangulo_rot_xy(
                        sdoc, v_plan, None, pts_4, rps_x4, rps_y4, z0, z1, None, None, p_mat_fer, mat_cromado,
                        sp_xy=sp_xy_fer, lote_alinhamentos=lote_alin_fer
                    )
                    if ex_f is not None:
                        exs_fer.append(ex_f)

                _finalizar_lote_alinhamentos_rot_xy(sdoc, v_plan, None, lote_alin_fer)
                _aplicar_formulas_diferidas(fm, formulas_fer)
                if p_ang3d is not None:
                    try:
                        fm.Set(p_ang3d, 0.0)
                    except Exception:
                        pass
                sdoc.Regenerate()
                for ex_f in exs_fer:
                    _aplicar_modo_planta(ex_f, "ocultar_total")
            else:
                _construir_pecas_ferragem(sdoc, pecas, p_mat_fer, mat_cromado)

            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_guarnicao(
    app,
    rft_gen,
    out_path,
    gw_ft,
    ge_ft,
    vao_w_ft,
    vao_h_ft,
    offset_y_ft,
    nome_mat,
    cor_rgb,
    nome_tipo=u"4x1 cm",
):
    """Subfamilia UNICA e 100% parametrica de Guarnicao (Alisar) usada em Interior e Exterior.
    Escala dinamicamente por Vao_Largura, Vao_Altura, Largura da Guarnicao, Espessura da Guarnicao e Offset_Face_Y.
    """
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Guarnicao Parametrica") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            mat_est = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=45)
            p_mat = _criar_param_material(sdoc, u"Material da Estrutura", mat_default=mat_est, is_instance=True)
            p_gw = _criar_param_comprimento(sdoc, u"Largura da Guarnição", gw_ft, "geometry", is_instance=True)
            p_ge = _criar_param_comprimento(sdoc, u"Espessura da Guarnição", ge_ft, "geometry", is_instance=True)
            p_vw = _criar_param_comprimento(sdoc, u"Vao_Largura", vao_w_ft, "other", is_instance=True)
            p_vh = _criar_param_comprimento(sdoc, u"Vao_Altura", vao_h_ft, "other", is_instance=True)
            p_off_y = _criar_param_comprimento(sdoc, u"Offset_Face_Y", offset_y_ft, "other", is_instance=True)

            p_mvw = _criar_param_comprimento(
                sdoc, u"Meio_Vao_W", vao_w_ft * 0.5, "other", is_instance=True, formula_str=u"Vao_Largura / 2"
            )
            p_mew = _criar_param_comprimento(
                sdoc,
                u"Meio_Ext_W",
                vao_w_ft * 0.5 + gw_ft,
                "other",
                is_instance=True,
                formula_str=u"(Vao_Largura / 2) + Largura da Guarnição",
            )
            p_teh = _criar_param_comprimento(
                sdoc,
                u"Topo_Ext_H",
                vao_h_ft + gw_ft,
                "other",
                is_instance=True,
                formula_str=u"Vao_Altura + Largura da Guarnição",
            )
            p_y_fim = _criar_param_comprimento(
                sdoc,
                u"Guarn_Y_Fim",
                offset_y_ft + ge_ft,
                "other",
                is_instance=True,
                formula_str=u"Offset_Face_Y + Espessura da Guarnição",
            )

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            hw = float(vao_w_ft) * 0.5
            vh = float(vao_h_ft)
            gw = max(1.0 * CM, float(gw_ft))

            rp_in_e = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -hw, p_mvw, 0.0)
            rp_out_e = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -hw - gw, p_mew, 0.0)
            rp_in_d = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, hw, p_mvw, 0.0)
            rp_out_d = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, hw + gw, p_mew, 0.0)
            rp_z_in = _criar_rp_z(sdoc, v_elev, rp_cz, vh, p_vh, 0.0)
            rp_z_out = _criar_rp_z(sdoc, v_elev, rp_cz, vh + gw, p_teh, 0.0)

            mapa_x = [(-hw - gw, rp_out_e), (-hw, rp_in_e), (hw, rp_in_d), (hw + gw, rp_out_d)]
            mapa_z = [(0.0, rp_cz), (vh, rp_z_in), (vh + gw, rp_z_out)]
            sdoc.Regenerate()

            def _construir_retangulos_guarn():
                g_loc = _planejar_guarnicao_local(vao_w_ft, vao_h_ft, gw_ft, ge_ft)
                exs = []
                for cx in g_loc["montantes"]:
                    ex = _criar_extrusao_xz(sdoc, cx[0], cx[1], offset_y_ft, offset_y_ft + ge_ft, cx[4], cx[5], ancorar_y_zero=True)
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_est, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex, p_off_y, p_y_fim)
                    exs.append((ex, "projecao_alto"))
                for cx in g_loc["travessa"]:
                    ex = _criar_extrusao_xz(sdoc, cx[0], cx[1], offset_y_ft, offset_y_ft + ge_ft, cx[4], cx[5], ancorar_y_zero=True)
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_est, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex, p_off_y, p_y_fim)
                    exs.append((ex, "ocultar_planta_alto"))
                sdoc.Regenerate()
                for ex, _ in exs:
                    _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, mapa_x, mapa_z)
                _unir_geometrias_lista(sdoc, [e for e, _ in exs])
                sdoc.Regenerate()
                for ex, modo_g in exs:
                    _aplicar_modo_planta(ex, modo_g)

            usou_chanfro = False
            st = SubTransaction(sdoc)
            st.Start()
            try:
                lista_c = _planejar_guarnicao_chanfro_45(vao_w_ft, vao_h_ft, gw_ft, ge_ft)
                exs_c = []
                for item_g in lista_c:
                    ex = _criar_extrusao_poligono_xz(
                        sdoc, item_g["pts_xz"], offset_y_ft, offset_y_ft + ge_ft, ancorar_y_zero=True
                    )
                    modo_g = "projecao_alto" if item_g["peca"] == "vert" else "ocultar_planta_alto"
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_est, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex, p_off_y, p_y_fim)
                    exs_c.append((ex, modo_g))
                sdoc.Regenerate()
                for ex, _ in exs_c:
                    _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, mapa_x, mapa_z)
                    sk = getattr(ex, "Sketch", None)
                    if sk is not None and v_elev is not None:
                        for ca in sk.Profile:
                            for crv in ca:
                                p0, p1 = crv.GetEndPoint(0), crv.GetEndPoint(1)
                                if abs(p0.X - p1.X) > 1e-4 and abs(p0.Z - p1.Z) > 1e-4:
                                    for idx_pt, pt in ((0, p0), (1, p1)):
                                        ref_ep = crv.GetEndPointReference(idx_pt)
                                        if ref_ep is not None:
                                            rpx = _achar_rp_proximo(mapa_x, pt.X)
                                            rpz = _achar_rp_proximo(mapa_z, pt.Z)
                                            if rpx is not None:
                                                sdoc.FamilyCreate.NewAlignment(v_elev, rpx.GetReference(), ref_ep)
                                            if rpz is not None:
                                                sdoc.FamilyCreate.NewAlignment(v_elev, rpz.GetReference(), ref_ep)

                # Auto-teste REAL de flex medindo o BoundingBoxXYZ apos alterar Vao_Largura e Vao_Altura
                fm.Set(p_vw, float(vao_w_ft) + 12.0 * CM)
                fm.Set(p_vh, float(vao_h_ft) + 10.0 * CM)
                sdoc.Regenerate()
                bb_dir = exs_c[1][0].get_BoundingBox(None)
                bb_top = exs_c[2][0].get_BoundingBox(None)
                if bb_dir is None or abs(bb_dir.Min.X - (hw + 6.0 * CM)) > 5e-3:
                    raise RuntimeError("Chanfro X nao flexionou")
                if bb_top is None or abs(bb_top.Max.Z - (vh + 10.0 * CM + gw)) > 5e-3:
                    raise RuntimeError("Chanfro Z nao flexionou")
                fm.Set(p_vw, float(vao_w_ft))
                fm.Set(p_vh, float(vao_h_ft))
                sdoc.Regenerate()
                for ex, modo_g in exs_c:
                    _aplicar_modo_planta(ex, modo_g)
                st.Commit()
                usou_chanfro = True
            except Exception:
                try:
                    st.RollBack()
                except Exception:
                    pass

            if not usou_chanfro:
                _construir_retangulos_guarn()

            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_painel(app, rft_gen, out_path, modelo, plano_ref, op, nome_mat, cor_rgb, nome_tipo=u"Painel"):
    """Subfamilia UNICA e 100% parametrica da Folha 3D (oculta em Planta) por modelo."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Painel Parametrico") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            mat_fol = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=45)
            mat_vid = _obter_ou_criar_material(sdoc, u"AutoBIM - Vidro Transparente", (185, 225, 242), transp=75, smooth=90)
            p_mat_fol = _criar_param_material(sdoc, u"Material do Painel", mat_default=mat_fol, is_instance=True)
            p_mat_vid = _criar_param_material(sdoc, u"Material do Visor", mat_default=mat_vid, is_instance=True)

            met = plano_ref["metricas"]
            fw_ft = met["folha_w_ft"]
            fh_ft = met["folha_h_ft"]
            finf_ft = met["folga_inf"]
            ft_ft = met["ft_ft"]
            z_topo = finf_ft + fh_ft
            hw = fw_ft * 0.5

            p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
            p_fh = _criar_param_comprimento(sdoc, u"Folha_Altura", fh_ft, "other", is_instance=True)
            p_finf = _criar_param_comprimento(sdoc, u"Folga Inferior", finf_ft, "geometry", is_instance=True)
            p_mfw = _criar_param_comprimento(
                sdoc, u"Meia_Folha_W", hw, "other", is_instance=True, formula_str=u"Folha_Largura / 2"
            )
            p_ztopo = _criar_param_comprimento(
                sdoc, u"Folha_Z_Topo", z_topo, "other", is_instance=True, formula_str=u"Folga Inferior + Folha_Altura"
            )

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            rp_z0 = _criar_rp_z(sdoc, v_elev, rp_cz, finf_ft, p_finf, 0.0)
            rp_z1 = _criar_rp_z(sdoc, v_elev, rp_cz, z_topo, p_ztopo, 0.0)

            y0_init = plano_ref["folha"][0][2] if plano_ref.get("folha") else (-ft_ft * 0.5)
            y1_init = plano_ref["folha"][0][3] if plano_ref.get("folha") else (ft_ft * 0.5)
            eh_pivo_dobr = modelo in ("lisa", "frisada", "visor", "balcao_giro_2f", "camarao_2f", "camarao_4f")
            if modelo == "pivotante" or eh_pivo_dobr:
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_fy0 = _criar_param_comprimento(
                    sdoc, u"Folha_Y0", -ft_ft * 0.5, "other", is_instance=True, formula_str=u"-Espessura da Folha / 2"
                )
                p_fy1 = _criar_param_comprimento(
                    sdoc, u"Folha_Y1", ft_ft * 0.5, "other", is_instance=True, formula_str=u"Espessura da Folha / 2"
                )
                y0_init, y1_init = -ft_ft * 0.5, ft_ft * 0.5
            elif modelo in ("correr_2f", "balcao_correr_2f"):
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_fy0 = None
                p_fy1 = None
            else:
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_fy0 = _criar_param_comprimento(sdoc, u"Folha_Y0", y0_init, "other", is_instance=True)
                p_fy1 = _criar_param_comprimento(sdoc, u"Folha_Y1", y1_init, "other", is_instance=True)

            exs_para_ocultar = []
            eh_rot3d_painel = modelo in ("lisa", "frisada", "visor", "pivotante", "balcao_giro_2f", "camarao_2f", "camarao_4f")

            if eh_rot3d_painel:
                eh_cam_p = modelo in ("camarao_2f", "camarao_4f")
                ang_init = math.radians(45.0)
                c45 = math.cos(ang_init)
                s45 = math.sin(ang_init)
                p_ang3d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 3D", ang_init, grupo_usuario="constraints",
                    max_graus=(85 if eh_cam_p else 175), min_zero_seguro=True,
                    nome_efetivo=u"Ang_3D_Efet", sufixo=u"3D", valor_efet_init_rad=ang_init,
                )
                base_3d = 10.0 * FT
                p_b3d = _criar_param_comprimento(sdoc, u"Base_Off_3D", base_3d, "other", is_instance=True)
                lote_cotas_p = []
                lote_alin_p = []
                grupos_unir_rot = []
                sp_xy_p = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
                rp_by_3d = _criar_rp_y(sdoc, v_plan, rp_cy, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas_p)
                formulas_painel = []
                cache_x_rot = {}
                cache_y_rot = {}

                def _obter_rp_x_rot(tag_x, rp_bx_ref, x_bx, mode_x, u_key, u_val, u_expr, v_key, v_val, v_expr):
                    k = (tag_x, u_key, v_key)
                    if k in cache_x_rot:
                        return cache_x_rot[k]
                    if mode_x == "giro_e":
                        x_v = x_bx + base_3d + u_val * c45 - v_val * s45
                        parts = [u"Base_Off_3D"]
                        if u_expr:
                            parts.append(u"+ (({}) * cos(Ang_3D_Efet))".format(u_expr))
                        if v_expr:
                            parts.append(u"- (({}) * sin(Ang_3D_Efet))".format(v_expr))
                    elif mode_x == "giro_d":
                        x_v = x_bx + base_3d - u_val * c45 + v_val * s45
                        parts = [u"Base_Off_3D"]
                        if u_expr:
                            parts.append(u"- (({}) * cos(Ang_3D_Efet))".format(u_expr))
                        if v_expr:
                            parts.append(u"+ (({}) * sin(Ang_3D_Efet))".format(v_expr))
                    elif mode_x == "cam_f1":
                        x_v = x_bx + base_3d + u_val * c45 + (ft_ft - v_val) * s45
                        parts = [u"Base_Off_3D"]
                        if u_expr:
                            parts.append(u"+ (({}) * cos(Ang_3D_Efet))".format(u_expr))
                        if v_key == u"w0":
                            parts.append(u"+ (Espessura da Folha * sin(Ang_3D_Efet))")
                    elif mode_x == "cam_f2":
                        x_v = x_bx + base_3d + (fw_ft + u_val) * c45 + (ft_ft + v_val) * s45
                        u_tot = u"Folha_Largura + ({})".format(u_expr) if u_expr else u"Folha_Largura"
                        parts = [u"Base_Off_3D", u"+ (({}) * cos(Ang_3D_Efet))".format(u_tot)]
                        if v_key == u"w0":
                            parts.append(u"+ (Espessura da Folha * sin(Ang_3D_Efet))")
                        else:
                            parts.append(u"+ (2 * Espessura da Folha * sin(Ang_3D_Efet))")
                    elif mode_x == "cam_f3":
                        x_v = x_bx + base_3d - u_val * c45 - (ft_ft - v_val) * s45
                        parts = [u"Base_Off_3D"]
                        if u_expr:
                            parts.append(u"- (({}) * cos(Ang_3D_Efet))".format(u_expr))
                        if v_key == u"w0":
                            parts.append(u"- (Espessura da Folha * sin(Ang_3D_Efet))")
                    else:  # "cam_f4"
                        x_v = x_bx + base_3d - (fw_ft + u_val) * c45 - (ft_ft + v_val) * s45
                        u_tot = u"Folha_Largura + ({})".format(u_expr) if u_expr else u"Folha_Largura"
                        parts = [u"Base_Off_3D", u"- (({}) * cos(Ang_3D_Efet))".format(u_tot)]
                        if v_key == u"w0":
                            parts.append(u"- (Espessura da Folha * sin(Ang_3D_Efet))")
                        else:
                            parts.append(u"- (2 * Espessura da Folha * sin(Ang_3D_Efet))")
                    f_str = u" ".join(parts)
                    nm_p = u"PX3D_{}".format(len(cache_x_rot) + 1)
                    rp, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_ref, x_v, nm_p, f_str, x_bx,
                        formulas_painel, lote_cotas=lote_cotas_p
                    )
                    cache_x_rot[k] = (x_v, rp)
                    return cache_x_rot[k]

                def _obter_rp_y_rot(mode_y, u_key, u_val, u_expr, v_key, v_val, v_expr):
                    k = (mode_y, u_key, v_key)
                    if k in cache_y_rot:
                        return cache_y_rot[k]
                    if mode_y == "cam_y1":
                        y_v = y0_init + u_val * s45 + v_val * c45
                        parts = [u"Base_Off_3D + Folha_Y0"]
                        if u_expr:
                            parts.append(u"+ (({}) * sin(Ang_3D_Efet))".format(u_expr))
                        if v_expr:
                            parts.append(u"+ (({}) * cos(Ang_3D_Efet))".format(v_expr))
                    elif mode_y == "cam_y2":
                        y_v = y0_init + (fw_ft - u_val) * s45 + v_val * c45
                        u_rem = u"Folha_Largura - ({})".format(u_expr) if u_expr else u"Folha_Largura"
                        parts = [u"Base_Off_3D + Folha_Y0"]
                        if u_val < fw_ft - 1e-6:
                            parts.append(u"+ (({}) * sin(Ang_3D_Efet))".format(u_rem))
                        if v_expr:
                            parts.append(u"+ (({}) * cos(Ang_3D_Efet))".format(v_expr))
                    else:  # "giro"
                        y_v = u_val * s45 + v_val * c45
                        parts = [u"Base_Off_3D"]
                        if u_expr:
                            parts.append(u"+ (({}) * sin(Ang_3D_Efet))".format(u_expr))
                        if v_expr:
                            parts.append(u"+ (({}) * cos(Ang_3D_Efet))".format(v_expr))
                    f_str = u" ".join(parts)
                    nm_p = u"PY3D_{}".format(len(cache_y_rot) + 1)
                    rp, _ = _criar_rp_y_formula_diferida(
                        sdoc, v_plan, rp_by_3d, y_v, nm_p, f_str, -base_3d,
                        formulas_painel, lote_cotas=lote_cotas_p
                    )
                    cache_y_rot[k] = (y_v, rp)
                    return cache_y_rot[k]

                def _criar_box_rot(
                    tag_x, rp_bx_ref, x_bx, mode_x, mode_y,
                    u0_spec, u1_spec, v0_spec, v1_spec, z0, z1, p_z0, p_z1, p_mat, mat_obj, is_solid=True
                ):
                    uk0, uv0, ue0 = u0_spec
                    uk1, uv1, ue1 = u1_spec
                    vk0, vv0, ve0 = v0_spec
                    vk1, vv1, ve1 = v1_spec
                    cantos = [(uk0, uv0, ue0, vk0, vv0, ve0), (uk1, uv1, ue1, vk0, vv0, ve0),
                              (uk1, uv1, ue1, vk1, vv1, ve1), (uk0, uv0, ue0, vk1, vv1, ve1)]
                    pts_4 = []
                    rps_x4 = []
                    rps_y4 = []
                    for uk, uv, ue, vk, vv, ve in cantos:
                        xv, rpx = _obter_rp_x_rot(tag_x, rp_bx_ref, x_bx, mode_x, uk, uv, ue, vk, vv, ve)
                        yv, rpy = _obter_rp_y_rot(mode_y, uk, uv, ue, vk, vv, ve)
                        pts_4.append((xv, yv))
                        rps_x4.append(rpx)
                        rps_y4.append(rpy)
                    ex = _criar_extrusao_retangulo_rot_xy(
                        sdoc, v_plan, None, pts_4, rps_x4, rps_y4, z0, z1, p_z0, p_z1, p_mat, mat_obj,
                        sp_xy=sp_xy_p, lote_alinhamentos=lote_alin_p, is_solid=is_solid
                    )
                    if ex is not None and is_solid:
                        exs_para_ocultar.append(ex)
                    return ex

                u0_h = (u"0", 0.0, None)
                uf_w = (u"fw", fw_ft, u"Folha_Largura")
                vy_0 = (u"fy0", y0_init, u"Folha_Y0")
                vy_1 = (u"fy1", y1_init, u"Folha_Y1")

                if modelo == "frisada":
                    n_f = max(2, int(op.get("frisos_qtd", 5)))
                    hf = max(0.5, float(op.get("friso_larg_cm", 1.0))) * CM
                    pf = min(0.30 * CM, ft_ft * 0.15)
                    rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas_p)

                    p_fl = _criar_param_comprimento(sdoc, u"Largura do Friso", hf, "geometry", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Meia_Larg_Friso", hf * 0.5, "other", is_instance=True, formula_str=u"Largura do Friso / 2"
                    )
                    _criar_param_comprimento(sdoc, u"Margem_Friso_Z", 22.0 * CM, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Friso_Zona_Util", max(10.0 * CM, fh_ft - 44.0 * CM),
                        "other", is_instance=True, formula_str=u"Folha_Altura - (2 * Margem_Friso_Z)",
                    )
                    _criar_param_comprimento(
                        sdoc, u"Passo_Friso", max(10.0 * CM, fh_ft - 44.0 * CM) / float(max(1, n_f - 1)),
                        "other", is_instance=True, formula_str=u"Friso_Zona_Util / {}".format(max(1, n_f - 1)),
                    )
                    _criar_param_comprimento(sdoc, u"Prof_Friso_Y", pf, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Friso_Y0", y0_init + pf, "other", is_instance=True, formula_str=u"Folha_Y0 + Prof_Friso_Y"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Friso_Y1", y1_init - pf, "other", is_instance=True, formula_str=u"Folha_Y1 - Prof_Friso_Y"
                    )
                    vy_f0 = (u"fry0", y0_init + pf, u"Friso_Y0")
                    vy_f1 = (u"fry1", y1_init - pf, u"Friso_Y1")

                    z_ini_f = finf_ft + 22.0 * CM
                    z_fim_f = z_topo - 22.0 * CM
                    span = max(10.0 * CM, z_fim_f - z_ini_f)
                    passo = span / float(max(1, n_f - 1)) if n_f > 1 else span

                    grupo_fr = []
                    ex_miolo = _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        u0_h, uf_w, vy_f0, vy_f1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )
                    if ex_miolo is not None:
                        grupo_fr.append(ex_miolo)

                    z_cur = finf_ft
                    pz_cur = p_finf
                    for idx_f in range(n_f):
                        zf_c = z_ini_f + idx_f * passo
                        zf0 = zf_c - hf * 0.5
                        zf1 = zf0 + hf
                        if idx_f == 0:
                            f_zf0 = u"Folga Inferior + Margem_Friso_Z - Meia_Larg_Friso"
                        else:
                            f_zf0 = u"Folga Inferior + Margem_Friso_Z + ({} * Passo_Friso) - Meia_Larg_Friso".format(idx_f)
                        f_zf1 = u"Friso_{}_Z0 + Largura do Friso".format(idx_f)
                        p_zf0 = _criar_param_comprimento(sdoc, u"Friso_{}_Z0".format(idx_f), zf0, "other", is_instance=True, formula_str=f_zf0)
                        p_zf1 = _criar_param_comprimento(sdoc, u"Friso_{}_Z1".format(idx_f), zf1, "other", is_instance=True, formula_str=f_zf1)
                        ex_c = _criar_box_rot(
                            "e", rp_bx, -base_3d, "giro_e", "giro",
                            u0_h, uf_w, vy_0, vy_1, z_cur, zf0, pz_cur, p_zf0, p_mat_fol, mat_fol
                        )
                        if ex_c is not None:
                            grupo_fr.append(ex_c)
                        z_cur = zf1
                        pz_cur = p_zf1

                    ex_top = _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        u0_h, uf_w, vy_0, vy_1, z_cur, z_topo, pz_cur, p_ztopo, p_mat_fol, mat_fol
                    )
                    if ex_top is not None:
                        grupo_fr.append(ex_top)
                    grupos_unir_rot.append(grupo_fr)

                elif modelo == "visor":
                    vb = plano_ref.get("visor_bounds") or (-22.5 * CM, 22.5 * CM, 135.0 * CM, 190.0 * CM)
                    vx0_r, vx1_r, vz0, vz1 = vb
                    vw_v = vx1_r - vx0_r
                    vh_v = vz1 - vz0
                    vp_v = vz0
                    mw_v = float(op.get("visor_mold_cm", 2.0)) * CM
                    vx0, vx1 = hw - vw_v * 0.5, hw + vw_v * 0.5
                    rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas_p)

                    _criar_param_comprimento(sdoc, u"Largura do Visor", vw_v, "geometry", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Altura do Visor", vh_v, "geometry", is_instance=True)
                    p_vp = _criar_param_comprimento(sdoc, u"Peitoril do Visor", vp_v, "geometry", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Moldura do Visor", mw_v, "geometry", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Meia_Visor_W", vw_v * 0.5, "other", is_instance=True, formula_str=u"Largura do Visor / 2"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Visor_U0", vx0, "other", is_instance=True, formula_str=u"Meia_Folha_W - Meia_Visor_W"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Visor_U1", vx1, "other", is_instance=True, formula_str=u"Meia_Folha_W + Meia_Visor_W"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Mold_Visor_U0", vx0 - mw_v, "other", is_instance=True, formula_str=u"Visor_U0 - Moldura do Visor"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Mold_Visor_U1", vx1 + mw_v, "other", is_instance=True, formula_str=u"Visor_U1 + Moldura do Visor"
                    )
                    p_vz1 = _criar_param_comprimento(
                        sdoc, u"Visor_Z1", vz1, "other", is_instance=True, formula_str=u"Peitoril do Visor + Altura do Visor"
                    )
                    _criar_param_comprimento(sdoc, u"Vidro_Meia_Esp", 3.0 * MM, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Folha_Centro_Y", 0.5 * (y0_init + y1_init), "other", is_instance=True, formula_str=u"(Folha_Y0 + Folha_Y1) / 2"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Vidro_Y0", 0.5 * (y0_init + y1_init) - 3.0 * MM, "other", is_instance=True, formula_str=u"Folha_Centro_Y - Vidro_Meia_Esp"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Vidro_Y1", 0.5 * (y0_init + y1_init) + 3.0 * MM, "other", is_instance=True, formula_str=u"Folha_Centro_Y + Vidro_Meia_Esp"
                    )
                    _criar_param_comprimento(sdoc, u"Mold_Visor_Proj", 0.25 * CM, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Mold_Ext_Y1", y1_init + 0.25 * CM, "other", is_instance=True, formula_str=u"Folha_Y1 + Mold_Visor_Proj"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Mold_Int_Y0", y0_init - 0.25 * CM, "other", is_instance=True, formula_str=u"Folha_Y0 - Mold_Visor_Proj"
                    )
                    p_mz0 = _criar_param_comprimento(
                        sdoc, u"Mold_Visor_Z0", vz0 - mw_v, "other", is_instance=True, formula_str=u"Peitoril do Visor - Moldura do Visor"
                    )
                    p_mz1 = _criar_param_comprimento(
                        sdoc, u"Mold_Visor_Z1", vz1 + mw_v, "other", is_instance=True, formula_str=u"Visor_Z1 + Moldura do Visor"
                    )

                    uv_0 = (u"vu0", vx0, u"Visor_U0")
                    uv_1 = (u"vu1", vx1, u"Visor_U1")
                    um_0 = (u"mu0", vx0 - mw_v, u"Mold_Visor_U0")
                    um_1 = (u"mu1", vx1 + mw_v, u"Mold_Visor_U1")
                    vy_v0 = (u"vy0", -3.0 * MM, u"Vidro_Y0")
                    vy_v1 = (u"vy1", 3.0 * MM, u"Vidro_Y1")
                    vy_m0 = (u"my0", y0_init - 0.25 * CM, u"Mold_Int_Y0")
                    vy_m1 = (u"my1", y1_init + 0.25 * CM, u"Mold_Ext_Y1")

                    # Folha unica monolitica cortada por Void interno parametrico (zero linhas de emenda!)
                    ex_folha = _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        u0_h, uf_w, vy_0, vy_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )
                    ex_void = _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        uv_0, uv_1, vy_m0, vy_m1, vz0, vz1, p_vp, p_vz1, None, None, is_solid=False
                    )
                    if ex_folha is not None and ex_void is not None:
                        cls_cea = globals().get("CombinableElementArray", None)
                        if cls_cea is not None:
                            try:
                                cea = cls_cea()
                                cea.Append(ex_folha)
                                cea.Append(ex_void)
                                sdoc.CombineElements(cea)
                            except Exception:
                                pass

                    _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        uv_0, uv_1, vy_v0, vy_v1, vz0, vz1, p_vp, p_vz1, p_mat_vid, mat_vid
                    )

                    grupo_mold_vis = []
                    for u_a, u_b, z_a, z_b, pza, pzb in (
                        (um_0, uv_0, vz0 - mw_v, vz1 + mw_v, p_mz0, p_mz1),
                        (uv_1, um_1, vz0 - mw_v, vz1 + mw_v, p_mz0, p_mz1),
                        (uv_0, uv_1, vz0 - mw_v, vz0, p_mz0, p_vp),
                        (uv_0, uv_1, vz1, vz1 + mw_v, p_vz1, p_mz1),
                    ):
                        ex_m = _criar_box_rot(
                            "e", rp_bx, -base_3d, "giro_e", "giro",
                            u_a, u_b, vy_m0, vy_m1, z_a, z_b, pza, pzb, p_mat_fol, mat_fol
                        )
                        if ex_m is not None:
                            grupo_mold_vis.append(ex_m)
                    grupos_unir_rot.append(grupo_mold_vis)

                elif modelo == "balcao_giro_2f":
                    mw_2f = met.get("mold_folha_ft", min(10.0 * CM, fw_ft * 0.28))
                    tw_2f = met.get("trav_grid_ft", 4.0 * CM)
                    n_cols = met.get("grid_cols", 2)
                    n_rows = met.get("grid_rows", 5)
                    fresta_g = met.get("fresta_ft", 0.20 * CM)

                    _criar_param_comprimento(sdoc, u"Largura da Moldura da Folha", mw_2f, "geometry", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Largura da Travessa", tw_2f, "geometry", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Fresta_Central_Dupla", fresta_g, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Meia_Fresta", fresta_g * 0.5, "other", is_instance=True, formula_str=u"Fresta_Central_Dupla / 2"
                    )
                    p_hinge_d = _criar_param_comprimento(
                        sdoc, u"Hinge_Dist_C", 0.5 * fresta_g + fw_ft, "other", is_instance=True, formula_str=u"Meia_Fresta + Folha_Largura"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Vidro_U1", fw_ft - mw_2f, "other", is_instance=True, formula_str=u"Folha_Largura - Largura da Moldura da Folha"
                    )
                    p_vz0_2f = _criar_param_comprimento(
                        sdoc, u"Vidro2F_Z0", finf_ft + mw_2f, "other", is_instance=True, formula_str=u"Folga Inferior + Largura da Moldura da Folha"
                    )
                    p_vz1_2f = _criar_param_comprimento(
                        sdoc, u"Vidro2F_Z1", z_topo - mw_2f, "other", is_instance=True, formula_str=u"Folha_Z_Topo - Largura da Moldura da Folha"
                    )
                    _criar_param_comprimento(sdoc, u"Vidro_Meia_Esp", 3.0 * MM, "other", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"VidroG_Y0", -3.0 * MM, "other", is_instance=True, formula_str=u"-Vidro_Meia_Esp"
                    )
                    _criar_param_comprimento(
                        sdoc, u"VidroG_Y1", 3.0 * MM, "other", is_instance=True, formula_str=u"Vidro_Meia_Esp"
                    )

                    x_he = -(0.5 * fresta_g + fw_ft)
                    x_hd = 0.5 * fresta_g + fw_ft
                    rp_he = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_he, p_hinge_d, 0.0, lote_cotas=lote_cotas_p)
                    rp_hd = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_hd, p_hinge_d, 0.0, lote_cotas=lote_cotas_p)
                    rp_bx_e = _criar_rp_x(sdoc, None, v_plan, rp_he, x_he - base_3d, p_b3d, x_he, lote_cotas=lote_cotas_p)
                    rp_bx_d = _criar_rp_x(sdoc, None, v_plan, rp_hd, x_hd - base_3d, p_b3d, x_hd, lote_cotas=lote_cotas_p)

                    vx0, vx1 = mw_2f, fw_ft - mw_2f
                    vz0, vz1 = finf_ft + mw_2f, z_topo - mw_2f
                    uv_0 = (u"vu0", vx0, u"Largura da Moldura da Folha")
                    uv_1 = (u"vu1", vx1, u"Vidro_U1")
                    vy_vg0 = (u"vgy0", -3.0 * MM, u"VidroG_Y0")
                    vy_vg1 = (u"vgy1", 3.0 * MM, u"VidroG_Y1")

                    travs_u = []
                    if n_cols >= 2 and (vx1 - vx0) > (n_cols - 1) * tw_2f + 2.0 * CM:
                        vao_vw = vx1 - vx0
                        passo_gx = (vao_vw - (n_cols - 1) * tw_2f) / float(n_cols)
                        _criar_param_comprimento(
                            sdoc, u"Vao_Vidro_3D_W", vao_vw, "other", is_instance=True,
                            formula_str=u"Folha_Largura - (2 * Largura da Moldura da Folha)",
                        )
                        _criar_param_comprimento(
                            sdoc, u"Passo_Grid_3D_X", passo_gx, "other", is_instance=True,
                            formula_str=u"(Vao_Vidro_3D_W - ({} * Largura da Travessa)) / {}".format(n_cols - 1, n_cols),
                        )
                        for ic in range(1, n_cols):
                            off_a = ic * passo_gx + (ic - 1) * tw_2f
                            off_b = off_a + tw_2f
                            nm_ua = u"Grid3D_U0_{}".format(ic)
                            nm_ub = u"Grid3D_U1_{}".format(ic)
                            _criar_param_comprimento(
                                sdoc, nm_ua, vx0 + off_a, "other", is_instance=True,
                                formula_str=u"Largura da Moldura da Folha + ({} * Passo_Grid_3D_X) + ({} * Largura da Travessa)".format(ic, ic - 1),
                            )
                            _criar_param_comprimento(
                                sdoc, nm_ub, vx0 + off_b, "other", is_instance=True,
                                formula_str=u"{} + Largura da Travessa".format(nm_ua),
                            )
                            travs_u.append(((nm_ua, vx0 + off_a, nm_ua), (nm_ub, vx0 + off_b, nm_ub)))

                    travs_hz = []
                    if n_rows >= 2 and (vz1 - vz0) > (n_rows - 1) * tw_2f + 2.0 * CM:
                        vao_vh = vz1 - vz0
                        passo_gz = (vao_vh - (n_rows - 1) * tw_2f) / float(n_rows)
                        _criar_param_comprimento(
                            sdoc, u"Vao_Vidro_3D_H", vao_vh, "other", is_instance=True,
                            formula_str=u"Folha_Altura - (2 * Largura da Moldura da Folha)",
                        )
                        _criar_param_comprimento(
                            sdoc, u"Passo_Grid_3D_Z", passo_gz, "other", is_instance=True,
                            formula_str=u"(Vao_Vidro_3D_H - ({} * Largura da Travessa)) / {}".format(n_rows - 1, n_rows),
                        )
                        for ir in range(1, n_rows):
                            off_za = ir * passo_gz + (ir - 1) * tw_2f
                            off_zb = off_za + tw_2f
                            p_gza = _criar_param_comprimento(
                                sdoc, u"Grid3D_HZ0_{}".format(ir), vz0 + off_za, "other", is_instance=True,
                                formula_str=u"Vidro2F_Z0 + ({} * Passo_Grid_3D_Z) + ({} * Largura da Travessa)".format(ir, ir - 1),
                            )
                            p_gzb = _criar_param_comprimento(
                                sdoc, u"Grid3D_HZ1_{}".format(ir), vz0 + off_zb, "other", is_instance=True,
                                formula_str=u"Grid3D_HZ0_{} + Largura da Travessa".format(ir),
                            )
                            travs_hz.append((vz0 + off_za, vz0 + off_zb, p_gza, p_gzb))

                    for tag_f, rp_bxf, x_bxf, mode_xf in (
                        ("e", rp_bx_e, x_he - base_3d, "giro_e"),
                        ("d", rp_bx_d, x_hd - base_3d, "giro_d"),
                    ):
                        grp_bg = []
                        for u_a, u_b, z_a, z_b, pza, pzb in (
                            (u0_h, uv_0, finf_ft, z_topo, p_finf, p_ztopo),
                            (uv_1, uf_w, finf_ft, z_topo, p_finf, p_ztopo),
                            (uv_0, uv_1, finf_ft, vz0, p_finf, p_vz0_2f),
                            (uv_0, uv_1, vz1, z_topo, p_vz1_2f, p_ztopo),
                        ):
                            ex_m = _criar_box_rot(
                                tag_f, rp_bxf, x_bxf, mode_xf, "giro",
                                u_a, u_b, vy_0, vy_1, z_a, z_b, pza, pzb, p_mat_fol, mat_fol
                            )
                            if ex_m is not None:
                                grp_bg.append(ex_m)
                        _criar_box_rot(
                            tag_f, rp_bxf, x_bxf, mode_xf, "giro",
                            uv_0, uv_1, vy_vg0, vy_vg1, vz0, vz1, p_vz0_2f, p_vz1_2f, p_mat_vid, mat_vid
                        )
                        for ua_t, ub_t in travs_u:
                            ex_tv = _criar_box_rot(
                                tag_f, rp_bxf, x_bxf, mode_xf, "giro",
                                ua_t, ub_t, vy_0, vy_1, vz0, vz1, p_vz0_2f, p_vz1_2f, p_mat_fol, mat_fol
                            )
                            if ex_tv is not None:
                                grp_bg.append(ex_tv)
                        for mza, mzb, pza, pzb in travs_hz:
                            ex_th = _criar_box_rot(
                                tag_f, rp_bxf, x_bxf, mode_xf, "giro",
                                uv_0, uv_1, vy_0, vy_1, mza, mzb, pza, pzb, p_mat_fol, mat_fol
                            )
                            if ex_th is not None:
                                grp_bg.append(ex_th)
                        grupos_unir_rot.append(grp_bg)

                elif modelo in ("camarao_2f", "camarao_4f"):
                    w_livre_ft = met["w_livre_ft"]
                    folga_inst = met["folga_inst"]
                    _criar_param_comprimento(sdoc, u"Vao_Largura", w_livre_ft, "other", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Folga de Instalação", folga_inst, "geometry", is_instance=True)
                    p_ced = _criar_param_comprimento(
                        sdoc, u"Cam_Hinge_Dist", w_livre_ft * 0.5 - folga_inst, "other", is_instance=True,
                        formula_str=u"(Vao_Largura / 2) - Folga de Instalação",
                    )
                    vw_0 = (u"w0", 0.0, None)
                    vw_1 = (u"wt", ft_ft, u"Espessura da Folha")
                    x_ce0 = -(w_livre_ft * 0.5 - folga_inst)
                    rp_he = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_ce0, p_ced, 0.0, lote_cotas=lote_cotas_p)
                    rp_bx_e = _criar_rp_x(sdoc, None, v_plan, rp_he, x_ce0 - base_3d, p_b3d, x_ce0, lote_cotas=lote_cotas_p)
                    _criar_box_rot(
                        "c1", rp_bx_e, x_ce0 - base_3d, "cam_f1", "cam_y1",
                        u0_h, uf_w, vw_0, vw_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )
                    _criar_box_rot(
                        "c2", rp_bx_e, x_ce0 - base_3d, "cam_f2", "cam_y2",
                        u0_h, uf_w, vw_0, vw_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )
                    if modelo == "camarao_4f":
                        x_cd0 = w_livre_ft * 0.5 - folga_inst
                        rp_hd = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_cd0, p_ced, 0.0, lote_cotas=lote_cotas_p)
                        rp_bx_d = _criar_rp_x(sdoc, None, v_plan, rp_hd, x_cd0 - base_3d, p_b3d, x_cd0, lote_cotas=lote_cotas_p)
                        _criar_box_rot(
                            "c3", rp_bx_d, x_cd0 - base_3d, "cam_f3", "cam_y1",
                            u0_h, uf_w, vw_0, vw_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                        )
                        _criar_box_rot(
                            "c4", rp_bx_d, x_cd0 - base_3d, "cam_f4", "cam_y2",
                            u0_h, uf_w, vw_0, vw_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                        )

                elif modelo == "pivotante":
                    rec_ft = met["recuo_pivo_ft"]
                    _criar_param_comprimento(sdoc, u"Recuo do Pivô", rec_ft, "geometry", is_instance=True)
                    _criar_param_comprimento(
                        sdoc, u"Neg_Recuo_Pivo", -rec_ft, "other", is_instance=True, formula_str=u"-Recuo do Pivô"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Raio_Pivo_Maior", fw_ft - rec_ft, "other", is_instance=True, formula_str=u"Folha_Largura - Recuo do Pivô"
                    )
                    rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas_p)
                    _criar_box_rot(
                        "p", rp_bx, -base_3d, "giro_e", "giro",
                        (u"uneg", -rec_ft, u"Neg_Recuo_Pivo"),
                        (u"rmaior", fw_ft - rec_ft, u"Raio_Pivo_Maior"),
                        vy_0, vy_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )

                else:  # "lisa"
                    rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas_p)
                    _criar_box_rot(
                        "e", rp_bx, -base_3d, "giro_e", "giro",
                        u0_h, uf_w, vy_0, vy_1, finf_ft, z_topo, p_finf, p_ztopo, p_mat_fol, mat_fol
                    )

                _finalizar_lote_cotas(sdoc, lote_cotas_p)
                _finalizar_lote_alinhamentos_rot_xy(sdoc, v_plan, None, lote_alin_p)
                for grp_u in grupos_unir_rot:
                    _unir_geometrias_lista(sdoc, grp_u)
                _aplicar_formulas_diferidas(fm, formulas_painel)
                if p_ang3d is not None:
                    try:
                        fm.Set(p_ang3d, 0.0)
                    except Exception:
                        pass
                sdoc.Regenerate()

            elif modelo in ("correr_2f", "balcao_correr_2f"):
                eh_balc_3d = modelo in ("balcao_correr_2f", "balcao_giro_2f")
                eh_balc_giro_3d = (modelo == "balcao_giro_2f")
                mw_2f = met.get("mold_folha_ft", min(10.0 * CM, fw_ft * 0.28)) if eh_balc_3d else min(7.0 * CM, fw_ft * 0.25)
                tw_2f = met.get("trav_grid_ft", 4.0 * CM)
                n_cols = met.get("grid_cols", 1) if eh_balc_3d else 1
                n_rows = met.get("grid_rows", 1) if eh_balc_3d else 1

                p_mw2 = _criar_param_comprimento(sdoc, u"Largura da Moldura da Folha", mw_2f, "geometry", is_instance=True)
                p_tw2 = _criar_param_comprimento(sdoc, u"Largura da Travessa", tw_2f, "geometry", is_instance=True)
                p_vz0_2f = _criar_param_comprimento(
                    sdoc, u"Vidro2F_Z0", finf_ft + mw_2f, "other", is_instance=True, formula_str=u"Folga Inferior + Largura da Moldura da Folha"
                )
                p_vz1_2f = _criar_param_comprimento(
                    sdoc, u"Vidro2F_Z1", z_topo - mw_2f, "other", is_instance=True, formula_str=u"Folha_Z_Topo - Largura da Moldura da Folha"
                )
                _criar_param_comprimento(sdoc, u"Vidro_Meia_Esp", 3.0 * MM, "other", is_instance=True)

                if eh_balc_giro_3d:
                    fresta_g = met.get("fresta_ft", 0.20 * CM)
                    _criar_param_comprimento(sdoc, u"Fresta_Central_Dupla", fresta_g, "other", is_instance=True)
                    p_mf = _criar_param_comprimento(
                        sdoc, u"Meia_Fresta", fresta_g * 0.5, "other", is_instance=True, formula_str=u"Fresta_Central_Dupla / 2"
                    )
                    _criar_param_comprimento(
                        sdoc, u"Folha_Centro_Y", 0.5 * (y0_init + y1_init), "other", is_instance=True, formula_str=u"(Folha_Y0 + Folha_Y1) / 2"
                    )
                    p_vid_g_y0 = _criar_param_comprimento(
                        sdoc, u"Vidro2F_G_Y0", 0.5 * (y0_init + y1_init) - 3.0 * MM, "other", is_instance=True,
                        formula_str=u"Folha_Centro_Y - Vidro_Meia_Esp",
                    )
                    p_vid_g_y1 = _criar_param_comprimento(
                        sdoc, u"Vidro2F_G_Y1", 0.5 * (y0_init + y1_init) + 3.0 * MM, "other", is_instance=True,
                        formula_str=u"Folha_Centro_Y + Vidro_Meia_Esp",
                    )
                    x1_1 = -0.5 * fresta_g
                    xL = x1_1 - fw_ft
                    x2_0 = 0.5 * fresta_g
                    xR = x2_0 + fw_ft
                    rp_x1_1 = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, x1_1, p_mf, 0.0)
                    rp_x2_0 = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, x2_0, p_mf, 0.0)
                    rp_xL = _criar_rp_x(sdoc, v_elev, v_plan, rp_x1_1, xL, p_fw, x1_1)
                    rp_xR = _criar_rp_x(sdoc, v_elev, v_plan, rp_x2_0, xR, p_fw, x2_0)
                    pares_fx_3d = (
                        (xL, x1_1, y0_init, y1_init, p_fy0, p_fy1, p_vid_g_y0, p_vid_g_y1, xL + mw_2f, x1_1 - mw_2f),
                        (x2_0, xR, y0_init, y1_init, p_fy0, p_fy1, p_vid_g_y0, p_vid_g_y1, x2_0 + mw_2f, xR - mw_2f),
                    )
                else:
                    w_livre_ft = met["w_livre_ft"]
                    trans_ft = met.get("transpasse_ft", 7.0 * CM)
                    _criar_param_comprimento(sdoc, u"Vao_Largura", w_livre_ft, "other", is_instance=True)
                    _criar_param_comprimento(sdoc, u"Transpasse Central", trans_ft, "geometry", is_instance=True)
                    p_mvl = _criar_param_comprimento(
                        sdoc, u"Meia_Vao_W", w_livre_ft * 0.5, "other", is_instance=True, formula_str=u"Vao_Largura / 2"
                    )
                    p_mtr = _criar_param_comprimento(
                        sdoc, u"Meia_Transpasse", trans_ft * 0.5, "other", is_instance=True, formula_str=u"Transpasse Central / 2"
                    )
                    _criar_param_comprimento(sdoc, u"Eixo_Folha_2F", 2.2 * CM, "other", is_instance=True)
                    p_f1_y0 = _criar_param_comprimento(
                        sdoc, u"Folha1_Y0", -2.2 * CM - ft_ft * 0.5, "other", is_instance=True, formula_str=u"-Eixo_Folha_2F - (Espessura da Folha / 2)"
                    )
                    p_f1_y1 = _criar_param_comprimento(
                        sdoc, u"Folha1_Y1", -2.2 * CM + ft_ft * 0.5, "other", is_instance=True, formula_str=u"-Eixo_Folha_2F + (Espessura da Folha / 2)"
                    )
                    p_f2_y0 = _criar_param_comprimento(
                        sdoc, u"Folha2_Y0", 2.2 * CM - ft_ft * 0.5, "other", is_instance=True, formula_str=u"Eixo_Folha_2F - (Espessura da Folha / 2)"
                    )
                    p_f2_y1 = _criar_param_comprimento(
                        sdoc, u"Folha2_Y1", 2.2 * CM + ft_ft * 0.5, "other", is_instance=True, formula_str=u"Eixo_Folha_2F + (Espessura da Folha / 2)"
                    )
                    p_v1_y0 = _criar_param_comprimento(
                        sdoc, u"Vidro1_Y0", -2.2 * CM - 3.0 * MM, "other", is_instance=True, formula_str=u"-Eixo_Folha_2F - Vidro_Meia_Esp"
                    )
                    p_v1_y1 = _criar_param_comprimento(
                        sdoc, u"Vidro1_Y1", -2.2 * CM + 3.0 * MM, "other", is_instance=True, formula_str=u"-Eixo_Folha_2F + Vidro_Meia_Esp"
                    )
                    p_v2_y0 = _criar_param_comprimento(
                        sdoc, u"Vidro2_Y0", 2.2 * CM - 3.0 * MM, "other", is_instance=True, formula_str=u"Eixo_Folha_2F - Vidro_Meia_Esp"
                    )
                    p_v2_y1 = _criar_param_comprimento(
                        sdoc, u"Vidro2_Y1", 2.2 * CM + 3.0 * MM, "other", is_instance=True, formula_str=u"Eixo_Folha_2F + Vidro_Meia_Esp"
                    )
                    xL = -w_livre_ft * 0.5
                    xR = w_livre_ft * 0.5
                    x1_1 = trans_ft * 0.5
                    x2_0 = -trans_ft * 0.5
                    rp_xL = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, xL, p_mvl, 0.0)
                    rp_xR = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, xR, p_mvl, 0.0)
                    rp_x1_1 = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, x1_1, p_mtr, 0.0)
                    rp_x2_0 = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, x2_0, p_mtr, 0.0)
                    pares_fx_3d = (
                        (xL, x1_1, -2.2 * CM - ft_ft * 0.5, -2.2 * CM + ft_ft * 0.5, p_f1_y0, p_f1_y1, p_v1_y0, p_v1_y1, xL + mw_2f, x1_1 - mw_2f),
                        (x2_0, xR, 2.2 * CM - ft_ft * 0.5, 2.2 * CM + ft_ft * 0.5, p_f2_y0, p_f2_y1, p_v2_y0, p_v2_y1, x2_0 + mw_2f, xR - mw_2f),
                    )

                vx1_0, vx1_1 = xL + mw_2f, x1_1 - mw_2f
                vx2_0, vx2_1 = x2_0 + mw_2f, xR - mw_2f
                vz0, vz1 = finf_ft + mw_2f, z_topo - mw_2f

                rp_vx1_0 = _criar_rp_x(sdoc, v_elev, v_plan, rp_xL, vx1_0, p_mw2, xL)
                rp_vx1_1 = _criar_rp_x(sdoc, v_elev, v_plan, rp_x1_1, vx1_1, p_mw2, x1_1)
                rp_vx2_0 = _criar_rp_x(sdoc, v_elev, v_plan, rp_x2_0, vx2_0, p_mw2, x2_0)
                rp_vx2_1 = _criar_rp_x(sdoc, v_elev, v_plan, rp_xR, vx2_1, p_mw2, xR)
                rp_vz0 = _criar_rp_z(sdoc, v_elev, rp_cz, vz0, p_vz0_2f, 0.0)
                rp_vz1 = _criar_rp_z(sdoc, v_elev, rp_cz, vz1, p_vz1_2f, 0.0)

                mapa_x_f1 = [
                    (xL, rp_xL),
                    (x1_1, rp_x1_1),
                    (vx1_0, rp_vx1_0),
                    (vx1_1, rp_vx1_1),
                ]
                mapa_x_f2 = [
                    (x2_0, rp_x2_0),
                    (xR, rp_xR),
                    (vx2_0, rp_vx2_0),
                    (vx2_1, rp_vx2_1),
                ]
                mapa_z = [(finf_ft, rp_z0), (z_topo, rp_z1), (vz0, rp_vz0), (vz1, rp_vz1)]

                travs_v_f1 = []
                travs_v_f2 = []
                if n_cols >= 2 and (vx1_1 - vx1_0) > (n_cols - 1) * tw_2f + 2.0 * CM:
                    vao_vw = vx1_1 - vx1_0
                    passo_gx = (vao_vw - (n_cols - 1) * tw_2f) / float(n_cols)
                    _criar_param_comprimento(
                        sdoc, u"Vao_Vidro_3D_W", vao_vw, "other", is_instance=True,
                        formula_str=u"Folha_Largura - (2 * Largura da Moldura da Folha)",
                    )
                    _criar_param_comprimento(
                        sdoc, u"Passo_Grid_3D_X", passo_gx, "other", is_instance=True,
                        formula_str=u"(Vao_Vidro_3D_W - ({} * Largura da Travessa)) / {}".format(n_cols - 1, n_cols),
                    )
                    for ic in range(1, n_cols):
                        off_a = ic * passo_gx + (ic - 1) * tw_2f
                        off_b = off_a + tw_2f
                        p_ga = _criar_param_comprimento(
                            sdoc, u"Grid3D_VX0_{}".format(ic), off_a, "other", is_instance=True,
                            formula_str=u"({} * Passo_Grid_3D_X) + ({} * Largura da Travessa)".format(ic, ic - 1),
                        )
                        p_gb = _criar_param_comprimento(
                            sdoc, u"Grid3D_VX1_{}".format(ic), off_b, "other", is_instance=True,
                            formula_str=u"Grid3D_VX0_{} + Largura da Travessa".format(ic),
                        )
                        mx1_a, mx1_b = vx1_0 + off_a, vx1_0 + off_b
                        mx2_a, mx2_b = vx2_0 + off_a, vx2_0 + off_b
                        rp_m1_a = _criar_rp_x(sdoc, v_elev, v_plan, rp_vx1_0, mx1_a, p_ga, vx1_0)
                        rp_m1_b = _criar_rp_x(sdoc, v_elev, v_plan, rp_vx1_0, mx1_b, p_gb, vx1_0)
                        rp_m2_a = _criar_rp_x(sdoc, v_elev, v_plan, rp_vx2_0, mx2_a, p_ga, vx2_0)
                        rp_m2_b = _criar_rp_x(sdoc, v_elev, v_plan, rp_vx2_0, mx2_b, p_gb, vx2_0)
                        mapa_x_f1.extend([(mx1_a, rp_m1_a), (mx1_b, rp_m1_b)])
                        mapa_x_f2.extend([(mx2_a, rp_m2_a), (mx2_b, rp_m2_b)])
                        travs_v_f1.append((mx1_a, mx1_b))
                        travs_v_f2.append((mx2_a, mx2_b))

                travs_h_z = []
                if n_rows >= 2 and (vz1 - vz0) > (n_rows - 1) * tw_2f + 2.0 * CM:
                    vao_vh = vz1 - vz0
                    passo_gz = (vao_vh - (n_rows - 1) * tw_2f) / float(n_rows)
                    _criar_param_comprimento(
                        sdoc, u"Vao_Vidro_3D_H", vao_vh, "other", is_instance=True,
                        formula_str=u"Folha_Altura - (2 * Largura da Moldura da Folha)",
                    )
                    _criar_param_comprimento(
                        sdoc, u"Passo_Grid_3D_Z", passo_gz, "other", is_instance=True,
                        formula_str=u"(Vao_Vidro_3D_H - ({} * Largura da Travessa)) / {}".format(n_rows - 1, n_rows),
                    )
                    for ir in range(1, n_rows):
                        off_za = ir * passo_gz + (ir - 1) * tw_2f
                        off_zb = off_za + tw_2f
                        p_gza = _criar_param_comprimento(
                            sdoc, u"Grid3D_HZ0_{}".format(ir), off_za, "other", is_instance=True,
                            formula_str=u"({} * Passo_Grid_3D_Z) + ({} * Largura da Travessa)".format(ir, ir - 1),
                        )
                        p_gzb = _criar_param_comprimento(
                            sdoc, u"Grid3D_HZ1_{}".format(ir), off_zb, "other", is_instance=True,
                            formula_str=u"Grid3D_HZ0_{} + Largura da Travessa".format(ir),
                        )
                        mz_a, mz_b = vz0 + off_za, vz0 + off_zb
                        rp_mz_a = _criar_rp_z(sdoc, v_elev, rp_vz0, mz_a, p_gza, vz0)
                        rp_mz_b = _criar_rp_z(sdoc, v_elev, rp_vz0, mz_b, p_gzb, vz0)
                        mapa_z.extend([(mz_a, rp_mz_a), (mz_b, rp_mz_b)])
                        travs_h_z.append((mz_a, mz_b))

                grupos_join_3d = []
                pares_travar_3d = []
                for idx_f3d, (fx0, fx1, l_y0, l_y1, p_ly0, p_ly1, p_vy0, p_vy1, vx_a, vx_b) in enumerate(pares_fx_3d):
                    mapa_x_folha = mapa_x_f1 if idx_f3d == 0 else mapa_x_f2
                    ex_f = _criar_extrusao_xz_com_furo(
                        sdoc, fx0, fx1, finf_ft, z_topo, vx_a, vx_b, vz0, vz1, l_y0, l_y1, ancorar_y_zero=True
                    )
                    _aplicar_mat_e_subcat(sdoc, ex_f, p_mat_fol, mat_fol, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex_f, p_ly0, p_ly1)
                    exs_para_ocultar.append(ex_f)
                    pares_travar_3d.append((ex_f, mapa_x_folha))
                    grupo_f = [ex_f]

                    ym_v = 0.5 * (l_y0 + l_y1)
                    ex_v = _criar_extrusao_xz(
                        sdoc, vx_a, vx_b, ym_v - 3.0 * MM, ym_v + 3.0 * MM, vz0, vz1, ancorar_y_zero=True
                    )
                    _aplicar_mat_e_subcat(sdoc, ex_v, p_mat_vid, mat_vid, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex_v, p_vy0, p_vy1)
                    exs_para_ocultar.append(ex_v)
                    pares_travar_3d.append((ex_v, mapa_x_folha))

                    for mx_a, mx_b in (travs_v_f1 if idx_f3d == 0 else travs_v_f2):
                        ex_tv = _criar_extrusao_xz(sdoc, mx_a, mx_b, l_y0, l_y1, vz0, vz1, ancorar_y_zero=True)
                        _aplicar_mat_e_subcat(sdoc, ex_tv, p_mat_fol, mat_fol, None, modo_planta="normal")
                        _associar_extrusao_y(sdoc, ex_tv, p_ly0, p_ly1)
                        exs_para_ocultar.append(ex_tv)
                        pares_travar_3d.append((ex_tv, mapa_x_folha))
                        grupo_f.append(ex_tv)

                    for mz_a, mz_b in travs_h_z:
                        ex_th = _criar_extrusao_xz(sdoc, vx_a, vx_b, l_y0, l_y1, mz_a, mz_b, ancorar_y_zero=True)
                        _aplicar_mat_e_subcat(sdoc, ex_th, p_mat_fol, mat_fol, None, modo_planta="normal")
                        _associar_extrusao_y(sdoc, ex_th, p_ly0, p_ly1)
                        exs_para_ocultar.append(ex_th)
                        pares_travar_3d.append((ex_th, mapa_x_folha))
                        grupo_f.append(ex_th)

                    grupos_join_3d.append(grupo_f)

                sdoc.Regenerate()
                for ex_i, mapa_x_i in pares_travar_3d:
                    _travar_extrusao_xz(sdoc, v_plan, v_elev, ex_i, mapa_x_i, mapa_z)
                for grp_f in grupos_join_3d:
                    _unir_geometrias_lista(sdoc, grp_f)

            else:
                # 'correr' 1F (folha unica centrada em X=0)
                rp_x_esq = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -hw, p_mfw, 0.0)
                rp_x_dir = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, hw, p_mfw, 0.0)
                ex = _criar_extrusao_xz(sdoc, -hw, hw, y0_init, y1_init, finf_ft, z_topo, ancorar_y_zero=True)
                _aplicar_mat_e_subcat(sdoc, ex, p_mat_fol, mat_fol, None, modo_planta="normal")
                _associar_extrusao_y(sdoc, ex, p_fy0, p_fy1)
                exs_para_ocultar.append(ex)
                sdoc.Regenerate()
                _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, [(-hw, rp_x_esq), (hw, rp_x_dir)], [(finf_ft, rp_z0), (z_topo, rp_z1)])

            # Oculta o painel 3D em Planta somente APOS travar os planos X e Z!
            sdoc.Regenerate()
            for ex_h in exs_para_ocultar:
                _aplicar_modo_planta(ex_h, "ocultar_total")

            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_folha_2d_camarao(app, rft_gen, out_path, fw_ft, ft_ft):
    """Peca retangular 2D parametrica (origem X=0 no eixo da dobradica) usada inclinada a 60 graus na Camarao."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Folha 2D Camarao") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "geometry", is_instance=True)
            _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
            p_mft = _criar_param_comprimento(
                sdoc, u"Meia_Esp_Folha", ft_ft * 0.5, "other", is_instance=True, formula_str=u"Espessura da Folha / 2"
            )

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, _ = _obter_planos_origem(sdoc, v_plan, v_elev)
            rp_x_end = _criar_rp_x(sdoc, None, v_plan, rp_cx, fw_ft, p_fw, 0.0)
            rp_y0 = _criar_rp_y(sdoc, v_plan, rp_cy, -ft_ft * 0.5, p_mft, 0.0)
            rp_y1 = _criar_rp_y(sdoc, v_plan, rp_cy, ft_ft * 0.5, p_mft, 0.0)
            sdoc.Regenerate()

            sp = _obter_sketch_plane_planta(sdoc, v_plan)
            mat_br = _obter_ou_criar_material(sdoc, u"AutoBIM - Mascara Branca", (255, 255, 255), transp=0, smooth=0)
            ex_m = _criar_extrusao_poligono_xy(
                sdoc, [(0.0, -ft_ft * 0.5), (fw_ft, -ft_ft * 0.5), (fw_ft, ft_ft * 0.5), (0.0, ft_ft * 0.5)], 0.0, 1.0 * MM
            )
            if ex_m is not None:
                _aplicar_mat_e_subcat(sdoc, ex_m, None, mat_br, None, modo_planta="normal")
                sdoc.Regenerate()
                _travar_extrusao_xy(
                    sdoc, v_plan, ex_m, [(0.0, rp_cx), (fw_ft, rp_x_end)], [(-ft_ft * 0.5, rp_y0), (ft_ft * 0.5, rp_y1)]
                )
                try:
                    vis = ex_m.GetVisibility()
                    vis.IsShownInTopBottom = True
                    vis.IsShownInFrontBack = False
                    vis.IsShownInLeftRight = False
                    ex_m.SetVisibility(vis)
                except Exception:
                    pass

            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_abertura_planta(app, rft_gen, out_path, modelo, plano_ref, sub_dir=None, nome_tipo=u"Abertura Planta"):
    """Subfamilia 2D de Planta 100% parametrica por modelo (com verificacao real de flex no Revit)."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Abertura Planta Parametrica") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            met = plano_ref["metricas"]
            fw_ft = met["folha_w_ft"]
            ft_ft = met["ft_ft"]
            w_livre_ft = met["w_livre_ft"]
            by1_ft = plano_ref["by1"]

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, _ = _obter_planos_origem(sdoc, v_plan, v_elev)
            sp = _obter_sketch_plane_planta(sdoc, v_plan)
            sub_swing = _garantir_subcategoria_giro_tracejada(sdoc)
            mat_branca = _obter_ou_criar_material(sdoc, u"AutoBIM - Mascara Branca", (255, 255, 255), transp=0, smooth=0)
            mat_vidro_2d = _obter_ou_criar_material(sdoc, u"AutoBIM - Vidro 2D", (185, 208, 228), transp=35, smooth=50)
            p_mat_fol_2d = _criar_param_material(sdoc, u"Material do Painel", is_instance=True)
            p_mat_vid_2d = _criar_param_material(sdoc, u"Material do Visor", is_instance=True)

            def _sc(crv, subcat=None):
                try:
                    el = sdoc.FamilyCreate.NewSymbolicCurve(crv, sp)
                    if el is not None and subcat is not None:
                        _aplicar_subcat_curva(el, subcat)
                    return el
                except Exception:
                    return None

            def _criar_solido_planta_2d(rect_xy, mapa_x, mapa_y, z_top, p_mat, mat_def):
                """Cria chapa 2D em Planta (>= 1mm para respeitar ShortCurveTolerance do Revit) e trava em XY."""
                x0, y0, x1, y1 = rect_xy
                z_fim = max(1.0 * MM, float(z_top))
                ex_s = _criar_extrusao_poligono_xy(
                    sdoc, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 0.0, z_fim
                )
                if ex_s is not None:
                    _aplicar_mat_e_subcat(sdoc, ex_s, p_mat, mat_def, None, modo_planta="normal")
                    sdoc.Regenerate()
                    _travar_extrusao_xy(sdoc, v_plan, ex_s, mapa_x, mapa_y)
                    try:
                        vis_s = ex_s.GetVisibility()
                        vis_s.IsShownInTopBottom = True
                        vis_s.IsShownInFrontBack = False
                        vis_s.IsShownInLeftRight = False
                        ex_s.SetVisibility(vis_s)
                    except Exception:
                        pass
                return ex_s

            def _criar_mask_e_travar(rect_xy, mapa_x, mapa_y, fp_teste=None, val_orig=None, exp_dx=0.0, exp_dy=0.0):
                """Cria MaskingRegion 2D pura (nunca gera solido 3D visivel fora da parede)."""
                st_m = SubTransaction(sdoc)
                st_m.Start()
                try:
                    reg = _criar_regiao_mascara_folha_2d(sdoc, sp, v_plan, rect_xy, None)
                    if reg is None:
                        raise RuntimeError("Sem MaskingRegion")
                    sdoc.Regenerate()
                    _travar_sketch_xy(sdoc, v_plan, reg, mapa_x, mapa_y)
                    if fp_teste is not None and val_orig is not None and (exp_dx > 1e-4 or exp_dy > 1e-4):
                        bb0 = reg.get_BoundingBox(v_plan)
                        fm.Set(fp_teste, float(val_orig) + 10.0 * CM)
                        sdoc.Regenerate()
                        bb1 = reg.get_BoundingBox(v_plan)
                        fm.Set(fp_teste, float(val_orig))
                        sdoc.Regenerate()
                        if bb0 is None or bb1 is None:
                            raise RuntimeError("BoundingBox nulo")
                        dw0 = bb0.Max.X - bb0.Min.X
                        dw1 = bb1.Max.X - bb1.Min.X
                        dh0 = bb0.Max.Y - bb0.Min.Y
                        dh1 = bb1.Max.Y - bb1.Min.Y
                        if exp_dx > 1e-4 and abs((dw1 - dw0) - exp_dx) > 3e-3:
                            raise RuntimeError("Mask X nao flexionou")
                        if exp_dy > 1e-4 and abs((dh1 - dh0) - exp_dy) > 3e-3:
                            raise RuntimeError("Mask Y nao flexionou")
                    st_m.Commit()
                    return reg
                except Exception:
                    try:
                        st_m.RollBack()
                    except Exception:
                        pass

                reg_fb = _criar_regiao_mascara_folha_2d(sdoc, sp, v_plan, rect_xy, None)
                if reg_fb is not None:
                    sdoc.Regenerate()
                    _travar_sketch_xy(sdoc, v_plan, reg_fb, mapa_x, mapa_y)
                    return reg_fb

                x0_m, y0_m, x1_m, y1_m = rect_xy
                crvs_m = [
                    _sc(Line.CreateBound(XYZ(x0_m, y0_m, 0.0), XYZ(x1_m, y0_m, 0.0)), None),
                    _sc(Line.CreateBound(XYZ(x1_m, y0_m, 0.0), XYZ(x1_m, y1_m, 0.0)), None),
                    _sc(Line.CreateBound(XYZ(x1_m, y1_m, 0.0), XYZ(x0_m, y1_m, 0.0)), None),
                    _sc(Line.CreateBound(XYZ(x0_m, y1_m, 0.0), XYZ(x0_m, y0_m, 0.0)), None),
                ]
                sdoc.Regenerate()
                for el_cm in crvs_m:
                    _alinhar_pontos_curva(sdoc, v_plan, el_cm, mapa_x, mapa_y, modo="xy")
                return None

            def _desenhar_folha_giro_2d_lote(lista_folhas):
                crvs_r = []
                for pts_r, rps_x, rps_y in (lista_folhas or []):
                    for idx_l in range(4):
                        pa = pts_r[idx_l]
                        pb = pts_r[(idx_l + 1) % 4]
                        el_l = _sc(Line.CreateBound(XYZ(pa[0], pa[1], 0.0), XYZ(pb[0], pb[1], 0.0)), None)
                        crvs_r.append((el_l, idx_l, (idx_l + 1) % 4, rps_x, rps_y))
                if crvs_r:
                    sdoc.Regenerate()
                for el_l, ia, ib, rps_x, rps_y in crvs_r:
                    if el_l is None:
                        continue
                    try:
                        opts = Options()
                        opts.ComputeReferences = True
                        opts.IncludeNonVisibleObjects = True
                        opts.View = v_plan
                        geom = el_l.get_Geometry(opts)
                        for gobj in geom:
                            if not isinstance(gobj, Curve):
                                continue
                            for end_i, v_idx in ((0, ia), (1, ib)):
                                ref_pt = gobj.GetEndPointReference(end_i)
                                if ref_pt is not None:
                                    try:
                                        sdoc.FamilyCreate.NewAlignment(v_plan, rps_x[v_idx].GetReference(), ref_pt)
                                    except Exception:
                                        pass
                                    try:
                                        sdoc.FamilyCreate.NewAlignment(v_plan, rps_y[v_idx].GetReference(), ref_pt)
                                    except Exception:
                                        pass
                            break
                    except Exception:
                        pass

            def _desenhar_folha_giro_2d(pts_r, rps_x, rps_y):
                _desenhar_folha_giro_2d_lote([(pts_r, rps_x, rps_y)])

            if modelo == "correr":
                bw_ft = met.get("bw_ft", 3.0 * CM)
                y_bando_out_ft = by1_ft + 2.0 * CM + ft_ft + 3.0 * CM
                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_bw = _criar_param_comprimento(sdoc, u"Espessura do Marco", bw_ft, "geometry", is_instance=True)
                p_mpos = _criar_param_comprimento(sdoc, u"Forra_Meia_Pos", by1_ft, "other", is_instance=True)
                p_af = _criar_param_comprimento(sdoc, u"Afastamento da Folha", 2.0 * CM, "geometry", is_instance=True)
                p_bext = _criar_param_comprimento(sdoc, u"Bando_Ext_Y", y_bando_out_ft, "other", is_instance=True)
                p_mfw = _criar_param_comprimento(
                    sdoc, u"Meia_Folha_W", fw_ft * 0.5, "other", is_instance=True, formula_str=u"Folha_Largura / 2"
                )
                p_tr_comp = _criar_param_comprimento(
                    sdoc, u"Correr_Trilho_Comp", fw_ft * 2.0, "other", is_instance=True, formula_str=u"Folha_Largura * 2"
                )
                p_y0 = _criar_param_comprimento(
                    sdoc, u"Correr_2D_Y0", by1_ft + 2.0 * CM, "other", is_instance=True, formula_str=u"Forra_Meia_Pos + Afastamento da Folha"
                )
                p_y1 = _criar_param_comprimento(
                    sdoc, u"Correr_2D_Y1", by1_ft + 2.0 * CM + ft_ft, "other", is_instance=True, formula_str=u"Correr_2D_Y0 + Espessura da Folha"
                )
                p_sgap = _criar_param_comprimento(sdoc, u"Correr_Seta_Gap_Y", 4.0 * CM, "other", is_instance=True)
                p_sx_h = _criar_param_comprimento(
                    sdoc, u"Correr_Seta_Meia_X", fw_ft * 0.25, "other", is_instance=True, formula_str=u"Folha_Largura / 4"
                )
                p_pdx = _criar_param_comprimento(sdoc, u"Correr_Ponta_DX", 3.0 * CM, "other", is_instance=True)
                p_pdy = _criar_param_comprimento(sdoc, u"Correr_Ponta_DY", 2.0 * CM, "other", is_instance=True)

                fx0, fx1 = -fw_ft * 0.5, fw_ft * 0.5
                x_tr0 = fx0 - bw_ft
                x_tr1 = x_tr0 + 2.0 * fw_ft
                y0_c = by1_ft + 2.0 * CM
                y1_c = y0_c + ft_ft
                ys = y_bando_out_ft + 4.0 * CM
                sx_h = fw_ft * 0.25
                sx_back = sx_h - 3.0 * CM

                rp_fx0 = _criar_rp_x(sdoc, None, v_plan, rp_cx, fx0, p_mfw, 0.0)
                rp_fx1 = _criar_rp_x(sdoc, None, v_plan, rp_cx, fx1, p_mfw, 0.0)
                rp_tr0 = _criar_rp_x(sdoc, None, v_plan, rp_fx0, x_tr0, p_bw, fx0)
                rp_tr1 = _criar_rp_x(sdoc, None, v_plan, rp_tr0, x_tr1, p_tr_comp, x_tr0)
                rp_sx0 = _criar_rp_x(sdoc, None, v_plan, rp_cx, -sx_h, p_sx_h, 0.0)
                rp_sx1 = _criar_rp_x(sdoc, None, v_plan, rp_cx, sx_h, p_sx_h, 0.0)
                rp_sx_b = _criar_rp_x(sdoc, None, v_plan, rp_sx1, sx_back, p_pdx, sx_h)

                rp_mpos = _criar_rp_y(sdoc, v_plan, rp_cy, by1_ft, p_mpos, 0.0)
                rp_y0 = _criar_rp_y(sdoc, v_plan, rp_cy, y0_c, p_y0, 0.0)
                rp_y1 = _criar_rp_y(sdoc, v_plan, rp_cy, y1_c, p_y1, 0.0)
                rp_bext = _criar_rp_y(sdoc, v_plan, rp_cy, y_bando_out_ft, p_bext, 0.0)
                rp_ys = _criar_rp_y(sdoc, v_plan, rp_bext, ys, p_sgap, y_bando_out_ft)
                rp_ys_up = _criar_rp_y(sdoc, v_plan, rp_ys, ys + 2.0 * CM, p_pdy, ys)
                rp_ys_dn = _criar_rp_y(sdoc, v_plan, rp_ys, ys - 2.0 * CM, p_pdy, ys)
                sdoc.Regenerate()

                _criar_mask_e_travar(
                    (fx0, y0_c, fx1, y1_c), [(fx0, rp_fx0), (fx1, rp_fx1)], [(y0_c, rp_y0), (y1_c, rp_y1)],
                    fp_teste=p_fw, val_orig=fw_ft, exp_dx=10.0 * CM,
                )
                el_f1 = _sc(Line.CreateBound(XYZ(fx0, y0_c, 0.0), XYZ(fx1, y0_c, 0.0)), None)
                el_f2 = _sc(Line.CreateBound(XYZ(fx1, y0_c, 0.0), XYZ(fx1, y1_c, 0.0)), None)
                el_f3 = _sc(Line.CreateBound(XYZ(fx1, y1_c, 0.0), XYZ(fx0, y1_c, 0.0)), None)
                el_f4 = _sc(Line.CreateBound(XYZ(fx0, y1_c, 0.0), XYZ(fx0, y0_c, 0.0)), None)
                el_tr1 = _sc(Line.CreateBound(XYZ(x_tr0, y_bando_out_ft, 0.0), XYZ(x_tr1, y_bando_out_ft, 0.0)), sub_swing)
                el_tr2 = _sc(Line.CreateBound(XYZ(x_tr1, y_bando_out_ft, 0.0), XYZ(x_tr1, by1_ft, 0.0)), sub_swing)
                el_s = _sc(Line.CreateBound(XYZ(-sx_h, ys, 0.0), XYZ(sx_h, ys, 0.0)), None)
                el_su = _sc(Line.CreateBound(XYZ(sx_back, ys + 2.0 * CM, 0.0), XYZ(sx_h, ys, 0.0)), None)
                el_sd = _sc(Line.CreateBound(XYZ(sx_back, ys - 2.0 * CM, 0.0), XYZ(sx_h, ys, 0.0)), None)
                sdoc.Regenerate()
                for el_fc in (el_f1, el_f2, el_f3, el_f4):
                    _alinhar_pontos_curva(sdoc, v_plan, el_fc, [(fx0, rp_fx0), (fx1, rp_fx1)], [(y0_c, rp_y0), (y1_c, rp_y1)], modo="xy")
                _alinhar_pontos_curva(sdoc, v_plan, el_tr1, [(x_tr0, rp_tr0), (x_tr1, rp_tr1)], [(y_bando_out_ft, rp_bext)], modo="xy")
                _alinhar_pontos_curva(sdoc, v_plan, el_tr2, [(x_tr1, rp_tr1)], [(y_bando_out_ft, rp_bext), (by1_ft, rp_mpos)], modo="xy")
                map_sx_c = [(-sx_h, rp_sx0), (sx_back, rp_sx_b), (sx_h, rp_sx1)]
                map_sy_c = [(ys - 2.0 * CM, rp_ys_dn), (ys, rp_ys), (ys + 2.0 * CM, rp_ys_up)]
                for el_c in (el_s, el_su, el_sd):
                    _alinhar_pontos_curva(sdoc, v_plan, el_c, map_sx_c, map_sy_c, modo="xy")

            elif modelo in ("correr_2f", "balcao_correr_2f"):
                trans_ft = met.get("transpasse_ft", 7.0 * CM)
                eh_balc_c = (modelo == "balcao_correr_2f")
                mw_ft = met.get("mold_folha_ft", min(10.0 * CM, fw_ft * 0.25)) if eh_balc_c else min(7.0 * CM, fw_ft * 0.25)
                tw_ft = met.get("trav_grid_ft", 4.0 * CM)
                n_cols = met.get("grid_cols", 1) if eh_balc_c else 1

                p_vl = _criar_param_comprimento(sdoc, u"Vao_Largura", w_livre_ft, "other", is_instance=True)
                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_tr = _criar_param_comprimento(sdoc, u"Transpasse Central", trans_ft, "geometry", is_instance=True)
                p_mw = _criar_param_comprimento(sdoc, u"Largura da Moldura da Folha", mw_ft, "geometry", is_instance=True)
                p_tw = _criar_param_comprimento(sdoc, u"Largura da Travessa", tw_ft, "geometry", is_instance=True)
                p_mvw = _criar_param_comprimento(
                    sdoc, u"Meia_Vao_W", w_livre_ft * 0.5, "other", is_instance=True, formula_str=u"Vao_Largura / 2"
                )
                p_mtr = _criar_param_comprimento(
                    sdoc, u"Meio_Transpasse_2D", trans_ft * 0.5, "other", is_instance=True, formula_str=u"Transpasse Central / 2"
                )
                p_eixo = _criar_param_comprimento(sdoc, u"Eixo_Folha_2F", 2.2 * CM, "other", is_instance=True)
                p_mft = _criar_param_comprimento(
                    sdoc, u"Meia_Esp_Folha", ft_ft * 0.5, "other", is_instance=True, formula_str=u"Espessura da Folha / 2"
                )
                p_mvid = _criar_param_comprimento(sdoc, u"Meia_Esp_Vidro", 3.0 * MM, "other", is_instance=True)
                p_sgap2 = _criar_param_comprimento(sdoc, u"Seta_2F_Gap_Y", 1.5 * CM, "other", is_instance=True)
                p_pdx2 = _criar_param_comprimento(sdoc, u"Seta_2F_Ponta_DX", 2.2 * CM, "other", is_instance=True)
                p_pdy2 = _criar_param_comprimento(sdoc, u"Seta_2F_Ponta_DY", 1.2 * CM, "other", is_instance=True)
                p_s2_out = _criar_param_comprimento(
                    sdoc, u"Seta_2F_Out_X", w_livre_ft * 0.36, "other", is_instance=True, formula_str=u"Vao_Largura * 36 / 100"
                )
                p_s2_in = _criar_param_comprimento(
                    sdoc, u"Seta_2F_In_X", w_livre_ft * 0.14, "other", is_instance=True, formula_str=u"Vao_Largura * 14 / 100"
                )

                x_esq = -w_livre_ft * 0.5
                x_dir = w_livre_ft * 0.5
                x1_1 = 0.5 * trans_ft
                x2_0 = -0.5 * trans_ft
                vx1_0 = x_esq + mw_ft
                vx1_1 = x1_1 - mw_ft
                vx2_0 = x2_0 + mw_ft
                vx2_1 = x_dir - mw_ft
                y1_c, y2_c = -2.2 * CM, 2.2 * CM
                ys2 = y1_c - ft_ft * 0.5 - 1.5 * CM
                sx_out = w_livre_ft * 0.36
                sx_in = w_livre_ft * 0.14

                rp_xL = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_esq, p_mvw, 0.0)
                rp_xR = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_dir, p_mvw, 0.0)
                rp_x1_1 = _criar_rp_x(sdoc, None, v_plan, rp_cx, x1_1, p_mtr, 0.0)
                rp_x2_0 = _criar_rp_x(sdoc, None, v_plan, rp_cx, x2_0, p_mtr, 0.0)
                rp_vx1_0 = _criar_rp_x(sdoc, None, v_plan, rp_xL, vx1_0, p_mw, x_esq)
                rp_vx1_1 = _criar_rp_x(sdoc, None, v_plan, rp_x1_1, vx1_1, p_mw, x1_1)
                rp_vx2_0 = _criar_rp_x(sdoc, None, v_plan, rp_x2_0, vx2_0, p_mw, x2_0)
                rp_vx2_1 = _criar_rp_x(sdoc, None, v_plan, rp_xR, vx2_1, p_mw, x_dir)

                rp_s1_a = _criar_rp_x(sdoc, None, v_plan, rp_cx, -sx_out, p_s2_out, 0.0)
                rp_s1_b = _criar_rp_x(sdoc, None, v_plan, rp_cx, -sx_in, p_s2_in, 0.0)
                rp_s1_bk = _criar_rp_x(sdoc, None, v_plan, rp_s1_b, -sx_in - 2.2 * CM, p_pdx2, -sx_in)
                rp_s2_a = _criar_rp_x(sdoc, None, v_plan, rp_cx, sx_out, p_s2_out, 0.0)
                rp_s2_b = _criar_rp_x(sdoc, None, v_plan, rp_cx, sx_in, p_s2_in, 0.0)
                rp_s2_bk = _criar_rp_x(sdoc, None, v_plan, rp_s2_b, sx_in + 2.2 * CM, p_pdx2, sx_in)

                rp_y1_m = _criar_rp_y(sdoc, v_plan, rp_cy, y1_c, p_eixo, 0.0)
                rp_y1_0 = _criar_rp_y(sdoc, v_plan, rp_y1_m, y1_c - ft_ft * 0.5, p_mft, y1_c)
                rp_y1_1 = _criar_rp_y(sdoc, v_plan, rp_y1_m, y1_c + ft_ft * 0.5, p_mft, y1_c)
                rp_v1_0 = _criar_rp_y(sdoc, v_plan, rp_y1_m, y1_c - 3.0 * MM, p_mvid, y1_c)
                rp_v1_1 = _criar_rp_y(sdoc, v_plan, rp_y1_m, y1_c + 3.0 * MM, p_mvid, y1_c)

                rp_y2_m = _criar_rp_y(sdoc, v_plan, rp_cy, y2_c, p_eixo, 0.0)
                rp_y2_0 = _criar_rp_y(sdoc, v_plan, rp_y2_m, y2_c - ft_ft * 0.5, p_mft, y2_c)
                rp_y2_1 = _criar_rp_y(sdoc, v_plan, rp_y2_m, y2_c + ft_ft * 0.5, p_mft, y2_c)
                rp_v2_0 = _criar_rp_y(sdoc, v_plan, rp_y2_m, y2_c - 3.0 * MM, p_mvid, y2_c)
                rp_v2_1 = _criar_rp_y(sdoc, v_plan, rp_y2_m, y2_c + 3.0 * MM, p_mvid, y2_c)

                rp_ys2 = _criar_rp_y(sdoc, v_plan, rp_y1_0, ys2, p_sgap2, y1_c - ft_ft * 0.5)
                rp_ys2_dn = _criar_rp_y(sdoc, v_plan, rp_ys2, ys2 - 1.2 * CM, p_pdy2, ys2)
                rp_ys2_up = _criar_rp_y(sdoc, v_plan, rp_ys2, ys2 + 1.2 * CM, p_pdy2, ys2)

                pin_f1 = []
                pin_f2 = []
                if n_cols >= 2 and (vx1_1 - vx1_0) > (n_cols - 1) * tw_ft + 2.0 * CM:
                    vao_vid_w = vx1_1 - vx1_0
                    passo_gx = (vao_vid_w - (n_cols - 1) * tw_ft) / float(n_cols)
                    _criar_param_comprimento(
                        sdoc, u"Vao_Vidro_2D_W", vao_vid_w, "other", is_instance=True,
                        formula_str=u"Folha_Largura - (2 * Largura da Moldura da Folha)",
                    )
                    _criar_param_comprimento(
                        sdoc, u"Passo_Grid_2D_X", passo_gx, "other", is_instance=True,
                        formula_str=u"(Vao_Vidro_2D_W - ({} * Largura da Travessa)) / {}".format(n_cols - 1, n_cols),
                    )
                    for ic in range(1, n_cols):
                        off_a = ic * passo_gx + (ic - 1) * tw_ft
                        off_b = off_a + tw_ft
                        p_ga = _criar_param_comprimento(
                            sdoc, u"Pin2D_A_{}".format(ic), off_a, "other", is_instance=True,
                            formula_str=u"({} * Passo_Grid_2D_X) + ({} * Largura da Travessa)".format(ic, ic - 1),
                        )
                        p_gb = _criar_param_comprimento(
                            sdoc, u"Pin2D_B_{}".format(ic), off_b, "other", is_instance=True,
                            formula_str=u"Pin2D_A_{} + Largura da Travessa".format(ic),
                        )
                        mx1_a, mx1_b = vx1_0 + off_a, vx1_0 + off_b
                        mx2_a, mx2_b = vx2_0 + off_a, vx2_0 + off_b
                        pin_f1.append((
                            mx1_a, mx1_b,
                            _criar_rp_x(sdoc, None, v_plan, rp_vx1_0, mx1_a, p_ga, vx1_0),
                            _criar_rp_x(sdoc, None, v_plan, rp_vx1_0, mx1_b, p_gb, vx1_0),
                        ))
                        pin_f2.append((
                            mx2_a, mx2_b,
                            _criar_rp_x(sdoc, None, v_plan, rp_vx2_0, mx2_a, p_ga, vx2_0),
                            _criar_rp_x(sdoc, None, v_plan, rp_vx2_0, mx2_b, p_gb, vx2_0),
                        ))
                sdoc.Regenerate()

                # Corpo continuo da travessa inferior da moldura (exibe linhas horizontais da moldura sob o vidro)
                for fx0_b, fx1_b, y0_b, y1_b, rp_fa, rp_fb, rp_ya, rp_yb in (
                    (x_esq, x1_1, y1_c - ft_ft * 0.5, y1_c + ft_ft * 0.5, rp_xL, rp_x1_1, rp_y1_0, rp_y1_1),
                    (x2_0, x_dir, y2_c - ft_ft * 0.5, y2_c + ft_ft * 0.5, rp_x2_0, rp_xR, rp_y2_0, rp_y2_1),
                ):
                    _criar_solido_planta_2d(
                        (fx0_b, y0_b, fx1_b, y1_b),
                        [(fx0_b, rp_fa), (fx1_b, rp_fb)],
                        [(y0_b, rp_ya), (y1_b, rp_yb)],
                        1.0 * MM,
                        p_mat_fol_2d,
                        mat_branca,
                    )

                # Montantes (moldura das 2 folhas em corte 2D acima da base e do vidro)
                for rect_m, map_mx, map_my in (
                    (
                        (x_esq, y1_c - ft_ft * 0.5, vx1_0, y1_c + ft_ft * 0.5),
                        [(x_esq, rp_xL), (vx1_0, rp_vx1_0)],
                        [(y1_c - ft_ft * 0.5, rp_y1_0), (y1_c + ft_ft * 0.5, rp_y1_1)],
                    ),
                    (
                        (vx1_1, y1_c - ft_ft * 0.5, x1_1, y1_c + ft_ft * 0.5),
                        [(vx1_1, rp_vx1_1), (x1_1, rp_x1_1)],
                        [(y1_c - ft_ft * 0.5, rp_y1_0), (y1_c + ft_ft * 0.5, rp_y1_1)],
                    ),
                    (
                        (x2_0, y2_c - ft_ft * 0.5, vx2_0, y2_c + ft_ft * 0.5),
                        [(x2_0, rp_x2_0), (vx2_0, rp_vx2_0)],
                        [(y2_c - ft_ft * 0.5, rp_y2_0), (y2_c + ft_ft * 0.5, rp_y2_1)],
                    ),
                    (
                        (vx2_1, y2_c - ft_ft * 0.5, x_dir, y2_c + ft_ft * 0.5),
                        [(vx2_1, rp_vx2_1), (x_dir, rp_xR)],
                        [(y2_c - ft_ft * 0.5, rp_y2_0), (y2_c + ft_ft * 0.5, rp_y2_1)],
                    ),
                ):
                    _criar_solido_planta_2d(rect_m, map_mx, map_my, 2.0 * MM, p_mat_fol_2d, mat_branca)

                # Painel de vidro central em 2D (segmentado entre pinazios) + pinazios verticais (quando grid > 1)
                for fx0_f, fx1_f, vx_a, vx_b, yc_f, yv0, yv1, rp_fa, rp_fb, rp_va, rp_vb, rp_y0_f, rp_y1_f, rp_yv0, rp_yv1, pins_f in (
                    (x_esq, x1_1, vx1_0, vx1_1, y1_c, y1_c - 3.0 * MM, y1_c + 3.0 * MM, rp_xL, rp_x1_1, rp_vx1_0, rp_vx1_1, rp_y1_0, rp_y1_1, rp_v1_0, rp_v1_1, pin_f1),
                    (x2_0, x_dir, vx2_0, vx2_1, y2_c, y2_c - 3.0 * MM, y2_c + 3.0 * MM, rp_x2_0, rp_xR, rp_vx2_0, rp_vx2_1, rp_y2_0, rp_y2_1, rp_v2_0, rp_v2_1, pin_f2),
                ):
                    y0_f = yc_f - ft_ft * 0.5
                    y1_f = yc_f + ft_ft * 0.5
                    segs_vidro_x = []
                    cur_vx, cur_rp_vx = vx_a, rp_va
                    for mx_a, mx_b, rp_ma, rp_mb in pins_f:
                        if mx_a > cur_vx + 1e-4:
                            segs_vidro_x.append((cur_vx, mx_a, cur_rp_vx, rp_ma))
                        cur_vx, cur_rp_vx = mx_b, rp_mb
                    if vx_b > cur_vx + 1e-4:
                        segs_vidro_x.append((cur_vx, vx_b, cur_rp_vx, rp_vb))

                    for sx0, sx1, rp_sx0, rp_sx1 in segs_vidro_x:
                        _criar_solido_planta_2d(
                            (sx0, yv0, sx1, yv1),
                            [(sx0, rp_sx0), (sx1, rp_sx1)],
                            [(yv0, rp_yv0), (yv1, rp_yv1)],
                            1.5 * MM,
                            p_mat_vid_2d,
                            mat_vidro_2d,
                        )

                    for mx_a, mx_b, rp_ma, rp_mb in pins_f:
                        _criar_solido_planta_2d(
                            (mx_a, y0_f, mx_b, y1_f),
                            [(mx_a, rp_ma), (mx_b, rp_mb)],
                            [(y0_f, rp_y0_f), (y1_f, rp_y1_f)],
                            2.0 * MM,
                            p_mat_fol_2d,
                            mat_branca,
                        )

                    # Linhas simbolicas explicitas da moldura completa, divisorias dos montantes, pinazios e vidro segmentado
                    crvs_f = [
                        _sc(Line.CreateBound(XYZ(fx0_f, y0_f, 0.0), XYZ(fx1_f, y0_f, 0.0)), None),
                        _sc(Line.CreateBound(XYZ(fx0_f, y1_f, 0.0), XYZ(fx1_f, y1_f, 0.0)), None),
                        _sc(Line.CreateBound(XYZ(fx0_f, y0_f, 0.0), XYZ(fx0_f, y1_f, 0.0)), None),
                        _sc(Line.CreateBound(XYZ(fx1_f, y0_f, 0.0), XYZ(fx1_f, y1_f, 0.0)), None),
                        _sc(Line.CreateBound(XYZ(vx_a, y0_f, 0.0), XYZ(vx_a, y1_f, 0.0)), None),
                        _sc(Line.CreateBound(XYZ(vx_b, y0_f, 0.0), XYZ(vx_b, y1_f, 0.0)), None),
                    ]
                    for sx0, sx1, _, _ in segs_vidro_x:
                        crvs_f.append(_sc(Line.CreateBound(XYZ(sx0, yv0, 0.0), XYZ(sx1, yv0, 0.0)), None))
                        crvs_f.append(_sc(Line.CreateBound(XYZ(sx0, yv1, 0.0), XYZ(sx1, yv1, 0.0)), None))
                    map_fx_l = [(fx0_f, rp_fa), (fx1_f, rp_fb), (vx_a, rp_va), (vx_b, rp_vb)]
                    for mx_a, mx_b, rp_ma, rp_mb in pins_f:
                        crvs_f.append(_sc(Line.CreateBound(XYZ(mx_a, y0_f, 0.0), XYZ(mx_a, y1_f, 0.0)), None))
                        crvs_f.append(_sc(Line.CreateBound(XYZ(mx_b, y0_f, 0.0), XYZ(mx_b, y1_f, 0.0)), None))
                        map_fx_l.extend([(mx_a, rp_ma), (mx_b, rp_mb)])
                    sdoc.Regenerate()
                    map_fy_l = [(y0_f, rp_y0_f), (y1_f, rp_y1_f), (yv0, rp_yv0), (yv1, rp_yv1)]
                    for el_cf in crvs_f:
                        _alinhar_pontos_curva(sdoc, v_plan, el_cf, map_fx_l, map_fy_l, modo="xy")

                # Setas solidas convergentes (Folha 1 ->, Folha 2 <-) no corredor inferior
                el_s1 = _sc(Line.CreateBound(XYZ(-sx_out, ys2, 0.0), XYZ(-sx_in, ys2, 0.0)), None)
                el_s1u = _sc(Line.CreateBound(XYZ(-sx_in - 2.2 * CM, ys2 + 1.2 * CM, 0.0), XYZ(-sx_in, ys2, 0.0)), None)
                el_s1d = _sc(Line.CreateBound(XYZ(-sx_in - 2.2 * CM, ys2 - 1.2 * CM, 0.0), XYZ(-sx_in, ys2, 0.0)), None)
                el_s2 = _sc(Line.CreateBound(XYZ(sx_out, ys2, 0.0), XYZ(sx_in, ys2, 0.0)), None)
                el_s2u = _sc(Line.CreateBound(XYZ(sx_in + 2.2 * CM, ys2 + 1.2 * CM, 0.0), XYZ(sx_in, ys2, 0.0)), None)
                el_s2d = _sc(Line.CreateBound(XYZ(sx_in + 2.2 * CM, ys2 - 1.2 * CM, 0.0), XYZ(sx_in, ys2, 0.0)), None)
                sdoc.Regenerate()
                map_s2_x = [
                    (-sx_out, rp_s1_a), (-sx_in - 2.2 * CM, rp_s1_bk), (-sx_in, rp_s1_b),
                    (sx_in, rp_s2_b), (sx_in + 2.2 * CM, rp_s2_bk), (sx_out, rp_s2_a),
                ]
                map_s2_y = [(ys2 - 1.2 * CM, rp_ys2_dn), (ys2, rp_ys2), (ys2 + 1.2 * CM, rp_ys2_up)]
                for el_s2i in (el_s1, el_s1u, el_s1d, el_s2, el_s2u, el_s2d):
                    _alinhar_pontos_curva(sdoc, v_plan, el_s2i, map_s2_x, map_s2_y, modo="xy")

            elif modelo == "balcao_giro_2f":
                fresta_ft = met.get("fresta_ft", 0.20 * CM)
                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                _criar_param_comprimento(sdoc, u"Fresta_Central_Dupla", fresta_ft, "other", is_instance=True)
                p_mf = _criar_param_comprimento(
                    sdoc, u"Meia_Fresta_2D", fresta_ft * 0.5, "other", is_instance=True, formula_str=u"Fresta_Central_Dupla / 2"
                )
                p_ang2d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 2D", math.radians(90.0), grupo_usuario="graphics",
                    max_graus=175, min_zero_seguro=True, nome_efetivo=u"Ang_2D_Efet", sufixo=u"2D",
                )
                _criar_param_angulo(
                    sdoc, u"Ang_2D_Arco", math.radians(90.0), grupo_tipo="other", is_instance=True,
                    formula_str=u"if(Ang_2D_Efet < 5°, 5°, Ang_2D_Efet)",
                )
                p_vis_arco = _criar_param_booleano(
                    sdoc, u"Vis_Arco_2D", grupo_tipo="other", valor_padrao=True, is_instance=True
                )
                if p_vis_arco is not None:
                    try:
                        fm.SetFormula(p_vis_arco, u"not(Ângulo de Abertura 2D < 2°)")
                    except Exception:
                        pass
                base_2d = 10.0 * FT
                p_b2d = _criar_param_comprimento(sdoc, u"Base_Off_2D", base_2d, "other", is_instance=True)

                hinge_x = 0.5 * fresta_ft + fw_ft
                x1_e, x1_i = -hinge_x, -hinge_x + ft_ft
                x2_d, x2_i = hinge_x, hinge_x - ft_ft

                lote_cotas_bg = []
                rp_f1 = _criar_rp_x(sdoc, None, v_plan, rp_cx, -0.5 * fresta_ft, p_mf, 0.0, lote_cotas=lote_cotas_bg)
                rp_f2 = _criar_rp_x(sdoc, None, v_plan, rp_cx, 0.5 * fresta_ft, p_mf, 0.0, lote_cotas=lote_cotas_bg)
                rp_x1_e = _criar_rp_x(sdoc, None, v_plan, rp_f1, x1_e, p_fw, -0.5 * fresta_ft, lote_cotas=lote_cotas_bg)
                rp_x2_d = _criar_rp_x(sdoc, None, v_plan, rp_f2, x2_d, p_fw, 0.5 * fresta_ft, lote_cotas=lote_cotas_bg)

                rp_bx1 = _criar_rp_x(sdoc, None, v_plan, rp_x1_e, x1_e - base_2d, p_b2d, x1_e, lote_cotas=lote_cotas_bg)
                rp_bx2 = _criar_rp_x(sdoc, None, v_plan, rp_x2_d, x2_d - base_2d, p_b2d, x2_d, lote_cotas=lote_cotas_bg)
                rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_bg)

                formulas_bg2d = []
                rp_tx1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx1, x1_e, u"BG_TipX_E",
                    u"Base_Off_2D + (Folha_Largura * cos(Ang_2D_Efet))", x1_e - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ex1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx1, x1_i, u"BG_EspX_E",
                    u"Base_Off_2D + (Espessura da Folha * sin(Ang_2D_Efet))", x1_e - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_tex1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx1, x1_i, u"BG_TipEX_E",
                    u"BG_TipX_E + (Espessura da Folha * sin(Ang_2D_Efet))", x1_e - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_tx2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx2, x2_d, u"BG_TipX_D",
                    u"Base_Off_2D - (Folha_Largura * cos(Ang_2D_Efet))", x2_d - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ex2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx2, x2_i, u"BG_EspX_D",
                    u"Base_Off_2D - (Espessura da Folha * sin(Ang_2D_Efet))", x2_d - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_tex2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx2, x2_i, u"BG_TipEX_D",
                    u"BG_TipX_D - (Espessura da Folha * sin(Ang_2D_Efet))", x2_d - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ty, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"BG_TipY",
                    u"Base_Off_2D + (Folha_Largura * sin(Ang_2D_Efet))", -base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ey, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, 0.0, u"BG_EspY",
                    u"Base_Off_2D - (Espessura da Folha * cos(Ang_2D_Efet))", -base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_tey, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"BG_TipEY",
                    u"BG_TipY - (Espessura da Folha * cos(Ang_2D_Efet))", -base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ax1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx1, x1_e, u"BG_ArcX_E",
                    u"Base_Off_2D + (Folha_Largura * cos(Ang_2D_Arco))", x1_e - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ax2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx2, x2_d, u"BG_ArcX_D",
                    u"Base_Off_2D - (Folha_Largura * cos(Ang_2D_Arco))", x2_d - base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                rp_ay, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"BG_ArcY",
                    u"Base_Off_2D + (Folha_Largura * sin(Ang_2D_Arco))", -base_2d, formulas_bg2d, lote_cotas=lote_cotas_bg
                )
                _finalizar_lote_cotas(sdoc, lote_cotas_bg)
                _aplicar_formulas_diferidas(fm, formulas_bg2d)
                sdoc.Regenerate()

                # Folhas abertas rotacionaveis (100% 2D SymbolicCurve, invisivel no 3D)
                _desenhar_folha_giro_2d_lote([
                    ([(x1_e, 0.0), (x1_i, 0.0), (x1_i, fw_ft), (x1_e, fw_ft)],
                     [rp_x1_e, rp_ex1, rp_tex1, rp_tx1],
                     [rp_cy, rp_ey, rp_tey, rp_ty]),
                    ([(x2_d, 0.0), (x2_i, 0.0), (x2_i, fw_ft), (x2_d, fw_ft)],
                     [rp_x2_d, rp_ex2, rp_tex2, rp_tx2],
                     [rp_cy, rp_ey, rp_tey, rp_ty]),
                ])

                rl_2d_e = _criar_reference_line_xy(sdoc, v_plan, sp, (x1_e, 0.0), (x1_e, fw_ft), rp_x1_e, rp_cy, rp_ax1, rp_ay)
                rl_2d_d = _criar_reference_line_xy(sdoc, v_plan, sp, (x2_d, 0.0), (x2_d, fw_ft), rp_x2_d, rp_cy, rp_ax2, rp_ay)

                def _tentar_arcos_balcao_giro(travar_pontas, usar_rl=True):
                    st_bg = SubTransaction(sdoc)
                    st_bg.Start()
                    try:
                        ang_45 = math.pi * 0.25
                        arc_e = Arc.Create(
                            XYZ(-0.5 * fresta_ft, 0.0, 0.0),
                            XYZ(-hinge_x, fw_ft, 0.0),
                            XYZ(-hinge_x + fw_ft * math.cos(ang_45), fw_ft * math.sin(ang_45), 0.0),
                        )
                        arc_d = Arc.Create(
                            XYZ(0.5 * fresta_ft, 0.0, 0.0),
                            XYZ(hinge_x, fw_ft, 0.0),
                            XYZ(hinge_x - fw_ft * math.cos(ang_45), fw_ft * math.sin(ang_45), 0.0),
                        )
                        el_ae = _sc(arc_e, sub_swing)
                        el_ad = _sc(arc_d, sub_swing)
                        _associar_visibilidade(sdoc, el_ae, p_vis_arco)
                        _associar_visibilidade(sdoc, el_ad, p_vis_arco)
                        sdoc.Regenerate()
                        alvo_e = rl_2d_e if (usar_rl and rl_2d_e is not None) else rp_ax1
                        alvo_d = rl_2d_d if (usar_rl and rl_2d_d is not None) else rp_ax2
                        _configurar_arco_radial_2d(
                            sdoc, v_plan, el_ae, rp_x1_e, rp_cy, rp_cy, alvo_e, p_fw,
                            XYZ(-hinge_x + fw_ft * 0.65, fw_ft * 0.65, 0.0), travar_pontas=travar_pontas
                        )
                        _configurar_arco_radial_2d(
                            sdoc, v_plan, el_ad, rp_x2_d, rp_cy, rp_cy, alvo_d, p_fw,
                            XYZ(hinge_x - fw_ft * 0.65, fw_ft * 0.65, 0.0), travar_pontas=travar_pontas
                        )
                        fm.Set(p_fw, fw_ft + 10.0 * CM)
                        sdoc.Regenerate()
                        if abs(el_ae.GeometryCurve.Radius - (fw_ft + 10.0 * CM)) > 5e-3:
                            raise RuntimeError("Raio balcao giro nao flexionou")
                        fm.Set(p_fw, fw_ft)
                        if usar_rl and p_ang2d is not None:
                            fm.Set(p_ang2d, 0.0)
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(45.0))
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(90.0))
                        sdoc.Regenerate()
                        st_bg.Commit()
                        return True
                    except Exception:
                        try:
                            st_bg.RollBack()
                        except Exception:
                            pass
                        return False

                if not _tentar_arcos_balcao_giro(True, usar_rl=True):
                    if not _tentar_arcos_balcao_giro(True, usar_rl=False):
                        if not _tentar_arcos_balcao_giro(False, usar_rl=False):
                            simb_bg = _planejar_simbologia_2d_porta(
                                -0.5 * w_livre_ft, 0.5 * w_livre_ft, 0.0, ft_ft,
                                modelo="balcao_giro_2f", w_livre_ft=w_livre_ft, fresta_ft=fresta_ft, folha_w_ft=fw_ft
                            )
                            for pa, pb, pm in simb_bg.get("arcos", []):
                                el_fb = _sc(Arc.Create(XYZ(pa[0], pa[1], 0.0), XYZ(pb[0], pb[1], 0.0), XYZ(pm[0], pm[1], 0.0)), sub_swing)
                                _associar_visibilidade(sdoc, el_fb, p_vis_arco)

            elif modelo in ("camarao_2f", "camarao_4f"):
                c45 = math.cos(math.radians(45.0))
                s45 = math.sin(math.radians(45.0))
                base_2d = 10.0 * FT
                eh_4f_2d = (modelo == "camarao_4f")
                div_2d = 4 if eh_4f_2d else 2
                wf_2d = w_livre_ft / float(div_2d)

                p_vl = _criar_param_comprimento(sdoc, u"Vao_Largura", w_livre_ft, "other", is_instance=True)
                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_ang2d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 2D", math.radians(45.0), grupo_usuario="graphics",
                    max_graus=85, min_zero_seguro=True, nome_efetivo=u"Ang_2D_Efet", sufixo=u"2D",
                )
                p_mvw = _criar_param_comprimento(
                    sdoc, u"Meia_Vao_W", w_livre_ft * 0.5, "other", is_instance=True, formula_str=u"Vao_Largura / 2"
                )
                p_b2d = _criar_param_comprimento(sdoc, u"Base_Off_2D", base_2d, "other", is_instance=True)
                _criar_param_comprimento(
                    sdoc, u"Folha_Cam_2D_W", wf_2d, "other", is_instance=True,
                    formula_str=u"Vao_Largura / {}".format(div_2d),
                )
                _criar_param_comprimento(
                    sdoc, u"Meia_Esp_Cam", ft_ft * 0.5, "other", is_instance=True, formula_str=u"Espessura da Folha / 2"
                )
                _criar_param_comprimento(
                    sdoc, u"Chev_Passo_X", wf_2d * c45, "other", is_instance=True, formula_str=u"Folha_Cam_2D_W * cos(Ang_2D_Efet)"
                )
                _criar_param_comprimento(
                    sdoc, u"Chev_Passo_Y", wf_2d * s45, "other", is_instance=True, formula_str=u"Folha_Cam_2D_W * sin(Ang_2D_Efet)"
                )
                _criar_param_comprimento(
                    sdoc, u"Cam_Esp_Sin", ft_ft * s45, "other", is_instance=True, formula_str=u"Espessura da Folha * sin(Ang_2D_Efet)"
                )
                _criar_param_comprimento(
                    sdoc, u"Cam_Esp_Cos", ft_ft * c45, "other", is_instance=True, formula_str=u"Espessura da Folha * cos(Ang_2D_Efet)"
                )

                x_esq = -w_livre_ft * 0.5
                x_dir = w_livre_ft * 0.5
                dx_h = wf_2d * c45
                dy_h = wf_2d * s45
                tx_s = ft_ft * s45
                ty_c = ft_ft * c45
                y_b0 = -ft_ft * 0.5

                lote_cotas_cam = []
                rp_xL = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_esq, p_mvw, 0.0, lote_cotas=lote_cotas_cam)
                rp_xR = _criar_rp_x(sdoc, None, v_plan, rp_cx, x_dir, p_mvw, 0.0, lote_cotas=lote_cotas_cam)
                rp_bx_e = _criar_rp_x(sdoc, None, v_plan, rp_xL, x_esq - base_2d, p_b2d, x_esq, lote_cotas=lote_cotas_cam)
                rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_cam)

                formulas_cam_2d = []
                rp_ce0_b, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + tx_s, u"CE_X0_Back",
                    u"Base_Off_2D + Cam_Esp_Sin", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_cem_f1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + dx_h, u"CE_XM_F1",
                    u"Base_Off_2D + Chev_Passo_X", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_cem_b, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + dx_h + tx_s, u"CE_XM_Back",
                    u"Base_Off_2D + Chev_Passo_X + Cam_Esp_Sin", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_cem_f2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + dx_h + 2.0 * tx_s, u"CE_XM_F2",
                    u"Base_Off_2D + Chev_Passo_X + (2 * Cam_Esp_Sin)", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_cef_b, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + 2.0 * dx_h + tx_s, u"CE_XF_Back",
                    u"Base_Off_2D + (2 * Chev_Passo_X) + Cam_Esp_Sin", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_cef_f, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx_e, x_esq + 2.0 * dx_h + 2.0 * tx_s, u"CE_XF_Front",
                    u"Base_Off_2D + (2 * Chev_Passo_X) + (2 * Cam_Esp_Sin)", x_esq - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_y_b0, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, y_b0, u"C_Y_B0",
                    u"Base_Off_2D - Meia_Esp_Cam", -base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_y_f0, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, y_b0 + ty_c, u"C_Y_F0",
                    u"Base_Off_2D - Meia_Esp_Cam + Cam_Esp_Cos", -base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_y_bm, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, y_b0 + dy_h, u"C_Y_BM",
                    u"Base_Off_2D - Meia_Esp_Cam + Chev_Passo_Y", -base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )
                rp_y_fm, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, y_b0 + dy_h + ty_c, u"C_Y_FM",
                    u"Base_Off_2D - Meia_Esp_Cam + Chev_Passo_Y + Cam_Esp_Cos", -base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                )

                if eh_4f_2d:
                    rp_bx_d = _criar_rp_x(sdoc, None, v_plan, rp_xR, x_dir - base_2d, p_b2d, x_dir, lote_cotas=lote_cotas_cam)
                    rp_cd0_b, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - tx_s, u"CD_X0_Back",
                        u"Base_Off_2D - Cam_Esp_Sin", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                    rp_cdm_f1, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - dx_h, u"CD_XM_F1",
                        u"Base_Off_2D - Chev_Passo_X", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                    rp_cdm_b, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - dx_h - tx_s, u"CD_XM_Back",
                        u"Base_Off_2D - Chev_Passo_X - Cam_Esp_Sin", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                    rp_cdm_f2, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - dx_h - 2.0 * tx_s, u"CD_XM_F2",
                        u"Base_Off_2D - Chev_Passo_X - (2 * Cam_Esp_Sin)", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                    rp_cdf_b, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - 2.0 * dx_h - tx_s, u"CD_XF_Back",
                        u"Base_Off_2D - (2 * Chev_Passo_X) - Cam_Esp_Sin", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                    rp_cdf_f, _ = _criar_rp_x_formula_diferida(
                        sdoc, None, v_plan, rp_bx_d, x_dir - 2.0 * dx_h - 2.0 * tx_s, u"CD_XF_Front",
                        u"Base_Off_2D - (2 * Chev_Passo_X) - (2 * Cam_Esp_Sin)", x_dir - base_2d, formulas_cam_2d, lote_cotas=lote_cotas_cam
                    )
                _finalizar_lote_cotas(sdoc, lote_cotas_cam)

                folhas_cam_2d = [
                    ([(x_esq + tx_s, y_b0), (x_esq + dx_h + tx_s, y_b0 + dy_h), (x_esq + dx_h, y_b0 + dy_h + ty_c), (x_esq, y_b0 + ty_c)],
                     [rp_ce0_b, rp_cem_b, rp_cem_f1, rp_xL],
                     [rp_y_b0, rp_y_bm, rp_y_fm, rp_y_f0]),
                    ([(x_esq + dx_h + tx_s, y_b0 + dy_h), (x_esq + 2.0 * dx_h + tx_s, y_b0), (x_esq + 2.0 * dx_h + 2.0 * tx_s, y_b0 + ty_c), (x_esq + dx_h + 2.0 * tx_s, y_b0 + dy_h + ty_c)],
                     [rp_cem_b, rp_cef_b, rp_cef_f, rp_cem_f2],
                     [rp_y_bm, rp_y_b0, rp_y_f0, rp_y_fm]),
                ]
                if eh_4f_2d:
                    folhas_cam_2d.extend([
                        ([(x_dir - tx_s, y_b0), (x_dir - dx_h - tx_s, y_b0 + dy_h), (x_dir - dx_h, y_b0 + dy_h + ty_c), (x_dir, y_b0 + ty_c)],
                         [rp_cd0_b, rp_cdm_b, rp_cdm_f1, rp_xR],
                         [rp_y_b0, rp_y_bm, rp_y_fm, rp_y_f0]),
                        ([(x_dir - dx_h - tx_s, y_b0 + dy_h), (x_dir - 2.0 * dx_h - tx_s, y_b0), (x_dir - 2.0 * dx_h - 2.0 * tx_s, y_b0 + ty_c), (x_dir - dx_h - 2.0 * tx_s, y_b0 + dy_h + ty_c)],
                         [rp_cdm_b, rp_cdf_b, rp_cdf_f, rp_cdm_f2],
                         [rp_y_bm, rp_y_b0, rp_y_f0, rp_y_fm]),
                    ])
                _desenhar_folha_giro_2d_lote(folhas_cam_2d)
                _aplicar_formulas_diferidas(fm, formulas_cam_2d)

            elif modelo == "pivotante":
                rec_ft = met["recuo_pivo_ft"]
                r_maior = max(0.20, fw_ft - rec_ft)
                r_menor = max(0.05, rec_ft)

                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_rec = _criar_param_comprimento(sdoc, u"Recuo do Pivô", rec_ft, "geometry", is_instance=True)
                p_rmaior = _criar_param_comprimento(
                    sdoc, u"Raio_Pivo_Maior", r_maior, "other", is_instance=True, formula_str=u"Folha_Largura - Recuo do Pivô"
                )
                _criar_param_comprimento(
                    sdoc, u"Meia_Esp_Folha", ft_ft * 0.5, "other", is_instance=True, formula_str=u"Espessura da Folha / 2"
                )
                p_ang2d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 2D", math.radians(90.0), grupo_usuario="graphics",
                    max_graus=175, min_zero_seguro=True, nome_efetivo=u"Ang_2D_Efet", sufixo=u"2D",
                )
                _criar_param_angulo(
                    sdoc, u"Ang_2D_Arco", math.radians(90.0), grupo_tipo="other", is_instance=True,
                    formula_str=u"if(Ang_2D_Efet < 5°, 5°, Ang_2D_Efet)",
                )
                p_vis_arco = _criar_param_booleano(
                    sdoc, u"Vis_Arco_2D", grupo_tipo="other", valor_padrao=True, is_instance=True
                )
                if p_vis_arco is not None:
                    try:
                        fm.SetFormula(p_vis_arco, u"not(Ângulo de Abertura 2D < 2°)")
                    except Exception:
                        pass
                base_2d = 10.0 * FT
                p_b2d = _criar_param_comprimento(sdoc, u"Base_Off_2D", base_2d, "other", is_instance=True)

                lote_cotas_pv = []
                rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_pv)
                rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_pv)
                formulas_pv = []

                rp_p0x, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Piv_0_X",
                    u"Base_Off_2D - (Recuo do Pivô * cos(Ang_2D_Efet)) - (Meia_Esp_Folha * sin(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p1x, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Piv_1_X",
                    u"Base_Off_2D + (Raio_Pivo_Maior * cos(Ang_2D_Efet)) - (Meia_Esp_Folha * sin(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p2x, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, ft_ft, u"Piv_2_X",
                    u"Base_Off_2D + (Raio_Pivo_Maior * cos(Ang_2D_Efet)) + (Meia_Esp_Folha * sin(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p3x, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, ft_ft, u"Piv_3_X",
                    u"Base_Off_2D - (Recuo do Pivô * cos(Ang_2D_Efet)) + (Meia_Esp_Folha * sin(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p0y, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, -r_menor, u"Piv_0_Y",
                    u"Base_Off_2D - (Recuo do Pivô * sin(Ang_2D_Efet)) + (Meia_Esp_Folha * cos(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p1y, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, r_maior, u"Piv_1_Y",
                    u"Base_Off_2D + (Raio_Pivo_Maior * sin(Ang_2D_Efet)) + (Meia_Esp_Folha * cos(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p2y, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, r_maior, u"Piv_2_Y",
                    u"Base_Off_2D + (Raio_Pivo_Maior * sin(Ang_2D_Efet)) - (Meia_Esp_Folha * cos(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_p3y, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, -r_menor, u"Piv_3_Y",
                    u"Base_Off_2D - (Recuo do Pivô * sin(Ang_2D_Efet)) - (Meia_Esp_Folha * cos(Ang_2D_Efet))",
                    -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_ax1, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Piv_Arc1_X",
                    u"Base_Off_2D + (Raio_Pivo_Maior * cos(Ang_2D_Arco))", -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_ay1, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, r_maior, u"Piv_Arc1_Y",
                    u"Base_Off_2D + (Raio_Pivo_Maior * sin(Ang_2D_Arco))", -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_ax2, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Piv_Arc2_X",
                    u"Base_Off_2D - (Recuo do Pivô * cos(Ang_2D_Arco))", -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                rp_ay2, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, -r_menor, u"Piv_Arc2_Y",
                    u"Base_Off_2D - (Recuo do Pivô * sin(Ang_2D_Arco))", -base_2d, formulas_pv, lote_cotas=lote_cotas_pv
                )
                _finalizar_lote_cotas(sdoc, lote_cotas_pv)
                _aplicar_formulas_diferidas(fm, formulas_pv)
                sdoc.Regenerate()

                _desenhar_folha_giro_2d_lote([
                    ([(-ft_ft * 0.5, -r_menor), (-ft_ft * 0.5, r_maior), (ft_ft * 0.5, r_maior), (ft_ft * 0.5, -r_menor)],
                     [rp_p0x, rp_p1x, rp_p2x, rp_p3x],
                     [rp_p0y, rp_p1y, rp_p2y, rp_p3y]),
                ])

                rl_pv1 = _criar_reference_line_xy(sdoc, v_plan, sp, (0.0, 0.0), (0.0, r_maior), rp_cx, rp_cy, rp_ax1, rp_ay1)
                rl_pv2 = _criar_reference_line_xy(sdoc, v_plan, sp, (0.0, 0.0), (0.0, -r_menor), rp_cx, rp_cy, rp_ax2, rp_ay2)

                def _tentar_arcos_pivot(travar_pontas, usar_rl=True):
                    st_a = SubTransaction(sdoc)
                    st_a.Start()
                    try:
                        ang_45 = math.pi * 0.25
                        arc1 = Arc.Create(
                            XYZ(r_maior, 0.0, 0.0),
                            XYZ(0.0, r_maior, 0.0),
                            XYZ(r_maior * math.cos(ang_45), r_maior * math.sin(ang_45), 0.0),
                        )
                        arc2 = Arc.Create(
                            XYZ(-r_menor, 0.0, 0.0),
                            XYZ(0.0, -r_menor, 0.0),
                            XYZ(-r_menor * math.cos(ang_45), -r_menor * math.sin(ang_45), 0.0),
                        )
                        el_a1 = _sc(arc1, sub_swing)
                        el_a2 = _sc(arc2, sub_swing)
                        _associar_visibilidade(sdoc, el_a1, p_vis_arco)
                        _associar_visibilidade(sdoc, el_a2, p_vis_arco)
                        sdoc.Regenerate()
                        alvo_1 = rl_pv1 if (usar_rl and rl_pv1 is not None) else rp_ax1
                        alvo_2 = rl_pv2 if (usar_rl and rl_pv2 is not None) else rp_ax2
                        _configurar_arco_radial_2d(
                            sdoc, v_plan, el_a1, rp_cx, rp_cy, rp_cy, alvo_1, p_rmaior,
                            XYZ(r_maior * 0.65, r_maior * 0.65, 0.0), travar_pontas=travar_pontas
                        )
                        _configurar_arco_radial_2d(
                            sdoc, v_plan, el_a2, rp_cx, rp_cy, rp_cy, alvo_2, p_rec,
                            XYZ(-r_menor * 0.65, -r_menor * 0.65, 0.0), travar_pontas=travar_pontas
                        )
                        fm.Set(p_fw, fw_ft + 10.0 * CM)
                        sdoc.Regenerate()
                        if abs(el_a1.GeometryCurve.Radius - (r_maior + 10.0 * CM)) > 5e-3:
                            raise RuntimeError("Raio pivotante nao flexionou")
                        fm.Set(p_fw, fw_ft)
                        if usar_rl and p_ang2d is not None:
                            fm.Set(p_ang2d, 0.0)
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(45.0))
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(90.0))
                        sdoc.Regenerate()
                        st_a.Commit()
                        return True
                    except Exception:
                        try:
                            st_a.RollBack()
                        except Exception:
                            pass
                        return False

                if not _tentar_arcos_pivot(True, usar_rl=True):
                    if not _tentar_arcos_pivot(True, usar_rl=False):
                        if not _tentar_arcos_pivot(False, usar_rl=False):
                            simb_fb = _planejar_simbologia_2d_porta(-rec_ft, fw_ft - rec_ft, 0.0, ft_ft, modelo="pivotante", recuo_pivo_ft=rec_ft)
                            for pa, pb, pm in simb_fb.get("arcos", []):
                                el_fb = _sc(Arc.Create(XYZ(pa[0], pa[1], 0.0), XYZ(pb[0], pb[1], 0.0), XYZ(pm[0], pm[1], 0.0)), sub_swing)
                                _associar_visibilidade(sdoc, el_fb, p_vis_arco)

            else:
                # Giro ('lisa', 'frisada', 'visor'): origem (0, 0) no eixo da dobradica com rotacao 2D parametrica!
                p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw_ft, "other", is_instance=True)
                p_ft = _criar_param_comprimento(sdoc, u"Espessura da Folha", ft_ft, "geometry", is_instance=True)
                p_ang2d, _, _ = _criar_params_angulo_efetivo(
                    sdoc, u"Ângulo de Abertura 2D", math.radians(90.0), grupo_usuario="graphics",
                    max_graus=175, min_zero_seguro=True, nome_efetivo=u"Ang_2D_Efet", sufixo=u"2D",
                )
                _criar_param_angulo(
                    sdoc, u"Ang_2D_Arco", math.radians(90.0), grupo_tipo="other", is_instance=True,
                    formula_str=u"if(Ang_2D_Efet < 5°, 5°, Ang_2D_Efet)",
                )
                p_vis_arco = _criar_param_booleano(
                    sdoc, u"Vis_Arco_2D", grupo_tipo="other", valor_padrao=True, is_instance=True
                )
                if p_vis_arco is not None:
                    try:
                        fm.SetFormula(p_vis_arco, u"not(Ângulo de Abertura 2D < 2°)")
                    except Exception:
                        pass
                base_2d = 10.0 * FT
                p_b2d = _criar_param_comprimento(sdoc, u"Base_Off_2D", base_2d, "other", is_instance=True)
                lote_cotas_g1 = []
                rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_g1)
                rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas_g1)
                formulas_g1 = []
                rp_tx, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Giro_TipX",
                    u"Base_Off_2D + (Folha_Largura * cos(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_ty, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"Giro_TipY",
                    u"Base_Off_2D + (Folha_Largura * sin(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_ex, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, ft_ft, u"Giro_EspX",
                    u"Base_Off_2D + (Espessura da Folha * sin(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_ey, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, 0.0, u"Giro_EspY",
                    u"Base_Off_2D - (Espessura da Folha * cos(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_tex, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, ft_ft, u"Giro_TipEX",
                    u"Giro_TipX + (Espessura da Folha * sin(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_tey, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"Giro_TipEY",
                    u"Giro_TipY - (Espessura da Folha * cos(Ang_2D_Efet))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_ax, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, 0.0, u"Arc_TipX",
                    u"Base_Off_2D + (Folha_Largura * cos(Ang_2D_Arco))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                rp_ay, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, fw_ft, u"Arc_TipY",
                    u"Base_Off_2D + (Folha_Largura * sin(Ang_2D_Arco))", -base_2d, formulas_g1, lote_cotas=lote_cotas_g1
                )
                _finalizar_lote_cotas(sdoc, lote_cotas_g1)
                _aplicar_formulas_diferidas(fm, formulas_g1)
                sdoc.Regenerate()

                _desenhar_folha_giro_2d_lote([
                    ([(0.0, 0.0), (ft_ft, 0.0), (ft_ft, fw_ft), (0.0, fw_ft)],
                     [rp_cx, rp_ex, rp_tex, rp_tx],
                     [rp_cy, rp_ey, rp_tey, rp_ty]),
                ])

                rl_2d_g = _criar_reference_line_xy(sdoc, v_plan, sp, (0.0, 0.0), (0.0, fw_ft), rp_cx, rp_cy, rp_ax, rp_ay)

                def _tentar_arco_giro(travar_pontas, usar_rl=True):
                    st_g = SubTransaction(sdoc)
                    st_g.Start()
                    try:
                        ang_45 = math.pi * 0.25
                        arc_g = Arc.Create(
                            XYZ(fw_ft, 0.0, 0.0),
                            XYZ(0.0, fw_ft, 0.0),
                            XYZ(fw_ft * math.cos(ang_45), fw_ft * math.sin(ang_45), 0.0),
                        )
                        el_ag = _sc(arc_g, sub_swing)
                        _associar_visibilidade(sdoc, el_ag, p_vis_arco)
                        sdoc.Regenerate()
                        alvo_g = rl_2d_g if (usar_rl and rl_2d_g is not None) else rp_ax
                        _configurar_arco_radial_2d(
                            sdoc, v_plan, el_ag, rp_cx, rp_cy, rp_cy, alvo_g, p_fw,
                            XYZ(fw_ft * 0.65, fw_ft * 0.65, 0.0), travar_pontas=travar_pontas
                        )
                        fm.Set(p_fw, fw_ft + 10.0 * CM)
                        sdoc.Regenerate()
                        if abs(el_ag.GeometryCurve.Radius - (fw_ft + 10.0 * CM)) > 5e-3:
                            raise RuntimeError("Raio giro nao flexionou")
                        fm.Set(p_fw, fw_ft)
                        if usar_rl and p_ang2d is not None:
                            fm.Set(p_ang2d, 0.0)
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(45.0))
                            sdoc.Regenerate()
                            fm.Set(p_ang2d, math.radians(90.0))
                        sdoc.Regenerate()
                        st_g.Commit()
                        return True
                    except Exception:
                        try:
                            st_g.RollBack()
                        except Exception:
                            pass
                        return False

                if not _tentar_arco_giro(True, usar_rl=True):
                    if not _tentar_arco_giro(True, usar_rl=False):
                        if not _tentar_arco_giro(False, usar_rl=False):
                            simb_g = _planejar_simbologia_2d_porta(0.0, fw_ft, 0.0, ft_ft, modelo="lisa")
                            for pa, pb, pm in simb_g.get("arcos", []):
                                el_gfb = _sc(Arc.Create(XYZ(pa[0], pa[1], 0.0), XYZ(pb[0], pb[1], 0.0), XYZ(pm[0], pm[1], 0.0)), sub_swing)
                                _associar_visibilidade(sdoc, el_gfb, p_vis_arco)

            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



# ==============================================================================
# MONTAGEM DA FAMILIA HOSPEDEIRA (.RFA)
# ==============================================================================

def _configurar_abertura_parede_porta(fdoc, w_bruto_ft, h_bruto_ft, w_livre_ft, h_livre_ft):
    """Desacopla as cotas da abertura da parede (Largura bruta / Altura bruta = vao na alvenaria)
    dos parametros nominais Largura e Altura (valores fechados de passagem livre, ex: 70x210 cm),
    limpando parametros orfaos do template.
    """
    fm = fdoc.FamilyManager
    fp_w = fm.get_Parameter(BuiltInParameter.DOOR_WIDTH)
    fp_h = fm.get_Parameter(BuiltInParameter.DOOR_HEIGHT)
    fp_rw = fm.get_Parameter(BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM)
    fp_rh = fm.get_Parameter(BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM)

    for fp in (fp_w, fp_h, fp_rw, fp_rh):
        if fp is not None:
            try:
                fm.SetFormula(fp, None)
            except Exception:
                pass

    revinculou_w = False
    revinculou_h = False
    try:
        dims = list(FilteredElementCollector(fdoc).OfClass(Dimension).ToElements())
    except Exception:
        dims = []

    for dim in dims:
        try:
            lbl = getattr(dim, "FamilyLabel", None)
            if lbl is None:
                continue
            if fp_rw is not None and lbl.Id == fp_rw.Id:
                revinculou_w = True
            elif fp_w is not None and fp_rw is not None and lbl.Id == fp_w.Id:
                dim.FamilyLabel = fp_rw
                revinculou_w = True
            elif fp_rh is not None and lbl.Id == fp_rh.Id:
                revinculou_h = True
            elif fp_h is not None and fp_rh is not None and lbl.Id == fp_h.Id:
                dim.FamilyLabel = fp_rh
                revinculou_h = True
        except Exception:
            pass

    if fp_rw is not None:
        try:
            fm.Set(fp_rw, float(w_bruto_ft))
        except Exception:
            pass
    if fp_rh is not None:
        try:
            fm.Set(fp_rh, float(h_bruto_ft))
        except Exception:
            pass

    if fp_w is not None:
        try:
            fm.Set(fp_w, float(w_livre_ft) if revinculou_w else float(w_bruto_ft))
        except Exception:
            pass
    if fp_h is not None:
        try:
            fm.Set(fp_h, float(h_livre_ft) if revinculou_h else float(h_bruto_ft))
        except Exception:
            pass

    alvos_orfaos = set([
        u"largura da estrutura",
        u"projecao da estrutura externa",
        u"projecao da estrutura interna",
        u"trim width",
        u"exterior trim projection",
        u"interior trim projection",
    ])
    for p in list(fm.Parameters):
        try:
            nm = _sem_acentos_lower(p.Definition.Name)
            if nm in alvos_orfaos and not p.IsReadOnly:
                fm.RemoveParameter(p)
        except Exception:
            pass

    return {
        "revinculou_w": revinculou_w,
        "revinculou_h": revinculou_h,
        "fp_w": fp_w,
        "fp_h": fp_h,
        "fp_rw": fp_rw,
        "fp_rh": fp_rh,
    }


def _aplicar_formulas_vao_bruto_porta(fdoc, info_abert=None):
    """Trava Largura bruta e Altura bruta por formula com base em Largura, Altura e Espessura do Marco."""
    fm = fdoc.FamilyManager
    info = info_abert or {}
    fp_w = info.get("fp_w") or fm.get_Parameter(BuiltInParameter.DOOR_WIDTH)
    fp_h = info.get("fp_h") or fm.get_Parameter(BuiltInParameter.DOOR_HEIGHT)
    fp_rw = info.get("fp_rw") or fm.get_Parameter(BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM)
    fp_rh = info.get("fp_rh") or fm.get_Parameter(BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM)

    w_nm = fp_w.Definition.Name if fp_w is not None else u"Largura"
    h_nm = fp_h.Definition.Name if fp_h is not None else u"Altura"

    rev_w = info.get("revinculou_w", True)
    rev_h = info.get("revinculou_h", True)

    if rev_w and fp_rw is not None:
        try:
            fm.SetFormula(fp_rw, u"{} + (2 * Espessura do Marco)".format(w_nm))
        except Exception:
            pass
    if rev_h and fp_rh is not None:
        try:
            fm.SetFormula(fp_rh, u"{} + Espessura do Marco".format(h_nm))
        except Exception:
            pass


def _carregar_e_obter_simbolos(fdoc, rfa_path):
    """Carrega uma subfamilia no fdoc e retorna lista de FamilySymbols ativados."""
    fam_ref = clr.Reference[Family]()
    ok = False
    try:
        ok = fdoc.LoadFamily(rfa_path, _FamLoadOpts(), fam_ref)
    except Exception:
        ok = False
    if not ok or fam_ref.Value is None:
        return []
    syms = []
    for sid in fam_ref.Value.GetFamilySymbolIds():
        sym = fdoc.GetElement(sid)
        if sym is not None:
            try:
                if not sym.IsActive:
                    sym.Activate()
            except Exception:
                pass
            syms.append(sym)
    return syms


def _nome_param_bip(fm, bip_attr, fallback):
    """Obtem o nome localizado de um parametro embutido no FamilyManager com seguranca."""
    try:
        bip = getattr(BuiltInParameter, bip_attr, None)
        getter = getattr(fm, "get_Parameter", None)
        if bip is not None and callable(getter):
            fp = getter(bip)
            if fp is not None:
                return unicode(fp.Definition.Name)
    except Exception:
        pass
    return unicode(fallback)


def _criar_parametros_dimensao_porta(fdoc, modelo, plano_dados, op):
    """Cria parametros construtivos editaveis em Cotas e auxiliares calculados por formula em Outros."""
    fm = fdoc.FamilyManager
    met = plano_dados["metricas"]
    defaults = []
    formulas_info = []

    w_nm = _nome_param_bip(fm, "DOOR_WIDTH", u"Largura")
    h_nm = _nome_param_bip(fm, "DOOR_HEIGHT", u"Altura")
    rw_nm = _nome_param_bip(fm, "FAMILY_ROUGH_WIDTH_PARAM", u"Largura bruta")
    rh_nm = _nome_param_bip(fm, "FAMILY_ROUGH_HEIGHT_PARAM", u"Altura bruta")

    def _add_len(nome, val, grp="geometry", formula=None, is_instance=False):
        fp = _criar_param_comprimento(fdoc, nome, val, grp, is_instance=is_instance, formula_str=formula)
        if fp is not None:
            if formula:
                formulas_info.append((nome, unicode(formula)))
            else:
                defaults.append((fp, float(val)))
        return fp

    def _add_int(nome, val, grp="construction"):
        fp = _criar_param_inteiro(fdoc, nome, val, grupo_tipo=grp)
        if fp is not None:
            defaults.append((fp, int(val)))
        return fp

    eh_giro = modelo in ("lisa", "frisada", "visor", "balcao_giro_2f")
    eh_correr_duplo = modelo in ("correr_2f", "balcao_correr_2f")
    eh_balcao = modelo in ("balcao_giro_2f", "balcao_correr_2f")

    # Parametros editaveis pelo usuario em Cotas
    p_bd = _add_len(u"Largura da Forra", met["bd_ft"], "geometry")
    p_ft = _add_len(u"Espessura da Folha", met["ft_ft"], "geometry")
    p_bw = _add_len(u"Espessura do Marco", met["bw_ft"], "geometry")
    p_reb = _add_len(u"Rebaixo do Marco", met["reb_x"], "geometry" if eh_giro else "other")
    p_finf = _add_len(u"Folga Inferior", met["folga_inf"], "geometry")
    p_finst = _add_len(u"Folga de Instalação", met["folga_inst"], "geometry")
    p_hmac = _add_len(u"Altura da Maçaneta", plano_dados["hz_fech"], "geometry")
    p_gw = _add_len(u"Largura da Guarnição", met["gw_ft"], "geometry")
    p_ge = _add_len(u"Espessura da Guarnição", met["ge_ft"], "geometry")

    # Auxiliares gerais em Outros (ForgeTypeId("")) para formulas e restricoes geometricas
    p_meia_bruta = _add_len(u"Meia_Largura_Bruta", met["w_bruto_ft"] * 0.5, "other", formula=u"{} / 2".format(rw_nm))
    p_meia_livre = _add_len(u"Meia_Largura_Livre", met["w_livre_ft"] * 0.5, "other", formula=u"{} / 2".format(w_nm))
    p_meia_h_livre = _add_len(u"Meia_Altura_Livre", met["h_livre_ft"] * 0.5, "other", formula=u"{} / 2".format(h_nm))
    p_mpos = _add_len(u"Forra_Meia_Pos", met["bd_ft"] * 0.5, "other", formula=u"Largura da Forra / 2")
    p_mneg = _add_len(u"Forra_Meia_Neg", -met["bd_ft"] * 0.5, "other", formula=u"-Largura da Forra / 2")

    rec_g_ext_val = 2.25 * CM if eh_giro else 1.75 * CM
    rec_g_int_val = 1.25 * CM if eh_giro else 1.75 * CM
    _add_len(u"Recuo_Guarn_Ext", rec_g_ext_val, "other")
    _add_len(u"Recuo_Guarn_Int", rec_g_int_val, "other")
    p_gext_w = _add_len(u"Guarn_Ext_Largura", met["guarn_ext_w_ft"], "other", formula=u"{} - (2 * Recuo_Guarn_Ext)".format(rw_nm))
    p_gext_h = _add_len(u"Guarn_Ext_Altura", met["guarn_ext_h_ft"], "other", formula=u"{} - Recuo_Guarn_Ext".format(rh_nm))
    p_gint_w = _add_len(u"Guarn_Int_Largura", met["guarn_int_w_ft"], "other", formula=u"{} - (2 * Recuo_Guarn_Int)".format(rw_nm))
    p_gint_h = _add_len(u"Guarn_Int_Altura", met["guarn_int_h_ft"], "other", formula=u"{} - Recuo_Guarn_Int".format(rh_nm))

    # Parametros especificos do modelo em Cotas + formulas da folha e subcomponentes em Outros
    extras = {}
    if modelo == "visor":
        vb = plano_dados.get("visor_bounds")
        vw_v = (vb[1] - vb[0]) if vb else float(op.get("visor_larg_cm", 45.0)) * CM
        vh_v = (vb[3] - vb[2]) if vb else float(op.get("visor_alt_cm", 55.0)) * CM
        vp_v = vb[2] if vb else float(op.get("visor_peit_cm", 135.0)) * CM
        extras["vw"] = _add_len(u"Largura do Visor", vw_v, "geometry")
        extras["vh"] = _add_len(u"Altura do Visor", vh_v, "geometry")
        extras["vp"] = _add_len(u"Peitoril do Visor", vp_v, "geometry")
        extras["vm"] = _add_len(u"Moldura do Visor", float(op.get("visor_mold_cm", 2.0)) * CM, "geometry")
    elif modelo == "frisada":
        extras["fqtd"] = _add_int(u"Quantidade de Frisos", int(op.get("frisos_qtd", 5)), "construction")
        extras["flarg"] = _add_len(u"Largura do Friso", float(op.get("friso_larg_cm", 1.0)) * CM, "geometry")
    elif modelo == "pivotante":
        extras["pivo"] = _add_len(u"Recuo do Pivô", met["recuo_pivo_ft"], "geometry")
        extras["pux"] = _add_len(u"Comprimento do Puxador", plano_dados.get("pux_comp_ft", 100.0 * CM), "geometry")
        extras["bat_esp"] = _add_len(u"Espessura do Batedor", 1.0 * CM, "geometry")
        extras["bat_prof"] = _add_len(u"Profundidade do Batedor", 2.5 * CM, "geometry")
    elif modelo == "correr":
        extras["bando_alt"] = _add_len(u"Altura do Bandô", 8.0 * CM, "geometry")
        extras["afast_folha"] = _add_len(u"Afastamento da Folha", 2.0 * CM, "geometry")
    elif eh_correr_duplo:
        extras["mold_2f"] = _add_len(
            u"Largura da Moldura da Folha",
            met.get("mold_folha_ft", 10.0 * CM) if eh_balcao else 7.0 * CM,
            "geometry",
        )
        extras["transpasse"] = _add_len(
            u"Transpasse Central",
            met.get("transpasse_ft", 7.0 * CM),
            "geometry",
            formula=u"Largura da Moldura da Folha",
        )
        if eh_balcao:
            extras["trav_grid"] = _add_len(u"Largura da Travessa", met.get("trav_grid_ft", 4.0 * CM), "geometry")
            extras["grid_cols"] = _add_int(u"Painéis Horizontais do Grid", int(met.get("grid_cols", 2)), "construction")
            extras["grid_rows"] = _add_int(u"Painéis Verticais do Grid", int(met.get("grid_rows", 5)), "construction")
    elif modelo == "balcao_giro_2f":
        extras["mold_2f"] = _add_len(u"Largura da Moldura da Folha", met.get("mold_folha_ft", 10.0 * CM), "geometry")
        extras["trav_grid"] = _add_len(u"Largura da Travessa", met.get("trav_grid_ft", 4.0 * CM), "geometry")
        extras["grid_cols"] = _add_int(u"Painéis Horizontais do Grid", int(met.get("grid_cols", 2)), "construction")
        extras["grid_rows"] = _add_int(u"Painéis Verticais do Grid", int(met.get("grid_rows", 5)), "construction")
    elif modelo in ("camarao_2f", "camarao_4f"):
        extras["nf_cam"] = _add_int(u"Quantidade de Folhas", int(met.get("n_folhas", 2)), "construction")

    # Calculo parametrico da folha em Outros (dependendo das variaveis acima)
    if modelo == "correr":
        _add_len(u"Transpasse_Correr", 5.0 * CM, "other")
        _add_len(u"Sobreposicao_Topo_Correr", 2.0 * CM, "other")
        p_fw = _add_len(u"Folha_Largura", met["folha_w_ft"], "other", formula=u"{} + Transpasse_Correr".format(w_nm))
        p_fh = _add_len(u"Folha_Altura", met["folha_h_ft"], "other", formula=u"{} + Sobreposicao_Topo_Correr".format(h_nm))
        f_y0_f = u"(Largura da Forra / 2) + Afastamento da Folha"
        f_y1_f = u"Folha_Y0 + Espessura da Folha"
        p_yreb = _add_len(u"Forra_Rebaixo_Y", met["bd_ft"] * 0.5, "other", formula=u"Largura da Forra / 2")
        p_fint = _add_len(u"Folha_Face_Int_Y", met["bd_ft"] * 0.5 + 2.0 * CM, "other", formula=f_y0_f)
        p_fy0 = _add_len(u"Folha_Y0", met["bd_ft"] * 0.5 + 2.0 * CM, "other", formula=f_y0_f)
        p_fy1 = _add_len(u"Folha_Y1", met["bd_ft"] * 0.5 + 2.0 * CM + met["ft_ft"], "other", formula=f_y1_f)
        extras["fech_y_off"] = _add_len(u"Fech_Afast_Y", 2.0 * CM + met["ft_ft"] * 0.5, "other", formula=u"Afastamento da Folha + (Espessura da Folha / 2)")
        extras["trilho_comp"] = _add_len(u"Trilho_Correr_Comp", met["folha_w_ft"] * 2.0, "other", formula=u"2 * Folha_Largura")
        extras["folga_rold_z"] = _add_len(u"Folga_Roldana_Z", 1.5 * CM, "other")
        extras["alt_trilho_1f"] = _add_len(u"Alt_Trilho_Correr", 3.5 * CM, "other")
        extras["bando_esp"] = _add_len(u"Esp_Bando_Correr", 1.5 * CM, "other")
        extras["bando_topo_folga"] = _add_len(u"Folga_Topo_Bando", 2.5 * CM, "other")
        extras["bando_proj_y"] = _add_len(u"Bando_Frente_Folha_Y", 1.5 * CM, "other")
        extras["trilho_ov_y"] = _add_len(u"Trilho_Correr_Ov_Y", 0.5 * CM, "other")
        extras["rold_x_in"] = _add_len(u"Roldana_Recuo_Int", 8.0 * CM, "other")
        extras["rold_x_out"] = _add_len(u"Roldana_Recuo_Ext", 12.0 * CM, "other")
        extras["trilho_y1"] = _add_len(u"Trilho_Correr_Y1", met["bd_ft"] * 0.5 + 2.5 * CM, "other", formula=u"Folha_Y0 + Trilho_Correr_Ov_Y")
        extras["bando_y_in"] = _add_len(u"Bando_Face_Y", met["bd_ft"] * 0.5 + 2.0 * CM + met["ft_ft"] + 1.5 * CM, "other", formula=u"Folha_Y1 + Bando_Frente_Folha_Y")
        extras["bando_y_out"] = _add_len(u"Bando_Ext_Y", met["bd_ft"] * 0.5 + 2.0 * CM + met["ft_ft"] + 3.0 * CM, "other", formula=u"Bando_Face_Y + Esp_Bando_Correr")
    elif eh_correr_duplo:
        extras["reb_2f"] = _add_len(u"Rebaixo_Trilho_2F", plano_dados.get("reb_2f_x", 0.8 * CM), "other")
        extras["sol_h_2f"] = _add_len(u"Alt_Soleira_2F", 0.5 * CM, "other")
        extras["eixo_f_2f"] = _add_len(u"Eixo_Folha_2F", 2.2 * CM, "other")
        extras["tr_y_pos"] = _add_len(u"Trilho_2F_Y_Pos", 4.2 * CM, "other")
        extras["tr_y_neg"] = _add_len(u"Trilho_2F_Y_Neg", -4.2 * CM, "other", formula=u"-Trilho_2F_Y_Pos")
        p_fw = _add_len(u"Folha_Largura", met["folha_w_ft"], "other", formula=u"({} + Transpasse Central) / 2".format(w_nm))
        p_fh = _add_len(u"Folha_Altura", met["folha_h_ft"], "other", formula=u"{} - Folga Inferior - Folga de Instalação".format(h_nm))
        p_yreb = _add_len(u"Forra_Rebaixo_Y", -met["ft_ft"] * 0.5, "other", formula=u"-Espessura da Folha / 2")
        p_fint = _add_len(u"Folha_Face_Int_Y", met["ft_ft"] * 0.5, "other", formula=u"Espessura da Folha / 2")
        p_fy0 = _add_len(u"Folha_Y0", -2.2 * CM - met["ft_ft"] * 0.5, "other", formula=u"-Eixo_Folha_2F - (Espessura da Folha / 2)")
        p_fy1 = _add_len(u"Folha_Y1", 2.2 * CM + met["ft_ft"] * 0.5, "other", formula=u"Eixo_Folha_2F + (Espessura da Folha / 2)")
    elif modelo in ("camarao_2f", "camarao_4f"):
        extras["fresta_cam"] = _add_len(u"Fresta_Camarao", 0.20 * CM, "other")
        if modelo == "camarao_2f":
            fw_f = u"({} - (2 * Folga de Instalação) - Fresta_Camarao) / 2".format(w_nm)
        else:
            fw_f = u"({} - (2 * Folga de Instalação) - (3 * Fresta_Camarao)) / 4".format(w_nm)
        p_fw = _add_len(u"Folha_Largura", met["folha_w_ft"], "other", formula=fw_f)
        p_fh = _add_len(u"Folha_Altura", met["folha_h_ft"], "other", formula=u"{} - Folga Inferior - Folga de Instalação".format(h_nm))
        p_yreb = _add_len(u"Forra_Rebaixo_Y", -met["ft_ft"] * 0.5, "other", formula=u"-Espessura da Folha / 2")
        p_fint = _add_len(u"Folha_Face_Int_Y", met["ft_ft"] * 0.5, "other", formula=u"Espessura da Folha / 2")
        p_fy0 = _add_len(u"Folha_Y0", -met["ft_ft"] * 0.5, "other", formula=u"-Espessura da Folha / 2")
        p_fy1 = _add_len(u"Folha_Y1", met["ft_ft"] * 0.5, "other", formula=u"Espessura da Folha / 2")
        extras["fech_cam_off"] = _add_len(
            u"Fech_Cam_Off",
            met["folga_inst"] + 2.0 * met["folha_w_ft"] + met["fresta_ft"],
            "other",
            formula=u"Folga de Instalação + (2 * Folha_Largura) + Fresta_Camarao",
        )
    elif modelo == "pivotante":
        p_fw = _add_len(u"Folha_Largura", met["folha_w_ft"], "other", formula=u"{} - (2 * Folga de Instalação)".format(w_nm))
        p_fh = _add_len(u"Folha_Altura", met["folha_h_ft"], "other", formula=u"{} - Folga Inferior - Folga de Instalação".format(h_nm))
        p_yreb = _add_len(u"Forra_Rebaixo_Y", -met["ft_ft"] * 0.5, "other", formula=u"-Espessura da Folha / 2")
        p_fint = _add_len(u"Folha_Face_Int_Y", met["ft_ft"] * 0.5, "other", formula=u"Espessura da Folha / 2")
        p_fy0 = p_yreb
        p_fy1 = p_fint
        extras["folga_bat_y"] = _add_len(u"Folga_Batedor_Pivot", 0.05 * CM, "other")
        extras["folga_bat_x"] = _add_len(u"Folga_Batedor_Eixo", 0.20 * CM, "other")
        extras["bat_y_int0"] = _add_len(u"Bat_Y_Int0", met["ft_ft"] * 0.5 + 0.05 * CM, "other", formula=u"(Espessura da Folha / 2) + Folga_Batedor_Pivot")
        extras["bat_y_int1"] = _add_len(u"Bat_Y_Int1", met["ft_ft"] * 0.5 + 2.55 * CM, "other", formula=u"Bat_Y_Int0 + Profundidade do Batedor")
        extras["bat_y_ext1"] = _add_len(u"Bat_Y_Ext1", -met["ft_ft"] * 0.5 - 0.05 * CM, "other", formula=u"-(Espessura da Folha / 2) - Folga_Batedor_Pivot")
        extras["bat_y_ext0"] = _add_len(u"Bat_Y_Ext0", -met["ft_ft"] * 0.5 - 2.55 * CM, "other", formula=u"Bat_Y_Ext1 - Profundidade do Batedor")
        extras["bat_topo_z0"] = _add_len(u"Bat_Topo_Z0", met["h_livre_ft"] - 1.0 * CM, "other", formula=u"{} - Espessura do Batedor".format(h_nm))
        extras["raio_maior"] = _add_len(u"Raio_Pivo_Maior", met["folha_w_ft"] - met["recuo_pivo_ft"], "other", formula=u"Folha_Largura - Recuo do Pivô")
    else:
        # Modelos de giro com rebaixo ('lisa', 'frisada', 'visor', 'balcao_giro_2f')
        if modelo == "balcao_giro_2f":
            extras["fresta_dupla"] = _add_len(u"Fresta_Central_Dupla", met["fresta_ft"], "other")
            extras["meia_fresta"] = _add_len(u"Meia_Fresta", met["fresta_ft"] * 0.5, "other", formula=u"Fresta_Central_Dupla / 2")
            fw_giro_f = u"({} + (2 * Rebaixo do Marco) - (2 * Folga de Instalação) - Fresta_Central_Dupla) / 2".format(w_nm)
        else:
            fw_giro_f = u"{} + (2 * Rebaixo do Marco) - (2 * Folga de Instalação)".format(w_nm)
        p_fw = _add_len(u"Folha_Largura", met["folha_w_ft"], "other", formula=fw_giro_f)
        p_fh = _add_len(u"Folha_Altura", met["folha_h_ft"], "other", formula=u"{} + Rebaixo do Marco - Folga Inferior - Folga de Instalação".format(h_nm))
        y_reb_val = met["bd_ft"] * 0.5 - met["ft_ft"] - met["folga_inst"]
        y_fint_val = met["bd_ft"] * 0.5 - met["folga_inst"]
        p_yreb = _add_len(u"Forra_Rebaixo_Y", y_reb_val, "other", formula=u"(Largura da Forra / 2) - Espessura da Folha - Folga de Instalação")
        p_fint = _add_len(u"Folha_Face_Int_Y", y_fint_val, "other", formula=u"(Largura da Forra / 2) - Folga de Instalação")
        p_fy0 = p_yreb
        p_fy1 = p_fint
        extras["meia_reb"] = _add_len(u"Meia_Largura_Rebaixo", met["w_livre_ft"] * 0.5 + met["reb_x"], "other", formula=u"({} / 2) + Rebaixo do Marco".format(w_nm))
        extras["h_reb"] = _add_len(u"Altura_Rebaixo_Topo", met["h_livre_ft"] + met["reb_x"], "other", formula=u"{} + Rebaixo do Marco".format(h_nm))
        extras["fech_dist_int"] = _add_len(u"Fechadura_Dist_Int_Y", met["folga_inst"] + met["ft_ft"] * 0.5, "other", formula=u"Folga de Instalação + (Espessura da Folha / 2)")
        extras["reb_prof_y"] = _add_len(u"Marco_Rebaixo_Prof_Y", met["folga_inst"] + met["ft_ft"], "other", formula=u"Folga de Instalação + Espessura da Folha")

    p_meia_fw = _add_len(u"Meia_Folha_Largura", met["folha_w_ft"] * 0.5, "other", formula=u"Folha_Largura / 2")
    p_fz_topo = _add_len(u"Folha_Z_Topo", met["folga_inf"] + met["folha_h_ft"], "other", formula=u"Folga Inferior + Folha_Altura")
    p_fz_meio = _add_len(u"Folha_Z_Meio", met["folga_inf"] + met["folha_h_ft"] * 0.5, "other", formula=u"Folga Inferior + (Folha_Altura / 2)")

    if modelo in ("lisa", "frisada", "visor", "pivotante", "balcao_giro_2f", "camarao_2f", "camarao_4f"):
        eh_cam_ang = modelo in ("camarao_2f", "camarao_4f")
        ang2d_def_rad = math.radians(45.0 if eh_cam_ang else 90.0)
        ang3d_max_deg = 85 if eh_cam_ang else 175
        p_ang3d, p_ang3d_ef, f_ang3d_ef = _criar_params_angulo_efetivo(
            fdoc, u"Ângulo de Abertura 3D", 0.0, grupo_usuario="constraints",
            max_graus=ang3d_max_deg, min_zero_seguro=True,
            nome_efetivo=u"Ang_3D_Efet", sufixo=u"3D", valor_efet_init_rad=0.0,
        )
        p_ang2d = _criar_param_angulo(fdoc, u"Ângulo de Abertura 2D", ang2d_def_rad, grupo_tipo="graphics", is_instance=True)
        if p_ang3d is not None:
            defaults.append((p_ang3d, 0.0))
        if p_ang2d is not None:
            defaults.append((p_ang2d, float(ang2d_def_rad)))
        if p_ang3d_ef is not None:
            formulas_info.append((u"Ang_3D_Efet", f_ang3d_ef))
        extras["ang_3d"] = p_ang3d
        extras["ang_2d"] = p_ang2d
        extras["ang_3d_efet"] = p_ang3d_ef
        base_rot = 10.0 * FT
        extras["base_off_rot"] = _add_len(u"Base_Off_Rot", base_rot, "other", is_instance=False)
        if modelo == "pivotante":
            r_pv_0 = met["folha_w_ft"] - met["recuo_pivo_ft"]
            extras["rot3d_tip_x"] = _add_len(
                u"Rot3D_Tip_X", base_rot + r_pv_0, "other",
                formula=u"Base_Off_Rot + (Raio_Pivo_Maior * cos(Ang_3D_Efet))", is_instance=True,
            )
            extras["rot3d_tip_y"] = _add_len(
                u"Rot3D_Tip_Y", base_rot, "other",
                formula=u"Base_Off_Rot + (Raio_Pivo_Maior * sin(Ang_3D_Efet))", is_instance=True,
            )
        else:
            extras["rot3d_tip_x"] = _add_len(
                u"Rot3D_Tip_X", base_rot + met["folha_w_ft"], "other",
                formula=u"Base_Off_Rot + (Folha_Largura * cos(Ang_3D_Efet))", is_instance=True,
            )
            extras["rot3d_tip_y"] = _add_len(
                u"Rot3D_Tip_Y", base_rot, "other",
                formula=u"Base_Off_Rot + (Folha_Largura * sin(Ang_3D_Efet))", is_instance=True,
            )
        if modelo in ("balcao_giro_2f", "camarao_4f"):
            extras["rot3d_tip_x_dir"] = _add_len(
                u"Rot3D_Tip_X_Dir", base_rot - met["folha_w_ft"], "other",
                formula=u"Base_Off_Rot - (Folha_Largura * cos(Ang_3D_Efet))", is_instance=True,
            )
        if eh_cam_ang:
            extras["rot3d_fim_x"] = _add_len(
                u"Rot3D_Fim_X", base_rot + 2.0 * met["folha_w_ft"], "other",
                formula=u"Base_Off_Rot + (2 * Folha_Largura * cos(Ang_3D_Efet)) + (3 * Espessura da Folha * sin(Ang_3D_Efet) / 2)",
                is_instance=True,
            )
            extras["rot3d_fim_y"] = _add_len(
                u"Rot3D_Fim_Y", base_rot, "other",
                formula=u"Base_Off_Rot - (Espessura da Folha / 2) + ((Espessura da Folha / 2) * cos(Ang_3D_Efet))",
                is_instance=True,
            )
            if modelo == "camarao_4f":
                extras["rot3d_fim_x_dir"] = _add_len(
                    u"Rot3D_Fim_X_Dir", base_rot - 2.0 * met["folha_w_ft"], "other",
                    formula=u"Base_Off_Rot - (2 * Folha_Largura * cos(Ang_3D_Efet)) - (3 * Espessura da Folha * sin(Ang_3D_Efet) / 2)",
                    is_instance=True,
                )

    if modelo == "correr":
        extras["trilho_z0"] = _add_len(u"Trilho_Correr_Z0", met["folga_inf"] + met["folha_h_ft"] + 1.5 * CM, "other", formula=u"Folha_Z_Topo + Folga_Roldana_Z")
        extras["trilho_z1"] = _add_len(u"Trilho_Correr_Z1", met["folga_inf"] + met["folha_h_ft"] + 5.0 * CM, "other", formula=u"Trilho_Correr_Z0 + Alt_Trilho_Correr")
        extras["bando_z1"] = _add_len(u"Bando_Correr_Z1", met["folga_inf"] + met["folha_h_ft"] + 7.5 * CM, "other", formula=u"Trilho_Correr_Z1 + Folga_Topo_Bando")
        extras["bando_z0"] = _add_len(u"Bando_Correr_Z0", met["folga_inf"] + met["folha_h_ft"] - 0.5 * CM, "other", formula=u"Bando_Correr_Z1 - Altura do Bandô")
        extras["bando_z_int"] = _add_len(u"Bando_Correr_Z_Int", met["folga_inf"] + met["folha_h_ft"] + 6.0 * CM, "other", formula=u"Bando_Correr_Z1 - Esp_Bando_Correr")

    return {
        "bd": p_bd,
        "ft": p_ft,
        "bw": p_bw,
        "reb": p_reb,
        "finf": p_finf,
        "finst": p_finst,
        "hmac": p_hmac,
        "gw": p_gw,
        "ge": p_ge,
        "mpos": p_mpos,
        "mneg": p_mneg,
        "yreb": p_yreb,
        "fint": p_fint,
        "fy0": p_fy0,
        "fy1": p_fy1,
        "fw": p_fw,
        "fh": p_fh,
        "meia_fw": p_meia_fw,
        "fz_topo": p_fz_topo,
        "fz_meio": p_fz_meio,
        "meia_bruta": p_meia_bruta,
        "meia_livre": p_meia_livre,
        "meia_h_livre": p_meia_h_livre,
        "gext_w": p_gext_w,
        "gext_h": p_gext_h,
        "gint_w": p_gint_w,
        "gint_h": p_gint_h,
        "extras": extras,
        "_defaults": defaults,
        "_formulas": formulas_info,
    }


def _preparar_tipos_familia(fm, nomes_tipos):
    """Cria todos os FamilyTypes desejados no documento e remove tipos residuais do template."""
    nomes_unicos = []
    for nm in (nomes_tipos or []):
        if nm and nm not in nomes_unicos:
            nomes_unicos.append(nm)
    if not nomes_unicos:
        return {}

    primeiro = nomes_unicos[0]
    if fm.CurrentType is not None:
        try:
            fm.RenameCurrentType(primeiro)
        except Exception:
            try:
                fm.NewType(primeiro)
            except Exception:
                pass
    else:
        fm.NewType(primeiro)

    try:
        tipos_existentes = list(fm.Types)
    except Exception:
        tipos_existentes = []

    for ft_old in tipos_existentes:
        nm_old = getattr(ft_old, "Name", u"")
        if nm_old and nm_old != primeiro:
            try:
                fm.CurrentType = ft_old
                fm.DeleteCurrentType()
            except Exception:
                pass

    try:
        for ft_cur in fm.Types:
            if getattr(ft_cur, "Name", u"") == primeiro:
                fm.CurrentType = ft_cur
                break
    except Exception:
        pass

    for nm in nomes_unicos[1:]:
        ja_existe = False
        try:
            for ft_cur in fm.Types:
                if getattr(ft_cur, "Name", u"") == nm:
                    ja_existe = True
                    break
        except Exception:
            ja_existe = False
        if not ja_existe:
            try:
                fm.NewType(nm)
            except Exception:
                pass

    mapa = {}
    try:
        for ft_cur in fm.Types:
            nm_c = getattr(ft_cur, "Name", u"")
            if nm_c:
                mapa[nm_c] = ft_cur
    except Exception:
        pass
    return mapa


# ==============================================================================
# SUBFAMILIAS ANINHADAS DE JANELAS (MARCO, FOLHA, GUARNICAO, PINGADEIRA, FERRAGEM)
# ==============================================================================

def _mostrar_visivel_em_planta_e_corte(elem):
    """Mantem geometria de janela visivel em projecao, corte em planta e todos os niveis de detalhe."""
    if elem is None:
        return
    try:
        vis = elem.GetVisibility()
        vis.IsShownInTopBottom = True
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = True
        except Exception:
            pass
        vis.IsShownInCoarse = True
        vis.IsShownInMedium = True
        vis.IsShownInFine = True
        elem.SetVisibility(vis)
    except Exception:
        pass


def _mostrar_apenas_em_planta(elem):
    """Exibe geometria exclusivamente em Planta Baixa/Corte de Planta (oculta em Elevacao/Corte lateral)."""
    if elem is None:
        return
    try:
        vis = elem.GetVisibility()
        vis.IsShownInTopBottom = True
        try:
            if hasattr(vis, "IsShownInPlanRCPCut"):
                vis.IsShownInPlanRCPCut = True
        except Exception:
            pass
        vis.IsShownInFrontBack = False
        vis.IsShownInLeftRight = False
        vis.IsShownInCoarse = True
        vis.IsShownInMedium = True
        vis.IsShownInFine = True
        elem.SetVisibility(vis)
    except Exception:
        pass


def _configurar_corte_abertura_transparente(fdoc):
    """Marca 'Transparente em: 3D e Elevacao' em todos os Cortes de Abertura (Opening) da familia."""
    try:
        for op_el in FilteredElementCollector(fdoc).OfClass(Opening).ToElements():
            try:
                if hasattr(op_el, "IsTransparentIn3D"):
                    op_el.IsTransparentIn3D = True
            except Exception:
                pass
            try:
                if hasattr(op_el, "IsTransparentInElevation"):
                    op_el.IsTransparentInElevation = True
            except Exception:
                pass
    except Exception:
        pass


def _desenhar_planta_quadro_2d(sdoc, v_plan, x0, x1, xi0, xi1, y0, y1, mapa_x, mapa_y):
    """Desenha representacao 2D pura em Planta Baixa (SymbolicCurve) travada em XY,
    eliminando extrusoes duplicadas em 3D/Elevacao e evitando FilledRegion em subfamilias.
    """
    sp_pl = _obter_sketch_plane_planta(sdoc, v_plan)
    if sp_pl is None:
        try:
            sp_pl = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
        except Exception:
            sp_pl = None
    if sp_pl is None or v_plan is None:
        return

    def _sc_pl(crv):
        try:
            return sdoc.FamilyCreate.NewSymbolicCurve(crv, sp_pl)
        except Exception:
            return None

    crvs = []
    for rx0, ry0, rx1, ry1 in [(x0, y0, xi0, y1), (xi1, y0, x1, y1)]:
        for pa, pb in (
            (XYZ(rx0, ry0, 0.0), XYZ(rx1, ry0, 0.0)),
            (XYZ(rx1, ry0, 0.0), XYZ(rx1, ry1, 0.0)),
            (XYZ(rx1, ry1, 0.0), XYZ(rx0, ry1, 0.0)),
            (XYZ(rx0, ry1, 0.0), XYZ(rx0, ry0, 0.0)),
        ):
            if pa.DistanceTo(pb) > 1e-4:
                crvs.append(_sc_pl(Line.CreateBound(pa, pb)))

    for pa, pb in (
        (XYZ(xi0, y0, 0.0), XYZ(xi1, y0, 0.0)),
        (XYZ(xi0, y1, 0.0), XYZ(xi1, y1, 0.0)),
    ):
        if pa.DistanceTo(pb) > 1e-4:
            crvs.append(_sc_pl(Line.CreateBound(pa, pb)))

    sdoc.Regenerate()
    for el_c in crvs:
        _alinhar_pontos_curva(sdoc, v_plan, el_c, mapa_x, mapa_y, modo="xy")


def _construir_subfamilia_marco_janela(
    app,
    rft_gen,
    out_path,
    met_0,
    nome_mat,
    cor_rgb,
    bandeira_modo=None,
    n_divisoes_maxim_ar=1,
    nome_tipo=u"Marco Janela",
):
    """Subfamilia parametrica de Marco e Contramarco de Janela (travessa de bandeira e montantes Maxim-ar)."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Marco Janela") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            w0 = float(met_0["w_bruto_ft"])
            h0 = float(met_0["h_bruto_ft"])
            bd0 = float(met_0["bd_ft"])
            bw0 = float(met_0["bw_ft"])
            reb0 = float(met_0["reb_ft"])
            band_h0 = float(met_0.get("bandeira_alt_ft", 40.0 * CM))
            n_div = max(1, int(n_divisoes_maxim_ar or 1))

            mat_est = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=45)
            p_mat = _criar_param_material(sdoc, u"Material da Estrutura", mat_default=mat_est, is_instance=True)
            _criar_param_comprimento(sdoc, u"Janela_Largura", w0, "other", is_instance=True)
            p_h = _criar_param_comprimento(sdoc, u"Janela_Altura", h0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Marco_Profundidade", bd0, "other", is_instance=True)
            p_bw = _criar_param_comprimento(sdoc, u"Marco_Espessura", bw0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Marco_Rebaixo", reb0, "other", is_instance=True)

            p_mw = _criar_param_comprimento(sdoc, u"Meia_W", w0 * 0.5, "other", is_instance=True, formula_str=u"Janela_Largura / 2")
            p_md = _criar_param_comprimento(sdoc, u"Meia_D", bd0 * 0.5, "other", is_instance=True, formula_str=u"Marco_Profundidade / 2")
            p_mdn = _criar_param_comprimento(sdoc, u"Meia_D_Neg", -bd0 * 0.5, "other", is_instance=True, formula_str=u"-Marco_Profundidade / 2")

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            rp_xe = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -w0 * 0.5, p_mw, 0.0)
            rp_xd = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, w0 * 0.5, p_mw, 0.0)
            # Planos internos encadeados diretamente com Marco_Espessura (sem formula conflitante!)
            rp_xei = _criar_rp_x(sdoc, v_elev, v_plan, rp_xe, -w0 * 0.5 + bw0, p_bw, -w0 * 0.5)
            rp_xdi = _criar_rp_x(sdoc, v_elev, v_plan, rp_xd, w0 * 0.5 - bw0, p_bw, w0 * 0.5)
            rp_zb0 = _criar_rp_z(sdoc, v_elev, rp_cz, bw0, p_bw, 0.0)
            rp_zt1 = _criar_rp_z(sdoc, v_elev, rp_cz, h0, p_h, 0.0)
            rp_zt0 = _criar_rp_z(sdoc, v_elev, rp_zt1, h0 - bw0, p_bw, h0)

            mapa_x = [(-w0 * 0.5, rp_xe), (-w0 * 0.5 + bw0, rp_xei), (w0 * 0.5 - bw0, rp_xdi), (w0 * 0.5, rp_xd)]
            mapa_z = [(0.0, rp_cz), (bw0, rp_zb0), (h0 - bw0, rp_zt0), (h0, rp_zt1)]

            trav_band_z = None
            zf_div0, zf_div1 = bw0, h0 - bw0
            if bandeira_modo in ("superior", "inferior"):
                p_bh = _criar_param_comprimento(sdoc, u"Bandeira_Altura", band_h0, "other", is_instance=True)
                if bandeira_modo == "superior":
                    z_tr1 = h0 - bw0 - band_h0
                    z_tr0 = z_tr1 - bw0
                    rp_tr1 = _criar_rp_z(sdoc, v_elev, rp_zt0, z_tr1, p_bh, h0 - bw0)
                    rp_tr0 = _criar_rp_z(sdoc, v_elev, rp_tr1, z_tr0, p_bw, z_tr1)
                    zf_div1 = z_tr0
                else:
                    z_tr0 = bw0 + band_h0
                    z_tr1 = z_tr0 + bw0
                    rp_tr0 = _criar_rp_z(sdoc, v_elev, rp_zb0, z_tr0, p_bh, bw0)
                    rp_tr1 = _criar_rp_z(sdoc, v_elev, rp_tr0, z_tr1, p_bw, z_tr0)
                    zf_div0 = z_tr1
                mapa_z.extend([(z_tr0, rp_tr0), (z_tr1, rp_tr1)])
                trav_band_z = (z_tr0, z_tr1)

            monts_div = []
            if n_div > 1:
                mont_w = bw0 * 0.65
                w_luz0 = w0 - 2.0 * bw0
                larg_vao0 = (w_luz0 - float(n_div - 1) * mont_w) / float(n_div)
                _criar_param_comprimento(sdoc, u"Montante_Interm_W", mont_w, "other", is_instance=True)
                _criar_param_comprimento(
                    sdoc, u"Larg_Vao_Luz_M", w_luz0, "other", is_instance=True,
                    formula_str=u"Janela_Largura - (2 * Marco_Espessura)",
                )
                _criar_param_comprimento(
                    sdoc, u"Larg_Folha_M", larg_vao0, "other", is_instance=True,
                    formula_str=u"(Larg_Vao_Luz_M - ({} * Montante_Interm_W)) / {}".format(n_div - 1, n_div),
                )
                formulas_m = []
                lote_m = []
                x_in0 = -w0 * 0.5 + bw0
                for idx_m in range(1, n_div):
                    xm0 = x_in0 + idx_m * larg_vao0 + (idx_m - 1) * mont_w
                    xm1 = xm0 + mont_w
                    f_xm0 = u"({} * Larg_Folha_M) + ({} * Montante_Interm_W)".format(idx_m, idx_m - 1)
                    f_xm1 = u"({} * Larg_Folha_M) + ({} * Montante_Interm_W)".format(idx_m, idx_m)
                    rp_m0, _ = _criar_rp_x_formula_diferida(
                        sdoc, v_elev, v_plan, rp_xei, xm0, u"MX0_{}".format(idx_m), f_xm0, x_in0, formulas_m, lote_cotas=lote_m
                    )
                    rp_m1, _ = _criar_rp_x_formula_diferida(
                        sdoc, v_elev, v_plan, rp_xei, xm1, u"MX1_{}".format(idx_m), f_xm1, x_in0, formulas_m, lote_cotas=lote_m
                    )
                    mapa_x.extend([(xm0, rp_m0), (xm1, rp_m1)])
                    monts_div.append((xm0, xm1))
                _finalizar_lote_cotas(sdoc, lote_m)
                _aplicar_formulas_diferidas(fm, formulas_m)

            sdoc.Regenerate()
            exs_planta_vis = []
            exs_ocultar_planta = []

            # Quadro monolitico com furo para Elevacao/3D (ZERO emendas nos 4 cantos; oculto em Planta!)
            exs_3d_unir = []
            ex_quadro = _criar_extrusao_xz_com_furo(
                sdoc, -w0 * 0.5, w0 * 0.5, 0.0, h0,
                -w0 * 0.5 + bw0, w0 * 0.5 - bw0, bw0, h0 - bw0,
                -bd0 * 0.5, bd0 * 0.5, ancorar_y_zero=True,
            )
            _aplicar_mat_e_subcat(sdoc, ex_quadro, p_mat, mat_est, None, modo_planta="normal")
            _associar_extrusao_y(sdoc, ex_quadro, p_mdn, p_md)
            exs_3d_unir.append(ex_quadro)
            exs_planta_vis.append(ex_quadro)

            for xm0, xm1 in monts_div:
                ex_md = _criar_extrusao_xz(sdoc, xm0, xm1, -bd0 * 0.5, bd0 * 0.5, zf_div0, zf_div1, ancorar_y_zero=True)
                _aplicar_mat_e_subcat(sdoc, ex_md, p_mat, mat_est, None, modo_planta="normal")
                _associar_extrusao_y(sdoc, ex_md, p_mdn, p_md)
                exs_planta_vis.append(ex_md)
                exs_3d_unir.append(ex_md)

            if trav_band_z is not None:
                ex_tb = _criar_extrusao_xz(
                    sdoc, -w0 * 0.5 + bw0, w0 * 0.5 - bw0, -bd0 * 0.5, bd0 * 0.5,
                    trav_band_z[0], trav_band_z[1], ancorar_y_zero=True
                )
                _aplicar_mat_e_subcat(sdoc, ex_tb, p_mat, mat_est, None, modo_planta="normal")
                _associar_extrusao_y(sdoc, ex_tb, p_mdn, p_md)
                exs_3d_unir.append(ex_tb)
                if bandeira_modo == "inferior":
                    exs_planta_vis.append(ex_tb)
                else:
                    exs_ocultar_planta.append(ex_tb)

            sdoc.Regenerate()
            for ex in exs_3d_unir:
                _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, mapa_x, mapa_z)
            _unir_geometrias_lista(sdoc, exs_3d_unir)
            sdoc.Regenerate()
            for ex in exs_planta_vis:
                _mostrar_visivel_em_planta_e_corte(ex)
            for ex in exs_ocultar_planta:
                _ocultar_total_em_planta(ex)
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_folha_janela(
    app,
    rft_gen,
    out_path,
    tipo_painel,
    fw_ft,
    fh_ft,
    fy0_ft,
    fy1_ft,
    mold_ft,
    nome_mat_mold,
    rgb_mold,
    nome_tipo=u"Folha Janela",
):
    """Subfamilia parametrica de Folha/Painel de Janela ('vidro' ou 'veneziana' com 16 aletas 3D)."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Folha Janela") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            fw0 = max(10.0 * CM, float(fw_ft))
            fh0 = max(10.0 * CM, float(fh_ft))
            mw0 = min(max(3.0 * CM, float(mold_ft)), min(fw0, fh0) * 0.28)
            fy0 = float(fy0_ft)
            fy1 = float(fy1_ft)
            if fy1 <= fy0 + 0.5 * CM:
                fy0, fy1 = -1.4 * CM, 1.4 * CM

            mat_mold = _obter_ou_criar_material(sdoc, nome_mat_mold, rgb_mold, transp=0, smooth=45)
            if tipo_painel == "veneziana":
                mat_miolo = _obter_ou_criar_material(sdoc, nome_mat_mold + u" - Aletas", rgb_mold, transp=0, smooth=40)
            else:
                mat_miolo = _obter_ou_criar_material(sdoc, u"AutoBIM - Vidro Transparente", (185, 225, 242), transp=75, smooth=90)

            p_mat_mold = _criar_param_material(sdoc, u"Material da Moldura do Painel", mat_default=mat_mold, is_instance=True)
            p_mat_pain = _criar_param_material(sdoc, u"Material do Painel", mat_default=mat_miolo, is_instance=True)

            _criar_param_comprimento(sdoc, u"Folha_Largura", fw0, "other", is_instance=True)
            p_fh = _criar_param_comprimento(sdoc, u"Folha_Altura", fh0, "other", is_instance=True)
            p_fy0 = _criar_param_comprimento(sdoc, u"Folha_Y0", fy0, "other", is_instance=True)
            p_fy1 = _criar_param_comprimento(sdoc, u"Folha_Y1", fy1, "other", is_instance=True)
            p_mw = _criar_param_comprimento(sdoc, u"Moldura_Largura", mw0, "other", is_instance=True)

            p_mfw = _criar_param_comprimento(sdoc, u"Meia_FW", fw0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Largura / 2")
            ym0 = 0.5 * (fy0 + fy1)
            ev0 = 0.35 * CM if tipo_painel == "vidro" else min(0.30 * CM, (fy1 - fy0) * 0.25)
            _criar_param_comprimento(sdoc, u"Meia_Esp_Miolo", ev0, "other", is_instance=True)
            p_my0 = _criar_param_comprimento(
                sdoc, u"Miolo_Y0", ym0 - ev0, "other", is_instance=True,
                formula_str=u"((Folha_Y0 + Folha_Y1) / 2) - Meia_Esp_Miolo",
            )
            p_my1 = _criar_param_comprimento(
                sdoc, u"Miolo_Y1", ym0 + ev0, "other", is_instance=True,
                formula_str=u"((Folha_Y0 + Folha_Y1) / 2) + Meia_Esp_Miolo",
            )

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            rp_xe = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -fw0 * 0.5, p_mfw, 0.0)
            rp_xd = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, fw0 * 0.5, p_mfw, 0.0)
            # Encadeamento direto com Moldura_Largura (sem formula conflitante!)
            rp_xei = _criar_rp_x(sdoc, v_elev, v_plan, rp_xe, -fw0 * 0.5 + mw0, p_mw, -fw0 * 0.5)
            rp_xdi = _criar_rp_x(sdoc, v_elev, v_plan, rp_xd, fw0 * 0.5 - mw0, p_mw, fw0 * 0.5)
            rp_zb = _criar_rp_z(sdoc, v_elev, rp_cz, mw0, p_mw, 0.0)
            rp_zt1 = _criar_rp_z(sdoc, v_elev, rp_cz, fh0, p_fh, 0.0)
            rp_zt0 = _criar_rp_z(sdoc, v_elev, rp_zt1, fh0 - mw0, p_mw, fh0)

            mapa_x = [(-fw0 * 0.5, rp_xe), (-fw0 * 0.5 + mw0, rp_xei), (fw0 * 0.5 - mw0, rp_xdi), (fw0 * 0.5, rp_xd)]
            mapa_z = [(0.0, rp_cz), (mw0, rp_zb), (fh0 - mw0, rp_zt0), (fh0, rp_zt1)]
            sdoc.Regenerate()

            # Moldura monolitica com furo para Elevacao/3D (ZERO emendas nos 4 cantos; oculta em Planta!)
            ex_moldura = _criar_extrusao_xz_com_furo(
                sdoc, -fw0 * 0.5, fw0 * 0.5, 0.0, fh0,
                -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, mw0, fh0 - mw0,
                fy0, fy1, ancorar_y_zero=True,
            )
            _aplicar_mat_e_subcat(sdoc, ex_moldura, p_mat_mold, mat_mold, None, modo_planta="normal")
            _associar_extrusao_y(sdoc, ex_moldura, p_fy0, p_fy1)

            # Alma central (vidro OU alma opaca da veneziana) -> sempre visivel em Planta Baixa!
            ex_miolo = _criar_extrusao_xz(
                sdoc, -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, ym0 - ev0, ym0 + ev0, mw0, fh0 - mw0, ancorar_y_zero=True
            )
            _aplicar_mat_e_subcat(sdoc, ex_miolo, p_mat_pain, mat_miolo, None, modo_planta="normal")
            _associar_extrusao_y(sdoc, ex_miolo, p_my0, p_my1)

            exs_aletas = []
            mapa_z_aletas = list(mapa_z)
            if tipo_painel == "veneziana":
                n_aletas = 16
                rec_al = min(0.25 * CM, max(0.05 * CM, (fy1 - fy0 - 2.0 * ev0) * 0.25))
                al_y0 = fy0 + rec_al
                al_y1 = fy1 - rec_al
                _criar_param_comprimento(sdoc, u"Recuo_Aleta_Y", rec_al, "other", is_instance=True)
                p_al_y0 = _criar_param_comprimento(
                    sdoc, u"Aleta_Y0", al_y0, "other", is_instance=True, formula_str=u"Folha_Y0 + Recuo_Aleta_Y"
                )
                p_al_y1 = _criar_param_comprimento(
                    sdoc, u"Aleta_Y1", al_y1, "other", is_instance=True, formula_str=u"Folha_Y1 - Recuo_Aleta_Y"
                )
                vao_al0 = max(10.0 * CM, fh0 - 2.0 * mw0)
                passo0 = vao_al0 / float(n_aletas)
                alt_al0 = max(0.4 * CM, passo0 * 0.70)
                _criar_param_comprimento(
                    sdoc, u"Vao_Aletas_H", vao_al0, "other", is_instance=True,
                    formula_str=u"Folha_Altura - (2 * Moldura_Largura)",
                )
                _criar_param_comprimento(
                    sdoc, u"Passo_Aleta", passo0, "other", is_instance=True,
                    formula_str=u"Vao_Aletas_H / {}".format(n_aletas),
                )
                _criar_param_comprimento(
                    sdoc, u"Alt_Aleta", alt_al0, "other", is_instance=True,
                    formula_str=u"Passo_Aleta * 7 / 10",
                )
                formulas_al = []
                lote_al = []
                cut_e = getattr(v_elev, "ViewDirection", None) or XYZ.BasisY
                if abs(cut_e.Y) < 0.1:
                    cut_e = XYZ.BasisY
                pares_al_z = []
                for ia in range(n_aletas):
                    za0 = mw0 + ia * passo0 + (passo0 - alt_al0) * 0.5
                    za1 = za0 + alt_al0
                    nm_z0 = u"ALZ0_{}".format(ia + 1)
                    nm_z1 = u"ALZ1_{}".format(ia + 1)
                    f_z0 = u"({} * Passo_Aleta) + ((Passo_Aleta - Alt_Aleta) / 2)".format(ia)
                    f_z1 = u"{} + Alt_Aleta".format(nm_z0)
                    fp_z0 = _criar_param_comprimento(sdoc, nm_z0, za0 - mw0, "other", is_instance=True, formula_str=None)
                    fp_z1 = _criar_param_comprimento(sdoc, nm_z1, za1 - mw0, "other", is_instance=True, formula_str=None)
                    rp_a0 = rp_a1 = None
                    if v_elev is not None and rp_zb is not None:
                        try:
                            rp_a0 = sdoc.FamilyCreate.NewReferencePlane(XYZ(-6.0, 0.0, za0), XYZ(6.0, 0.0, za0), cut_e, v_elev)
                            rp_a1 = sdoc.FamilyCreate.NewReferencePlane(XYZ(-6.0, 0.0, za1), XYZ(6.0, 0.0, za1), cut_e, v_elev)
                            if fp_z0 is not None and rp_a0 is not None:
                                lote_al.append((v_elev, Line.CreateBound(XYZ(-5.0, 0.0, mw0), XYZ(-5.0, 0.0, za0)), rp_zb, rp_a0, fp_z0))
                            if fp_z1 is not None and rp_a1 is not None:
                                lote_al.append((v_elev, Line.CreateBound(XYZ(-5.0, 0.0, mw0), XYZ(-5.0, 0.0, za1)), rp_zb, rp_a1, fp_z1))
                        except Exception:
                            pass
                    if fp_z0 is not None:
                        formulas_al.append((fp_z0, f_z0))
                    if fp_z1 is not None:
                        formulas_al.append((fp_z1, f_z1))
                    mapa_z_aletas.extend([(za0, rp_a0), (za1, rp_a1)])
                    pares_al_z.append((za0, za1))
                _finalizar_lote_cotas(sdoc, lote_al)
                _aplicar_formulas_diferidas(fm, formulas_al)

                for za0, za1 in pares_al_z:
                    ex_al = _criar_extrusao_xz(
                        sdoc, -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, al_y0, al_y1, za0, za1, ancorar_y_zero=True
                    )
                    if ex_al is not None:
                        _aplicar_mat_e_subcat(sdoc, ex_al, p_mat_pain, mat_miolo, None, modo_planta="normal")
                        _associar_extrusao_y(sdoc, ex_al, p_al_y0, p_al_y1)
                        exs_aletas.append(ex_al)

            sdoc.Regenerate()
            for ex_m in [ex_moldura, ex_miolo]:
                _travar_extrusao_xz(sdoc, v_plan, v_elev, ex_m, mapa_x, mapa_z)
            for ex_al in exs_aletas:
                _travar_extrusao_xz(sdoc, v_plan, v_elev, ex_al, mapa_x, mapa_z_aletas)
            sdoc.Regenerate()
            _mostrar_visivel_em_planta_e_corte(ex_miolo)
            _mostrar_visivel_em_planta_e_corte(ex_moldura)
            for ex_al in exs_aletas:
                _ocultar_total_em_planta(ex_al)
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_folha_janela_rot3d(
    app,
    rft_gen,
    out_path,
    tipo_painel,
    modo_rot,
    fw_ft,
    fh_ft,
    f_esp_ft,
    mold_ft,
    nome_mat_mold,
    rgb_mold,
    nome_tipo=u"Folha Janela Rot3D",
):
    """Subfamilia 3D rotacionavel no eixo vertical Z para janelas de Giro, Pivotante e Oscilobatente.
    Abre para -Y (Interior no Metric Window.rft) via parametro de instancia 'Ângulo de Abertura 3D'.
    """
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Folha Janela Rot3D") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            fw0 = max(10.0 * CM, float(fw_ft))
            fh0 = max(10.0 * CM, float(fh_ft))
            fe0 = max(1.6 * CM, float(f_esp_ft))
            mw0 = min(max(3.0 * CM, float(mold_ft)), min(fw0, fh0) * 0.28)
            em0 = 0.35 * CM

            mat_mold = _obter_ou_criar_material(sdoc, nome_mat_mold, rgb_mold, transp=0, smooth=45)
            if tipo_painel == "veneziana":
                mat_miolo = _obter_ou_criar_material(sdoc, nome_mat_mold + u" - Aletas", rgb_mold, transp=0, smooth=40)
            else:
                mat_miolo = _obter_ou_criar_material(sdoc, u"AutoBIM - Vidro Transparente", (185, 225, 242), transp=75, smooth=90)

            p_mat_mold = _criar_param_material(sdoc, u"Material da Moldura do Painel", mat_default=mat_mold, is_instance=True)
            p_mat_pain = _criar_param_material(sdoc, u"Material do Painel", mat_default=mat_miolo, is_instance=True)

            _criar_param_comprimento(sdoc, u"Folha_Largura", fw0, "other", is_instance=True)
            p_fh = _criar_param_comprimento(sdoc, u"Folha_Altura", fh0, "other", is_instance=True)
            p_mw = _criar_param_comprimento(sdoc, u"Moldura_Largura", mw0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Folha_Espessura", fe0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Meia_FW", fw0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Largura / 2")
            _criar_param_comprimento(sdoc, u"Meia_Esp_F", fe0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Espessura / 2")
            _criar_param_comprimento(sdoc, u"Meia_Esp_M", em0, "other", is_instance=True)

            ang_init = math.radians(45.0)
            c45 = math.cos(ang_init)
            s45 = math.sin(ang_init)
            max_g = 90 if modo_rot == "pivotante" else 175
            p_ang3d, _, _ = _criar_params_angulo_efetivo(
                sdoc, u"Ângulo de Abertura 3D", ang_init, grupo_usuario="constraints",
                max_graus=max_g, min_zero_seguro=True, nome_efetivo=u"Ang_3D_Efet",
                sufixo=u"3D", valor_efet_init_rad=ang_init,
            )

            base_3d = 10.0 * FT
            p_b3d = _criar_param_comprimento(sdoc, u"Base_Off_3D", base_3d, "other", is_instance=True)

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            lote_cotas = []
            lote_alin = []
            formulas_r = []

            rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas)
            rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas)
            rp_zb = _criar_rp_z(sdoc, v_elev, rp_cz, mw0, p_mw, 0.0)
            rp_zt1 = _criar_rp_z(sdoc, v_elev, rp_cz, fh0, p_fh, 0.0)
            rp_zt0 = _criar_rp_z(sdoc, v_elev, rp_zt1, fh0 - mw0, p_mw, fh0)
            p_z0_c = _criar_param_comprimento(sdoc, u"Z0_Zero_R", 0.0, "other", is_instance=True)
            p_zt0_c = _criar_param_comprimento(
                sdoc, u"ZT0_Calc_R", fh0 - mw0, "other", is_instance=True, formula_str=u"Folha_Altura - Moldura_Largura"
            )

            sp_xy = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
            cache_x = {}
            cache_y = {}

            def _termo_trig(sinal_base, expr, func_trig):
                e = expr.strip()
                s = sinal_base
                if e.startswith(u"-"):
                    s = u"-" if s == u"+" else u"+"
                    e = e[1:].strip()
                if u" " in e:
                    return u"{} (({}) * {}(Ang_3D_Efet))".format(s, e, func_trig)
                return u"{} ({} * {}(Ang_3D_Efet))".format(s, e, func_trig)

            def _rp_rot_x(uk, uv, ue, vk, vv, ve):
                k = (uk, vk)
                if k in cache_x:
                    return cache_x[k]
                if modo_rot == "giro_d":
                    xv = -uv * c45 - vv * s45
                    parts = [u"Base_Off_3D"]
                    if ue:
                        parts.append(_termo_trig(u"-", ue, u"cos"))
                    if ve:
                        parts.append(_termo_trig(u"-", ve, u"sin"))
                else:
                    xv = uv * c45 + vv * s45
                    parts = [u"Base_Off_3D"]
                    if ue:
                        parts.append(_termo_trig(u"+", ue, u"cos"))
                    if ve:
                        parts.append(_termo_trig(u"+", ve, u"sin"))
                f_str = u" ".join(parts)
                rp, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, xv, u"JW_PX_{}".format(len(cache_x) + 1),
                    f_str, -base_3d, formulas_r, lote_cotas=lote_cotas,
                )
                cache_x[k] = (xv, rp)
                return cache_x[k]

            def _rp_rot_y(uk, uv, ue, vk, vv, ve):
                k = (uk, vk)
                if k in cache_y:
                    return cache_y[k]
                yv = -uv * s45 + vv * c45
                parts = [u"Base_Off_3D"]
                if ue:
                    parts.append(_termo_trig(u"-", ue, u"sin"))
                if ve:
                    parts.append(_termo_trig(u"+", ve, u"cos"))
                f_str = u" ".join(parts)
                rp, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, yv, u"JW_PY_{}".format(len(cache_y) + 1),
                    f_str, -base_3d, formulas_r, lote_cotas=lote_cotas,
                )
                cache_y[k] = (yv, rp)
                return cache_y[k]

            if modo_rot == "pivotante":
                u0_s = (u"u0", -fw0 * 0.5, u"-Meia_FW")
                u1_s = (u"u1", -fw0 * 0.5 + mw0, u"Moldura_Largura - Meia_FW")
                u2_s = (u"u2", fw0 * 0.5 - mw0, u"Meia_FW - Moldura_Largura")
                u3_s = (u"u3", fw0 * 0.5, u"Meia_FW")
            else:
                u0_s = (u"u0", 0.0, None)
                u1_s = (u"u1", mw0, u"Moldura_Largura")
                u2_s = (u"u2", fw0 - mw0, u"Folha_Largura - Moldura_Largura")
                u3_s = (u"u3", fw0, u"Folha_Largura")

            v0_s = (u"v0", -fe0 * 0.5, u"-Meia_Esp_F")
            v1_s = (u"v1", fe0 * 0.5, u"Meia_Esp_F")
            vm0_s = (u"vm0", -em0, u"-Meia_Esp_M")
            vm1_s = (u"vm1", em0, u"Meia_Esp_M")
            _criar_param_comprimento(
                sdoc, u"Esp_Void_Extra", 1.0 * CM, "other", is_instance=True,
            )
            _criar_param_comprimento(
                sdoc, u"Folha_Void_Neg", -fe0 * 0.5 - 1.0 * CM, "other", is_instance=True,
                formula_str=u"-Meia_Esp_F - Esp_Void_Extra",
            )
            _criar_param_comprimento(
                sdoc, u"Folha_Void_Pos", fe0 * 0.5 + 1.0 * CM, "other", is_instance=True,
                formula_str=u"Meia_Esp_F + Esp_Void_Extra",
            )
            vv0_s = (u"vv0", -fe0 * 0.5 - 1.0 * CM, u"Folha_Void_Neg")
            vv1_s = (u"vv1", fe0 * 0.5 + 1.0 * CM, u"Folha_Void_Pos")

            exs_mold = []
            exs_todos = []
            exs_aletas = []

            def _box_r(ua, ub, va, vb, z0, z1, p_z0, p_z1, p_mat, mat_o, eh_mold=True, is_solid=True):
                cantos = [(ua, va), (ub, va), (ub, vb), (ua, vb)]
                pts_4 = []
                rps_x4 = []
                rps_y4 = []
                for us, vs in cantos:
                    xv, rx = _rp_rot_x(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                    yv, ry = _rp_rot_y(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                    pts_4.append((xv, yv))
                    rps_x4.append(rx)
                    rps_y4.append(ry)
                ex = _criar_extrusao_retangulo_rot_xy(
                    sdoc, v_plan, None, pts_4, rps_x4, rps_y4, z0, z1, p_z0, p_z1, p_mat, mat_o,
                    sp_xy=sp_xy, lote_alinhamentos=lote_alin, is_solid=is_solid,
                )
                if ex is not None and is_solid:
                    exs_todos.append(ex)
                    if eh_mold:
                        exs_mold.append(ex)
                return ex

            ex_mold_sol = _box_r(u0_s, u3_s, v0_s, v1_s, 0.0, fh0, p_z0_c, p_fh, p_mat_mold, mat_mold, eh_mold=True, is_solid=True)
            sdoc.Regenerate()
            ex_mold_void = _box_r(u1_s, u2_s, vv0_s, vv1_s, mw0, fh0 - mw0, p_mw, p_zt0_c, None, None, eh_mold=False, is_solid=False)
            sdoc.Regenerate()
            ex_miolo = _box_r(u1_s, u2_s, vm0_s, vm1_s, mw0, fh0 - mw0, p_mw, p_zt0_c, p_mat_pain, mat_miolo, eh_mold=False, is_solid=True)

            if tipo_painel == "veneziana":
                n_aletas = 16
                rec_al = min(0.25 * CM, max(0.05 * CM, (fe0 - 2.0 * em0) * 0.25))
                al_meia = max(0.3 * CM, fe0 * 0.5 - rec_al)
                _criar_param_comprimento(sdoc, u"Recuo_Aleta_Y", rec_al, "other", is_instance=True)
                _criar_param_comprimento(
                    sdoc, u"Meia_Esp_Al", al_meia, "other", is_instance=True,
                    formula_str=u"Meia_Esp_F - Recuo_Aleta_Y",
                )
                vao_al0 = max(10.0 * CM, fh0 - 2.0 * mw0)
                passo0 = vao_al0 / float(n_aletas)
                alt_al0 = max(0.4 * CM, passo0 * 0.70)
                _criar_param_comprimento(
                    sdoc, u"Vao_Aletas_H", vao_al0, "other", is_instance=True,
                    formula_str=u"Folha_Altura - (2 * Moldura_Largura)",
                )
                _criar_param_comprimento(
                    sdoc, u"Passo_Aleta", passo0, "other", is_instance=True,
                    formula_str=u"Vao_Aletas_H / {}".format(n_aletas),
                )
                _criar_param_comprimento(
                    sdoc, u"Alt_Aleta", alt_al0, "other", is_instance=True,
                    formula_str=u"Passo_Aleta * 7 / 10",
                )
                val0_s = (u"val0", -al_meia, u"-Meia_Esp_Al")
                val1_s = (u"val1", al_meia, u"Meia_Esp_Al")
                for ia in range(n_aletas):
                    za0 = mw0 + ia * passo0 + (passo0 - alt_al0) * 0.5
                    za1 = za0 + alt_al0
                    nm_z0 = u"ALZ0_{}".format(ia + 1)
                    nm_z1 = u"ALZ1_{}".format(ia + 1)
                    if ia == 0:
                        f_z0 = u"Moldura_Largura + ((Passo_Aleta - Alt_Aleta) / 2)"
                    else:
                        f_z0 = u"Moldura_Largura + ({} * Passo_Aleta) + ((Passo_Aleta - Alt_Aleta) / 2)".format(ia)
                    f_z1 = u"{} + Alt_Aleta".format(nm_z0)
                    fp_z0 = _criar_param_comprimento(sdoc, nm_z0, za0, "other", is_instance=True, formula_str=f_z0)
                    fp_z1 = _criar_param_comprimento(sdoc, nm_z1, za1, "other", is_instance=True, formula_str=f_z1)
                    ex_al = _box_r(u1_s, u2_s, val0_s, val1_s, za0, za1, fp_z0, fp_z1, p_mat_pain, mat_miolo, eh_mold=False, is_solid=True)
                    if ex_al is not None:
                        exs_aletas.append(ex_al)

            _finalizar_lote_cotas(sdoc, lote_cotas)
            _aplicar_formulas_diferidas(fm, formulas_r)
            sdoc.Regenerate()
            _finalizar_lote_alinhamentos_rot_xy(sdoc, v_plan, None, lote_alin)
            sdoc.Regenerate()
            gc_mold = None
            if ex_mold_sol is not None and ex_mold_void is not None:
                try:
                    cea = CombinableElementArray()
                    cea.Append(ex_mold_sol)
                    cea.Append(ex_mold_void)
                    gc_mold = sdoc.CombineElements(cea)
                except Exception:
                    try:
                        SolidSolidCutUtils.AddCutBetweenSolids(sdoc, ex_mold_sol, ex_mold_void)
                    except Exception:
                        pass
                sdoc.Regenerate()
            if ex_miolo is not None and ex_mold_void is not None:
                try:
                    if SolidSolidCutUtils.CutExistsBetweenElements(ex_miolo, ex_mold_void):
                        SolidSolidCutUtils.RemoveCutBetweenSolids(sdoc, ex_miolo, ex_mold_void)
                except Exception:
                    pass
            for ex_al in exs_aletas:
                _ocultar_total_em_planta(ex_al)
            if ex_mold_sol is not None:
                _mostrar_visivel_em_planta_e_corte(ex_mold_sol)
            if gc_mold is not None:
                _mostrar_visivel_em_planta_e_corte(gc_mold)
            if ex_miolo is not None:
                _mostrar_visivel_em_planta_e_corte(ex_miolo)
            if p_ang3d is not None:
                try:
                    fm.Set(p_ang3d, 0.0)
                except Exception:
                    pass
            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_folha_janela_tilt3d(
    app,
    rft_gen,
    out_path,
    modo_tilt,
    fw_ft,
    fh_ft,
    f_esp_ft,
    mold_ft,
    nome_mat_mold,
    rgb_mold,
    nome_tipo=u"Folha Janela Tilt",
):
    """Subfamilia 3D parametrica para Janelas Maxim-ar e Basculante (inclinacao no plano YZ via Ang_3D_Efet).
    Sem FilledRegion/MaskingRegion: Planta Baixa usa SymbolicCurve puro + projecao tracejada quando aberta.
    """
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Folha Janela Tilt3D") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            fw0 = max(10.0 * CM, float(fw_ft))
            fh0 = max(10.0 * CM, float(fh_ft))
            fe0 = max(1.6 * CM, float(f_esp_ft))
            mw0 = min(max(3.0 * CM, float(mold_ft)), min(fw0, fh0) * 0.28)
            em0 = 0.35 * CM

            mat_mold = _obter_ou_criar_material(sdoc, nome_mat_mold, rgb_mold, transp=0, smooth=45)
            mat_miolo = _obter_ou_criar_material(sdoc, u"AutoBIM - Vidro Transparente", (185, 225, 242), transp=75, smooth=90)
            p_mat_mold = _criar_param_material(sdoc, u"Material da Moldura do Painel", mat_default=mat_mold, is_instance=True)
            p_mat_pain = _criar_param_material(sdoc, u"Material do Painel", mat_default=mat_miolo, is_instance=True)

            _criar_param_comprimento(sdoc, u"Folha_Largura", fw0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Folha_Altura", fh0, "other", is_instance=True)
            p_mw = _criar_param_comprimento(sdoc, u"Moldura_Largura", mw0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Folha_Espessura", fe0, "other", is_instance=True)
            p_mfw = _criar_param_comprimento(sdoc, u"Meia_FW", fw0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Largura / 2")
            _criar_param_comprimento(sdoc, u"Meia_FH", fh0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Altura / 2")
            p_mef = _criar_param_comprimento(sdoc, u"Meia_Esp_F", fe0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Espessura / 2")
            p_mem = _criar_param_comprimento(sdoc, u"Meia_Esp_M", em0, "other", is_instance=True)
            p_mem_neg = _criar_param_comprimento(
                sdoc, u"Meia_Esp_M_Neg", -em0, "other", is_instance=True, formula_str=u"-Meia_Esp_M"
            )

            p_x_ee = _criar_param_comprimento(sdoc, u"X_Ext_E", -fw0 * 0.5, "other", is_instance=True, formula_str=u"-Meia_FW")
            p_x_ie = _criar_param_comprimento(sdoc, u"X_Int_E", -fw0 * 0.5 + mw0, "other", is_instance=True, formula_str=u"Moldura_Largura - Meia_FW")
            p_x_id = _criar_param_comprimento(sdoc, u"X_Int_D", fw0 * 0.5 - mw0, "other", is_instance=True, formula_str=u"Meia_FW - Moldura_Largura")
            p_x_ed = _criar_param_comprimento(sdoc, u"X_Ext_D", fw0 * 0.5, "other", is_instance=True, formula_str=u"Meia_FW")

            ang_init = math.radians(30.0)
            s30 = math.sin(ang_init)
            c30 = math.cos(ang_init)
            max_g = 75 if modo_tilt == "basculante" else 60
            p_ang3d, _, _ = _criar_params_angulo_efetivo(
                sdoc, u"Ângulo de Abertura 3D", ang_init, grupo_usuario="constraints",
                max_graus=max_g, min_zero_seguro=True, nome_efetivo=u"Ang_3D_Efet",
                sufixo=u"3D", valor_efet_init_rad=ang_init,
            )
            _criar_param_angulo(
                sdoc, u"Ang_Proj_Tilt", ang_init, grupo_tipo="other", is_instance=True,
                formula_str=u"if(Ang_3D_Efet < 5°, 5°, Ang_3D_Efet)",
            )
            p_vis_proj_tilt = _criar_param_booleano(
                sdoc, u"Vis_Proj_Tilt", grupo_tipo="other", valor_padrao=False, is_instance=True
            )
            if p_vis_proj_tilt is not None:
                try:
                    fm.SetFormula(p_vis_proj_tilt, u"not(Ângulo de Abertura 3D < 2°)")
                except Exception:
                    pass

            base_3d = 10.0 * FT
            p_b3d = _criar_param_comprimento(sdoc, u"Base_Off_3D", base_3d, "other", is_instance=True)

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            v_side = _encontrar_vista_lateral_x(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            lote_cotas = []
            lote_alin = []
            formulas_t = []

            rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas)
            rp_bz = _criar_rp_z(sdoc, v_elev, rp_cz, -base_3d, p_b3d, 0.0, lote_cotas=lote_cotas)

            # Planos X/Y para folha fechada 2D e projecao tracejada em Planta
            rp_xe = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -fw0 * 0.5, p_mfw, 0.0, lote_cotas=lote_cotas)
            rp_xd = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, fw0 * 0.5, p_mfw, 0.0, lote_cotas=lote_cotas)
            rp_xei = _criar_rp_x(sdoc, v_elev, v_plan, rp_xe, -fw0 * 0.5 + mw0, p_mw, -fw0 * 0.5, lote_cotas=lote_cotas)
            rp_xdi = _criar_rp_x(sdoc, v_elev, v_plan, rp_xd, fw0 * 0.5 - mw0, p_mw, fw0 * 0.5, lote_cotas=lote_cotas)
            rp_y_fe0 = _criar_rp_y(sdoc, v_plan, rp_cy, -fe0 * 0.5, p_mef, 0.0, lote_cotas=lote_cotas)
            rp_y_fe1 = _criar_rp_y(sdoc, v_plan, rp_cy, fe0 * 0.5, p_mef, 0.0, lote_cotas=lote_cotas)
            rp_y_em0 = _criar_rp_y(sdoc, v_plan, rp_cy, -em0, p_mem, 0.0, lote_cotas=lote_cotas)
            rp_y_em1 = _criar_rp_y(sdoc, v_plan, rp_cy, em0, p_mem, 0.0, lote_cotas=lote_cotas)

            sp_yz = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisX, XYZ.Zero))
            cache_y = {}
            cache_z = {}

            def _termo_trig_t(sinal_base, expr, func_trig):
                e = expr.strip()
                s = sinal_base
                if e.startswith(u"-"):
                    s = u"-" if s == u"+" else u"+"
                    e = e[1:].strip()
                if u" " in e:
                    return u"{} (({}) * {}(Ang_3D_Efet))".format(s, e, func_trig)
                return u"{} ({} * {}(Ang_3D_Efet))".format(s, e, func_trig)

            z_pivo = fh0 * 0.5 if modo_tilt == "basculante" else fh0
            z_pivo_expr = u"Meia_FH" if modo_tilt == "basculante" else u"Folha_Altura"
            if modo_tilt == "basculante":
                y_pivo = 0.0
                y_pivo_expr = None
            else:
                y_pivo = fe0 * 0.5
                y_pivo_expr = u"Meia_Esp_F"

            def _rp_tilt_y(uk, uv, ue, vk, vv, ve):
                k = (uk, vk)
                if k in cache_y:
                    return cache_y[k]
                yv = y_pivo + uv * s30 + vv * c30
                parts = [u"Base_Off_3D", u"+", y_pivo_expr] if y_pivo_expr else [u"Base_Off_3D"]
                if ue:
                    parts.append(_termo_trig_t(u"+", ue, u"sin"))
                if ve:
                    parts.append(_termo_trig_t(u"+", ve, u"cos"))
                rp, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, yv, u"JT_PY_{}".format(len(cache_y) + 1),
                    u" ".join(parts), -base_3d, formulas_t, lote_cotas=lote_cotas,
                )
                cache_y[k] = (yv, rp)
                return cache_y[k]

            def _rp_tilt_z(uk, uv, ue, vk, vv, ve):
                k = (uk, vk)
                if k in cache_z:
                    return cache_z[k]
                zv = z_pivo - uv * c30 + vv * s30
                parts = [u"Base_Off_3D", u"+", z_pivo_expr]
                if ue:
                    parts.append(_termo_trig_t(u"-", ue, u"cos"))
                if ve:
                    parts.append(_termo_trig_t(u"+", ve, u"sin"))
                rp, _ = _criar_rp_z_formula_diferida(
                    sdoc, v_elev, rp_bz, zv,
                    u"JT_PZ_{}".format(len(cache_z) + 1), u" ".join(parts),
                    -base_3d, formulas_t, lote_cotas=lote_cotas,
                )
                cache_z[k] = (zv, rp)
                return cache_z[k]

            _criar_param_comprimento(
                sdoc, u"Esp_Void_Extra", 1.0 * CM, "other", is_instance=True,
            )

            if modo_tilt == "basculante":
                u0_s = (u"u0", -fh0 * 0.5, u"-Meia_FH")
                u1_s = (u"u1", -fh0 * 0.5 + mw0, u"Moldura_Largura - Meia_FH")
                u2_s = (u"u2", fh0 * 0.5 - mw0, u"Meia_FH - Moldura_Largura")
                u3_s = (u"u3", fh0 * 0.5, u"Meia_FH")
                proj_0 = fh0 * 0.5 * s30
                proj_expr = u"Meia_FH * sin(Ang_Proj_Tilt)"
                v0_s = (u"v0", -fe0 * 0.5, u"-Meia_Esp_F")
                v1_s = (u"v1", fe0 * 0.5, u"Meia_Esp_F")
                vm0_s = (u"vm0", -em0, u"-Meia_Esp_M")
                vm1_s = (u"vm1", em0, u"Meia_Esp_M")
                _criar_param_comprimento(
                    sdoc, u"Folha_Void_Neg", -fe0 * 0.5 - 1.0 * CM, "other", is_instance=True,
                    formula_str=u"-Meia_Esp_F - Esp_Void_Extra",
                )
                _criar_param_comprimento(
                    sdoc, u"Folha_Void_Pos", fe0 * 0.5 + 1.0 * CM, "other", is_instance=True,
                    formula_str=u"Meia_Esp_F + Esp_Void_Extra",
                )
                vv0_s = (u"vv0", -fe0 * 0.5 - 1.0 * CM, u"Folha_Void_Neg")
                vv1_s = (u"vv1", fe0 * 0.5 + 1.0 * CM, u"Folha_Void_Pos")
            else:
                u0_s = (u"u0", 0.0, None)
                u1_s = (u"u1", mw0, u"Moldura_Largura")
                u2_s = (u"u2", fh0 - mw0, u"Folha_Altura - Moldura_Largura")
                u3_s = (u"u3", fh0, u"Folha_Altura")
                proj_0 = fh0 * s30
                proj_expr = u"Folha_Altura * sin(Ang_Proj_Tilt)"
                _criar_param_comprimento(
                    sdoc, u"Esp_Vid_Neg", -fe0 * 0.5 - em0, "other", is_instance=True,
                    formula_str=u"-Meia_Esp_F - Meia_Esp_M",
                )
                _criar_param_comprimento(
                    sdoc, u"Esp_Vid_Pos", em0 - fe0 * 0.5, "other", is_instance=True,
                    formula_str=u"Meia_Esp_M - Meia_Esp_F",
                )
                v0_s = (u"v0", -fe0, u"-Folha_Espessura")
                v1_s = (u"v1", 0.0, None)
                vm0_s = (u"vm0", -fe0 * 0.5 - em0, u"Esp_Vid_Neg")
                vm1_s = (u"vm1", em0 - fe0 * 0.5, u"Esp_Vid_Pos")
                _criar_param_comprimento(
                    sdoc, u"Folha_Void_Neg", -fe0 - 1.0 * CM, "other", is_instance=True,
                    formula_str=u"-Folha_Espessura - Esp_Void_Extra",
                )
                _criar_param_comprimento(
                    sdoc, u"Folha_Void_Pos", 1.0 * CM, "other", is_instance=True,
                    formula_str=u"Esp_Void_Extra",
                )
                vv0_s = (u"vv0", -fe0 - 1.0 * CM, u"Folha_Void_Neg")
                vv1_s = (u"vv1", 1.0 * CM, u"Folha_Void_Pos")

            exs_mold = []
            exs_todos = []

            def _box_t(ua, ub, va, vb, x0, x1, p_x0, p_x1, p_mat, mat_o, eh_mold=True, is_solid=True):
                cantos = [(ua, va), (ub, va), (ub, vb), (ua, vb)]
                pts_4 = []
                rps_y4 = []
                rps_z4 = []
                for us, vs in cantos:
                    yv, ry = _rp_tilt_y(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                    zv, rz = _rp_tilt_z(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                    pts_4.append((yv, zv))
                    rps_y4.append(ry)
                    rps_z4.append(rz)
                ex = _criar_extrusao_retangulo_rot_yz(
                    sdoc, v_side, pts_4, rps_y4, rps_z4, x0, x1, p_x0, p_x1, p_mat, mat_o,
                    sp_yz=sp_yz, lote_alinhamentos=lote_alin, is_solid=is_solid,
                )
                if ex is not None and is_solid:
                    exs_todos.append(ex)
                    if eh_mold:
                        exs_mold.append(ex)
                return ex

            ex_mold_sol = _box_t(u0_s, u3_s, v0_s, v1_s, -fw0 * 0.5, fw0 * 0.5, p_x_ee, p_x_ed, p_mat_mold, mat_mold, eh_mold=True, is_solid=True)
            sdoc.Regenerate()
            ex_mold_void = _box_t(u1_s, u2_s, vv0_s, vv1_s, -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, p_x_ie, p_x_id, None, None, eh_mold=False, is_solid=False)
            sdoc.Regenerate()
            ex_miolo = _box_t(u1_s, u2_s, vm0_s, vm1_s, -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, p_x_ie, p_x_id, p_mat_pain, mat_miolo, eh_mold=False, is_solid=True)

            rp_y_proj_pos, _ = _criar_rp_y_formula_diferida(
                sdoc, v_plan, rp_by, proj_0, u"JT_Proj_YP",
                u"Base_Off_3D + ({})".format(proj_expr), -base_3d, formulas_t, lote_cotas=lote_cotas,
            )
            rp_y_proj_neg = rp_cy
            y_proj_neg = 0.0
            if modo_tilt == "basculante":
                y_proj_neg = -proj_0
                rp_y_proj_neg, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, y_proj_neg, u"JT_Proj_YN",
                    u"Base_Off_3D - ({})".format(proj_expr), -base_3d, formulas_t, lote_cotas=lote_cotas,
                )

            # Planos YZ para arcos tracejados curtos em Corte (apenas inteiros nas formulas!)
            n_seg_corte = 9
            if modo_tilt == "basculante":
                arcos_corte_spec = [
                    (u"inf", 1.0, fh0 * 0.5, u"Meia_FH", 0.0, None, fh0 * 0.5, u"Meia_FH"),
                    (u"sup", -1.0, fh0 * 0.5, u"Meia_FH", 0.0, None, fh0 * 0.5, u"Meia_FH"),
                ]
            else:
                arcos_corte_spec = [
                    (u"inf", 1.0, fh0, u"Folha_Altura", y_pivo, u"Meia_Esp_F", z_pivo, u"Folha_Altura"),
                ]
            pts_arco_corte = {}
            for tag_a, sinal_a, r_val, r_expr, yc_val, yc_expr, zc_val, zc_expr in arcos_corte_spec:
                s_y = u"+" if sinal_a > 0 else u"-"
                s_z = u"-" if sinal_a > 0 else u"+"
                base_y = (u"Base_Off_3D + " + yc_expr) if yc_expr else u"Base_Off_3D"
                base_z = u"Base_Off_3D + " + zc_expr
                pts_a = []
                for k_a in range(n_seg_corte + 1):
                    ang_k = ang_init * (float(k_a) / float(n_seg_corte))
                    yk = yc_val + sinal_a * r_val * math.sin(ang_k)
                    zk = zc_val - sinal_a * r_val * math.cos(ang_k)
                    if k_a == 0:
                        fy_a = base_y
                        fz_a = u"{} {} {}".format(base_z, s_z, r_expr)
                    elif k_a == n_seg_corte:
                        fy_a = u"{} {} ({} * sin(Ang_Proj_Tilt))".format(base_y, s_y, r_expr)
                        fz_a = u"{} {} ({} * cos(Ang_Proj_Tilt))".format(base_z, s_z, r_expr)
                    else:
                        fy_a = u"{} {} ({} * sin(Ang_Proj_Tilt * {} / {}))".format(base_y, s_y, r_expr, k_a, n_seg_corte)
                        fz_a = u"{} {} ({} * cos(Ang_Proj_Tilt * {} / {}))".format(base_z, s_z, r_expr, k_a, n_seg_corte)
                    rp_ay, _ = _criar_rp_y_formula_diferida(
                        sdoc, v_plan, rp_by, yk, u"JT_AY_{}_{}".format(tag_a, k_a),
                        fy_a, -base_3d, formulas_t, lote_cotas=lote_cotas,
                    )
                    rp_az, _ = _criar_rp_z_formula_diferida(
                        sdoc, v_elev, rp_bz, zk, u"JT_AZ_{}_{}".format(tag_a, k_a),
                        fz_a, -base_3d, formulas_t, lote_cotas=lote_cotas,
                    )
                    pts_a.append((yk, zk, rp_ay, rp_az))
                pts_arco_corte[tag_a] = pts_a

            _finalizar_lote_cotas(sdoc, lote_cotas)
            _aplicar_formulas_diferidas(fm, formulas_t)
            sdoc.Regenerate()
            _finalizar_lote_alinhamentos_rot_yz(sdoc, v_side, lote_alin)
            sdoc.Regenerate()
            gc_mold = None
            if ex_mold_sol is not None and ex_mold_void is not None:
                try:
                    cea = CombinableElementArray()
                    cea.Append(ex_mold_sol)
                    cea.Append(ex_mold_void)
                    gc_mold = sdoc.CombineElements(cea)
                except Exception:
                    try:
                        SolidSolidCutUtils.AddCutBetweenSolids(sdoc, ex_mold_sol, ex_mold_void)
                    except Exception:
                        pass
                sdoc.Regenerate()
            if ex_miolo is not None and ex_mold_void is not None:
                try:
                    if SolidSolidCutUtils.CutExistsBetweenElements(ex_miolo, ex_mold_void):
                        SolidSolidCutUtils.RemoveCutBetweenSolids(sdoc, ex_miolo, ex_mold_void)
                except Exception:
                    pass
            # Folha 3D inclinavel fica oculta em Planta (Planta usa folha fechada 2D + projecao tracejada)
            if ex_mold_sol is not None:
                _ocultar_total_em_planta(ex_mold_sol)
            if gc_mold is not None:
                _ocultar_total_em_planta(gc_mold)
            if ex_miolo is not None:
                _ocultar_total_em_planta(ex_miolo)

            # Vidro fino visivel apenas em Planta (evidencia o material real do vidro sem FilledRegion nem duplicar em 3D)
            ex_vidro_planta = _criar_extrusao_xz(
                sdoc, -fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, -em0, em0, 0.0, 2.0 * MM, ancorar_y_zero=True
            )
            if ex_vidro_planta is not None:
                _aplicar_mat_e_subcat(sdoc, ex_vidro_planta, p_mat_pain, mat_miolo, None, modo_planta="normal")
                _associar_extrusao_y(sdoc, ex_vidro_planta, p_mem_neg, p_mem)
                sdoc.Regenerate()
                mapa_x_vp = [(-fw0 * 0.5 + mw0, rp_xei), (fw0 * 0.5 - mw0, rp_xdi)]
                _travar_extrusao_xz(sdoc, v_plan, v_elev, ex_vidro_planta, mapa_x_vp, [])
                try:
                    vis_vp = ex_vidro_planta.GetVisibility()
                    vis_vp.IsShownInTopBottom = True
                    if hasattr(vis_vp, "IsShownInPlanRCPCut"):
                        vis_vp.IsShownInPlanRCPCut = True
                    vis_vp.IsShownInFrontBack = False
                    vis_vp.IsShownInLeftRight = False
                    ex_vidro_planta.SetVisibility(vis_vp)
                except Exception:
                    pass

            # Folha fechada 2D + projecao tracejada 2D da folha aberta em Planta
            sub_swing = _garantir_subcategoria_giro_tracejada(sdoc)
            sp_pl = _obter_sketch_plane_planta(sdoc, v_plan)
            if sp_pl is not None and v_plan is not None:
                def _desenhar_linha_pl(x0_l, y0_l, rpx0, rpy0, x1_l, y1_l, rpx1, rpy1, sub_l=None, p_vis_l=None):
                    pa_l = XYZ(float(x0_l), float(y0_l), 0.0)
                    pb_l = XYZ(float(x1_l), float(y1_l), 0.0)
                    if pa_l.DistanceTo(pb_l) <= 1e-4:
                        return
                    try:
                        sc_l = sdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa_l, pb_l), sp_pl)
                        if sc_l is not None:
                            if sub_l is not None:
                                _aplicar_subcat_curva(sc_l, sub_l)
                            if p_vis_l is not None:
                                _associar_visibilidade(sdoc, sc_l, p_vis_l)
                            for ip, rpx_i, rpy_i in ((0, rpx0, rpy0), (1, rpx1, rpy1)):
                                ref_ep = sc_l.GeometryCurve.GetEndPointReference(ip)
                                if ref_ep is not None:
                                    if rpx_i is not None:
                                        sdoc.FamilyCreate.NewAlignment(v_plan, rpx_i.GetReference(), ref_ep)
                                    if rpy_i is not None:
                                        sdoc.FamilyCreate.NewAlignment(v_plan, rpy_i.GetReference(), ref_ep)
                    except Exception:
                        pass

                # 1. Folha fechada em Planta (montante esquerdo, montante direito e vidro central)
                rets_fechada = (
                    (-fw0 * 0.5, -fw0 * 0.5 + mw0, -fe0 * 0.5, fe0 * 0.5, rp_xe, rp_xei, rp_y_fe0, rp_y_fe1),
                    (fw0 * 0.5 - mw0, fw0 * 0.5, -fe0 * 0.5, fe0 * 0.5, rp_xdi, rp_xd, rp_y_fe0, rp_y_fe1),
                    (-fw0 * 0.5 + mw0, fw0 * 0.5 - mw0, -em0, em0, rp_xei, rp_xdi, rp_y_em0, rp_y_em1),
                )
                for rx0, rx1, ry0, ry1, rpx0, rpx1, rpy0, rpy1 in rets_fechada:
                    pts_r = (
                        (rx0, ry0, rpx0, rpy0),
                        (rx1, ry0, rpx1, rpy0),
                        (rx1, ry1, rpx1, rpy1),
                        (rx0, ry1, rpx0, rpy1),
                    )
                    for idx_r in range(4):
                        pa_r = pts_r[idx_r]
                        pb_r = pts_r[(idx_r + 1) % 4]
                        _desenhar_linha_pl(pa_r[0], pa_r[1], pa_r[2], pa_r[3], pb_r[0], pb_r[1], pb_r[2], pb_r[3])
                # Linhas horizontais da base da moldura entre os montantes esquerdo e direito
                _desenhar_linha_pl(-fw0 * 0.5 + mw0, -fe0 * 0.5, rp_xei, rp_y_fe0, fw0 * 0.5 - mw0, -fe0 * 0.5, rp_xdi, rp_y_fe0)
                _desenhar_linha_pl(-fw0 * 0.5 + mw0, fe0 * 0.5, rp_xei, rp_y_fe1, fw0 * 0.5 - mw0, fe0 * 0.5, rp_xdi, rp_y_fe1)

                # 2. Retangulo externo tracejado + V tracejado da projecao aberta (oculta quando Ang == 0)
                pts_pr = [
                    (-fw0 * 0.5, y_proj_neg, rp_xe, rp_y_proj_neg),
                    (fw0 * 0.5, y_proj_neg, rp_xd, rp_y_proj_neg),
                    (fw0 * 0.5, proj_0, rp_xd, rp_y_proj_pos),
                    (-fw0 * 0.5, proj_0, rp_xe, rp_y_proj_pos),
                ]
                for idx_e in range(4):
                    pa_e = pts_pr[idx_e]
                    pb_e = pts_pr[(idx_e + 1) % 4]
                    _desenhar_linha_pl(
                        pa_e[0], pa_e[1], pa_e[2], pa_e[3],
                        pb_e[0], pb_e[1], pb_e[2], pb_e[3],
                        sub_l=sub_swing, p_vis_l=p_vis_proj_tilt,
                    )
                _desenhar_linha_pl(-fw0 * 0.5, fe0 * 0.5, rp_xe, rp_y_fe1, 0.0, proj_0, rp_cx, rp_y_proj_pos, sub_l=sub_swing, p_vis_l=p_vis_proj_tilt)
                _desenhar_linha_pl(fw0 * 0.5, fe0 * 0.5, rp_xd, rp_y_fe1, 0.0, proj_0, rp_cx, rp_y_proj_pos, sub_l=sub_swing, p_vis_l=p_vis_proj_tilt)
                if modo_tilt == "basculante":
                    _desenhar_linha_pl(-fw0 * 0.5, -fe0 * 0.5, rp_xe, rp_y_fe0, 0.0, y_proj_neg, rp_cx, rp_y_proj_neg, sub_l=sub_swing, p_vis_l=p_vis_proj_tilt)
                    _desenhar_linha_pl(fw0 * 0.5, -fe0 * 0.5, rp_xd, rp_y_fe0, 0.0, y_proj_neg, rp_cx, rp_y_proj_neg, sub_l=sub_swing, p_vis_l=p_vis_proj_tilt)

            # Arco tracejado curto em Corte Lateral (plano YZ, visivel apenas em Left/Right)
            if v_side is not None and sp_yz is not None:
                for tag_a in sorted(pts_arco_corte.keys()):
                    pts_a = pts_arco_corte[tag_a]
                    for k_a in range(0, n_seg_corte, 2):
                        ya, za, rpay0, rpaz0 = pts_a[k_a]
                        yb, zb, rpay1, rpaz1 = pts_a[k_a + 1]
                        pa_c = XYZ(0.0, float(ya), float(za))
                        pb_c = XYZ(0.0, float(yb), float(zb))
                        if pa_c.DistanceTo(pb_c) <= 1e-4:
                            continue
                        try:
                            sc_a = sdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa_c, pb_c), sp_yz)
                            if sc_a is not None:
                                if sub_swing is not None:
                                    _aplicar_subcat_curva(sc_a, sub_swing)
                                _definir_visibilidade_apenas_corte_yz(sc_a)
                                _associar_visibilidade(sdoc, sc_a, p_vis_proj_tilt)
                                for ip, rpy_i, rpz_i in ((0, rpay0, rpaz0), (1, rpay1, rpaz1)):
                                    ref_ep = sc_a.GeometryCurve.GetEndPointReference(ip)
                                    if ref_ep is not None:
                                        if rpy_i is not None:
                                            sdoc.FamilyCreate.NewAlignment(v_side, rpy_i.GetReference(), ref_ep)
                                        if rpz_i is not None:
                                            sdoc.FamilyCreate.NewAlignment(v_side, rpz_i.GetReference(), ref_ep)
                        except Exception:
                            pass

            if p_ang3d is not None:
                try:
                    fm.Set(p_ang3d, 0.0)
                except Exception:
                    pass
            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)

def _construir_subfamilia_abertura_planta_janela(
    app,
    rft_gen,
    out_path,
    modo_rot,
    fw_ft,
    f_esp_ft,
    nome_tipo=u"Abertura Planta Janela",
):
    """Subfamilia 2D parametrica em Planta Baixa (folha + arco tracejado) para Giro, Pivotante e Oscilobatente.
    Abre para -Y (Interior no Metric Window.rft) via parametro de instancia 'Ângulo de Abertura 2D'.
    """
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Abertura Planta Janela") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _garantir_nao_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            fw0 = max(10.0 * CM, float(fw_ft))
            fe0 = max(1.6 * CM, float(f_esp_ft))
            p_fw = _criar_param_comprimento(sdoc, u"Folha_Largura", fw0, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Folha_Espessura", fe0, "other", is_instance=True)
            p_mfw = _criar_param_comprimento(sdoc, u"Meia_FW", fw0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Largura / 2")
            _criar_param_comprimento(sdoc, u"Meia_Esp_F", fe0 * 0.5, "other", is_instance=True, formula_str=u"Folha_Espessura / 2")

            max_g = 90 if modo_rot == "pivotante" else 175
            ang_init = math.radians(45.0)
            c45 = math.cos(ang_init)
            s45 = math.sin(ang_init)
            p_ang2d, _, _ = _criar_params_angulo_efetivo(
                sdoc, u"Ângulo de Abertura 2D", ang_init, grupo_usuario="graphics",
                max_graus=max_g, min_zero_seguro=True, nome_efetivo=u"Ang_2D_Efet",
                sufixo=u"2D", valor_efet_init_rad=ang_init,
            )
            _criar_param_angulo(
                sdoc, u"Ang_2D_Arco", ang_init, grupo_tipo="other", is_instance=True,
                formula_str=u"if(Ang_2D_Efet < 12°, 12°, Ang_2D_Efet)",
            )
            p_vis_arco = _criar_param_booleano(
                sdoc, u"Vis_Arco_2D", grupo_tipo="other", valor_padrao=True, is_instance=True
            )
            if p_vis_arco is not None:
                try:
                    fm.SetFormula(p_vis_arco, u"not(Ângulo de Abertura 2D < 2°)")
                except Exception:
                    pass

            sub_swing = _garantir_subcategoria_giro_tracejado_curto(sdoc)
            sub_leaf = _garantir_subcategoria_seta_solida(sdoc)
            v_plan, _ = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, _ = _obter_planos_origem(sdoc, v_plan, None)
            sp = _obter_sketch_plane_planta(sdoc, v_plan)
            if sp is None:
                sp = SketchPlane.Create(sdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))

            base_2d = 10.0 * FT
            p_b2d = _criar_param_comprimento(sdoc, u"Base_Off_2D", base_2d, "other", is_instance=True)
            lote_cotas = []
            formulas_2d = []
            rp_bx = _criar_rp_x(sdoc, None, v_plan, rp_cx, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas)
            rp_by = _criar_rp_y(sdoc, v_plan, rp_cy, -base_2d, p_b2d, 0.0, lote_cotas=lote_cotas)

            cache_x = {}
            cache_y = {}

            def _termo_trig2(sinal_base, expr, func_trig, ang_nome):
                e = expr.strip()
                s = sinal_base
                if e.startswith(u"-"):
                    s = u"-" if s == u"+" else u"+"
                    e = e[1:].strip()
                if u" " in e:
                    return u"{} (({}) * {}({}))".format(s, e, func_trig, ang_nome)
                return u"{} ({} * {}({}))".format(s, e, func_trig, ang_nome)

            def _rp2_x(uk, uv, ue, vk, vv, ve, ang_nome=u"Ang_2D_Efet", ang_val=None):
                if ue is None and ve is None:
                    return (0.0, rp_cx)
                k = (uk, vk, ang_nome)
                if k in cache_x:
                    return cache_x[k]
                a_v = ang_init if ang_val is None else ang_val
                ca = math.cos(a_v)
                sa = math.sin(a_v)
                if modo_rot == "giro_d":
                    xv = -uv * ca - vv * sa
                    parts = [u"Base_Off_2D"]
                    if ue:
                        parts.append(_termo_trig2(u"-", ue, u"cos", ang_nome))
                    if ve:
                        parts.append(_termo_trig2(u"-", ve, u"sin", ang_nome))
                else:
                    xv = uv * ca + vv * sa
                    parts = [u"Base_Off_2D"]
                    if ue:
                        parts.append(_termo_trig2(u"+", ue, u"cos", ang_nome))
                    if ve:
                        parts.append(_termo_trig2(u"+", ve, u"sin", ang_nome))
                rp, _ = _criar_rp_x_formula_diferida(
                    sdoc, None, v_plan, rp_bx, xv, u"JA_PX_{}".format(len(cache_x) + 1),
                    u" ".join(parts), -base_2d, formulas_2d, lote_cotas=lote_cotas,
                )
                cache_x[k] = (xv, rp)
                return cache_x[k]

            def _rp2_y(uk, uv, ue, vk, vv, ve, ang_nome=u"Ang_2D_Efet", ang_val=None):
                if ue is None and ve is None:
                    return (0.0, rp_cy)
                k = (uk, vk, ang_nome)
                if k in cache_y:
                    return cache_y[k]
                a_v = ang_init if ang_val is None else ang_val
                yv = -uv * math.sin(a_v) + vv * math.cos(a_v)
                parts = [u"Base_Off_2D"]
                if ue:
                    parts.append(_termo_trig2(u"-", ue, u"sin", ang_nome))
                if ve:
                    parts.append(_termo_trig2(u"+", ve, u"cos", ang_nome))
                rp, _ = _criar_rp_y_formula_diferida(
                    sdoc, v_plan, rp_by, yv, u"JA_PY_{}".format(len(cache_y) + 1),
                    u" ".join(parts), -base_2d, formulas_2d, lote_cotas=lote_cotas,
                )
                cache_y[k] = (yv, rp)
                return cache_y[k]

            if modo_rot == "pivotante":
                ua = (u"ua", -fw0 * 0.5, u"-Meia_FW")
                ub = (u"ub", fw0 * 0.5, u"Meia_FW")
                va = (u"va", -fe0 * 0.5, u"-Meia_Esp_F")
                vb = (u"vb", fe0 * 0.5, u"Meia_Esp_F")
            else:
                ua = (u"ua", 0.0, None)
                ub = (u"ub", fw0, u"Folha_Largura")
                va = (u"va", 0.0, None)
                vb = (u"vb", fe0, u"Folha_Espessura")

            cantos = [(ua, va), (ub, va), (ub, vb), (ua, vb)]
            pts_c = []
            rps_cx = []
            rps_cy = []
            for us, vs in cantos:
                xv, rx = _rp2_x(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                yv, ry = _rp2_y(us[0], us[1], us[2], vs[0], vs[1], vs[2])
                pts_c.append((xv, yv))
                rps_cx.append(rx)
                rps_cy.append(ry)

            # Arco(s) com tracejado geometrico curto (7 tracos + 6 espacos reais em qualquer angulo/escala)
            n_seg_arco = 13
            r_arc = (fw0 * 0.5) if modo_rot == "pivotante" else fw0
            r_expr = u"Meia_FW" if modo_rot == "pivotante" else u"Folha_Largura"
            sinais_arco = [(1.0, u"")]
            if modo_rot == "pivotante":
                sinais_arco.append((-1.0, u"-"))
            arcos_pts = []
            for idx_arc, (sg, sg_txt) in enumerate(sinais_arco):
                pts_k = []
                for k in range(n_seg_arco + 1):
                    uk = u"arc{}_{}".format(idx_arc, k)
                    if k == 0:
                        sinal_x0 = (-sg) if modo_rot == "giro_d" else sg
                        xv = sinal_x0 * r_arc
                        op_x0 = u"+" if sinal_x0 >= 0.0 else u"-"
                        f_x0 = u"Base_Off_2D {} {}".format(op_x0, r_expr)
                        rx, _ = _criar_rp_x_formula_diferida(
                            sdoc, None, v_plan, rp_bx, xv, u"JA_PX_{}".format(len(cache_x) + 1),
                            f_x0, -base_2d, formulas_2d, lote_cotas=lote_cotas,
                        )
                        cache_x[(uk, u"v0", u"0")] = (xv, rx)
                        pts_k.append((xv, 0.0, rx, rp_cy))
                    else:
                        if k == n_seg_arco:
                            ang_nome_k = u"Ang_2D_Arco"
                        else:
                            ang_nome_k = u"Ang_2D_Arco * {} / {}".format(k, n_seg_arco)
                        ang_val_k = ang_init * float(k) / float(n_seg_arco)
                        xv, rx = _rp2_x(uk, sg * r_arc, sg_txt + r_expr, u"v0", 0.0, None, ang_nome_k, ang_val_k)
                        yv, ry = _rp2_y(uk, sg * r_arc, sg_txt + r_expr, u"v0", 0.0, None, ang_nome_k, ang_val_k)
                        pts_k.append((xv, yv, rx, ry))
                arcos_pts.append(pts_k)

            _finalizar_lote_cotas(sdoc, lote_cotas)
            _aplicar_formulas_diferidas(fm, formulas_2d)
            sdoc.Regenerate()

            def _sc(crv, subc):
                el = sdoc.FamilyCreate.NewSymbolicCurve(crv, sp)
                if el is not None and subc is not None:
                    _aplicar_subcat_curva(el, subc)
                return el

            def _linha_travada(pa_xy, pb_xy, rpxa, rpya, rpxb, rpyb, subc, p_vis):
                pa = XYZ(pa_xy[0], pa_xy[1], 0.0)
                pb = XYZ(pb_xy[0], pb_xy[1], 0.0)
                if pa.DistanceTo(pb) <= 1e-4:
                    return None
                sc = _sc(Line.CreateBound(pa, pb), subc)
                if sc is None:
                    return None
                if p_vis is not None:
                    _associar_visibilidade(sdoc, sc, p_vis)
                if v_plan is not None:
                    for ip, rp_xi, rp_yi in ((0, rpxa, rpya), (1, rpxb, rpyb)):
                        try:
                            ref_ep = sc.GeometryCurve.GetEndPointReference(ip)
                            if ref_ep is not None:
                                if rp_xi is not None:
                                    sdoc.FamilyCreate.NewAlignment(v_plan, rp_xi.GetReference(), ref_ep)
                                if rp_yi is not None:
                                    sdoc.FamilyCreate.NewAlignment(v_plan, rp_yi.GetReference(), ref_ep)
                        except Exception:
                            pass
                return sc

            for idx_e in range(4):
                jn = (idx_e + 1) % 4
                _linha_travada(
                    pts_c[idx_e], pts_c[jn],
                    rps_cx[idx_e], rps_cy[idx_e], rps_cx[jn], rps_cy[jn],
                    sub_leaf, p_vis_arco,
                )

            for pts_k in arcos_pts:
                for k in range(0, n_seg_arco, 2):
                    a_k = pts_k[k]
                    b_k = pts_k[k + 1]
                    _linha_travada(
                        (a_k[0], a_k[1]), (b_k[0], b_k[1]),
                        a_k[2], a_k[3], b_k[2], b_k[3],
                        sub_swing, p_vis_arco,
                    )

            if p_ang2d is not None:
                try:
                    fm.Set(p_ang2d, math.radians(90.0))
                except Exception:
                    pass
            sdoc.Regenerate()
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_guarnicao_janela(
    app,
    rft_gen,
    out_path,
    gw_ft,
    ge_ft,
    vao_w_ft,
    vao_h_ft,
    offset_y_ft,
    nome_mat,
    cor_rgb,
    nome_tipo=u"4,2x0,9 cm",
):
    """Subfamilia parametrica de Guarnicao Interior 4 lados para Janela (sem formulas em cotas)."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Guarnicao Janela") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            mat_est = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=45)
            p_mat = _criar_param_material(sdoc, u"Material da Estrutura", mat_default=mat_est, is_instance=True)
            p_gw = _criar_param_comprimento(sdoc, u"Largura da Guarnição", gw_ft, "geometry", is_instance=True)
            _criar_param_comprimento(sdoc, u"Espessura da Guarnição", ge_ft, "geometry", is_instance=True)
            p_vw = _criar_param_comprimento(sdoc, u"Vao_Largura", vao_w_ft, "other", is_instance=True)
            p_vh = _criar_param_comprimento(sdoc, u"Vao_Altura", vao_h_ft, "other", is_instance=True)
            p_off_y = _criar_param_comprimento(sdoc, u"Offset_Face_Y", 0.0, "other", is_instance=True)

            p_mvw = _criar_param_comprimento(sdoc, u"Meio_Vao_W", vao_w_ft * 0.5, "other", is_instance=True, formula_str=u"Vao_Largura / 2")
            p_y_ini = _criar_param_comprimento(sdoc, u"Guarn_Y_Ini", -ge_ft, "other", is_instance=True, formula_str=u"Offset_Face_Y - Espessura da Guarnição")

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            hw = float(vao_w_ft) * 0.5
            vh = float(vao_h_ft)
            gw = max(1.0 * CM, float(gw_ft))

            # Encadeia planos externos diretamente dos internos usando Largura da Guarnição (sem formulas em cotas!)
            rp_in_e = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -hw, p_mvw, 0.0)
            rp_in_d = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, hw, p_mvw, 0.0)
            rp_out_e = _criar_rp_x(sdoc, v_elev, v_plan, rp_in_e, -hw - gw, p_gw, -hw)
            rp_out_d = _criar_rp_x(sdoc, v_elev, v_plan, rp_in_d, hw + gw, p_gw, hw)
            rp_z_b_out = _criar_rp_z(sdoc, v_elev, rp_cz, -gw, p_gw, 0.0)
            rp_z_in = _criar_rp_z(sdoc, v_elev, rp_cz, vh, p_vh, 0.0)
            rp_z_out = _criar_rp_z(sdoc, v_elev, rp_z_in, vh + gw, p_gw, vh)

            mapa_x = [(-hw - gw, rp_out_e), (-hw, rp_in_e), (hw, rp_in_d), (hw + gw, rp_out_d)]
            mapa_z = [(-gw, rp_z_b_out), (0.0, rp_cz), (vh, rp_z_in), (vh + gw, rp_z_out)]
            sdoc.Regenerate()

            def _construir_retangulos_guarn_win():
                exs_r = []
                for x0, x1, z0, z1, vis_pl in [
                    (-hw - gw, -hw, -gw, vh + gw, True),
                    (hw, hw + gw, -gw, vh + gw, True),
                    (-hw, hw, vh, vh + gw, False),
                    (-hw, hw, -gw, 0.0, True),
                ]:
                    ex = _criar_extrusao_xz(sdoc, x0, x1, -ge_ft, 0.0, z0, z1, ancorar_y_zero=True)
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_est, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex, p_y_ini, p_off_y)
                    exs_r.append((ex, vis_pl))
                sdoc.Regenerate()
                for ex, _ in exs_r:
                    _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, mapa_x, mapa_z)
                sdoc.Regenerate()
                for ex, vis_pl in exs_r:
                    if vis_pl:
                        _mostrar_visivel_em_planta_e_corte(ex)
                    else:
                        _ocultar_total_em_planta(ex)

            usou_chanfro = False
            st = SubTransaction(sdoc)
            st.Start()
            try:
                pecas_c45 = [
                    ([(-hw - gw, -gw), (-hw, 0.0), (-hw, vh), (-hw - gw, vh + gw)], True),
                    ([(hw, 0.0), (hw + gw, -gw), (hw + gw, vh + gw), (hw, vh)], True),
                    ([(-hw, vh), (hw, vh), (hw + gw, vh + gw), (-hw - gw, vh + gw)], False),
                    ([(-hw - gw, -gw), (hw + gw, -gw), (hw, 0.0), (-hw, 0.0)], True),
                ]
                exs_c = []
                for pts_xz, vis_pl in pecas_c45:
                    ex = _criar_extrusao_poligono_xz(sdoc, pts_xz, -ge_ft, 0.0, ancorar_y_zero=True)
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_est, None, modo_planta="normal")
                    _associar_extrusao_y(sdoc, ex, p_y_ini, p_off_y)
                    exs_c.append((ex, vis_pl))
                sdoc.Regenerate()
                for ex, _ in exs_c:
                    _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, mapa_x, mapa_z)
                    sk = getattr(ex, "Sketch", None)
                    if sk is not None and v_elev is not None:
                        for ca in sk.Profile:
                            for crv in ca:
                                p0, p1 = crv.GetEndPoint(0), crv.GetEndPoint(1)
                                if abs(p0.X - p1.X) > 1e-4 and abs(p0.Z - p1.Z) > 1e-4:
                                    for idx_pt, pt in ((0, p0), (1, p1)):
                                        ref_ep = crv.GetEndPointReference(idx_pt)
                                        if ref_ep is not None:
                                            rpx = _achar_rp_proximo(mapa_x, pt.X)
                                            rpz = _achar_rp_proximo(mapa_z, pt.Z)
                                            if rpx is not None:
                                                sdoc.FamilyCreate.NewAlignment(v_elev, rpx.GetReference(), ref_ep)
                                            if rpz is not None:
                                                sdoc.FamilyCreate.NewAlignment(v_elev, rpz.GetReference(), ref_ep)

                fm.Set(p_vw, float(vao_w_ft) + 12.0 * CM)
                fm.Set(p_vh, float(vao_h_ft) + 10.0 * CM)
                sdoc.Regenerate()
                bb_dir = exs_c[1][0].get_BoundingBox(None)
                bb_top = exs_c[2][0].get_BoundingBox(None)
                if bb_dir is None or abs(bb_dir.Min.X - (hw + 6.0 * CM)) > 5e-3:
                    raise RuntimeError("Chanfro janela X nao flexionou")
                if bb_top is None or abs(bb_top.Max.Z - (vh + 10.0 * CM + gw)) > 5e-3:
                    raise RuntimeError("Chanfro janela Z nao flexionou")
                fm.Set(p_vw, float(vao_w_ft))
                fm.Set(p_vh, float(vao_h_ft))
                sdoc.Regenerate()
                for ex, vis_pl in exs_c:
                    if vis_pl:
                        _mostrar_visivel_em_planta_e_corte(ex)
                    else:
                        _ocultar_total_em_planta(ex)
                st.Commit()
                usou_chanfro = True
            except Exception:
                try:
                    st.RollBack()
                except Exception:
                    pass
                usou_chanfro = False
            if not usou_chanfro:
                _construir_retangulos_guarn_win()

            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_pingadeira_janela(
    app,
    rft_gen,
    out_path,
    vao_w_ft,
    bd_ft,
    ping_esp_ft,
    ping_proj_ft,
    ping_off_lat_ft,
    nome_mat=u"AutoBIM - Pedra Pingadeira",
    cor_rgb=(202, 204, 208),
    nome_tipo=u"Pingadeira",
):
    """Subfamilia parametrica de Pingadeira Externa sob o peitoril da janela."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Pingadeira") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            mat_ping = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=55)
            p_mat = _criar_param_material(sdoc, u"Material da Pingadeira", mat_default=mat_ping, is_instance=True)
            _criar_param_comprimento(sdoc, u"Janela_Largura", vao_w_ft, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Marco_Profundidade", bd_ft, "other", is_instance=True)
            p_pe = _criar_param_comprimento(sdoc, u"Pingadeira_Espessura", ping_esp_ft, "other", is_instance=True)
            _criar_param_comprimento(sdoc, u"Pingadeira_Projecao", ping_proj_ft, "other", is_instance=True)
            p_po = _criar_param_comprimento(sdoc, u"Pingadeira_Offset_Horizontal", ping_off_lat_ft, "other", is_instance=True)

            hw_in = vao_w_ft * 0.5
            hw = hw_in + ping_off_lat_ft
            # Projeta para +Y (Exterior no Metric Window.rft, oposto ao alisar Interior)
            y0 = -bd_ft
            y1 = ping_proj_ft
            z0 = -ping_esp_ft

            p_mjw = _criar_param_comprimento(sdoc, u"Meia_Janela_W", hw_in, "other", is_instance=True, formula_str=u"Janela_Largura / 2")
            p_y0 = _criar_param_comprimento(sdoc, u"Ping_Y0", y0, "other", is_instance=True, formula_str=u"-Marco_Profundidade")
            p_y1 = _criar_param_comprimento(sdoc, u"Ping_Y1", y1, "other", is_instance=True, formula_str=u"Pingadeira_Projecao")

            v_plan, v_elev = _encontrar_vistas_alinhamento(sdoc)
            rp_cx, rp_cy, rp_cz = _obter_planos_origem(sdoc, v_plan, v_elev)
            rp_xe_in = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, -hw_in, p_mjw, 0.0)
            rp_xd_in = _criar_rp_x(sdoc, v_elev, v_plan, rp_cx, hw_in, p_mjw, 0.0)
            rp_xe = _criar_rp_x(sdoc, v_elev, v_plan, rp_xe_in, -hw, p_po, -hw_in)
            rp_xd = _criar_rp_x(sdoc, v_elev, v_plan, rp_xd_in, hw, p_po, hw_in)
            rp_zb = _criar_rp_z(sdoc, v_elev, rp_cz, z0, p_pe, 0.0)

            sdoc.Regenerate()
            ex = _criar_extrusao_xz(sdoc, -hw, hw, y0, y1, z0, 0.0, ancorar_y_zero=True)
            _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_ping, None, modo_planta="normal")
            _associar_extrusao_y(sdoc, ex, p_y0, p_y1)
            sdoc.Regenerate()
            _travar_extrusao_xz(sdoc, v_plan, v_elev, ex, [(-hw, rp_xe), (hw, rp_xd)], [(z0, rp_zb), (0.0, rp_cz)])
            _mostrar_planta_projecao_nivel_alto(ex)
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _construir_subfamilia_ferragem_janela(
    app,
    rft_gen,
    out_path,
    tipo_puxador,
    nome_mat=u"AutoBIM - Metal Cromado",
    cor_rgb=(212, 216, 220),
    nome_tipo=u"Puxador Janela",
):
    """Subfamilia parametrica de Puxador/Fecho Interior de Janela."""
    sdoc = app.NewFamilyDocument(rft_gen)
    try:
        with Transaction(sdoc, u"AutoBIM - Subfamilia Ferragem Janela") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            _limpar_geometria_nativa_rft(sdoc)
            _marcar_familia_compartilhada(sdoc)

            fm = sdoc.FamilyManager
            if fm.CurrentType is not None:
                try:
                    fm.RenameCurrentType(nome_tipo)
                except Exception:
                    pass
            else:
                fm.NewType(nome_tipo)

            mat_fer = _obter_ou_criar_material(sdoc, nome_mat, cor_rgb, transp=0, smooth=90)
            p_mat = _criar_param_material(sdoc, u"Material da Ferragem", mat_default=mat_fer, is_instance=True)

            exs = []
            if tipo_puxador == "concha_lat":
                ex_base = _criar_extrusao_capsula_xz(sdoc, 1.4 * CM, 6.0 * CM, -0.35 * CM, 0.0)
                ex_aro = _criar_extrusao_capsula_xz(
                    sdoc, 1.4 * CM, 6.0 * CM, -0.75 * CM, -0.35 * CM, furo_hw=0.75 * CM, furo_hh=4.8 * CM
                )
                for ex_c in (ex_base, ex_aro):
                    if ex_c is not None:
                        _aplicar_mat_e_subcat(sdoc, ex_c, p_mat, mat_fer, None, modo_planta="normal")
                        exs.append(ex_c)
            else:
                caixas = []
                if tipo_puxador == "alavanca_inf":
                    caixas.append((-1.5 * CM, 1.5 * CM, -1.4 * CM, 0.0, -1.0 * CM, 1.0 * CM))
                    caixas.append((-4.8 * CM, 4.8 * CM, -2.4 * CM, -1.4 * CM, -0.7 * CM, 0.7 * CM))
                elif tipo_puxador == "alavanca_lat":
                    caixas.append((-1.0 * CM, 1.0 * CM, -1.4 * CM, 0.0, -1.6 * CM, 1.6 * CM))
                    caixas.append((-0.7 * CM, 0.7 * CM, -2.4 * CM, -1.4 * CM, -4.8 * CM, 4.8 * CM))
                else:
                    caixas.append((-5.0 * CM, 5.0 * CM, -0.8 * CM, 0.0, -1.2 * CM, 1.2 * CM))
                for x0, x1, y0, y1, z0, z1 in caixas:
                    ex = _criar_extrusao_xz(sdoc, x0, x1, y0, y1, z0, z1, ancorar_y_zero=False)
                    _aplicar_mat_e_subcat(sdoc, ex, p_mat, mat_fer, None, modo_planta="normal")
                    exs.append(ex)
            _unir_geometrias_lista(sdoc, exs)
            sdoc.Regenerate()
            for ex in exs:
                _mostrar_visivel_em_planta_e_corte(ex)
            t.Commit()

        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        sdoc.SaveAs(out_path, opts)
    finally:
        sdoc.Close(False)



def _desenhar_projecao_elevacao_janela(
    fdoc, simb_j, sub_proj_elev, sub_panel=None, p_vis_abert=None, p_vis_vao=None, v_elev=None, mapa_x=None, mapa_z=None
):
    """Desenha simbolos ABNT apenas em Elevacao/Corte via NewSymbolicCurve (nunca polui o 3D)."""
    sp_elev = _obter_sketch_plane_elevacao_frontal(fdoc)
    if sp_elev is None or not simb_j:
        return
    tipo_ab = simb_j.get("tipo", "")
    sub_abert = sub_panel if (tipo_ab in ("correr", "guilhotina") and sub_panel is not None) else sub_proj_elev
    criadas = []
    for x0, z0, x1, z1 in simb_j.get("linhas_elevacao", []):
        p0 = XYZ(float(x0), 0.0, float(z0))
        p1 = XYZ(float(x1), 0.0, float(z1))
        if p0.DistanceTo(p1) <= 1e-4:
            continue
        try:
            sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(p0, p1), sp_elev)
            if sc is not None:
                _aplicar_subcat_curva(sc, sub_abert)
                _definir_visibilidade_apenas_elevacao_xz(sc)
                _associar_visibilidade(fdoc, sc, p_vis_abert)
                criadas.append(sc)
        except Exception:
            pass
    for x0, z0, x1, z1 in simb_j.get("projecao_vao_bruto", []):
        p0 = XYZ(float(x0), 0.0, float(z0))
        p1 = XYZ(float(x1), 0.0, float(z1))
        if p0.DistanceTo(p1) <= 1e-4:
            continue
        try:
            sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(p0, p1), sp_elev)
            if sc is not None:
                _aplicar_subcat_curva(sc, sub_proj_elev)
                _definir_visibilidade_apenas_elevacao_xz(sc)
                _associar_visibilidade(fdoc, sc, p_vis_vao)
                criadas.append(sc)
        except Exception:
            pass
    if criadas and v_elev is not None and mapa_x and mapa_z:
        try:
            fdoc.Regenerate()
        except Exception:
            pass
        for sc in criadas:
            _alinhar_pontos_curva(fdoc, v_elev, sc, mapa_x, mapa_z, modo="xz")


def _desenhar_simbologia_planta_janela(fdoc, v_plan, simb_j, sub_swing_dashed, p_vis_abert=None, sub_panel=None, y_offset=0.0, y_seta_abs=None, pular_giro_estatico=False):
    """Desenha arcos tracejados e setas de correr 2D em Planta para janelas."""
    sp = _obter_sketch_plane_planta(fdoc, v_plan)
    if sp is None or not simb_j:
        return
    dy = float(y_offset)
    # Folhas abertas a 90 graus em Planta Baixa (giro, oscilobatente e pivotante)
    if not pular_giro_estatico:
        for fx0, fy0, fx1, fy1 in simb_j.get("folhas_abertas_planta") or []:
            pa = XYZ(float(fx0), float(fy0) + dy, 0.0)
            pb = XYZ(float(fx1), float(fy1) + dy, 0.0)
            if pa.DistanceTo(pb) <= 1e-4:
                continue
            try:
                sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa, pb), sp)
                if sc is not None:
                    _aplicar_subcat_curva(sc, sub_panel if sub_panel is not None else sub_swing_dashed)
                    _associar_visibilidade(fdoc, sc, p_vis_abert)
            except Exception:
                pass
        arcos = simb_j.get("arcos_planta") or []
    else:
        arcos = []
    for arc_j in arcos:
        cx_a = float(arc_j["cx"])
        cy_a = float(arc_j["cy"]) + dy
        r_a = float(arc_j["raio"])
        a0 = float(arc_j["ang0"])
        a1 = float(arc_j["ang1"])
        am = 0.5 * (a0 + a1)
        if r_a <= 1e-4:
            continue
        try:
            pa = XYZ(cx_a + r_a * math.cos(a0), cy_a + r_a * math.sin(a0), 0.0)
            pb = XYZ(cx_a + r_a * math.cos(a1), cy_a + r_a * math.sin(a1), 0.0)
            pm = XYZ(cx_a + r_a * math.cos(am), cy_a + r_a * math.sin(am), 0.0)
            sc = fdoc.FamilyCreate.NewSymbolicCurve(Arc.Create(pa, pb, pm), sp)
            if sc is not None:
                _aplicar_subcat_curva(sc, sub_swing_dashed)
                _associar_visibilidade(fdoc, sc, p_vis_abert)
        except Exception:
            pass
    setas_pl = simb_j.get("setas_planta") or []
    y_base_seta = float(setas_pl[0][1]) if setas_pl else 0.0
    for ax, ay, bx, by in setas_pl:
        if y_seta_abs is not None:
            ya_u = float(y_seta_abs) + (float(ay) - y_base_seta)
            yb_u = float(y_seta_abs) + (float(by) - y_base_seta)
        else:
            ya_u = float(ay) + dy
            yb_u = float(by) + dy
        pa = XYZ(float(ax), ya_u, 0.0)
        pb = XYZ(float(bx), yb_u, 0.0)
        if pa.DistanceTo(pb) <= 1e-4:
            continue
        try:
            sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa, pb), sp)
            if sc is not None:
                _aplicar_subcat_curva(sc, sub_panel if sub_panel is not None else sub_swing_dashed)
                _associar_visibilidade(fdoc, sc, p_vis_abert)
        except Exception:
            pass


def _construir_janela_hospedeira_multitipo(
    fdoc,
    app,
    out_path,
    modelo,
    tipos_unicos,
    op,
    rft_gen,
    mats_info,
    subs_info,
):
    """Constroi janela hospedeira multitipo com 5 subfamilias aninhadas, trilhos separados, formulas BIM e Planta Baixa."""
    fm = fdoc.FamilyManager
    espec = _obter_espec_janela(modelo)
    sill_m = float(op.get("sill_m", 1.00))
    prof_uso_cm = float(op.get("prof_batente_cm", espec["prof_marco_cm"]))
    if prof_uso_cm < espec["prof_marco_cm"]:
        prof_uso_cm = float(espec["prof_marco_cm"])
    perfil_cm = float(op.get("batente_cm", 3.0))
    rebaixo_cm = float(op.get("rebaixo_cm", 0.7))
    mold_cm = op.get("moldura_cm", espec["moldura_cm"])
    sobrep_cm = op.get("sobreposicao_cm", espec["sobreposicao_cm"])
    band_alt_cm = op.get("bandeira_alt_cm", espec.get("bandeira_alt_cm", 40.0))
    incluir_g_int = bool(op.get("guarnicao", True))
    guarn_larg_cm = float(op.get("guarn_larg_cm", 4.2))
    guarn_esp_cm = float(op.get("guarn_esp_cm", 0.9))
    tem_ping = espec.get("pingadeira_padrao", False) if op.get("tem_pingadeira") is None else bool(op.get("tem_pingadeira"))
    ping_proj_cm = float(op.get("ping_proj_cm", 3.5))
    ping_esp_cm = float(op.get("ping_esp_cm", 2.0))
    ping_off_cm = float(op.get("ping_off_lat_cm", 2.0))

    mat_painel = mats_info["mat_painel"]
    mat_vidro = mats_info["mat_vidro"]
    mat_cromado = mats_info["mat_cromado"]
    mat_ping = _obter_ou_criar_material(fdoc, u"AutoBIM - Pedra Pingadeira", (202, 204, 208), transp=0, smooth=55)

    p_mat_bat = mats_info["p_mat_bat"]
    p_mat_fol = mats_info["p_mat_fol"]
    p_mat_vid = mats_info["p_mat_vid"]
    p_mat_fer = mats_info["p_mat_fer"]
    p_mat_mold = _criar_param_material(fdoc, u"Material da Moldura do Painel", mat_default=mat_painel)
    p_mat_ping = _criar_param_material(fdoc, u"Material da Pingadeira", mat_default=mat_ping)
    mat_folha_default = mat_painel if espec["painel"] == "veneziana" else mat_vidro

    sub_panel = subs_info["sub_panel"]
    sub_frame = subs_info["sub_frame"]
    sub_glass = subs_info["sub_glass"]
    sub_proj_elev = _garantir_subcategoria_proj_abertura_tracejada(fdoc)
    sub_swing_dashed = _garantir_subcategoria_giro_tracejada(fdoc)

    nomes_tipos = [_nome_tipo_esquadria(w_t, h_t) for w_t, h_t in tipos_unicos]
    w_0, h_0 = tipos_unicos[0]
    plano_0 = _planejar_caixas_janela(
        w_0, h_0, sill_m=sill_m, modelo=modelo, perfil_cm=perfil_cm,
        prof_marco_cm=prof_uso_cm, rebaixo_cm=rebaixo_cm, moldura_cm=mold_cm,
        sobreposicao_cm=sobrep_cm, bandeira_alt_cm=band_alt_cm,
        guarnicao=incluir_g_int, guarn_larg_cm=guarn_larg_cm, guarn_esp_cm=guarn_esp_cm,
        tem_pingadeira=tem_ping, ping_proj_cm=ping_proj_cm, ping_esp_cm=ping_esp_cm, ping_off_lat_cm=ping_off_cm,
    )
    met_0 = plano_0["metricas"]
    tipo_ab = espec["tipo_abertura"]
    n_f = int(espec["n_folhas"])
    vias = int(met_0["vias"])
    bandeira_modo = espec.get("bandeira")

    w_nm = _nome_param_bip(fm, "WINDOW_WIDTH", u"Largura")
    h_nm = _nome_param_bip(fm, "WINDOW_HEIGHT", u"Altura")

    p_m_prof = _criar_param_comprimento(fdoc, u"Marco e Contramarco_Profundidade", met_0["bd_ft"], "construction")
    p_m_esp = _criar_param_comprimento(fdoc, u"Marco e Contramarco_Espessura", met_0["bw_ft"], "construction")
    p_m_reb = _criar_param_comprimento(fdoc, u"Marco e Contramarco_Rebaixo", met_0["reb_ft"], "construction")
    p_mold_w = _criar_param_comprimento(fdoc, u"Moldura do Painel_Largura", met_0["mold_ft"], "construction")
    p_sobrep = None
    p_ee = None
    if vias >= 2 or tipo_ab in ("correr", "guilhotina"):
        p_sobrep = _criar_param_comprimento(fdoc, u"Sobreposição da Moldura dos Painéis", met_0["sobrep_ft"], "construction")
        p_ee = _criar_param_comprimento(fdoc, u"Entre Eixos", met_0["entre_eixos_ft"], "construction")
    p_band_h = None
    if bandeira_modo in ("superior", "inferior"):
        p_band_h = _criar_param_comprimento(fdoc, u"Bandeira_Altura", met_0["bandeira_alt_ft"], "construction")

    p_gw = _criar_param_comprimento(fdoc, u"Guarnição Interior_Largura Instalação", met_0["gw_ft"], "construction")
    p_ge = _criar_param_comprimento(fdoc, u"Guarnição Interior_Espessura", met_0["ge_ft"], "construction")
    p_ping_p = _criar_param_comprimento(fdoc, u"Pingadeira_Projeção", met_0["ping_proj_ft"], "construction")
    p_ping_e = _criar_param_comprimento(fdoc, u"Pingadeira_Espessura", met_0["ping_esp_ft"], "construction")
    p_ping_off = _criar_param_comprimento(fdoc, u"Pingadeira_Offset Horizontal de Instalação", met_0["ping_off_lat_ft"], "construction")

    # Parametros BIM e formulas de Vao Luz
    _criar_param_comprimento(
        fdoc, u"Largura do Vão Luz", met_0["w_luz_ft"], "geometry", is_instance=False,
        formula_str=u"{} - (2 * Marco e Contramarco_Espessura)".format(w_nm),
    )
    _criar_param_comprimento(
        fdoc, u"Altura do Vão Luz", met_0["h_luz_ft"], "geometry", is_instance=False,
        formula_str=u"{} - (2 * Marco e Contramarco_Espessura)".format(h_nm),
    )
    _criar_param_area(
        fdoc, u"Área do Vão Luz", met_0["area_luz_ft2"], "geometry", is_instance=False,
        formula_str=u"Largura do Vão Luz * Altura do Vão Luz",
    )
    _criar_param_numero(fdoc, u"Coeficiente de Iluminação Natural", met_0["coef_ilum"], "data", is_instance=False)
    _criar_param_numero(fdoc, u"Coeficiente de Ventilação", met_0["coef_vent"], "data", is_instance=False)
    _criar_param_texto(fdoc, u"Tipo de Abertura", espec["texto_abertura"], "text", is_instance=False)

    # Booleanos de visibilidade/opcionais
    p_vis_gint = _criar_param_booleano(fdoc, u"Guarnição Interior", "construction", valor_padrao=incluir_g_int)
    p_vis_ping = _criar_param_booleano(fdoc, u"Tem Pingadeira", "construction", valor_padrao=tem_ping)
    p_vis_pux = _criar_param_booleano(fdoc, u"Puxador Interior", "construction", valor_padrao=(espec.get("puxador") != "nenhum"))
    p_vis_vao = _criar_param_booleano(fdoc, u"Exibir Projeção do Vão Bruto", "graphics", valor_padrao=False)
    p_vis_abert = _criar_param_booleano(fdoc, u"Exibir Projeção de Abertura", "graphics", valor_padrao=True)

    # Auxiliares de posicionamento/escala para subfamilias aninhadas (ZERO literais decimais!)
    p_guarn_y = _criar_param_comprimento(
        fdoc, u"Guarn_Offset_Y_Calc", met_0["bd_ft"] * 0.5, "other", is_instance=False,
        formula_str=u"Marco e Contramarco_Profundidade / 2",
    )
    z0_0 = met_0["z0_ft"]
    f_esp_0 = met_0["folha_esp_ft"]
    ee_0 = met_0["entre_eixos_ft"]
    _criar_param_comprimento(fdoc, u"Peitoril_Base_Z", z0_0, "other", is_instance=False)
    p_fol_esp = _criar_param_comprimento(fdoc, u"Folha_Esp_Calc", f_esp_0, "other", is_instance=False)
    p_z_base_folha = _criar_param_comprimento(
        fdoc, u"Z_Base_Folha", met_0["zf0"], "other", is_instance=False,
        formula_str=(
            u"Peitoril_Base_Z + (2 * Marco e Contramarco_Espessura) + Bandeira_Altura"
            if bandeira_modo == "inferior"
            else u"Peitoril_Base_Z + Marco e Contramarco_Espessura"
        ),
    )
    p_z_band = None
    if bandeira_modo in ("superior", "inferior"):
        f_z_band = (
            u"Peitoril_Base_Z + Marco e Contramarco_Espessura"
            if bandeira_modo == "inferior"
            else u"Peitoril_Base_Z + {} - Marco e Contramarco_Espessura - Bandeira_Altura".format(h_nm)
        )
        p_z_band = _criar_param_comprimento(fdoc, u"Z_Base_Bandeira", met_0["zb0"], "other", is_instance=False, formula_str=f_z_band)

    # Largura e Altura parametricas das folhas (sem literais decimais)
    eh_4f_centrais = (tipo_ab == "correr" and n_f == 4 and tuple(espec["trilhos"]) == (0, 1, 1, 0))
    if tipo_ab == "correr":
        if eh_4f_centrais:
            f_cw = u"(Largura do Vão Luz + (2 * Sobreposição da Moldura dos Painéis)) / 4"
        else:
            f_cw = u"(Largura do Vão Luz + ({} * Sobreposição da Moldura dos Painéis)) / {}".format(n_f - 1, n_f)
    elif tipo_ab == "guilhotina":
        f_cw = u"Largura do Vão Luz"
    elif tipo_ab == "maxim_ar" and n_f > 1:
        mont_w_0 = met_0["bw_ft"] * 0.65
        _criar_param_comprimento(fdoc, u"Montante_Interm_W", mont_w_0, "other", is_instance=False)
        f_cw = u"(Largura do Vão Luz - ({} * Montante_Interm_W)) / {}".format(n_f - 1, n_f)
    else:
        f_cw = u"Largura do Vão Luz / {}".format(max(1, n_f))

    if tipo_ab == "guilhotina":
        f_ch = u"(Altura do Vão Luz + Sobreposição da Moldura dos Painéis) / 2"
    elif bandeira_modo in ("superior", "inferior"):
        f_ch = u"Altura do Vão Luz - Bandeira_Altura - Marco e Contramarco_Espessura"
    else:
        f_ch = u"Altura do Vão Luz"

    fw_ref_0 = (plano_0["folhas_espec"][0]["fx1"] - plano_0["folhas_espec"][0]["fx0"]) if plano_0["folhas_espec"] else met_0["w_luz_ft"]
    fh_ref_0 = (plano_0["folhas_espec"][0]["fz1"] - plano_0["folhas_espec"][0]["fz0"]) if plano_0["folhas_espec"] else met_0["h_luz_ft"]
    p_calc_fw = _criar_param_comprimento(fdoc, u"Calc_Folha_W", fw_ref_0, "other", is_instance=False, formula_str=f_cw)
    p_calc_fh = _criar_param_comprimento(fdoc, u"Calc_Folha_H", fh_ref_0, "other", is_instance=False, formula_str=f_ch)
    p_z_guilh_sup = None
    if tipo_ab == "guilhotina":
        p_z_guilh_sup = _criar_param_comprimento(
            fdoc, u"Z_Base_Guilhotina_Sup", met_0["zf1"] - fh_ref_0, "other", is_instance=False,
            formula_str=u"Peitoril_Base_Z + {} - Marco e Contramarco_Espessura - Calc_Folha_H".format(h_nm),
        )

    # Folha sempre simetrica em Y=0 na subfamilia (trilho Y e controlado por ReferencePlanes na hospedeira)
    p_fol_y0_sym = _criar_param_comprimento(
        fdoc, u"Folha_Y0_Sim", -f_esp_0 * 0.5, "other", is_instance=False, formula_str=u"-Folha_Esp_Calc / 2"
    )
    p_fol_y1_sym = _criar_param_comprimento(
        fdoc, u"Folha_Y1_Sim", f_esp_0 * 0.5, "other", is_instance=False, formula_str=u"Folha_Esp_Calc / 2"
    )
    p_meio_ee = None
    if vias == 2:
        p_meio_ee = _criar_param_comprimento(
            fdoc, u"Meio_Entre_Eixos", ee_0 * 0.5, "other", is_instance=False, formula_str=u"Entre Eixos / 2"
        )
    p_mw_h = _criar_param_comprimento(
        fdoc, u"Meia_W_Host", met_0["w_bruto_ft"] * 0.5, "other", is_instance=False, formula_str=u"{} / 2".format(w_nm)
    )
    p_z1_h = _criar_param_comprimento(
        fdoc, u"Topo_Z_Host", z0_0 + met_0["h_bruto_ft"], "other", is_instance=False,
        formula_str=u"Peitoril_Base_Z + {}".format(h_nm),
    )
    p_z_pux_mid = _criar_param_comprimento(
        fdoc, u"Z_Puxador_Mid", met_0["zf0"] + 0.5 * fh_ref_0, "other", is_instance=False,
        formula_str=u"Z_Base_Folha + (Calc_Folha_H / 2)",
    )
    p_z_pux_inf = None
    if tipo_ab != "guilhotina":
        p_z_pux_inf = _criar_param_comprimento(
            fdoc, u"Z_Puxador_Inf", met_0["zf0"] + met_0["mold_ft"] * 0.5, "other", is_instance=False,
            formula_str=u"Z_Base_Folha + (Moldura do Painel_Largura / 2)",
        )
    p_meia_mold = _criar_param_comprimento(
        fdoc, u"Meia_Moldura_Pux", met_0["mold_ft"] * 0.5, "other", is_instance=False,
        formula_str=u"Moldura do Painel_Largura / 2",
    )
    p_off_pux_lat = _criar_param_comprimento(
        fdoc, u"Off_Pux_Lat", max(1.0 * CM, (fw_ref_0 - met_0["mold_ft"]) * 0.5), "other", is_instance=False,
        formula_str=u"(Calc_Folha_W - Moldura do Painel_Largura) / 2",
    )
    # Parametro de instancia Recuo Interno (faceada na face interior da parede quando 0)
    _criar_param_comprimento(fdoc, u"Recuo Interno", 0.0, "constraints", is_instance=True)
    p_eixo_y_jan = _criar_param_comprimento(
        fdoc, u"Eixo_Y_Janela", met_0["bd_ft"] * 0.5, "other", is_instance=True,
        formula_str=u"Recuo Interno + (Marco e Contramarco_Profundidade / 2)",
    )
    p_meia_fol_esp = _criar_param_comprimento(
        fdoc, u"Meia_Folha_Esp_Pux", f_esp_0 * 0.5, "other", is_instance=False,
        formula_str=u"Folha_Esp_Calc / 2",
    )
    # Alisar sobreposto ao marco + parametro de tipo de deslocamento lateral
    _criar_param_comprimento(
        fdoc, u"Guarnição Interior_Deslocamento Lateral", 2.0 * CM, "construction", is_instance=False
    )
    p_g_vao_w = _criar_param_comprimento(
        fdoc, u"Guarn_Vao_W_Calc", max(10.0 * CM, met_0["w_bruto_ft"] - 4.0 * CM), "other", is_instance=False,
        formula_str=u"{} - (2 * Guarnição Interior_Deslocamento Lateral)".format(w_nm),
    )
    p_g_vao_h = _criar_param_comprimento(
        fdoc, u"Guarn_Vao_H_Calc", max(10.0 * CM, met_0["h_bruto_ft"] - 4.0 * CM), "other", is_instance=False,
        formula_str=u"{} - (2 * Guarnição Interior_Deslocamento Lateral)".format(h_nm),
    )
    p_z_guarn = _criar_param_comprimento(
        fdoc, u"Z_Base_Guarnicao", z0_0 + 2.0 * CM, "other", is_instance=False,
        formula_str=u"Peitoril_Base_Z + Guarnição Interior_Deslocamento Lateral",
    )

    # Lote 1: Parametros de instancia de abertura 2D e 3D para Giro, Pivotante e Oscilobatente
    eh_lote1_rot = (tipo_ab in ("giro", "pivotante", "oscilobatente"))
    p_ang3d_win = None
    p_ang2d_win = None
    p_vis_pux_rot = None
    p_meia_m_prof_2d = None
    if eh_lote1_rot:
        p_meia_m_prof_2d = _criar_param_comprimento(
            fdoc, u"Meia_Marco_Prof_2D", met_0["bd_ft"] * 0.5, "other", is_instance=True,
            formula_str=u"Marco e Contramarco_Profundidade / 2",
        )
        p_ang3d_win = _criar_param_angulo(
            fdoc, u"Ângulo de Abertura 3D", 0.0, grupo_tipo="constraints", is_instance=True
        )
        p_ang2d_win = _criar_param_angulo(
            fdoc, u"Ângulo de Abertura 2D", math.radians(90.0), grupo_tipo="graphics", is_instance=True
        )
        p_vis_pux_rot = _criar_param_booleano(
            fdoc, u"Vis_Puxador_Fechado", "other", valor_padrao=True, is_instance=True
        )
        if p_vis_pux_rot is not None:
            try:
                fm.SetFormula(p_vis_pux_rot, u"and(Puxador Interior, Ângulo de Abertura 3D < 2°)")
            except Exception:
                pass

    # Lote 2: Parametro de instancia de abertura linear (%) para Correr (X) e Guilhotina (Z)
    eh_lote2_slide = (tipo_ab in ("correr", "guilhotina"))
    p_ab_pct_l2 = None
    p_ab_pct_efet = None
    p_curso_max_l2 = None
    p_desl_ab_l2 = None
    p_z_folha_movel = None
    if eh_lote2_slide:
        p_ab_pct_l2 = _criar_param_inteiro(fdoc, u"Porcentagem de Abertura", 0, is_instance=True, grupo_tipo="constraints")
        p_ab_pct_efet = _criar_param_inteiro(fdoc, u"Abertura_Pct_Efet", 0, is_instance=True, grupo_tipo="other")
        if p_ab_pct_efet is not None:
            try:
                fm.SetFormula(p_ab_pct_efet, u"if(Porcentagem de Abertura < 0, 0, if(Porcentagem de Abertura > 100, 100, Porcentagem de Abertura))")
            except Exception:
                pass
        if tipo_ab == "guilhotina":
            curso_0 = max(1.0 * CM, fh_ref_0 - met_0["sobrep_ft"])
            f_curso = u"Calc_Folha_H - Sobreposição da Moldura dos Painéis"
        elif modelo == "correr_3f_2vias_lat":
            curso_0 = max(1.0 * CM, (met_0["w_luz_ft"] - 2.0 * fw_ref_0) * 0.5)
            f_curso = u"(Largura do Vão Luz - (2 * Calc_Folha_W)) / 2"
        else:
            curso_0 = max(1.0 * CM, fw_ref_0 - met_0["sobrep_ft"])
            f_curso = u"Calc_Folha_W - Sobreposição da Moldura dos Painéis"
        p_curso_max_l2 = _criar_param_comprimento(
            fdoc, u"Curso_Abertura_Max", curso_0, "other", is_instance=False, formula_str=f_curso
        )
        p_desl_ab_l2 = _criar_param_comprimento(
            fdoc, u"Desl_Abertura", 0.0, "other", is_instance=True,
            formula_str=u"(Curso_Abertura_Max * Abertura_Pct_Efet) / 100",
        )
        if tipo_ab == "guilhotina":
            p_z_folha_movel = _criar_param_comprimento(
                fdoc, u"Z_Base_Folha_Movel", met_0["zf0"], "other", is_instance=True,
                formula_str=u"Z_Base_Folha + Desl_Abertura",
            )
            p_z_pux_inf = _criar_param_comprimento(
                fdoc, u"Z_Puxador_Inf", met_0["zf0"] + met_0["mold_ft"] * 0.5, "other", is_instance=True,
                formula_str=u"Z_Base_Folha_Movel + (Moldura do Painel_Largura / 2)",
            )

    # Lote 3: Parametro de instancia de inclinacao 3D para Maxim-ar e Basculante
    eh_lote3_tilt = (tipo_ab in ("maxim_ar", "basculante"))
    if eh_lote3_tilt:
        p_ang3d_win = _criar_param_angulo(
            fdoc, u"Ângulo de Abertura 3D", 0.0, grupo_tipo="constraints", is_instance=True
        )
        p_vis_pux_rot = _criar_param_booleano(
            fdoc, u"Vis_Puxador_Fechado", "other", valor_padrao=True, is_instance=True
        )
        if p_vis_pux_rot is not None:
            try:
                fm.SetFormula(p_vis_pux_rot, u"and(Puxador Interior, Ângulo de Abertura 3D < 2°)")
            except Exception:
                pass

    mapa_tipos = _preparar_tipos_familia(fm, nomes_tipos)
    ft_0 = mapa_tipos.get(nomes_tipos[0])
    if ft_0 is not None:
        try:
            fm.CurrentType = ft_0
        except Exception:
            pass
    _definir_dimensoes_tipo(
        fdoc, "janela", w_0, h_0, sill_m=sill_m, w_bruto_ft=w_0 * FT, h_bruto_ft=h_0 * FT
    )
    fdoc.Regenerate()

    tem_gen = bool(rft_gen and os.path.exists(rft_gen))
    sub_dir = os.path.join(os.path.dirname(out_path), "_subfamilias")
    if tem_gen and not os.path.isdir(sub_dir):
        os.makedirs(sub_dir)

    usou_aninhadas = False
    usou_abert2d_param = False
    sym_marco = sym_folha = sym_folha_band = sym_guarn = sym_ping = sym_ferr = None
    sym_folha_rot = {}
    sym_abert2d = {}
    sym_folha_tilt = None
    p_tipo_folha = p_tipo_folha_band = p_tipo_gint = p_tipo_pux = None

    if tem_gen:
        try:
            nome_mat_est = op.get("nome_mat", u"AutoBIM - Metal Grafite")
            rgb_est = op.get("cor_rgb", (68, 72, 78))
            suf_m = re.sub(r"[^A-Za-z0-9_]+", "_", unicode(modelo))

            path_marco = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Marco_{}.rfa".format(suf_m))
            _construir_subfamilia_marco_janela(
                app, rft_gen, path_marco, met_0, nome_mat_est, rgb_est,
                bandeira_modo=bandeira_modo,
                n_divisoes_maxim_ar=(n_f if tipo_ab == "maxim_ar" else 1),
            )
            syms_marco = _carregar_e_obter_simbolos(fdoc, path_marco)
            sym_marco = syms_marco[0] if syms_marco else None

            path_folha = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Folha_{}.rfa".format(espec["painel"]))
            f_ref = plano_0["folhas_espec"][0] if plano_0["folhas_espec"] else None
            fw_ref = (f_ref["fx1"] - f_ref["fx0"]) if f_ref else met_0["w_luz_ft"]
            fh_ref = (f_ref["fz1"] - f_ref["fz0"]) if f_ref else met_0["h_luz_ft"]
            fy0_sym_init = -f_esp_0 * 0.5
            fy1_sym_init = f_esp_0 * 0.5
            _construir_subfamilia_folha_janela(
                app, rft_gen, path_folha, espec["painel"], fw_ref, fh_ref, fy0_sym_init, fy1_sym_init, met_0["mold_ft"], nome_mat_est, rgb_est
            )
            syms_folha = _carregar_e_obter_simbolos(fdoc, path_folha)
            sym_folha = syms_folha[0] if syms_folha else None

            if bandeira_modo in ("superior", "inferior") and espec["painel"] == "veneziana":
                path_folha_v = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Folha_vidro.rfa")
                _construir_subfamilia_folha_janela(
                    app, rft_gen, path_folha_v, "vidro", met_0["w_luz_ft"], met_0["bandeira_alt_ft"], fy0_sym_init, fy1_sym_init, met_0["mold_ft"], nome_mat_est, rgb_est
                )
                syms_fb = _carregar_e_obter_simbolos(fdoc, path_folha_v)
                sym_folha_band = syms_fb[0] if syms_fb else sym_folha
            else:
                sym_folha_band = sym_folha

            if eh_lote1_rot:
                modos_l1 = set()
                for f_l1 in plano_0["folhas_espec"]:
                    if f_l1.get("eh_bandeira") or not f_l1.get("movel"):
                        continue
                    if tipo_ab == "pivotante":
                        modos_l1.add("pivotante")
                    elif int(f_l1.get("sentido", 1)) >= 0:
                        modos_l1.add("giro_e")
                    else:
                        modos_l1.add("giro_d")
                for mr in sorted(modos_l1):
                    try:
                        p_fr = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_FolhaRot_{}_{}.rfa".format(espec["painel"], mr))
                        _construir_subfamilia_folha_janela_rot3d(
                            app, rft_gen, p_fr, espec["painel"], mr, fw_ref, fh_ref, f_esp_0, met_0["mold_ft"], nome_mat_est, rgb_est
                        )
                        sr_list = _carregar_e_obter_simbolos(fdoc, p_fr)
                        if sr_list:
                            sym_folha_rot[mr] = sr_list[0]
                    except Exception:
                        pass
                    try:
                        p_a2 = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Abert2D_{}.rfa".format(mr))
                        _construir_subfamilia_abertura_planta_janela(
                            app, rft_gen, p_a2, mr, fw_ref, f_esp_0
                        )
                        sa_list = _carregar_e_obter_simbolos(fdoc, p_a2)
                        if sa_list:
                            sym_abert2d[mr] = sa_list[0]
                    except Exception:
                        pass

            if eh_lote3_tilt:
                try:
                    p_ft = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_FolhaTilt_{}.rfa".format(tipo_ab))
                    _construir_subfamilia_folha_janela_tilt3d(
                        app, rft_gen, p_ft, tipo_ab, fw_ref, fh_ref, f_esp_0, met_0["mold_ft"], nome_mat_est, rgb_est
                    )
                    st_list = _carregar_e_obter_simbolos(fdoc, p_ft)
                    if st_list:
                        sym_folha_tilt = st_list[0]
                except Exception:
                    pass

            path_guarn = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Guarnicao.rfa")
            _construir_subfamilia_guarnicao_janela(
                app, rft_gen, path_guarn, met_0["gw_ft"], met_0["ge_ft"], met_0["w_bruto_ft"], met_0["h_bruto_ft"], 0.0, nome_mat_est, rgb_est
            )
            syms_guarn = _carregar_e_obter_simbolos(fdoc, path_guarn)
            sym_guarn = syms_guarn[0] if syms_guarn else None

            path_ping = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Pingadeira.rfa")
            _construir_subfamilia_pingadeira_janela(
                app, rft_gen, path_ping, met_0["w_bruto_ft"], met_0["bd_ft"], met_0["ping_esp_ft"], met_0["ping_proj_ft"], met_0["ping_off_lat_ft"]
            )
            syms_ping = _carregar_e_obter_simbolos(fdoc, path_ping)
            sym_ping = syms_ping[0] if syms_ping else None

            if espec.get("puxador") and espec["puxador"] != "nenhum":
                path_ferr = os.path.join(sub_dir, u"AutoBIM_Sub_Janela_Ferragem_{}.rfa".format(espec["puxador"]))
                _construir_subfamilia_ferragem_janela(app, rft_gen, path_ferr, espec["puxador"])
                syms_ferr = _carregar_e_obter_simbolos(fdoc, path_ferr)
                sym_ferr = syms_ferr[0] if syms_ferr else None

            if sym_folha is not None:
                p_tipo_folha = _criar_param_tipo_familia(fdoc, u"Tipo da Folha", sym_folha.Category)
            if sym_folha_band is not None and sym_folha_band is not sym_folha:
                p_tipo_folha_band = _criar_param_tipo_familia(fdoc, u"Tipo da Bandeira", sym_folha_band.Category)
            if sym_guarn is not None:
                p_tipo_gint = _criar_param_tipo_familia(fdoc, u"Tipo de Guarnição Interior", sym_guarn.Category)
            if sym_ferr is not None:
                p_tipo_pux = _criar_param_tipo_familia(fdoc, u"Tipo de Puxador Interior", sym_ferr.Category)

            # Inicializa seletores <Tipo de familia> em TODOS os tipos antes de associar instancias
            for t_nm in nomes_tipos:
                ft_k = mapa_tipos.get(t_nm)
                if ft_k is not None:
                    try:
                        fm.CurrentType = ft_k
                    except Exception:
                        pass
                for fp_sel, sym_sel in (
                    (p_tipo_folha, sym_folha),
                    (p_tipo_folha_band, sym_folha_band),
                    (p_tipo_gint, sym_guarn),
                    (p_tipo_pux, sym_ferr),
                ):
                    if fp_sel is not None and sym_sel is not None:
                        try:
                            fm.Set(fp_sel, sym_sel.Id)
                        except Exception:
                            pass
            if ft_0 is not None:
                try:
                    fm.CurrentType = ft_0
                except Exception:
                    pass

            usou_aninhadas = (sym_marco is not None)
        except Exception:
            usou_aninhadas = False

    if usou_aninhadas:
        v_plan, v_elev = _encontrar_vistas_alinhamento(fdoc)
        rp_cx, rp_cy, rp_cz = _obter_planos_origem(fdoc, v_plan, v_elev)
        fp_w = fm.get_Parameter(BuiltInParameter.WINDOW_WIDTH)
        fp_h = fm.get_Parameter(BuiltInParameter.WINDOW_HEIGHT)

        # Reutiliza planos nativos do Metric Window.rft (sem duplicidade e sem mutar ViewRange headless)
        rp_xe_h, rp_xd_h, rp_zb_h, rp_zt_h = _encontrar_planos_nativos_janela(
            fdoc, met_0["w_bruto_ft"] * 0.5, z0_0, z0_0 + met_0["h_bruto_ft"]
        )
        if rp_xe_h is None:
            rp_xe_h = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -met_0["w_bruto_ft"] * 0.5, p_mw_h, 0.0)
        if rp_xd_h is None:
            rp_xd_h = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, met_0["w_bruto_ft"] * 0.5, p_mw_h, 0.0)
        if rp_zb_h is None:
            rp_zb_h = _criar_rp_z(fdoc, v_elev, rp_cz, z0_0, None, 0.0)
        if rp_zt_h is None:
            rp_zt_h = _criar_rp_z(fdoc, v_elev, rp_cz, z0_0 + met_0["h_bruto_ft"], p_z1_h, 0.0)
        z_mid_win = met_0["zf0"] + 0.5 * fh_ref_0
        rp_z_mid_h = _criar_rp_z(fdoc, v_elev, rp_cz, z_mid_win, p_z_pux_mid, 0.0)
        mapa_x_win = [(-met_0["w_bruto_ft"] * 0.5, rp_xe_h), (0.0, rp_cx), (met_0["w_bruto_ft"] * 0.5, rp_xd_h)]
        mapa_z_win = [(z0_0, rp_zb_h), (z_mid_win, rp_z_mid_h), (z0_0 + met_0["h_bruto_ft"], rp_zt_h)]
        sub_seta_win = _garantir_subcategoria_seta_solida(fdoc)
        ref_int_wall, y_int_wall, rp_int_wall = _encontrar_face_interior_parede_janela(fdoc, met_0["bd_ft"])
        ref_ext_wall, y_ext_wall, rp_ext_wall = _encontrar_face_exterior_parede_janela(fdoc, met_0["bd_ft"])
        if rp_int_wall is not None:
            y_eixo_0 = y_int_wall + met_0["bd_ft"] * 0.5
            rp_eixo_jan_y = _criar_rp_y(fdoc, v_plan, rp_int_wall, y_eixo_0, p_eixo_y_jan, y_int_wall)
        else:
            y_eixo_0 = 0.0
            rp_eixo_jan_y = rp_cy
        rp_face_int_marco = rp_eixo_jan_y
        if eh_lote1_rot and p_meia_m_prof_2d is not None:
            rp_face_int_marco = _criar_rp_y(
                fdoc, v_plan, rp_eixo_jan_y, y_eixo_0 - met_0["bd_ft"] * 0.5, p_meia_m_prof_2d, y_eixo_0
            )
        rp_in_e_h = rp_xe_h
        rp_in_d_h = rp_xd_h
        rp_fx_por_idx = {}
        rp_via = {0: rp_eixo_jan_y}

        def _set_offset_z(inst, p_z_param, z_val):
            ok_z = _associar_param_elemento(fdoc, inst, BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM, p_z_param)
            if not ok_z:
                bip_el = getattr(BuiltInParameter, "INSTANCE_ELEVATION_PARAM", None)
                if bip_el is not None:
                    ok_z = _associar_param_elemento(fdoc, inst, bip_el, p_z_param)
            if not ok_z and abs(float(z_val)) > 1e-4:
                try:
                    ElementTransformUtils.MoveElement(fdoc, inst.Id, XYZ(0.0, 0.0, float(z_val)))
                except Exception:
                    pass

        inst_marco = _inserir_instancia_aninhada(fdoc, XYZ(0.0, y_eixo_0, z0_0), sym_marco, v_plan=v_plan)
        if inst_marco is not None:
            _associar_param_elemento(fdoc, inst_marco, u"Material da Estrutura", p_mat_bat)
            _associar_param_elemento(fdoc, inst_marco, u"Janela_Largura", fp_w)
            _associar_param_elemento(fdoc, inst_marco, u"Janela_Altura", fp_h)
            _associar_param_elemento(fdoc, inst_marco, u"Marco_Profundidade", p_m_prof)
            _associar_param_elemento(fdoc, inst_marco, u"Marco_Espessura", p_m_esp)
            _associar_param_elemento(fdoc, inst_marco, u"Marco_Rebaixo", p_m_reb)
            if p_band_h is not None:
                _associar_param_elemento(fdoc, inst_marco, u"Bandeira_Altura", p_band_h)
            fdoc.Regenerate()
            _alinhar_instancia_xy(fdoc, v_plan, inst_marco, rp_cx, rp_eixo_jan_y)

        # Posicoes X parametricas por folha + planos Y por trilho (ancorados em rp_eixo_jan_y / Recuo Interno)
        if sym_folha is not None:
            rp_in_e_h = _criar_rp_x(fdoc, v_elev, v_plan, rp_xe_h, -met_0["w_luz_ft"] * 0.5, p_m_esp, -met_0["w_bruto_ft"] * 0.5)
            rp_in_d_h = _criar_rp_x(fdoc, v_elev, v_plan, rp_xd_h, met_0["w_luz_ft"] * 0.5, p_m_esp, met_0["w_bruto_ft"] * 0.5)
            if vias == 2:
                rp_via[0] = _criar_rp_y(fdoc, v_plan, rp_eixo_jan_y, y_eixo_0 - ee_0 * 0.5, p_meio_ee, y_eixo_0)
                rp_via[1] = _criar_rp_y(fdoc, v_plan, rp_eixo_jan_y, y_eixo_0 + ee_0 * 0.5, p_meio_ee, y_eixo_0)
            elif vias == 3:
                rp_via[0] = _criar_rp_y(fdoc, v_plan, rp_eixo_jan_y, y_eixo_0 - ee_0, p_ee, y_eixo_0)
                rp_via[1] = rp_eixo_jan_y
                rp_via[2] = _criar_rp_y(fdoc, v_plan, rp_eixo_jan_y, y_eixo_0 + ee_0, p_ee, y_eixo_0)
            lote_fx = []
            formulas_fx = []
            folhas_insercao = []
            fator_l2_por_idx = {}
            for f_esp in plano_0["folhas_espec"]:
                fxm = 0.5 * (f_esp["fx0"] + f_esp["fx1"])
                idx_f = int(f_esp["idx"])
                eh_band = bool(f_esp.get("eh_bandeira"))
                fator_l2 = _fator_deslocamento_folha_lote2(modelo, tipo_ab, idx_f, f_esp, espec) if eh_lote2_slide else 0
                fator_l2_por_idx[idx_f] = fator_l2
                rp_fx = rp_cx
                if not eh_band and (abs(fxm) > 1e-4 or (tipo_ab == "correr" and fator_l2 != 0)):
                    if tipo_ab == "correr" and eh_4f_centrais:
                        if idx_f == 0:
                            rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_in_e_h, fxm, u"FXC_0", u"Calc_Folha_W / 2", -met_0["w_luz_ft"] * 0.5, formulas_fx, is_instance=False, lote_cotas=lote_fx)
                        elif idx_f == 1:
                            rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_cx, fxm, u"FXC_1", u"(Calc_Folha_W / 2) + Desl_Abertura", 0.0, formulas_fx, is_instance=True, lote_cotas=lote_fx)
                        elif idx_f == 2:
                            rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_cx, fxm, u"FXC_2", u"(Calc_Folha_W / 2) + Desl_Abertura", 0.0, formulas_fx, is_instance=True, lote_cotas=lote_fx)
                        else:
                            rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_in_d_h, fxm, u"FXC_3", u"Calc_Folha_W / 2", met_0["w_luz_ft"] * 0.5, formulas_fx, is_instance=False, lote_cotas=lote_fx)
                    elif tipo_ab == "correr":
                        f_cx = u"Calc_Folha_W / 2" if idx_f == 0 else u"({} * (Calc_Folha_W - Sobreposição da Moldura dos Painéis)) + (Calc_Folha_W / 2)".format(idx_f)
                        if fator_l2 == 1:
                            f_cx = f_cx + u" + Desl_Abertura"
                        elif fator_l2 == 2:
                            f_cx = f_cx + u" + (2 * Desl_Abertura)"
                        elif fator_l2 == -1:
                            f_cx = f_cx + u" - Desl_Abertura"
                        rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_in_e_h, fxm, u"FXC_{}".format(idx_f), f_cx, -met_0["w_luz_ft"] * 0.5, formulas_fx, is_instance=(fator_l2 != 0), lote_cotas=lote_fx)
                    elif tipo_ab == "maxim_ar" and n_f > 1:
                        f_cx = u"Calc_Folha_W / 2" if idx_f == 0 else u"({} * (Calc_Folha_W + Montante_Interm_W)) + (Calc_Folha_W / 2)".format(idx_f)
                        rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_in_e_h, fxm, u"FXC_{}".format(idx_f), f_cx, -met_0["w_luz_ft"] * 0.5, formulas_fx, is_instance=False, lote_cotas=lote_fx)
                    elif n_f > 1:
                        f_cx = u"Calc_Folha_W / 2" if idx_f == 0 else u"({} * Calc_Folha_W) + (Calc_Folha_W / 2)".format(idx_f)
                        rp_fx, _ = _criar_rp_x_formula_diferida(fdoc, None, v_plan, rp_in_e_h, fxm, u"FXC_{}".format(idx_f), f_cx, -met_0["w_luz_ft"] * 0.5, formulas_fx, is_instance=False, lote_cotas=lote_fx)
                folhas_insercao.append((f_esp, fxm, rp_fx))
                rp_fx_por_idx[idx_f] = (f_esp, rp_fx)

            _finalizar_lote_cotas(fdoc, lote_fx)
            _aplicar_formulas_diferidas(fm, formulas_fx)
            fdoc.Regenerate()

            p_w_luz = None
            for p_cand in fm.Parameters:
                if p_cand.Definition.Name == u"Largura do Vão Luz":
                    p_w_luz = p_cand
                    break

            lote_hx = []
            formulas_hx = []
            hinges_por_idx = {}
            for f_esp, fxm, rp_fx in folhas_insercao:
                eh_band = bool(f_esp.get("eh_bandeira"))
                if not eh_lote1_rot or eh_band or not f_esp.get("movel"):
                    continue
                idx_f = int(f_esp["idx"])
                mr = "pivotante" if tipo_ab == "pivotante" else ("giro_e" if int(f_esp.get("sentido", 1)) >= 0 else "giro_d")
                if mr == "pivotante":
                    rp_hx, x_h = rp_fx, fxm
                elif mr == "giro_e":
                    if idx_f == 0:
                        rp_hx, x_h = rp_in_e_h, f_esp["fx0"]
                    else:
                        x_h = f_esp["fx0"]
                        rp_hx, _ = _criar_rp_x_formula_diferida(
                            fdoc, None, v_plan, rp_in_e_h, x_h, u"FHX_{}".format(idx_f),
                            u"{} * Calc_Folha_W".format(idx_f), -met_0["w_luz_ft"] * 0.5,
                            formulas_hx, is_instance=False, lote_cotas=lote_hx,
                        )
                else:
                    if idx_f == n_f - 1:
                        rp_hx, x_h = rp_in_d_h, f_esp["fx1"]
                    else:
                        x_h = f_esp["fx1"]
                        rp_hx, _ = _criar_rp_x_formula_diferida(
                            fdoc, None, v_plan, rp_in_e_h, x_h, u"FHX_{}".format(idx_f),
                            u"{} * Calc_Folha_W".format(idx_f + 1), -met_0["w_luz_ft"] * 0.5,
                            formulas_hx, is_instance=False, lote_cotas=lote_hx,
                        )
                hinges_por_idx[idx_f] = (mr, rp_hx, x_h)
            if lote_hx:
                _finalizar_lote_cotas(fdoc, lote_hx)
                _aplicar_formulas_diferidas(fm, formulas_hx)
                fdoc.Regenerate()

            for f_esp, fxm, rp_fx in folhas_insercao:
                eh_band = bool(f_esp.get("eh_bandeira"))
                idx_f = int(f_esp["idx"])
                via_idx = int(f_esp.get("via", 0))
                fym = 0.5 * (f_esp["fy0"] + f_esp["fy1"])
                rp_via_uso = rp_via.get(via_idx, rp_cy)
                sym_uso = sym_folha_band if (eh_band and sym_folha_band is not None) else sym_folha
                p_tipo_uso = p_tipo_folha_band if (eh_band and p_tipo_folha_band is not None) else p_tipo_folha
                p_mat_miolo_uso = p_mat_vid if (eh_band or f_esp.get("painel") == "vidro") else p_mat_fol

                if eh_band and p_z_band is not None:
                    p_z_uso = p_z_band
                elif tipo_ab == "guilhotina" and idx_f == 0 and p_z_guilh_sup is not None:
                    p_z_uso = p_z_guilh_sup
                elif tipo_ab == "guilhotina" and idx_f == 1 and p_z_folha_movel is not None:
                    p_z_uso = p_z_folha_movel
                else:
                    p_z_uso = p_z_base_folha

                info_rot = hinges_por_idx.get(idx_f)
                if info_rot is not None and info_rot[0] in sym_folha_rot:
                    mr_u, rp_hx_u, x_h_u = info_rot
                    inst_fr = _inserir_instancia_aninhada(fdoc, XYZ(x_h_u, y_eixo_0, 0.0), sym_folha_rot[mr_u], v_plan=v_plan)
                    if inst_fr is not None:
                        _associar_param_elemento(fdoc, inst_fr, u"Material da Moldura do Painel", p_mat_mold)
                        _associar_param_elemento(fdoc, inst_fr, u"Material do Painel", p_mat_miolo_uso)
                        _associar_param_elemento(fdoc, inst_fr, u"Moldura_Largura", p_mold_w)
                        _associar_param_elemento(fdoc, inst_fr, u"Folha_Largura", p_calc_fw)
                        _associar_param_elemento(fdoc, inst_fr, u"Folha_Altura", p_calc_fh)
                        _associar_param_elemento(fdoc, inst_fr, u"Folha_Espessura", p_fol_esp)
                        _associar_param_elemento(fdoc, inst_fr, u"Ângulo de Abertura 3D", p_ang3d_win)
                        _set_offset_z(inst_fr, p_z_uso, f_esp["fz0"])
                        fdoc.Regenerate()
                        _alinhar_instancia_xy(fdoc, v_plan, inst_fr, rp_hx_u, rp_eixo_jan_y)
                    if mr_u in sym_abert2d:
                        if mr_u == "pivotante":
                            y_a2 = y_eixo_0
                            rp_y_a2 = rp_eixo_jan_y
                        else:
                            y_a2 = y_eixo_0 - met_0["bd_ft"] * 0.5
                            rp_y_a2 = rp_face_int_marco
                        inst_a2 = _inserir_instancia_aninhada(fdoc, XYZ(x_h_u, y_a2, 0.0), sym_abert2d[mr_u], v_plan=v_plan)
                        if inst_a2 is not None:
                            _associar_visibilidade(fdoc, inst_a2, p_vis_abert)
                            _associar_param_elemento(fdoc, inst_a2, u"Folha_Largura", p_calc_fw)
                            _associar_param_elemento(fdoc, inst_a2, u"Folha_Espessura", p_fol_esp)
                            _associar_param_elemento(fdoc, inst_a2, u"Ângulo de Abertura 2D", p_ang2d_win)
                            _set_offset_z(inst_a2, p_z1_h, z0_0 + met_0["h_bruto_ft"])
                            fdoc.Regenerate()
                            _alinhar_instancia_xy(fdoc, v_plan, inst_a2, rp_hx_u, rp_y_a2)
                            usou_abert2d_param = True
                    continue

                if eh_lote3_tilt and (not eh_band) and f_esp.get("movel") and sym_folha_tilt is not None:
                    inst_ft = _inserir_instancia_aninhada(fdoc, XYZ(fxm, y_eixo_0, 0.0), sym_folha_tilt, v_plan=v_plan)
                    if inst_ft is not None:
                        _associar_param_elemento(fdoc, inst_ft, u"Material da Moldura do Painel", p_mat_mold)
                        _associar_param_elemento(fdoc, inst_ft, u"Material do Painel", p_mat_miolo_uso)
                        _associar_param_elemento(fdoc, inst_ft, u"Moldura_Largura", p_mold_w)
                        _associar_param_elemento(fdoc, inst_ft, u"Folha_Largura", p_calc_fw)
                        _associar_param_elemento(fdoc, inst_ft, u"Folha_Altura", p_calc_fh)
                        _associar_param_elemento(fdoc, inst_ft, u"Folha_Espessura", p_fol_esp)
                        _associar_param_elemento(fdoc, inst_ft, u"Ângulo de Abertura 3D", p_ang3d_win)
                        _set_offset_z(inst_ft, p_z_uso, f_esp["fz0"])
                        fdoc.Regenerate()
                        _alinhar_instancia_xy(fdoc, v_plan, inst_ft, rp_fx, rp_eixo_jan_y)
                    continue

                inst_f = _inserir_instancia_aninhada(fdoc, XYZ(fxm, y_eixo_0 + fym, 0.0), sym_uso, v_plan=v_plan)
                if inst_f is not None:
                    _associar_tipo_instancia_aninhada(fdoc, inst_f, p_tipo_uso)
                    _associar_param_elemento(fdoc, inst_f, u"Material da Moldura do Painel", p_mat_mold)
                    _associar_param_elemento(fdoc, inst_f, u"Material do Painel", p_mat_miolo_uso)
                    _associar_param_elemento(fdoc, inst_f, u"Moldura_Largura", p_mold_w)
                    _associar_param_elemento(fdoc, inst_f, u"Folha_Largura", p_w_luz if eh_band else p_calc_fw)
                    _associar_param_elemento(fdoc, inst_f, u"Folha_Altura", p_band_h if eh_band else p_calc_fh)
                    _associar_param_elemento(fdoc, inst_f, u"Folha_Y0", p_fol_y0_sym)
                    _associar_param_elemento(fdoc, inst_f, u"Folha_Y1", p_fol_y1_sym)
                    _set_offset_z(inst_f, p_z_uso, f_esp["fz0"])
                    fdoc.Regenerate()
                    _alinhar_instancia_xy(fdoc, v_plan, inst_f, rp_fx, rp_via_uso)

        if sym_guarn is not None:
            inst_g = _inserir_instancia_aninhada(fdoc, XYZ(0.0, y_int_wall, 0.0), sym_guarn, v_plan=v_plan)
            if inst_g is not None:
                _associar_tipo_instancia_aninhada(fdoc, inst_g, p_tipo_gint)
                _associar_visibilidade(fdoc, inst_g, p_vis_gint)
                _associar_param_elemento(fdoc, inst_g, u"Material da Estrutura", p_mat_bat)
                _associar_param_elemento(fdoc, inst_g, u"Vao_Largura", p_g_vao_w)
                _associar_param_elemento(fdoc, inst_g, u"Vao_Altura", p_g_vao_h)
                _associar_param_elemento(fdoc, inst_g, u"Largura da Guarnição", p_gw)
                _associar_param_elemento(fdoc, inst_g, u"Espessura da Guarnição", p_ge)
                _set_offset_z(inst_g, p_z_guarn, z0_0 + 2.0 * CM)
                fdoc.Regenerate()
                if rp_int_wall is not None:
                    _alinhar_instancia_xy(fdoc, v_plan, inst_g, rp_cx, rp_int_wall)
                else:
                    _alinhar_instancia_xy(fdoc, v_plan, inst_g, rp_cx, None)
                    if ref_int_wall is not None and v_plan is not None:
                        try:
                            refs_fb = inst_g.GetReferences(FamilyInstanceReferenceType.CenterFrontBack)
                            if refs_fb and len(refs_fb) > 0:
                                fdoc.FamilyCreate.NewAlignment(v_plan, ref_int_wall, refs_fb[0])
                        except Exception:
                            pass

        if sym_ping is not None:
            inst_p = _inserir_instancia_aninhada(fdoc, XYZ(0.0, y_ext_wall, z0_0), sym_ping, v_plan=v_plan)
            if inst_p is not None:
                _associar_visibilidade(fdoc, inst_p, p_vis_ping)
                _associar_param_elemento(fdoc, inst_p, u"Material da Pingadeira", p_mat_ping)
                _associar_param_elemento(fdoc, inst_p, u"Janela_Largura", fp_w)
                _associar_param_elemento(fdoc, inst_p, u"Marco_Profundidade", p_m_prof)
                _associar_param_elemento(fdoc, inst_p, u"Pingadeira_Espessura", p_ping_e)
                _associar_param_elemento(fdoc, inst_p, u"Pingadeira_Projecao", p_ping_p)
                _associar_param_elemento(fdoc, inst_p, u"Pingadeira_Offset_Horizontal", p_ping_off)
                fdoc.Regenerate()
                if rp_ext_wall is not None:
                    _alinhar_instancia_xy(fdoc, v_plan, inst_p, rp_cx, rp_ext_wall)
                elif ref_ext_wall is not None and v_plan is not None:
                    _alinhar_instancia_xy(fdoc, v_plan, inst_p, rp_cx, None)
                    try:
                        refs_fb = inst_p.GetReferences(FamilyInstanceReferenceType.CenterFrontBack)
                        if refs_fb and len(refs_fb) > 0:
                            fdoc.FamilyCreate.NewAlignment(v_plan, ref_ext_wall, refs_fb[0])
                    except Exception:
                        pass
                else:
                    _alinhar_instancia_xy(fdoc, v_plan, inst_p, rp_cx, rp_eixo_jan_y)

        if sym_ferr is not None:
            folhas_por_idx = {}
            for f_item in plano_0["folhas_espec"]:
                folhas_por_idx[f_item["idx"]] = f_item
            rp_fe_y_por_via = {}
            for item_fe in plano_0["ferragem"]:
                px, py, pz = item_fe["pos_xyz"]
                f_idx_fe = item_fe.get("folha_idx")
                f_esp_fe, rp_fx_fe = rp_fx_por_idx.get(f_idx_fe, (folhas_por_idx.get(f_idx_fe), rp_cx))
                py_int = (y_eixo_0 + float(f_esp_fe["fy0"])) if f_esp_fe is not None else (y_eixo_0 + float(py))
                rp_fe_y = rp_eixo_jan_y
                if f_esp_fe is not None:
                    via_fe = int(f_esp_fe.get("via", 0))
                    if via_fe not in rp_fe_y_por_via:
                        rp_via_fe = rp_via.get(via_fe, rp_eixo_jan_y)
                        fym_fe = 0.5 * (f_esp_fe["fy0"] + f_esp_fe["fy1"])
                        rp_fe_y_por_via[via_fe] = _criar_rp_y(
                            fdoc, v_plan, rp_via_fe, y_eixo_0 + fym_fe - f_esp_0 * 0.5, p_meia_fol_esp, y_eixo_0 + fym_fe
                        )
                    rp_fe_y = rp_fe_y_por_via[via_fe]
                rp_fe_x = rp_fx_fe
                if item_fe.get("tipo") in ("concha_lat", "alavanca_lat") and f_esp_fe is not None:
                    f_xm = 0.5 * (f_esp_fe["fx0"] + f_esp_fe["fx1"])
                    lado_esq = (px < f_xm)
                    folha_desliza = (tipo_ab == "correr" and fator_l2_por_idx.get(f_idx_fe, 0) != 0)
                    if folha_desliza:
                        rp_fe_x = _criar_rp_x(fdoc, None, v_plan, rp_fx_fe, px, p_off_pux_lat, f_xm)
                    elif lado_esq and abs(f_esp_fe["fx0"] + met_0["w_luz_ft"] * 0.5) < 1e-3:
                        rp_fe_x = _criar_rp_x(fdoc, None, v_plan, rp_in_e_h, px, p_meia_mold, -met_0["w_luz_ft"] * 0.5)
                    elif (not lado_esq) and abs(f_esp_fe["fx1"] - met_0["w_luz_ft"] * 0.5) < 1e-3:
                        rp_fe_x = _criar_rp_x(fdoc, None, v_plan, rp_in_d_h, px, p_meia_mold, met_0["w_luz_ft"] * 0.5)
                    else:
                        rp_fe_x = _criar_rp_x(fdoc, None, v_plan, rp_fx_fe, px, p_off_pux_lat, f_xm)
                inst_fe = _inserir_instancia_aninhada(fdoc, XYZ(px, py_int, 0.0), sym_ferr, v_plan=v_plan)
                if inst_fe is not None:
                    _associar_tipo_instancia_aninhada(fdoc, inst_fe, p_tipo_pux)
                    _associar_visibilidade(fdoc, inst_fe, p_vis_pux_rot if ((eh_lote1_rot or eh_lote3_tilt) and p_vis_pux_rot is not None) else p_vis_pux)
                    _associar_param_elemento(fdoc, inst_fe, u"Material da Ferragem", p_mat_fer)
                    p_zf_uso = p_z_pux_inf if item_fe.get("tipo") in ("alavanca_inf", "embutido_inf") else p_z_pux_mid
                    _set_offset_z(inst_fe, p_zf_uso, pz)
                    fdoc.Regenerate()
                    _alinhar_instancia_xy(fdoc, v_plan, inst_fe, rp_fe_x, rp_fe_y)

        rp_in_b_h = _criar_rp_z(fdoc, v_elev, rp_zb_h, z0_0 + met_0["bw_ft"], p_m_esp, z0_0)
        rp_in_t_h = _criar_rp_z(
            fdoc, v_elev, rp_zt_h, z0_0 + met_0["h_bruto_ft"] - met_0["bw_ft"], p_m_esp, z0_0 + met_0["h_bruto_ft"]
        )
        if rp_in_e_h is not None:
            mapa_x_win.append((-met_0["w_luz_ft"] * 0.5, rp_in_e_h))
        if rp_in_d_h is not None:
            mapa_x_win.append((met_0["w_luz_ft"] * 0.5, rp_in_d_h))
        if rp_in_b_h is not None:
            mapa_z_win.append((z0_0 + met_0["bw_ft"], rp_in_b_h))
        if rp_in_t_h is not None:
            mapa_z_win.append((z0_0 + met_0["h_bruto_ft"] - met_0["bw_ft"], rp_in_t_h))

        def _add_mapa_unico(mapa_lst, val_u, rp_u):
            if rp_u is None:
                return
            for v_ex, _ in mapa_lst:
                if abs(float(v_ex) - float(val_u)) <= 1e-4:
                    return
            mapa_lst.append((float(val_u), rp_u))

        if bandeira_modo == "inferior":
            rp_zf0_h = _criar_rp_z(fdoc, v_elev, rp_cz, met_0["zf0"], p_z_base_folha, 0.0)
            _add_mapa_unico(mapa_z_win, met_0["zf0"], rp_zf0_h)
        elif bandeira_modo == "superior":
            p_z_fol_topo = _criar_param_comprimento(
                fdoc, u"Z_Topo_Folha", met_0["zf1"], "other", is_instance=False,
                formula_str=u"Z_Base_Folha + Calc_Folha_H",
            )
            rp_zf1_h = _criar_rp_z(fdoc, v_elev, rp_cz, met_0["zf1"], p_z_fol_topo, 0.0)
            _add_mapa_unico(mapa_z_win, met_0["zf1"], rp_zf1_h)

        for idx_rx, (f_esp_rx, rp_fx_rx) in rp_fx_por_idx.items():
            if f_esp_rx.get("eh_bandeira"):
                continue
            if tipo_ab == "correr" and fator_l2_por_idx.get(int(idx_rx), 0) != 0:
                continue
            _add_mapa_unico(mapa_x_win, 0.5 * (f_esp_rx["fx0"] + f_esp_rx["fx1"]), rp_fx_rx)

        for _, rp_hx_m, x_h_m in hinges_por_idx.values():
            _add_mapa_unico(mapa_x_win, x_h_m, rp_hx_m)

        if tipo_ab == "maxim_ar" and n_f > 1:
            lote_mx_proj = []
            formulas_mx_proj = []
            for f_esp_m in plano_0["folhas_espec"]:
                if f_esp_m.get("eh_bandeira"):
                    continue
                idx_m = int(f_esp_m["idx"])
                for lado_m, x_bm, f_bm in (
                    (u"E", f_esp_m["fx0"], u"{} * (Calc_Folha_W + Montante_Interm_W)".format(idx_m)),
                    (u"D", f_esp_m["fx1"], u"({} * (Calc_Folha_W + Montante_Interm_W)) + Calc_Folha_W".format(idx_m)),
                ):
                    if any(abs(float(v_ex) - float(x_bm)) <= 1e-4 for v_ex, _ in mapa_x_win):
                        continue
                    rp_bm, _ = _criar_rp_x_formula_diferida(
                        fdoc, v_elev, v_plan, rp_in_e_h, x_bm, u"PMX_{}_{}".format(lado_m, idx_m),
                        f_bm, -met_0["w_luz_ft"] * 0.5, formulas_mx_proj, is_instance=False, lote_cotas=lote_mx_proj,
                    )
                    _add_mapa_unico(mapa_x_win, x_bm, rp_bm)
            if lote_mx_proj:
                _finalizar_lote_cotas(fdoc, lote_mx_proj)
                _aplicar_formulas_diferidas(fm, formulas_mx_proj)
                fdoc.Regenerate()

        sub_seta_uso = sub_seta_win if sub_seta_win is not None else sub_panel
        _desenhar_projecao_elevacao_janela(
            fdoc, plano_0["simbologia"], sub_proj_elev, sub_panel=sub_seta_uso,
            p_vis_abert=p_vis_abert, p_vis_vao=p_vis_vao, v_elev=v_elev,
            mapa_x=mapa_x_win, mapa_z=mapa_z_win,
        )
        y_seta_ext = float(y_ext_wall) + 1.5 * CM
        _desenhar_simbologia_planta_janela(
            fdoc, v_plan, plano_0["simbologia"], sub_swing_dashed,
            p_vis_abert=p_vis_abert, sub_panel=sub_seta_uso, y_offset=y_eixo_0,
            y_seta_abs=y_seta_ext, pular_giro_estatico=usou_abert2d_param,
        )

        for w_t, h_t in tipos_unicos:
            t_nome = _nome_tipo_esquadria(w_t, h_t)
            ft_obj = mapa_tipos.get(t_nome)
            if ft_obj is not None:
                try:
                    fm.CurrentType = ft_obj
                except Exception:
                    pass
            _definir_dimensoes_tipo(
                fdoc, "janela", w_t, h_t, sill_m=sill_m, w_bruto_ft=w_t * FT, h_bruto_ft=h_t * FT
            )
            for p_m, m_obj in [
                (p_mat_bat, mat_painel),
                (p_mat_mold, mat_painel),
                (p_mat_fol, mat_folha_default),
                (p_mat_vid, mat_vidro),
                (p_mat_ping, mat_ping),
                (p_mat_fer, mat_cromado),
            ]:
                if p_m is not None and m_obj is not None:
                    try:
                        fm.Set(p_m, m_obj.Id)
                    except Exception:
                        pass
            for p_b, val_b in [
                (p_vis_gint, incluir_g_int),
                (p_vis_ping, tem_ping),
                (p_vis_pux, espec.get("puxador") != "nenhum"),
                (p_vis_abert, True),
                (p_vis_vao, False),
            ]:
                if p_b is not None:
                    try:
                        fm.Set(p_b, 1 if val_b else 0)
                    except Exception:
                        pass
            for fp_sel, sym_sel in [
                (p_tipo_folha, sym_folha),
                (p_tipo_gint, sym_guarn),
                (p_tipo_pux, sym_ferr),
            ]:
                if fp_sel is not None and sym_sel is not None:
                    try:
                        fm.Set(fp_sel, sym_sel.Id)
                    except Exception:
                        pass
        return mapa_tipos

    # Fallback direto na hospedeira (quando nao houver template generico .rft para subfamilias)
    multi = (len(tipos_unicos) > 1)
    janelas_flags = []
    for w_t, h_t in tipos_unicos:
        slug = _slug_tipo_esquadria(w_t, h_t)
        p_ativo_j = _criar_param_booleano(fdoc, u"Ativo_" + slug, "other", valor_padrao=False) if multi else None
        janelas_flags.append((w_t, h_t, _nome_tipo_esquadria(w_t, h_t), p_ativo_j))

    janelas_info = []
    for w_t, h_t, t_nome, p_ativo_j in janelas_flags:
        ft_obj = mapa_tipos.get(t_nome)
        if ft_obj is not None:
            try:
                fm.CurrentType = ft_obj
            except Exception:
                pass
        _definir_dimensoes_tipo(
            fdoc, "janela", w_t, h_t, sill_m=sill_m, w_bruto_ft=w_t * FT, h_bruto_ft=h_t * FT
        )
        fdoc.Regenerate()
        plano_d = _planejar_caixas_janela(
            w_t, h_t, sill_m=sill_m, modelo=modelo, perfil_cm=perfil_cm,
            prof_marco_cm=prof_uso_cm, rebaixo_cm=rebaixo_cm, moldura_cm=mold_cm,
            sobreposicao_cm=sobrep_cm, bandeira_alt_cm=band_alt_cm,
            guarnicao=incluir_g_int, guarn_larg_cm=guarn_larg_cm, guarn_esp_cm=guarn_esp_cm,
            tem_pingadeira=tem_ping, ping_proj_cm=ping_proj_cm, ping_esp_cm=ping_esp_cm, ping_off_lat_cm=ping_off_cm,
        )
        for cx in plano_d["batente"]:
            ex = _criar_extrusao_xz(fdoc, *cx[:6])
            _aplicar_mat_e_subcat(fdoc, ex, p_mat_bat, mat_painel, sub_frame, modo_planta="normal")
            _associar_visibilidade(fdoc, ex, p_ativo_j)
        for cx in plano_d["folha"]:
            ex = _criar_extrusao_xz(fdoc, *cx[:6])
            _aplicar_mat_e_subcat(fdoc, ex, p_mat_mold, mat_painel, sub_panel, modo_planta="normal")
            _associar_visibilidade(fdoc, ex, p_ativo_j)
        for cx in plano_d["vidro"]:
            ex = _criar_extrusao_xz(fdoc, *cx[:6])
            _aplicar_mat_e_subcat(fdoc, ex, p_mat_vid, mat_vidro, sub_glass, modo_planta="normal")
            _associar_visibilidade(fdoc, ex, p_ativo_j)
        for cx in plano_d.get("guarnicoes", []):
            ex = _criar_extrusao_xz(fdoc, *cx[:6])
            _aplicar_mat_e_subcat(fdoc, ex, p_mat_bat, mat_painel, sub_frame, modo_planta="ocultar_planta_alto")
            _associar_visibilidade(fdoc, ex, p_ativo_j)
        for cx in plano_d.get("pingadeira", []):
            ex = _criar_extrusao_xz(fdoc, *cx[:6])
            _aplicar_mat_e_subcat(fdoc, ex, p_mat_ping, mat_ping, sub_frame, modo_planta="projecao_alto")
            _associar_visibilidade(fdoc, ex, p_ativo_j)
        janelas_info.append({"w_t": w_t, "h_t": h_t, "t_nome": t_nome, "p_ativo": p_ativo_j})

    for idx_k, j_k in enumerate(janelas_info):
        ft_obj = mapa_tipos.get(j_k["t_nome"])
        if ft_obj is not None:
            try:
                fm.CurrentType = ft_obj
            except Exception:
                pass
        _definir_dimensoes_tipo(
            fdoc, "janela", j_k["w_t"], j_k["h_t"], sill_m=sill_m,
            w_bruto_ft=j_k["w_t"] * FT, h_bruto_ft=j_k["h_t"] * FT,
        )
        for p_m, m_obj in [
            (p_mat_bat, mat_painel),
            (p_mat_mold, mat_painel),
            (p_mat_fol, mat_folha_default),
            (p_mat_vid, mat_vidro),
            (p_mat_ping, mat_ping),
            (p_mat_fer, mat_cromado),
        ]:
            if p_m is not None and m_obj is not None:
                try:
                    fm.Set(p_m, m_obj.Id)
                except Exception:
                    pass
        if multi:
            for idx_j, j_j in enumerate(janelas_info):
                if j_j["p_ativo"] is not None:
                    try:
                        fm.Set(j_j["p_ativo"], 1 if idx_j == idx_k else 0)
                    except Exception:
                        pass
    return mapa_tipos


def _construir_familia_rfa_multitipo(
    app,
    rft_path,
    out_path,
    categoria,
    modelo,
    lista_tipos,
    op,
    rft_gen=None,
):
    """Constroi UMA unica familia .rfa contendo todas as dimensoes selecionadas como Tipos."""
    tipos_unicos = []
    vistos_slug = set()
    for w_t, h_t in (lista_tipos or []):
        sl = _slug_tipo_esquadria(w_t, h_t)
        if sl not in vistos_slug:
            vistos_slug.add(sl)
            tipos_unicos.append((float(w_t), float(h_t)))
    tipos_unicos.sort(key=lambda wh: (wh[0], wh[1]))
    if not tipos_unicos:
        return

    multi = (len(tipos_unicos) > 1)
    fdoc = app.NewFamilyDocument(rft_path)
    try:
        with Transaction(fdoc, u"AutoBIM - Gerar Esquadria") as t:
            _configurar_silenciador_avisos(t)
            t.Start()
            fm = fdoc.FamilyManager

            _limpar_geometria_nativa_rft(fdoc)

            rgb_painel = op.get("cor_rgb", (165, 118, 84))
            nome_mat_painel = op.get("nome_mat", u"AutoBIM - Madeira Nogueira")
            mat_painel = _obter_ou_criar_material(fdoc, nome_mat_painel, rgb_painel, transp=0, smooth=45)
            mat_vidro = _obter_ou_criar_material(fdoc, u"AutoBIM - Vidro Transparente", (185, 225, 242), transp=75, smooth=90)
            mat_cromado = _obter_ou_criar_material(fdoc, u"AutoBIM - Metal Cromado", (212, 216, 220), transp=0, smooth=90)

            p_mat_bat = _criar_param_material(fdoc, u"Material da Estrutura", mat_default=mat_painel)
            p_mat_fol = _criar_param_material(fdoc, u"Material do Painel", mat_default=mat_painel)
            p_mat_vid = _criar_param_material(fdoc, u"Material do Visor", mat_default=mat_vidro)
            p_mat_fer = _criar_param_material(fdoc, u"Material da Ferragem", mat_default=mat_cromado)

            sub_panel = _obter_subcategoria(fdoc, [u"panel", u"painel"])
            sub_frame = _obter_subcategoria(fdoc, [u"frame", u"mullion", u"estrutura", u"marco", u"montante"])
            sub_glass = _obter_subcategoria(fdoc, [u"glass", u"vidro"])
            sub_swing_dashed = _garantir_subcategoria_giro_tracejada(fdoc) if categoria == "porta" else None
            sub_proj_elev = _garantir_subcategoria_proj_abertura_tracejada(fdoc) if categoria == "porta" else None

            v_plan, _ = _encontrar_vistas_alinhamento(fdoc)
            prof_uso_cm = float(op["prof_batente_cm"])
            sill_m = op["sill_m"] if categoria == "janela" else None

            nomes_tipos = [_nome_tipo_esquadria(w_t, h_t) for w_t, h_t in tipos_unicos]

            if categoria == "porta":
                fmt_mac = op.get("formato_macaneta", "quadrada")
                planos_por_tipo = []
                for w_t, h_t in tipos_unicos:
                    t_nome = _nome_tipo_esquadria(w_t, h_t)
                    plano_d = _planejar_caixas_porta(
                        w_t,
                        h_t,
                        modelo=modelo,
                        folha_cm=op["folha_cm"],
                        batente_cm=op["batente_cm"],
                        prof_batente_cm=prof_uso_cm,
                        guarnicao=op.get("guarnicao", True),
                        guarn_larg_cm=op.get("guarn_larg_cm", 4.0),
                        guarn_esp_cm=op.get("guarn_esp_cm", 1.0),
                        formato_macaneta=fmt_mac,
                        alt_macaneta_m=op.get("alt_macaneta_m", 1.10),
                        visor_larg_cm=op.get("visor_larg_cm", 45.0),
                        visor_alt_cm=op.get("visor_alt_cm", 55.0),
                        visor_peit_cm=op.get("visor_peit_cm", 135.0),
                        visor_mold_cm=op.get("visor_mold_cm", 2.0),
                        frisos_qtd=op.get("frisos_qtd", 5),
                        friso_larg_cm=op.get("friso_larg_cm", 1.0),
                        recuo_pivo_cm=op.get("recuo_pivo_cm", 15.0),
                        puxador_comp_cm=op.get("puxador_comp_cm", 100.0),
                        grid_cols=op.get("grid_cols", 2),
                        grid_rows=op.get("grid_rows", 5),
                        balcao_mold_cm=op.get("balcao_mold_cm", 10.0),
                        balcao_trav_cm=op.get("balcao_trav_cm", 4.0),
                    )
                    planos_por_tipo.append({
                        "w_t": w_t,
                        "h_t": h_t,
                        "t_nome": t_nome,
                        "plano": plano_d,
                    })

                # Fase A: Abertura nominal fechada + formulas de vao bruto + parametros limpos
                plano_0 = planos_por_tipo[0]["plano"]
                met_0 = plano_0["metricas"]
                info_abert = _configurar_abertura_parede_porta(
                    fdoc, met_0["w_bruto_ft"], met_0["h_bruto_ft"], met_0["w_livre_ft"], met_0["h_livre_ft"]
                )
                fdoc.Regenerate()

                p_dim = _criar_parametros_dimensao_porta(fdoc, modelo, plano_0, op)
                _aplicar_formulas_vao_bruto_porta(fdoc, info_abert)
                fdoc.Regenerate()

                incluir_g = bool(op.get("guarnicao", True))
                incluir_g_int = incluir_g and (modelo != "correr")
                p_vis_gext = _criar_param_booleano(fdoc, u"Guarnição Exterior", "construction", valor_padrao=incluir_g)
                p_vis_gint = _criar_param_booleano(fdoc, u"Guarnição Interior", "construction", valor_padrao=incluir_g_int)
                p_vis_fech = _criar_param_booleano(fdoc, u"Conjunto de Fechadura", "construction", valor_padrao=True)
                p_vis_abert = _criar_param_booleano(fdoc, u"Exibir Abertura 2D", "graphics", valor_padrao=True)
                p_vis_proj = _criar_param_booleano(fdoc, u"Exibir Projeção de Abertura", "graphics", valor_padrao=True)

                mapa_tipos = _preparar_tipos_familia(fm, nomes_tipos)
                ft_0 = mapa_tipos.get(planos_por_tipo[0]["t_nome"])
                if ft_0 is not None:
                    try:
                        fm.CurrentType = ft_0
                    except Exception:
                        pass

                tem_gen = bool(rft_gen and os.path.exists(rft_gen))
                sub_dir = os.path.join(os.path.dirname(out_path), "_subfamilias")
                if tem_gen and not os.path.isdir(sub_dir):
                    os.makedirs(sub_dir)

                # Fase B: Esqueleto parametrico de ReferencePlanes na hospedeira (1 conjunto unico)
                v_plan, v_elev = _encontrar_vistas_alinhamento(fdoc)
                rp_cx, rp_cy, rp_cz = _obter_planos_origem(fdoc, v_plan, v_elev)
                fp_w = info_abert.get("fp_w")
                fp_h = info_abert.get("fp_h")
                ext_d = p_dim.get("extras", {})

                x_bruto_h = met_0["w_bruto_ft"] * 0.5
                x_livre_h = met_0["w_livre_ft"] * 0.5
                x_folha_h = met_0["folha_w_ft"] * 0.5
                h_livre_v = met_0["h_livre_ft"]
                h_bruto_v = met_0["h_bruto_ft"]
                z_l0 = plano_0["z_l0"]
                z_l1 = plano_0["z_l1"]
                zm_f = 0.5 * (z_l0 + z_l1)

                rp_nat_e, rp_nat_d, rp_nat_top = _encontrar_planos_nativos_porta(fdoc, x_bruto_h, h_bruto_v)
                rp_bruto_e = (
                    rp_nat_e
                    if rp_nat_e is not None
                    else _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -x_bruto_h, p_dim["meia_bruta"], 0.0)
                )
                rp_bruto_d = (
                    rp_nat_d
                    if rp_nat_d is not None
                    else _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, x_bruto_h, p_dim["meia_bruta"], 0.0)
                )
                rp_livre_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_bruto_e, -x_livre_h, p_dim["bw"], -x_bruto_h)
                rp_livre_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_bruto_d, x_livre_h, p_dim["bw"], x_bruto_h)
                rp_folha_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -x_folha_h, p_dim["meia_fw"], 0.0)
                rp_folha_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, x_folha_h, p_dim["meia_fw"], 0.0)

                if rp_nat_top is not None:
                    rp_z_bruto = rp_nat_top
                    rp_z_livre = _criar_rp_z(fdoc, v_elev, rp_z_bruto, h_livre_v, p_dim["bw"], h_bruto_v)
                else:
                    rp_z_livre = _criar_rp_z(fdoc, v_elev, rp_cz, h_livre_v, fp_h, 0.0)
                    rp_z_bruto = _criar_rp_z(fdoc, v_elev, rp_z_livre, h_bruto_v, p_dim["bw"], h_livre_v)
                rp_fz0 = _criar_rp_z(fdoc, v_elev, rp_cz, z_l0, p_dim["finf"], 0.0)
                rp_fz1 = _criar_rp_z(fdoc, v_elev, rp_cz, z_l1, p_dim["fz_topo"], 0.0)
                rp_fzm = _criar_rp_z(fdoc, v_elev, rp_cz, zm_f, p_dim["fz_meio"], 0.0)

                mapa_x_host = [
                    (0.0, rp_cx),
                    (-x_bruto_h, rp_bruto_e),
                    (x_bruto_h, rp_bruto_d),
                    (-x_livre_h, rp_livre_e),
                    (x_livre_h, rp_livre_d),
                    (-x_folha_h, rp_folha_e),
                    (x_folha_h, rp_folha_d),
                ]
                mapa_z_host = [
                    (0.0, rp_cz),
                    (h_livre_v, rp_z_livre),
                    (h_bruto_v, rp_z_bruto),
                    (z_l0, rp_fz0),
                    (z_l1, rp_fz1),
                    (zm_f, rp_fzm),
                ]

                rp_forra_int = _criar_rp_y(fdoc, v_plan, rp_cy, plano_0["by1"], p_dim["mpos"], 0.0)
                rp_forra_ext = _criar_rp_y(fdoc, v_plan, rp_cy, plano_0["by0"], p_dim["mpos"], 0.0)
                mapa_y_host = [
                    (0.0, rp_cy),
                    (plano_0["by0"], rp_forra_ext),
                    (plano_0["by1"], rp_forra_int),
                ]
                rp_fech_x = rp_folha_d
                rp_fech_y = rp_cy
                rp_fech_y_esq = None
                rp_pivo_x = rp_cx

                if modelo in ("lisa", "frisada", "visor", "balcao_giro_2f"):
                    x_reb_e = -x_livre_h - met_0["reb_x"]
                    x_reb_d = x_livre_h + met_0["reb_x"]
                    z_reb = h_livre_v + met_0["reb_x"]
                    rp_reb_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_e, x_reb_e, p_dim["reb"], -x_livre_h)
                    rp_reb_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_d, x_reb_d, p_dim["reb"], x_livre_h)
                    rp_z_reb = _criar_rp_z(fdoc, v_elev, rp_z_livre, z_reb, p_dim["reb"], h_livre_v)
                    rp_y_reb = _criar_rp_y(
                        fdoc, v_plan, rp_forra_int, plano_0["y_reb"], ext_d["reb_prof_y"], plano_0["by1"]
                    )
                    mapa_x_host.extend([(x_reb_e, rp_reb_e), (x_reb_d, rp_reb_d)])
                    mapa_y_host.append((plano_0["y_reb"], rp_y_reb))
                    mapa_z_host.append((z_reb, rp_z_reb))
                    if modelo == "balcao_giro_2f":
                        rp_fech_x = rp_cx
                    rp_fech_y = _criar_rp_y(
                        fdoc, v_plan, rp_forra_int, plano_0["ym_folha"], ext_d["fech_dist_int"], plano_0["by1"]
                    )
                elif modelo == "pivotante":
                    xp_h = -x_folha_h + met_0["recuo_pivo_ft"]
                    bat_esp = 1.0 * CM
                    rp_pivo_x = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_e, xp_h, ext_d["pivo"], -x_folha_h)
                    rp_bat_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_e, -x_livre_h + bat_esp, ext_d["bat_esp"], -x_livre_h)
                    rp_bat_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_d, x_livre_h - bat_esp, ext_d["bat_esp"], x_livre_h)
                    rp_bat_pe = _criar_rp_x(fdoc, v_elev, v_plan, rp_pivo_x, xp_h - 0.2 * CM, ext_d["folga_bat_x"], xp_h)
                    rp_bat_pd = _criar_rp_x(fdoc, v_elev, v_plan, rp_pivo_x, xp_h + 0.2 * CM, ext_d["folga_bat_x"], xp_h)
                    rp_bat_z0 = _criar_rp_z(fdoc, v_elev, rp_cz, h_livre_v - bat_esp, ext_d["bat_topo_z0"], 0.0)
                    mapa_x_host.extend([
                        (xp_h, rp_pivo_x),
                        (-x_livre_h + bat_esp, rp_bat_e),
                        (x_livre_h - bat_esp, rp_bat_d),
                        (xp_h - 0.2 * CM, rp_bat_pe),
                        (xp_h + 0.2 * CM, rp_bat_pd),
                    ])
                    mapa_z_host.append((h_livre_v - bat_esp, rp_bat_z0))
                    rp_fech_x = rp_folha_d
                    rp_fech_y = rp_cy
                elif modelo == "correr":
                    rp_fech_x = rp_folha_e
                    rp_fech_y = _criar_rp_y(
                        fdoc, v_plan, rp_forra_int, plano_0["ym_folha"], ext_d["fech_y_off"], plano_0["by1"]
                    )
                    x_t0 = -x_folha_h - met_0["bw_ft"]
                    x_t1 = x_t0 + 2.0 * met_0["folha_w_ft"]
                    rp_tr_l = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_e, x_t0, p_dim["bw"], -x_folha_h)
                    rp_tr_r = _criar_rp_x(fdoc, v_elev, v_plan, rp_tr_l, x_t1, ext_d["trilho_comp"], x_t0)
                    rp_lat_lip = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_e, -x_folha_h + 1.5 * CM, ext_d["bando_esp"], -x_folha_h)
                    rp_b_lin = _criar_rp_x(fdoc, v_elev, v_plan, rp_tr_l, x_t0 + 1.5 * CM, ext_d["bando_esp"], x_t0)
                    rp_b_rin = _criar_rp_x(fdoc, v_elev, v_plan, rp_tr_r, x_t1 - 1.5 * CM, ext_d["bando_esp"], x_t1)
                    rp_rl0 = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_e, -x_folha_h + 8.0 * CM, ext_d["rold_x_in"], -x_folha_h)
                    rp_rl1 = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_e, -x_folha_h + 12.0 * CM, ext_d["rold_x_out"], -x_folha_h)
                    rp_rr0 = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_d, x_folha_h - 12.0 * CM, ext_d["rold_x_out"], x_folha_h)
                    rp_rr1 = _criar_rp_x(fdoc, v_elev, v_plan, rp_folha_d, x_folha_h - 8.0 * CM, ext_d["rold_x_in"], x_folha_h)
                    y_bz_in_v = plano_0["by1"] + 2.0 * CM + met_0["ft_ft"] + 1.5 * CM
                    y_bz_out_v = y_bz_in_v + 1.5 * CM
                    rp_bando_yin = _criar_rp_y(fdoc, v_plan, rp_cy, y_bz_in_v, ext_d["bando_y_in"], 0.0)
                    rp_bando_yout = _criar_rp_y(fdoc, v_plan, rp_cy, y_bz_out_v, ext_d["bando_y_out"], 0.0)
                    z_tr0 = z_l1 + 1.5 * CM
                    z_tr1 = z_tr0 + 3.5 * CM
                    z_bz1 = z_tr1 + 2.5 * CM
                    z_bz0 = max(z_l1 - 1.5 * CM, z_bz1 - 8.0 * CM)
                    z_bz_i = z_bz1 - 1.5 * CM
                    rp_trz0 = _criar_rp_z(fdoc, v_elev, rp_cz, z_tr0, ext_d["trilho_z0"], 0.0)
                    rp_trz1 = _criar_rp_z(fdoc, v_elev, rp_cz, z_tr1, ext_d["trilho_z1"], 0.0)
                    rp_bz0 = _criar_rp_z(fdoc, v_elev, rp_cz, z_bz0, ext_d["bando_z0"], 0.0)
                    rp_bz1 = _criar_rp_z(fdoc, v_elev, rp_cz, z_bz1, ext_d["bando_z1"], 0.0)
                    rp_bzi = _criar_rp_z(fdoc, v_elev, rp_cz, z_bz_i, ext_d["bando_z_int"], 0.0)
                    mapa_x_host.extend([
                        (x_t0, rp_tr_l),
                        (x_t1, rp_tr_r),
                        (-x_folha_h + 1.5 * CM, rp_lat_lip),
                        (x_t0 + 1.5 * CM, rp_b_lin),
                        (x_t1 - 1.5 * CM, rp_b_rin),
                        (-x_folha_h + 8.0 * CM, rp_rl0),
                        (-x_folha_h + 12.0 * CM, rp_rl1),
                        (x_folha_h - 12.0 * CM, rp_rr0),
                        (x_folha_h - 8.0 * CM, rp_rr1),
                    ])
                    mapa_y_host.extend([
                        (y_bz_in_v, rp_bando_yin),
                        (y_bz_out_v, rp_bando_yout),
                    ])
                    mapa_z_host.extend([
                        (z_tr0, rp_trz0),
                        (z_tr1, rp_trz1),
                        (z_bz0, rp_bz0),
                        (z_bz1, rp_bz1),
                        (z_bz_i, rp_bzi),
                    ])
                elif modelo in ("correr_2f", "balcao_correr_2f"):
                    reb_2f_v = plano_0.get("reb_2f_x", min(0.8 * CM, met_0["bw_ft"] * 0.35))
                    xL_rec_h = -x_livre_h - reb_2f_v
                    xR_rec_h = x_livre_h + reb_2f_v
                    rp_reb2f_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_e, xL_rec_h, ext_d["reb_2f"], -x_livre_h)
                    rp_reb2f_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_livre_d, xR_rec_h, ext_d["reb_2f"], x_livre_h)
                    mapa_x_host.extend([(xL_rec_h, rp_reb2f_e), (xR_rec_h, rp_reb2f_d)])
                    rp_sol_z1 = _criar_rp_z(fdoc, v_elev, rp_cz, 0.5 * CM, ext_d["sol_h_2f"], 0.0)
                    mapa_z_host.append((0.5 * CM, rp_sol_z1))
                    rp_fech_x = rp_livre_d
                    rp_fech_y = _criar_rp_y(fdoc, v_plan, rp_cy, 2.2 * CM, ext_d["eixo_f_2f"], 0.0)
                    rp_fech_y_esq = _criar_rp_y(fdoc, v_plan, rp_cy, -2.2 * CM, ext_d["eixo_f_2f"], 0.0)
                elif modelo in ("camarao_2f", "camarao_4f"):
                    w_nm_cam = fp_w.Definition.Name if fp_w is not None else u"Largura"
                    w_livre_v = met_0["w_livre_ft"]
                    rp_fech_x = _criar_rp_x(
                        fdoc, v_elev, v_plan, rp_livre_e, plano_0["ferragem_pos"][0], ext_d["fech_cam_off"], -x_livre_h
                    )
                    mapa_x_host.append((plano_0["ferragem_pos"][0], rp_fech_x))

                    p_cam_qw = _criar_param_comprimento(
                        fdoc, u"Cam_Elev_Quarto_W", w_livre_v * 0.25, "other", formula_str=u"{} / 4".format(w_nm_cam)
                    )
                    rp_cam_qw_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -0.25 * w_livre_v, p_cam_qw, 0.0)
                    rp_cam_qw_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, 0.25 * w_livre_v, p_cam_qw, 0.0)
                    mapa_x_host.extend([(-0.25 * w_livre_v, rp_cam_qw_e), (0.25 * w_livre_v, rp_cam_qw_d)])

                    p_seta_meio = _criar_param_comprimento(fdoc, u"Cam_Elev_Seta_Meio", 2.5 * CM, "other")
                    p_seta_asa = _criar_param_comprimento(fdoc, u"Cam_Elev_Seta_Asa", 1.3 * CM, "other")
                    p_seta_dz = _criar_param_comprimento(fdoc, u"Cam_Elev_Seta_DZ", 0.8 * CM, "other")
                    rp_sz_dn = _criar_rp_z(fdoc, v_elev, rp_fzm, zm_f - 0.8 * CM, p_seta_dz, zm_f)
                    rp_sz_up = _criar_rp_z(fdoc, v_elev, rp_fzm, zm_f + 0.8 * CM, p_seta_dz, zm_f)
                    mapa_z_host.extend([(zm_f - 0.8 * CM, rp_sz_dn), (zm_f + 0.8 * CM, rp_sz_up)])

                    if modelo == "camarao_2f":
                        centros_setas_c = [(-0.25 * w_livre_v, rp_cam_qw_e, -1.0), (0.25 * w_livre_v, rp_cam_qw_d, -1.0)]
                    else:
                        p_cam_ow = _criar_param_comprimento(
                            fdoc, u"Cam_Elev_Oitavo_W", w_livre_v * 0.125, "other", formula_str=u"{} / 8".format(w_nm_cam)
                        )
                        p_cam_tow = _criar_param_comprimento(
                            fdoc, u"Cam_Elev_TresOit_W", w_livre_v * 0.375, "other", formula_str=u"{} * 3 / 8".format(w_nm_cam)
                        )
                        rp_cam_o_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -0.125 * w_livre_v, p_cam_ow, 0.0)
                        rp_cam_o_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, 0.125 * w_livre_v, p_cam_ow, 0.0)
                        rp_cam_to_e = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, -0.375 * w_livre_v, p_cam_tow, 0.0)
                        rp_cam_to_d = _criar_rp_x(fdoc, v_elev, v_plan, rp_cx, 0.375 * w_livre_v, p_cam_tow, 0.0)
                        centros_setas_c = [
                            (-0.375 * w_livre_v, rp_cam_to_e, -1.0),
                            (-0.125 * w_livre_v, rp_cam_o_e, -1.0),
                            (0.125 * w_livre_v, rp_cam_o_d, 1.0),
                            (0.375 * w_livre_v, rp_cam_to_d, 1.0),
                        ]

                    for xc_s, rp_xc_s, sinal_s in centros_setas_c:
                        rp_sl = _criar_rp_x(fdoc, v_elev, v_plan, rp_xc_s, xc_s - 2.5 * CM, p_seta_meio, xc_s)
                        rp_sr = _criar_rp_x(fdoc, v_elev, v_plan, rp_xc_s, xc_s + 2.5 * CM, p_seta_meio, xc_s)
                        rp_sa = _criar_rp_x(fdoc, v_elev, v_plan, rp_xc_s, xc_s + sinal_s * 1.3 * CM, p_seta_asa, xc_s)
                        mapa_x_host.extend([
                            (xc_s - 2.5 * CM, rp_sl),
                            (xc_s + 2.5 * CM, rp_sr),
                            (xc_s + sinal_s * 1.3 * CM, rp_sa),
                        ])
                    rp_fech_y = rp_cy

                fdoc.Regenerate()

                # 1. Marco parametrico unico (montantes monoliticos em XY + travessa em XZ)
                def _resolver_y_marco(y_mode_str):
                    if y_mode_str == "forra_base":
                        return (plano_0["by0"], met_0["bd_ft"] * 0.5 - met_0["ft_ft"] - met_0["folga_inst"], p_dim["mneg"], p_dim["yreb"])
                    if y_mode_str == "forra_reb":
                        return (met_0["bd_ft"] * 0.5 - met_0["ft_ft"] - met_0["folga_inst"], plano_0["by1"], p_dim["yreb"], p_dim["mpos"])
                    return (plano_0["by0"], plano_0["by1"], p_dim["mneg"], p_dim["mpos"])

                exs_marco_vert = []
                exs_marco_topo = []
                exs_trilho_xy = []
                pares_modo_planta = []
                for m_xy in plano_0.get("batente_montantes_xy", []):
                    ex_v = _criar_extrusao_poligono_xy(fdoc, m_xy["pts_xy"], m_xy["z0"], m_xy["z1"])
                    _aplicar_mat_e_subcat(fdoc, ex_v, p_mat_bat, mat_painel, sub_frame, modo_planta="normal")
                    if ex_v is not None:
                        pares_modo_planta.append((ex_v, "apenas_corte"))
                        exs_marco_vert.append(ex_v)

                for parte_m in plano_0.get("batente_partes_param", []):
                    if parte_m["peca"] == "vert":
                        continue
                    ym_a, ym_b, py_a, py_b = _resolver_y_marco(parte_m["y_mode"])
                    ex_m = _criar_extrusao_xz(
                        fdoc, parte_m["x0"], parte_m["x1"], ym_a, ym_b, parte_m["z0"], parte_m["z1"], ancorar_y_zero=True
                    )
                    _aplicar_mat_e_subcat(fdoc, ex_m, p_mat_bat, mat_painel, sub_frame, modo_planta="normal")
                    _associar_extrusao_y(fdoc, ex_m, py_a, py_b)
                    if ex_m is not None:
                        pares_modo_planta.append((ex_m, "ocultar_total"))
                        exs_marco_topo.append(ex_m)

                # 1B. Batedores da Pivotante (1 conjunto parametrico unico)
                grupos_bat_join = {}
                exs_batedores = []
                for item_b in plano_0.get("batedores_pivotante", []):
                    bx0, bx1, by0_b, by1_b, bz0, bz1 = item_b["box"]
                    ex_b = _criar_extrusao_xz(fdoc, bx0, bx1, by0_b, by1_b, bz0, bz1, ancorar_y_zero=True)
                    modo_b = "apenas_corte" if item_b["peca"] == "vert" else "ocultar_total"
                    _aplicar_mat_e_subcat(fdoc, ex_b, p_mat_bat, mat_painel, sub_frame, modo_planta="normal")
                    if item_b["grupo_join"] == "esq":
                        _associar_extrusao_y(fdoc, ex_b, ext_d["bat_y_int0"], ext_d["bat_y_int1"])
                    else:
                        _associar_extrusao_y(fdoc, ex_b, ext_d["bat_y_ext0"], ext_d["bat_y_ext1"])
                    if ex_b is not None:
                        pares_modo_planta.append((ex_b, modo_b))
                        exs_batedores.append(ex_b)
                        grupos_bat_join.setdefault(item_b["grupo_join"], []).append(ex_b)

                # 1C. Sistema de trilhos / roldanas / bando / peca lateral correr (1 conjunto parametrico unico)
                grupos_tr_join = {}
                exs_trilho = []
                for idx_tr, item_tr in enumerate(plano_0.get("trilho_sistema", [])):
                    eh_metal_tr = (item_tr.get("mat") == "metal")
                    if item_tr.get("pts_xy"):
                        ex_tr = _criar_extrusao_poligono_xy(fdoc, item_tr["pts_xy"], item_tr["z0"], item_tr["z1"])
                        _aplicar_mat_e_subcat(fdoc, ex_tr, p_mat_bat, mat_painel, sub_frame, modo_planta="normal")
                        if ex_tr is not None:
                            pares_modo_planta.append((ex_tr, "apenas_corte"))
                            exs_trilho_xy.append(ex_tr)
                            grupos_tr_join.setdefault(item_tr.get("grupo_join", "bando"), []).append(ex_tr)
                        continue
                    tx0, tx1, ty0, ty1, tz0, tz1 = item_tr["box"]
                    ex_tr = _criar_extrusao_xz(fdoc, tx0, tx1, ty0, ty1, tz0, tz1, ancorar_y_zero=True)
                    _aplicar_mat_e_subcat(
                        fdoc,
                        ex_tr,
                        p_mat_fer if eh_metal_tr else p_mat_bat,
                        mat_cromado if eh_metal_tr else mat_painel,
                        sub_frame,
                        modo_planta="normal",
                    )
                    if modelo == "correr":
                        grp_tr = item_tr.get("grupo_join", "")
                        if grp_tr == "trilho":
                            _associar_extrusao_y(fdoc, ex_tr, p_dim["mpos"], ext_d["trilho_y1"])
                        elif grp_tr == "roldana":
                            _associar_extrusao_y(fdoc, ex_tr, p_dim["fy0"], p_dim["fy1"])
                        elif idx_tr == 3:
                            _associar_extrusao_y(fdoc, ex_tr, p_dim["mpos"], ext_d["bando_y_out"])
                        elif idx_tr == 4:
                            _associar_extrusao_y(fdoc, ex_tr, ext_d["bando_y_in"], ext_d["bando_y_out"])
                        else:
                            _associar_extrusao_y(fdoc, ex_tr, p_dim["mpos"], ext_d["bando_y_in"])
                    elif modelo in ("correr_2f", "balcao_correr_2f"):
                        _associar_extrusao_y(fdoc, ex_tr, ext_d["tr_y_neg"], ext_d["tr_y_pos"])
                    if ex_tr is not None:
                        pares_modo_planta.append((ex_tr, "ocultar_total"))
                        exs_trilho.append(ex_tr)
                        if not eh_metal_tr:
                            grupos_tr_join.setdefault(item_tr.get("grupo_join", "bando"), []).append(ex_tr)

                fdoc.Regenerate()
                for ex_xy in exs_marco_vert + exs_trilho_xy:
                    _travar_extrusao_xyz(fdoc, v_plan, v_elev, ex_xy, mapa_x_host, mapa_y_host, mapa_z_host)
                for ex_i in exs_marco_topo + exs_batedores + exs_trilho:
                    _travar_extrusao_xz(fdoc, v_plan, v_elev, ex_i, mapa_x_host, mapa_z_host)
                _unir_geometrias_lista(fdoc, exs_marco_topo)
                for exs_j in grupos_bat_join.values():
                    _unir_geometrias_lista(fdoc, exs_j)
                for exs_tj in grupos_tr_join.values():
                    _unir_geometrias_lista(fdoc, exs_tj)
                fdoc.Regenerate()
                for ex_i, modo_i in pares_modo_planta:
                    _aplicar_modo_planta(ex_i, modo_i)

                # 2. Projecao ABNT em Elevacao/Corte (criada UMA vez + alinhada aos ReferencePlanes)
                sp_xz = _obter_sketch_plane_elevacao_frontal(fdoc)
                if sp_xz is not None:
                    linhas_elev = plano_0["simbologia_2d"].get("linhas_elevacao") or []
                    linhas_elev_sol = plano_0["simbologia_2d"].get("linhas_elevacao_solidas") or []
                    evs_proj = []
                    for lista_e, sub_e in ((linhas_elev, sub_proj_elev), (linhas_elev_sol, sub_panel)):
                        for (xa, za), (xb, zb) in lista_e:
                            pa_e = XYZ(float(xa), 0.0, float(za))
                            pb_e = XYZ(float(xb), 0.0, float(zb))
                            if pa_e.DistanceTo(pb_e) > 1e-4:
                                try:
                                    el_v = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa_e, pb_e), sp_xz)
                                    if el_v is not None:
                                        _aplicar_subcat_curva(el_v, sub_e)
                                        _definir_visibilidade_apenas_elevacao_xz(el_v)
                                        _associar_visibilidade(fdoc, el_v, p_vis_proj)
                                        evs_proj.append(el_v)
                                except Exception:
                                    pass
                    if evs_proj:
                        fdoc.Regenerate()
                        for el_v in evs_proj:
                            _alinhar_pontos_curva(fdoc, v_elev, el_v, mapa_x_host, mapa_z_host, modo="xz")

                # 3. Construcao e carregamento das SUBFAMILIAS UNICAS (sem sufixo de dimensao)
                syms_ferr_q = []
                syms_ferr_r = []
                syms_ferr = []
                sym_fech_padrao = None
                sym_painel = None
                sym_guarn = None
                sym_abert = None

                if tem_gen:
                    if modelo == "pivotante":
                        tipos_ferr_cfg = PUXADOR_TIPOS
                        pux_cm_i = int(round(plano_0.get("pux_comp_ft", 100.0 * CM) / CM))
                        path_ferr_q = os.path.join(sub_dir, u"AutoBIM_Sub_Puxador_Quadrado_{}cm.rfa".format(pux_cm_i))
                        path_ferr_r = os.path.join(sub_dir, u"AutoBIM_Sub_Puxador_Redondo_{}cm.rfa".format(pux_cm_i))
                    elif modelo in ("camarao_2f", "camarao_4f"):
                        tipos_ferr_cfg = CONCHA_TIPOS
                        path_ferr_q = os.path.join(sub_dir, u"AutoBIM_Sub_Concha_Camarao_Quadrada.rfa")
                        path_ferr_r = os.path.join(sub_dir, u"AutoBIM_Sub_Concha_Camarao_Redonda.rfa")
                    elif modelo in ("correr", "correr_2f", "balcao_correr_2f"):
                        tipos_ferr_cfg = CONCHA_TIPOS
                        path_ferr_q = os.path.join(sub_dir, u"AutoBIM_Sub_Concha_Quadrada.rfa")
                        path_ferr_r = os.path.join(sub_dir, u"AutoBIM_Sub_Concha_Redonda.rfa")
                    else:
                        tipos_ferr_cfg = FECHADURA_TIPOS
                        path_ferr_q = os.path.join(sub_dir, u"AutoBIM_Sub_Fechadura_Quadrada.rfa")
                        path_ferr_r = os.path.join(sub_dir, u"AutoBIM_Sub_Fechadura_Redonda.rfa")

                    _construir_subfamilia_fechadura_formato(
                        app, rft_gen, path_ferr_q, met_0["ft_ft"], "quadrada", tipos_ferr_cfg[0][1],
                        modelo=modelo, pux_comp_ft=plano_0.get("pux_comp_ft", 100.0 * CM),
                    )
                    _construir_subfamilia_fechadura_formato(
                        app, rft_gen, path_ferr_r, met_0["ft_ft"], "redonda", tipos_ferr_cfg[1][1],
                        modelo=modelo, pux_comp_ft=plano_0.get("pux_comp_ft", 100.0 * CM),
                    )
                    syms_ferr_q = _carregar_e_obter_simbolos(fdoc, path_ferr_q)
                    syms_ferr_r = _carregar_e_obter_simbolos(fdoc, path_ferr_r)
                    syms_ferr = list(syms_ferr_q) + list(syms_ferr_r)
                    if syms_ferr:
                        sym_fech_padrao = syms_ferr_r[0] if (fmt_mac == "redonda" and syms_ferr_r) else syms_ferr_q[0]

                    path_painel = os.path.join(sub_dir, u"AutoBIM_Sub_Painel_{}.rfa".format(modelo))
                    path_guarn = os.path.join(sub_dir, u"AutoBIM_Sub_Guarnicao.rfa")
                    path_abert = os.path.join(sub_dir, u"AutoBIM_Sub_AberturaPlanta_{}.rfa".format(modelo))

                    _construir_subfamilia_painel(
                        app, rft_gen, path_painel, modelo, plano_0, op, nome_mat_painel, rgb_painel, nome_tipo=u"Painel Padrão"
                    )
                    gw_i = int(round(float(op.get("guarn_larg_cm", 4.0))))
                    ge_i = int(round(float(op.get("guarn_esp_cm", 1.0))))
                    nome_tipo_guarn = u"{}x{} cm".format(gw_i, ge_i)
                    _construir_subfamilia_guarnicao(
                        app, rft_gen, path_guarn, met_0["gw_ft"], met_0["ge_ft"],
                        met_0["guarn_int_w_ft"], met_0["guarn_int_h_ft"], plano_0["by1"],
                        nome_mat_painel, rgb_painel, nome_tipo=nome_tipo_guarn,
                    )
                    _construir_subfamilia_abertura_planta(
                        app, rft_gen, path_abert, modelo, plano_0, sub_dir=sub_dir, nome_tipo=u"Abertura Planta"
                    )

                    sp_list = _carregar_e_obter_simbolos(fdoc, path_painel)
                    gu_list = _carregar_e_obter_simbolos(fdoc, path_guarn)
                    ab_list = _carregar_e_obter_simbolos(fdoc, path_abert)
                    if sp_list:
                        sym_painel = sp_list[0]
                    if gu_list:
                        sym_guarn = gu_list[0]
                    if ab_list:
                        sym_abert = ab_list[0]

                usou_aninhadas = False
                p_tipo_folha = None
                p_tipo_fech = None
                p_tipo_gint = None
                p_tipo_gext = None

                if (
                    tem_gen
                    and syms_ferr
                    and sym_fech_padrao is not None
                    and sym_painel is not None
                    and sym_abert is not None
                ):
                    usou_aninhadas = True
                    fdoc.Regenerate()

                    try:
                        cat_gm = fdoc.Settings.Categories.get_Item(BuiltInCategory.OST_GenericModel)
                    except Exception:
                        cat_gm = None
                    p_tipo_folha = _criar_param_tipo_familia(fdoc, u"Tipo de Folha", cat_gm, is_instance=False)
                    p_tipo_fech = _criar_param_tipo_familia(fdoc, u"Tipo de Conjunto da Fechadura", cat_gm, is_instance=False)
                    p_tipo_gint = _criar_param_tipo_familia(fdoc, u"Tipo de Guarnição Interior", cat_gm, is_instance=False)
                    p_tipo_gext = _criar_param_tipo_familia(fdoc, u"Tipo de Guarnição Exterior", cat_gm, is_instance=False)

                    # Inicializa seletores <Tipo de familia> em TODOS os tipos antes de associar instancias
                    for info_k in planos_por_tipo:
                        ft_obj = mapa_tipos.get(info_k["t_nome"])
                        if ft_obj is not None:
                            try:
                                fm.CurrentType = ft_obj
                            except Exception:
                                pass
                        for fp_sel, sym_sel in [
                            (p_tipo_folha, sym_painel),
                            (p_tipo_fech, sym_fech_padrao),
                            (p_tipo_gint, sym_guarn),
                            (p_tipo_gext, sym_guarn),
                        ]:
                            if fp_sel is not None and sym_sel is not None:
                                try:
                                    fm.Set(fp_sel, sym_sel.Id)
                                except Exception:
                                    pass

                    if ft_0 is not None:
                        try:
                            fm.CurrentType = ft_0
                        except Exception:
                            pass

                    # 3A. Instancia Painel 3D unica 100% parametrica (rotacao 3D interna na subfamilia)
                    eh_modelo_rot3d = modelo in ("lisa", "frisada", "visor", "pivotante", "balcao_giro_2f", "camarao_2f", "camarao_4f")
                    if modelo in ("lisa", "frisada", "visor"):
                        pt_p0 = XYZ(-x_folha_h, plano_0["ym_folha"], 0.0)
                        rp_px0, rp_py0 = rp_folha_e, rp_fech_y
                    elif modelo == "pivotante":
                        pt_p0 = XYZ(-x_folha_h + met_0["recuo_pivo_ft"], 0.0, 0.0)
                        rp_px0, rp_py0 = rp_pivo_x, rp_cy
                    elif modelo == "balcao_giro_2f":
                        pt_p0 = XYZ(0.0, plano_0["ym_folha"], 0.0)
                        rp_px0, rp_py0 = rp_cx, rp_fech_y
                    else:
                        pt_p0 = XYZ.Zero
                        rp_px0, rp_py0 = rp_cx, rp_cy

                    inst_painel = _inserir_instancia_aninhada(fdoc, pt_p0, sym_painel, v_plan=v_plan)
                    if inst_painel is not None:
                        _associar_tipo_instancia_aninhada(fdoc, inst_painel, p_tipo_folha)
                        _associar_param_elemento(fdoc, inst_painel, u"Material do Painel", p_mat_fol)
                        _associar_param_elemento(fdoc, inst_painel, u"Material do Visor", p_mat_vid)
                        _associar_param_elemento(fdoc, inst_painel, u"Folha_Largura", p_dim["fw"])
                        _associar_param_elemento(fdoc, inst_painel, u"Folha_Altura", p_dim["fh"])
                        _associar_param_elemento(fdoc, inst_painel, u"Folga Inferior", p_dim["finf"])
                        _associar_param_elemento(fdoc, inst_painel, u"Espessura da Folha", p_dim["ft"])
                        if eh_modelo_rot3d and ext_d.get("ang_3d") is not None:
                            _associar_param_elemento(fdoc, inst_painel, u"Ângulo de Abertura 3D", ext_d.get("ang_3d"))
                        else:
                            _associar_param_elemento(fdoc, inst_painel, u"Folha_Y0", p_dim["fy0"])
                            _associar_param_elemento(fdoc, inst_painel, u"Folha_Y1", p_dim["fy1"])
                        if modelo == "pivotante":
                            _associar_param_elemento(fdoc, inst_painel, u"Recuo do Pivô", ext_d.get("pivo"))
                        elif modelo == "frisada":
                            _associar_param_elemento(fdoc, inst_painel, u"Largura do Friso", ext_d.get("flarg"))
                        elif modelo == "visor":
                            _associar_param_elemento(fdoc, inst_painel, u"Largura do Visor", ext_d.get("vw"))
                            _associar_param_elemento(fdoc, inst_painel, u"Altura do Visor", ext_d.get("vh"))
                            _associar_param_elemento(fdoc, inst_painel, u"Peitoril do Visor", ext_d.get("vp"))
                            _associar_param_elemento(fdoc, inst_painel, u"Moldura do Visor", ext_d.get("vm"))
                        elif modelo in ("correr_2f", "balcao_correr_2f", "balcao_giro_2f"):
                            _associar_param_elemento(fdoc, inst_painel, u"Largura da Moldura da Folha", ext_d.get("mold_2f"))
                            _associar_param_elemento(fdoc, inst_painel, u"Largura da Travessa", ext_d.get("trav_grid"))
                            if modelo == "balcao_giro_2f" and ext_d.get("fresta_dupla") is not None:
                                _associar_param_elemento(fdoc, inst_painel, u"Fresta_Central_Dupla", ext_d.get("fresta_dupla"))
                            if modelo in ("correr_2f", "balcao_correr_2f"):
                                _associar_param_elemento(fdoc, inst_painel, u"Vao_Largura", fp_w)
                                _associar_param_elemento(fdoc, inst_painel, u"Transpasse Central", ext_d.get("transpasse"))
                        elif modelo in ("camarao_2f", "camarao_4f"):
                            _associar_param_elemento(fdoc, inst_painel, u"Vao_Largura", fp_w)
                            _associar_param_elemento(fdoc, inst_painel, u"Folga de Instalação", p_dim["finst"])
                        fdoc.Regenerate()
                        _alinhar_instancia_xy(fdoc, v_plan, inst_painel, rp_px0, rp_py0)

                    # 3B. Guarnicoes Interior e Exterior compartilhando a MESMA subfamilia parametrica
                    if sym_guarn is not None:
                        inst_gint = _inserir_instancia_aninhada(fdoc, XYZ.Zero, sym_guarn, v_plan=v_plan)
                        if inst_gint is not None:
                            _associar_tipo_instancia_aninhada(fdoc, inst_gint, p_tipo_gint)
                            _associar_visibilidade(fdoc, inst_gint, p_vis_gint)
                            _associar_param_elemento(fdoc, inst_gint, u"Material da Estrutura", p_mat_bat)
                            _associar_param_elemento(fdoc, inst_gint, u"Largura da Guarnição", p_dim["gw"])
                            _associar_param_elemento(fdoc, inst_gint, u"Espessura da Guarnição", p_dim["ge"])
                            _associar_param_elemento(fdoc, inst_gint, u"Vao_Largura", p_dim["gint_w"])
                            _associar_param_elemento(fdoc, inst_gint, u"Vao_Altura", p_dim["gint_h"])
                            _associar_param_elemento(fdoc, inst_gint, u"Offset_Face_Y", p_dim["mpos"])
                            fdoc.Regenerate()
                            _alinhar_instancia_xy(fdoc, v_plan, inst_gint, rp_cx, rp_cy)

                        inst_gext = _inserir_instancia_aninhada(fdoc, XYZ.Zero, sym_guarn, v_plan=v_plan)
                        if inst_gext is not None:
                            try:
                                eixo_z = Line.CreateBound(XYZ.Zero, XYZ(0.0, 0.0, 1.0))
                                ElementTransformUtils.RotateElement(fdoc, inst_gext.Id, eixo_z, math.pi)
                            except Exception:
                                pass
                            _associar_tipo_instancia_aninhada(fdoc, inst_gext, p_tipo_gext)
                            _associar_visibilidade(fdoc, inst_gext, p_vis_gext)
                            _associar_param_elemento(fdoc, inst_gext, u"Material da Estrutura", p_mat_bat)
                            _associar_param_elemento(fdoc, inst_gext, u"Largura da Guarnição", p_dim["gw"])
                            _associar_param_elemento(fdoc, inst_gext, u"Espessura da Guarnição", p_dim["ge"])
                            _associar_param_elemento(fdoc, inst_gext, u"Vao_Largura", p_dim["gext_w"])
                            _associar_param_elemento(fdoc, inst_gext, u"Vao_Altura", p_dim["gext_h"])
                            _associar_param_elemento(fdoc, inst_gext, u"Offset_Face_Y", p_dim["mpos"])
                            fdoc.Regenerate()
                            _alinhar_instancia_xy(fdoc, v_plan, inst_gext, rp_cx, rp_cy)

                    # 3C. Conjunto de Fechadura / Puxador unico alinhado aos planos trigonometricos (XY) e rotacionado internamente
                    fx_rot_alvo, fy_rot_alvo = plano_0["ferragem_pos"][0], plano_0["ferragem_pos"][1]
                    if eh_modelo_rot3d:
                        base_r = 10.0 * FT
                        ym_f0 = plano_0["ym_folha"]
                        fw_h0 = met_0["folha_w_ft"]
                        if modelo in ("lisa", "frisada", "visor"):
                            x_h0 = -x_folha_h
                            rp_rot_bx = _criar_rp_x(fdoc, None, v_plan, rp_folha_e, x_h0 - base_r, ext_d["base_off_rot"], x_h0)
                            rp_rot_by = _criar_rp_y(fdoc, v_plan, rp_fech_y, ym_f0 - base_r, ext_d["base_off_rot"], ym_f0)
                            rp_fech_x = _criar_rp_x(fdoc, None, v_plan, rp_rot_bx, x_h0 + fw_h0, ext_d["rot3d_tip_x"], x_h0 - base_r)
                            rp_fech_y = _criar_rp_y(fdoc, v_plan, rp_rot_by, ym_f0, ext_d["rot3d_tip_y"], ym_f0 - base_r)
                            fx_rot_alvo = x_h0 + fw_h0
                        elif modelo == "pivotante":
                            xp_h0 = -x_folha_h + met_0["recuo_pivo_ft"]
                            r_pv_h0 = fw_h0 - met_0["recuo_pivo_ft"]
                            rp_rot_bx = _criar_rp_x(fdoc, None, v_plan, rp_pivo_x, xp_h0 - base_r, ext_d["base_off_rot"], xp_h0)
                            rp_rot_by = _criar_rp_y(fdoc, v_plan, rp_cy, -base_r, ext_d["base_off_rot"], 0.0)
                            rp_fech_x = _criar_rp_x(fdoc, None, v_plan, rp_rot_bx, xp_h0 + r_pv_h0, ext_d["rot3d_tip_x"], xp_h0 - base_r)
                            rp_fech_y = _criar_rp_y(fdoc, v_plan, rp_rot_by, 0.0, ext_d["rot3d_tip_y"], -base_r)
                            fx_rot_alvo = xp_h0 + r_pv_h0
                            fy_rot_alvo = 0.0
                        elif modelo == "balcao_giro_2f":
                            fresta_h0 = met_0["fresta_ft"] * 0.5
                            x_he = -(fresta_h0 + fw_h0)
                            rp_bg_x1 = _criar_rp_x(fdoc, None, v_plan, rp_cx, -fresta_h0, ext_d["meia_fresta"], 0.0)
                            rp_bg_he = _criar_rp_x(fdoc, None, v_plan, rp_bg_x1, x_he, p_dim["fw"], -fresta_h0)
                            rp_bg_bxe = _criar_rp_x(fdoc, None, v_plan, rp_bg_he, x_he - base_r, ext_d["base_off_rot"], x_he)
                            rp_bg_by = _criar_rp_y(fdoc, v_plan, rp_fech_y, ym_f0 - base_r, ext_d["base_off_rot"], ym_f0)
                            rp_fech_x = _criar_rp_x(fdoc, None, v_plan, rp_bg_bxe, -fresta_h0, ext_d["rot3d_tip_x"], x_he - base_r)
                            rp_fech_y = _criar_rp_y(fdoc, v_plan, rp_bg_by, ym_f0, ext_d["rot3d_tip_y"], ym_f0 - base_r)
                            fx_rot_alvo = -fresta_h0
                        elif modelo in ("camarao_2f", "camarao_4f"):
                            x_ce0 = -x_livre_h + met_0["folga_inst"]
                            rp_cam_e0 = _criar_rp_x(fdoc, None, v_plan, rp_livre_e, x_ce0, p_dim["finst"], -x_livre_h)
                            rp_cam_bxe = _criar_rp_x(fdoc, None, v_plan, rp_cam_e0, x_ce0 - base_r, ext_d["base_off_rot"], x_ce0)
                            rp_cam_by = _criar_rp_y(fdoc, v_plan, rp_cy, -base_r, ext_d["base_off_rot"], 0.0)
                            rp_fech_x = _criar_rp_x(fdoc, None, v_plan, rp_cam_bxe, x_ce0 + 2.0 * fw_h0, ext_d["rot3d_fim_x"], x_ce0 - base_r)
                            rp_fech_y = _criar_rp_y(fdoc, v_plan, rp_cam_by, 0.0, ext_d["rot3d_fim_y"], -base_r)
                            fx_rot_alvo = x_ce0 + 2.0 * fw_h0
                            fy_rot_alvo = 0.0
                        fdoc.Regenerate()

                    alvos_ferragem = [((fx_rot_alvo, fy_rot_alvo, plano_0["ferragem_pos"][2]), float(plano_0.get("ferragem_rot_z", 0.0)), rp_fech_x, rp_fech_y)]
                    if modelo in ("correr_2f", "balcao_correr_2f") and rp_fech_y_esq is not None:
                        pos_fech_esq = plano_0.get("ferragem_pos_esq") or (-x_livre_h, -2.2 * CM, plano_0["ferragem_pos"][2])
                        alvos_ferragem.append((pos_fech_esq, math.pi, rp_livre_e, rp_fech_y_esq))
                    for (fx, fy, fz), rot_f, rp_fx_i, rp_fy_i in alvos_ferragem:
                        pt_f0 = XYZ(fx, fy, 0.0)
                        inst_fech = _inserir_instancia_aninhada(fdoc, pt_f0, sym_fech_padrao, v_plan=v_plan)
                        if inst_fech is not None:
                            if abs(rot_f) > 1e-4:
                                try:
                                    eixo_zf = Line.CreateBound(pt_f0, XYZ(fx, fy, 1.0))
                                    ElementTransformUtils.RotateElement(fdoc, inst_fech.Id, eixo_zf, rot_f)
                                except Exception:
                                    pass
                            _associar_visibilidade(fdoc, inst_fech, p_vis_fech)
                            _associar_tipo_instancia_aninhada(fdoc, inst_fech, p_tipo_fech)
                            _associar_param_elemento(fdoc, inst_fech, u"Material da Ferragem", p_mat_fer)
                            if eh_modelo_rot3d and ext_d.get("ang_3d") is not None:
                                _associar_param_elemento(fdoc, inst_fech, u"Ângulo de Abertura 3D", ext_d.get("ang_3d"))
                            ok_h = _associar_param_elemento(
                                fdoc, inst_fech, BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM, p_dim["hmac"]
                            )
                            if not ok_h:
                                bip_elev = getattr(BuiltInParameter, "INSTANCE_ELEVATION_PARAM", None)
                                if bip_elev is not None:
                                    ok_h = _associar_param_elemento(fdoc, inst_fech, bip_elev, p_dim["hmac"])
                            if not ok_h and abs(fz) > 1e-4:
                                try:
                                    ElementTransformUtils.MoveElement(fdoc, inst_fech.Id, XYZ(0.0, 0.0, float(fz)))
                                except Exception:
                                    pass
                            fdoc.Regenerate()
                            _alinhar_instancia_xy(fdoc, v_plan, inst_fech, rp_fx_i, rp_fy_i)

                    # 3D. Abertura 2D em Planta parametrica unica (sem poluir Construcao)
                    if modelo in ("lisa", "frisada", "visor"):
                        pt_ab = XYZ(plano_0["x_l0"], plano_0["by1"], 0.0)
                        rp_ab_x, rp_ab_y = rp_folha_e, rp_forra_int
                    elif modelo == "balcao_giro_2f":
                        pt_ab = XYZ(0.0, plano_0["by1"], 0.0)
                        rp_ab_x, rp_ab_y = rp_cx, rp_forra_int
                    elif modelo == "pivotante":
                        pt_ab = XYZ(-x_folha_h + met_0["recuo_pivo_ft"], 0.0, 0.0)
                        rp_ab_x, rp_ab_y = rp_pivo_x, rp_cy
                    else:
                        pt_ab = XYZ.Zero
                        rp_ab_x, rp_ab_y = rp_cx, rp_cy

                    inst_abert = _inserir_instancia_aninhada(fdoc, pt_ab, sym_abert, v_plan=v_plan)
                    if inst_abert is not None:
                        _associar_visibilidade(fdoc, inst_abert, p_vis_abert)
                        _associar_param_elemento(fdoc, inst_abert, u"Material do Painel", p_mat_fol)
                        _associar_param_elemento(fdoc, inst_abert, u"Material do Visor", p_mat_vid)
                        _associar_param_elemento(fdoc, inst_abert, u"Folha_Largura", p_dim["fw"])
                        _associar_param_elemento(fdoc, inst_abert, u"Espessura da Folha", p_dim["ft"])
                        if eh_modelo_rot3d and ext_d.get("ang_2d") is not None:
                            _associar_param_elemento(fdoc, inst_abert, u"Ângulo de Abertura 2D", ext_d.get("ang_2d"))
                        if modelo == "pivotante":
                            _associar_param_elemento(fdoc, inst_abert, u"Recuo do Pivô", ext_d.get("pivo"))
                        elif modelo == "correr":
                            _associar_param_elemento(fdoc, inst_abert, u"Forra_Meia_Pos", p_dim["mpos"])
                            _associar_param_elemento(fdoc, inst_abert, u"Afastamento da Folha", ext_d.get("afast_folha"))
                            _associar_param_elemento(fdoc, inst_abert, u"Espessura do Marco", p_dim["bw"])
                            _associar_param_elemento(fdoc, inst_abert, u"Bando_Ext_Y", ext_d.get("bando_y_out"))
                        elif modelo in ("correr_2f", "balcao_correr_2f"):
                            _associar_param_elemento(fdoc, inst_abert, u"Vao_Largura", fp_w)
                            _associar_param_elemento(fdoc, inst_abert, u"Transpasse Central", ext_d.get("transpasse"))
                            _associar_param_elemento(fdoc, inst_abert, u"Largura da Moldura da Folha", ext_d.get("mold_2f"))
                            _associar_param_elemento(fdoc, inst_abert, u"Largura da Travessa", ext_d.get("trav_grid"))
                        elif modelo == "balcao_giro_2f":
                            _associar_param_elemento(fdoc, inst_abert, u"Largura da Moldura da Folha", ext_d.get("mold_2f"))
                            _associar_param_elemento(fdoc, inst_abert, u"Largura da Travessa", ext_d.get("trav_grid"))
                        elif modelo in ("camarao_2f", "camarao_4f"):
                            _associar_param_elemento(fdoc, inst_abert, u"Vao_Largura", fp_w)
                        fdoc.Regenerate()
                        _alinhar_instancia_xy(fdoc, v_plan, inst_abert, rp_ab_x, rp_ab_y)

                # Fallback in-place caso o template de Modelo Generico Metrico nao exista no PC
                if not usou_aninhadas:
                    for item_g in plano_0.get("guarnicoes_chanfro_45", []):
                        ex = _criar_extrusao_poligono_xz(fdoc, item_g["pts_xz"], item_g["y0"], item_g["y1"])
                        modo_g = "corte_alto" if item_g["peca"] == "vert" else "ocultar_planta_alto"
                        _aplicar_mat_e_subcat(fdoc, ex, p_mat_bat, mat_painel, sub_frame, modo_planta=modo_g)
                        _associar_visibilidade(fdoc, ex, p_vis_gint if item_g["lado"] == "int" else p_vis_gext)
                    _desenhar_simbologia_planta_2d(
                        fdoc, v_plan, plano_0["simbologia_2d"], sub_panel, sub_swing_dashed, p_vis_planta=p_vis_abert
                    )
                    furos_lista = plano_0.get("folhas_com_furo") or (
                        [plano_0["folha_com_furo"]] if plano_0.get("folha_com_furo") is not None else []
                    )
                    if furos_lista:
                        for furo in furos_lista:
                            ex = _criar_extrusao_xz_com_furo(
                                fdoc, furo[0], furo[1], furo[4], furo[5], furo[6], furo[7], furo[8], furo[9], furo[2], furo[3]
                            )
                            _aplicar_mat_e_subcat(fdoc, ex, p_mat_fol, mat_painel, sub_panel, modo_planta="ocultar_total")
                    else:
                        for cx in plano_0["folha"]:
                            ex = _criar_extrusao_xz(fdoc, *cx[:6])
                            _aplicar_mat_e_subcat(fdoc, ex, p_mat_fol, mat_painel, sub_panel, modo_planta="ocultar_total")
                    for cx in plano_0["vidro"]:
                        ex = _criar_extrusao_xz(fdoc, *cx[:6])
                        _aplicar_mat_e_subcat(fdoc, ex, p_mat_vid, mat_vidro, sub_glass, modo_planta="ocultar_total")
                    for m_poly in plano_0.get("molduras_visor", []):
                        ex_m = _criar_extrusao_poligono_xz(fdoc, m_poly["pts_xz"], m_poly["y0"], m_poly["y1"])
                        _aplicar_mat_e_subcat(fdoc, ex_m, p_mat_fol, mat_painel, sub_panel, modo_planta="ocultar_total")
                    exs_f = _construir_pecas_ferragem(fdoc, plano_0.get("ferragem", []), p_mat_fer, mat_cromado)
                    for ex_f in exs_f:
                        _associar_visibilidade(fdoc, ex_f, p_vis_fech)

                # Fase D: Configura cotas nominais fechadas, defaults construtivos e seletores em cada FamilyType
                for info_k in planos_por_tipo:
                    ft_obj = mapa_tipos.get(info_k["t_nome"])
                    if ft_obj is not None:
                        try:
                            fm.CurrentType = ft_obj
                        except Exception:
                            pass
                    met_k = info_k["plano"]["metricas"]

                    if fp_w is not None:
                        try:
                            fm.Set(fp_w, float(met_k["w_livre_ft"] if info_abert["revinculou_w"] else met_k["w_bruto_ft"]))
                        except Exception:
                            pass
                    if fp_h is not None:
                        try:
                            fm.Set(fp_h, float(met_k["h_livre_ft"] if info_abert["revinculou_h"] else met_k["h_bruto_ft"]))
                        except Exception:
                            pass

                    for fp_def, val_def in p_dim.get("_defaults", []):
                        try:
                            fm.Set(fp_def, val_def)
                        except Exception:
                            pass

                    for p_m, m_obj in [
                        (p_mat_bat, mat_painel),
                        (p_mat_fol, mat_painel),
                        (p_mat_vid, mat_vidro),
                        (p_mat_fer, mat_cromado),
                    ]:
                        if p_m is not None and m_obj is not None:
                            try:
                                fm.Set(p_m, m_obj.Id)
                            except Exception:
                                pass

                    for p_b, val_b in [
                        (p_vis_gext, incluir_g),
                        (p_vis_gint, incluir_g_int),
                        (p_vis_fech, True),
                        (p_vis_abert, True),
                        (p_vis_proj, True),
                    ]:
                        if p_b is not None:
                            try:
                                fm.Set(p_b, 1 if val_b else 0)
                            except Exception:
                                pass

                    if usou_aninhadas:
                        for fp_sel, sym_sel in [
                            (p_tipo_folha, sym_painel),
                            (p_tipo_fech, sym_fech_padrao),
                            (p_tipo_gint, sym_guarn),
                            (p_tipo_gext, sym_guarn),
                        ]:
                            if fp_sel is not None and sym_sel is not None:
                                try:
                                    fm.Set(fp_sel, sym_sel.Id)
                                except Exception:
                                    pass

            else:
                mapa_tipos = _construir_janela_hospedeira_multitipo(
                    fdoc,
                    app,
                    out_path,
                    modelo,
                    tipos_unicos,
                    op,
                    rft_gen,
                    {
                        "mat_painel": mat_painel,
                        "mat_vidro": mat_vidro,
                        "mat_cromado": mat_cromado,
                        "p_mat_bat": p_mat_bat,
                        "p_mat_fol": p_mat_fol,
                        "p_mat_vid": p_mat_vid,
                        "p_mat_fer": p_mat_fer,
                    },
                    {
                        "sub_panel": sub_panel,
                        "sub_frame": sub_frame,
                        "sub_glass": sub_glass,
                    },
                )

            # Seleciona tipo padrao ativo antes de salvar
            for nm_pref in nomes_tipos:
                if any(k in nm_pref for k in ("80x210", "100x210", "160x210", "150x120")):
                    ft_pref = mapa_tipos.get(nm_pref)
                    if ft_pref is not None:
                        try:
                            fm.CurrentType = ft_pref
                        except Exception:
                            pass
                    break

            _configurar_corte_abertura_transparente(fdoc)
            fdoc.Regenerate()
            t.Commit()

        save_opts = SaveAsOptions()
        save_opts.OverwriteExistingFile = True
        fdoc.SaveAs(out_path, save_opts)
    finally:
        fdoc.Close(False)


def _construir_familia_rfa(
    app,
    rft_path,
    out_path,
    categoria,
    modelo,
    w_t,
    h_t,
    op,
    rft_gen=None,
):
    return _construir_familia_rfa_multitipo(
        app, rft_path, out_path, categoria, modelo, [(w_t, h_t)], op, rft_gen=rft_gen
    )


# ==============================================================================
# INTERFACE WPF
# ==============================================================================

PASSOS_GUIA = (
    ("btn_cat_porta", "btn_cat_janela", u"Escolha a categoria",
     u"Alterne entre portas e janelas. Abra a galeria para escolher o modelo."),
    ("btn_abrir_galeria", None, u"Selecione o modelo",
     u"Compare os modelos na galeria. O formulário exibe as opções do modelo selecionado."),
    ("ck_custom", "tb_h", u"Defina o vão livre",
     u"Ative a medida personalizada para informar largura e altura em centímetros. Confira as opções do modelo."),
    ("btn_prev_elev", "btn_prev_3d", u"Revise a esquadria",
     u"Alterne entre elevação, planta e 3D para conferir o modelo antes de gerar a família."),
    ("tb_dir", "btn_dir", u"Confira a pasta de saída",
     u"Escolha onde salvar a família RFA."),
    ("ck_inserir", "btn_ok", u"Gere a família",
     u"Selecione a opção de inserção se quiser carregar a esquadria no projeto. Use Gerar Esquadria quando terminar."),
)

PASSOS_GALERIA = (
    ("txt_busca_modelo", "pnl_filtros_grupo", u"Encontre um modelo",
     u"Use a busca ou os filtros para comparar os modelos. Clique em um cartão para usar o modelo."),
    ("btn_fechar_galeria", None, u"Volte ao formulário",
     u"Use Fechar para retornar às opções da esquadria atual."),
)

XAML_ESQUADRIAS = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM - Gerador Paramétrico de Esquadrias"
        Width="1060" Height="780" MinWidth="920" MinHeight="650"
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
        <Style x:Key="PillBtn" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="BorderBrush" Value="#CBD5E1"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="12,5"/>
            <Setter Property="Margin" Value="0,0,6,6"/>
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}"
                                CornerRadius="14" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="HeaderPill" TargetType="Button">
            <Setter Property="Background" Value="#1E293B"/>
            <Setter Property="Foreground" Value="#CBD5E1"/>
            <Setter Property="BorderBrush" Value="#334155"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="14,6"/>
            <Setter Property="Margin" Value="6,0,0,0"/>
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}"
                                CornerRadius="15" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="PrimaryCta" TargetType="Button">
            <Setter Property="Background" Value="#0284C7"/>
            <Setter Property="Foreground" Value="#FFFFFF"/>
            <Setter Property="BorderThickness" Value="0"/>
            <Setter Property="Padding" Value="18,8"/>
            <Setter Property="FontSize" Value="12.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}" CornerRadius="16" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="SecondaryCta" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="Foreground" Value="#0F172A"/>
            <Setter Property="BorderBrush" Value="#CBD5E1"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="14,7"/>
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="1" CornerRadius="16" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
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

    <Grid>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <!-- Barra Superior AutoBIM -->
        <Border Grid.Row="0" Background="#0F172A" Padding="18,12">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0">
                    <TextBlock Text="Gerador Paramétrico de Esquadrias" FontSize="17" FontWeight="Bold" Foreground="#F8FAFC"/>
                    <TextBlock Text="Famílias aninhadas multitipo com parâmetros editáveis, chanfro 45°, máscara 2D e projeção ABNT." FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0"/>
                </StackPanel>
                <StackPanel Grid.Column="1" Orientation="Horizontal" VerticalAlignment="Center">
                    <Button x:Name="btn_como_usar" Content="Como usar" Style="{StaticResource PrimaryCta}"
                            Foreground="White" Margin="0,0,10,0"/>
                    <Button x:Name="btn_cat_porta" Content="Portas (10)" Style="{StaticResource HeaderPill}"/>
                    <Button x:Name="btn_cat_janela" Content="Janelas (21)" Style="{StaticResource HeaderPill}"/>
                </StackPanel>
            </Grid>
        </Border>

        <!-- Corpo Principal em 2 Colunas -->
        <Grid Grid.Row="1" Margin="18,12,18,8">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="16"/>
                <ColumnDefinition Width="455"/>
            </Grid.ColumnDefinitions>

            <!-- COLUNA ESQUERDA: Formulario Contextual ou Galeria Visual de Modelos -->
            <Grid Grid.Column="0">

                <!-- MODO 1: Formulario Principal -->
                <ScrollViewer x:Name="scr_formulario" VerticalScrollBarVisibility="Auto" Padding="0,0,8,0">
                    <StackPanel>

                        <!-- Card 1: Modelo, Acabamento e Ferragem -->
                        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,10" Margin="0,0,0,10">
                            <StackPanel>
                                <TextBlock Text="MODELO E ACABAMENTO" Style="{StaticResource SecTitle}" Margin="0,0,0,8"/>

                                <Grid Margin="0,0,0,10">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="108"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Modelo:" Style="{StaticResource FieldLabel}"/>
                                    <Button x:Name="btn_abrir_galeria" Grid.Column="1" Height="48" Background="#FFFFFF" BorderBrush="#CBD5E1" BorderThickness="1" Cursor="Hand" HorizontalContentAlignment="Stretch" Padding="6,4">
                                        <Grid>
                                            <Grid.ColumnDefinitions>
                                                <ColumnDefinition Width="Auto"/>
                                                <ColumnDefinition Width="*"/>
                                                <ColumnDefinition Width="Auto"/>
                                            </Grid.ColumnDefinitions>
                                            <Border Grid.Column="0" Width="38" Height="38" CornerRadius="5" BorderBrush="#CBD5E1" BorderThickness="1" Background="#F8FAFC" Margin="0,0,10,0">
                                                <Image x:Name="img_modelo_atual" Stretch="Uniform"/>
                                            </Border>
                                            <StackPanel Grid.Column="1" VerticalAlignment="Center">
                                                <TextBlock x:Name="lbl_modelo_atual" Text="Giro - 1 Folha Lisa" FontSize="12.5" FontWeight="SemiBold" Foreground="#0F172A"/>
                                                <TextBlock x:Name="lbl_modelo_grupo" Text="Portas de Giro · Clique para abrir a galeria visual" FontSize="10.5" Foreground="#64748B"/>
                                            </StackPanel>
                                            <TextBlock Grid.Column="2" Text="▾" FontSize="14" Foreground="#475569" VerticalAlignment="Center" Margin="6,0,4,0"/>
                                        </Grid>
                                    </Button>
                                </Grid>

                                <Grid Margin="0,0,0,10">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="108"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Acabamento:" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1">
                                        <WrapPanel x:Name="pnl_amostras_acab" VerticalAlignment="Center"/>
                                        <TextBlock x:Name="lbl_acab_atual" Text="AutoBIM - Madeira Nogueira" FontSize="11" Foreground="#475569" Margin="0,2,0,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_ferragem">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="108"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Ferragem:" Style="{StaticResource FieldLabel}"/>
                                    <ComboBox x:Name="cb_macaneta" Grid.Column="1" Height="27" VerticalContentAlignment="Center"/>
                                </Grid>
                            </StackPanel>
                        </Border>

                        <!-- Card 2: Dimensoes do Vao Livre -->
                        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,10" Margin="0,0,0,10">
                            <StackPanel>
                                <TextBlock Text="DIMENSÕES DO VÃO LIVRE (CM)" Style="{StaticResource SecTitle}" Margin="0,0,0,8"/>
                                <CheckBox x:Name="ck_cat_padrao" Content="Gerar catálogo padrão (70 / 80 / 90 × 210 cm)" IsChecked="True" Margin="0,0,0,6" FontSize="12"/>
                                <CheckBox x:Name="ck_custom" Content="Incluir medida personalizada:" Margin="0,0,0,6" FontSize="12"/>
                                <WrapPanel Margin="20,0,0,2">
                                    <StackPanel Orientation="Horizontal" Margin="0,0,12,4">
                                        <TextBlock Text="Largura (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_w" Text="80" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                    <StackPanel Orientation="Horizontal" Margin="0,0,12,4">
                                        <TextBlock Text="Altura (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_h" Text="210" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                    <StackPanel x:Name="pnl_peitoril" Orientation="Horizontal" Margin="0,0,0,4" Visibility="Collapsed">
                                        <TextBlock Text="Peitoril (cm):" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_sill" Text="110" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </WrapPanel>
                            </StackPanel>
                        </Border>

                        <!-- Card 3: Parametros Construtivos e Saida -->
                        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,10" Margin="0,0,0,6">
                            <StackPanel>
                                <TextBlock Text="PARÂMETROS CONSTRUTIVOS (CM) E SAÍDA (.RFA)" Style="{StaticResource SecTitle}" Margin="0,0,0,8"/>

                                <Grid x:Name="pnl_folha_mac" Margin="0,0,0,7">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Folha × Alt. Maçaneta (cm):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_folha" Text="3,5" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,8,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                        <TextBox x:Name="tb_alt_mac" Text="110" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid Margin="0,0,0,7">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock x:Name="lbl_marco_dim" Grid.Column="0" Text="Marco: Esp. × Larg. Forra (cm):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_bw" Text="3,0" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,8,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                        <TextBox x:Name="tb_bd" Text="15,0" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_guarnicao" Margin="0,0,0,7">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <CheckBox x:Name="ck_guarnicao" Grid.Column="0" Content="Guarnição (Larg × Esp cm):" IsChecked="True" VerticalAlignment="Center" FontSize="12"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_gw" Text="4,0" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,8,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                        <TextBox x:Name="tb_ge" Text="1,0" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_janela_opcoes" Margin="0,0,0,7" Visibility="Collapsed">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Pingadeira externa:" Style="{StaticResource FieldLabel}"/>
                                    <CheckBox x:Name="ck_pingadeira" Grid.Column="1" Content="Incluir pingadeira em pedra sob o vão" IsChecked="False" VerticalAlignment="Center" FontSize="12"/>
                                </Grid>

                                <Grid x:Name="pnl_bandeira" Margin="0,0,0,7" Visibility="Collapsed">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock x:Name="lbl_bandeira" Grid.Column="0" Text="Altura da Bandeira (cm):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_bandeira_alt" Text="40" Width="62" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_visor" Margin="0,0,0,7" Visibility="Collapsed">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Visor (Larg × Alt × Peit cm):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_vw" Text="45" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,6,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_vh" Text="55" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,6,0"/>
                                        <TextBlock Text="Peit:" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_vp" Text="135" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_pivotante" Margin="0,0,0,7" Visibility="Collapsed">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Pivotante (Pivô × Puxador cm):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_pivo" Text="15" Width="55" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,8,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,8,0"/>
                                        <TextBox x:Name="tb_pux" Text="100" Width="55" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Grid x:Name="pnl_balcao" Margin="0,0,0,7" Visibility="Collapsed">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Balcão Grid (Col × Lin × Mold):" Style="{StaticResource FieldLabel}"/>
                                    <StackPanel Grid.Column="1" Orientation="Horizontal">
                                        <TextBox x:Name="tb_grid_h" Text="2" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,6,0"/>
                                        <TextBlock Text="×" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_grid_v" Text="5" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,6,0"/>
                                        <TextBlock Text="Mold:" Style="{StaticResource FieldLabel}" Margin="0,0,6,0"/>
                                        <TextBox x:Name="tb_mold_balc" Text="10" Width="50" Height="26" VerticalContentAlignment="Center" Padding="5,0"/>
                                    </StackPanel>
                                </Grid>

                                <Border Height="1" Background="#E2E8F0" Margin="0,4,0,8"/>

                                <Grid>
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="195"/>
                                        <ColumnDefinition Width="*"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Pasta para salvar .rfa:" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_dir" Grid.Column="1" Height="26" VerticalContentAlignment="Center" Padding="5,0" Margin="0,0,6,0"/>
                                    <Button x:Name="btn_dir" Grid.Column="2" Content="Procurar..." Style="{StaticResource SecondaryCta}" Padding="10,4"/>
                                </Grid>
                            </StackPanel>
                        </Border>
                    </StackPanel>
                </ScrollViewer>

                <!-- MODO 2: Galeria Visual de Modelos -->
                <Border x:Name="brd_galeria_modelos" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14" Visibility="Collapsed">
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
                            <TextBlock Grid.Column="0" Text="Escolha o modelo de esquadria" FontSize="15" FontWeight="Bold" Foreground="#0F172A" VerticalAlignment="Center"/>
                            <Button x:Name="btn_fechar_galeria" Grid.Column="1" Content="Fechar" Style="{StaticResource SecondaryCta}" Padding="14,5"/>
                        </Grid>

                        <Border Grid.Row="1" Background="#F8FAFC" BorderBrush="#0284C7" BorderThickness="1.5" CornerRadius="8" Padding="8,4" Margin="0,0,0,10">
                            <TextBox x:Name="txt_busca_modelo" BorderThickness="0" Background="Transparent" FontSize="12.5" VerticalContentAlignment="Center" ToolTip="Digite para filtrar os modelos pelo nome"/>
                        </Border>

                        <WrapPanel x:Name="pnl_filtros_grupo" Grid.Row="2" Margin="0,0,0,8"/>

                        <ScrollViewer Grid.Row="3" VerticalScrollBarVisibility="Auto">
                            <StackPanel x:Name="pnl_cards_galeria"/>
                        </ScrollViewer>
                    </Grid>
                </Border>
            </Grid>

            <!-- COLUNA DIREITA: VAI SER CRIADO + PREVIA AO VIVO (rolavel) -->
            <ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto" Padding="0,0,4,0">
                <StackPanel>

                    <!-- Card VAI SER CRIADO -->
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12" Margin="0,0,0,12">
                        <StackPanel>
                            <TextBlock Text="VAI SER CRIADO" FontSize="11" FontWeight="Bold" Foreground="#64748B" Margin="0,0,0,8"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="68"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                </Grid.RowDefinitions>

                                <TextBlock Grid.Row="0" Grid.Column="0" Text="Família" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,5"/>
                                <TextBlock x:Name="lbl_resumo_familia" Grid.Row="0" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="11.5" FontWeight="SemiBold" Foreground="#0F172A" TextWrapping="Wrap" Margin="0,0,0,5"/>

                                <TextBlock Grid.Row="1" Grid.Column="0" Text="Tipos" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,5"/>
                                <TextBlock x:Name="lbl_resumo_tipos" Grid.Row="1" Grid.Column="1" Text="" FontSize="11.5" Foreground="#1E293B" TextWrapping="Wrap" Margin="0,0,6,5"/>
                                <Border Grid.Row="1" Grid.Column="2" HorizontalAlignment="Right" VerticalAlignment="Top" Background="#E0F2FE" CornerRadius="10" Padding="8,2">
                                    <TextBlock x:Name="lbl_badge_tipos" Text="3 tipos" FontSize="10.5" FontWeight="SemiBold" Foreground="#0369A1"/>
                                </Border>

                                <TextBlock Grid.Row="2" Grid.Column="0" Text="Estrutura" FontSize="11.5" Foreground="#64748B" Margin="0,0,0,4"/>
                                <TextBlock x:Name="lbl_resumo_arq" Grid.Row="2" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="11" Foreground="#475569" TextWrapping="Wrap" Margin="0,0,0,4"/>

                                <TextBlock Grid.Row="3" Grid.Column="0" Text="Pasta" FontSize="11.5" Foreground="#64748B"/>
                                <TextBlock x:Name="lbl_resumo_pasta" Grid.Row="3" Grid.Column="1" Grid.ColumnSpan="2" Text="" FontSize="10.5" Foreground="#64748B" TextTrimming="CharacterEllipsis"/>
                            </Grid>
                        </StackPanel>
                    </Border>

                    <!-- Card PREVIA AO VIVO -->
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12">
                        <StackPanel>
                            <Grid Margin="0,0,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="Auto"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="PRÉVIA AO VIVO" FontSize="11" FontWeight="Bold" Foreground="#64748B" VerticalAlignment="Center"/>
                                <Button x:Name="btn_reset_3d" Grid.Column="1" Content="Resetar câmera" Style="{StaticResource LinkBtn}" Visibility="Collapsed"/>
                            </Grid>

                            <WrapPanel Margin="0,0,0,8">
                                <Button x:Name="btn_prev_elev" Content="Elevação" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_planta" Content="Planta 2D" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_3d" Content="3D Interativo" Style="{StaticResource PillBtn}"/>
                            </WrapPanel>

                            <Border x:Name="brd_previa_host" Height="360" Background="#F1F5F9" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="4" ClipToBounds="True">
                                <Grid>
                                    <Image x:Name="img_previa" Stretch="Uniform" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                                    <Grid x:Name="pnl_viewport_3d" Visibility="Collapsed" Background="#F8FAFC">
                                        <Viewport3D x:Name="vp_3d"/>
                                        <Border Background="#CC0F172A" CornerRadius="6" Padding="8,3" HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,6" IsHitTestVisible="False">
                                            <TextBlock Text="Arraste: orbitar · Scroll: zoom · Botão direito / Shift+arraste: mover" FontSize="10" Foreground="#F8FAFC"/>
                                        </Border>
                                    </Grid>
                                </Grid>
                            </Border>

                            <StackPanel x:Name="pnl_abertura_previa" Margin="0,10,0,0">
                                <Grid Margin="0,0,0,4">
                                    <Grid.ColumnDefinitions>
                                        <ColumnDefinition Width="*"/>
                                        <ColumnDefinition Width="Auto"/>
                                    </Grid.ColumnDefinitions>
                                    <TextBlock Grid.Column="0" Text="Abertura na prévia:" FontSize="11.5" Foreground="#334155"/>
                                    <TextBlock x:Name="lbl_abertura_val" Grid.Column="1" Text="Fechada (0%)" FontSize="11.5" FontWeight="SemiBold" Foreground="#0284C7"/>
                                </Grid>
                                <Slider x:Name="sld_abertura" Minimum="0" Maximum="100" Value="0" TickFrequency="5" IsSnapToTickEnabled="False"/>
                            </StackPanel>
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
                <CheckBox x:Name="ck_inserir" Grid.Column="0" Content="Carregar no Revit e iniciar inserção após gerar" IsChecked="True" VerticalAlignment="Center" FontSize="12"/>
                <StackPanel Grid.Column="1" Orientation="Horizontal">
                    <Button x:Name="btn_cancel" Content="Cancelar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_ok" Content="Gerar Esquadria" Style="{StaticResource PrimaryCta}"/>
                </StackPanel>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


PORTA_MODELOS = [
    ("lisa", u"Porta de Giro - Lisa"),
    ("frisada", u"Porta de Giro - Frisada"),
    ("visor", u"Porta de Giro - Com Visor"),
    ("pivotante", u"Porta Pivotante (com Puxador Barra)"),
    ("correr", u"Porta de Correr - 1 Folha"),
    ("correr_2f", u"Porta de Correr - 2 Folhas"),
    ("camarao_2f", u"Porta Camarão - 2 Folhas"),
    ("camarao_4f", u"Porta Camarão - 4 Folhas"),
    ("balcao_giro_2f", u"Porta Balcão de Giro - 2 Folhas (com Grid)"),
    ("balcao_correr_2f", u"Porta Balcão de Correr - 2 Folhas (com Grid)"),
]

JANELA_MODELOS = [(k, ESPEC_JANELAS[k]["rotulo"]) for k in ORDEM_MODELOS_JANELA]


_BaseWPFWindowEsq = forms.WPFWindow if (forms is not None and hasattr(forms, "WPFWindow")) else object


def _bytes_png_para_bitmap_wpf_esq(png_bytes):
    if BitmapImage is None or MemoryStream is None or Array is None or Byte is None or not png_bytes:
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


class GeradorEsquadriasWindow(_BaseWPFWindowEsq):
    def __init__(self, prefs):
        forms.WPFWindow.__init__(self, XAML_ESQUADRIAS, literal_string=True, handle_esc=False)
        try:
            from Snippets._ui_theme import aplicar_fonte_janela
            aplicar_fonte_janela(self)
        except Exception:
            pass
        self.confirmado = False
        self.resultado = None
        self._suspend_events = True

        self._cat_atual = "porta" if int(prefs.get("eg_cat", 0) or 0) == 0 else "janela"
        mod_pref = unicode(prefs.get("eg_modelo") or u"").strip()
        chaves_validas = [m[0] for m in (PORTA_MODELOS if self._cat_atual == "porta" else JANELA_MODELOS)]
        self._modelo_key = mod_pref if mod_pref in chaves_validas else chaves_validas[0]
        self._acab_idx = max(0, min(len(ACABAMENTOS_COR) - 1, int(prefs.get("eg_acab", 0) or 0)))
        self._mac_idx_pref = max(0, min(1, int(prefs.get("eg_mac", 0) or 0)))
        self._modo_previa = "elevacao"  # "elevacao", "planta", "3d"
        self._grupo_galeria = u"Todos"
        self._galeria_populada = False
        self._botoes_acab = []
        self._vp3d_ctrl = None
        self._timer_previa = None

        self.tb_dir.Text = unicode(prefs.get("eg_dir") or DEFAULT_OUT_DIR)
        self.tb_w.Text = _migrar_para_cm_texto(prefs.get("eg_w"), u"80")
        self.tb_h.Text = _migrar_para_cm_texto(prefs.get("eg_h"), u"210")
        self.tb_sill.Text = _migrar_para_cm_texto(prefs.get("eg_sill"), u"110")
        self.tb_folha.Text = unicode(prefs.get("eg_folha", u"3,5"))
        self.tb_alt_mac.Text = _migrar_para_cm_texto(prefs.get("eg_hmac"), u"110")
        self.tb_bw.Text = unicode(prefs.get("eg_bw", u"3,0"))
        self.tb_bd.Text = unicode(prefs.get("eg_bd", u"15,0"))
        self.ck_guarnicao.IsChecked = bool(prefs.get("eg_guarn", True))
        self.tb_gw.Text = unicode(prefs.get("eg_gw", u"4,0"))
        self.tb_ge.Text = unicode(prefs.get("eg_ge", u"1,0"))
        self.tb_vw.Text = unicode(prefs.get("eg_vw", u"45"))
        self.tb_vh.Text = unicode(prefs.get("eg_vh", u"55"))
        self.tb_vp.Text = unicode(prefs.get("eg_vp", u"135"))
        self.tb_pivo.Text = unicode(prefs.get("eg_pivo", u"15"))
        self.tb_pux.Text = unicode(prefs.get("eg_pux", u"100"))
        self.tb_grid_h.Text = unicode(prefs.get("eg_grid_cols", u"2"))
        self.tb_grid_v.Text = unicode(prefs.get("eg_grid_rows", u"5"))
        self.tb_mold_balc.Text = unicode(prefs.get("eg_balcao_mold", u"10"))
        self.tb_bandeira_alt.Text = _migrar_para_cm_texto(prefs.get("eg_bandeira_alt"), u"40")
        self._ping_override = prefs.get("eg_ping", None)
        if self._ping_override is not None:
            self.ck_pingadeira.IsChecked = bool(self._ping_override)
        elif self._cat_atual == "janela":
            self.ck_pingadeira.IsChecked = bool(_obter_espec_janela(self._modelo_key).get("pingadeira_padrao", False))

        self._construir_amostras_acabamento()
        self._inicializar_viewport_3d()
        self._inicializar_timer_previa()
        from Snippets._ui_guia import conectar_guia
        self._guia = conectar_guia(self, lambda: PASSOS_GALERIA if self.brd_galeria_modelos.IsVisible else PASSOS_GUIA)
        self._conectar_eventos()

        self._suspend_events = False
        self._atualizar_estados_campos()
        self._atualizar_cabecalho_modelo()
        self._atualizar_estilos_pilulas()
        self._atualizar_resumo_e_previa()

    def _inicializar_viewport_3d(self):
        try:
            from Snippets._viewport3d_wpf import ControladorViewport3D
            self._vp3d_ctrl = ControladorViewport3D(self.vp_3d, host_element=self.pnl_viewport_3d)
        except Exception:
            self._vp3d_ctrl = None

    def _inicializar_timer_previa(self):
        if DispatcherTimer is None or TimeSpan is None:
            return
        try:
            self._timer_previa = DispatcherTimer()
            self._timer_previa.Interval = TimeSpan.FromMilliseconds(120)
            self._timer_previa.Tick += self._on_timer_previa_tick
        except Exception:
            self._timer_previa = None

    def _on_timer_previa_tick(self, s, e):
        if self._timer_previa is not None:
            self._timer_previa.Stop()
        self._atualizar_resumo_e_previa()

    def _agendar_previa(self):
        if self._suspend_events:
            return
        if self._timer_previa is not None:
            self._timer_previa.Stop()
            self._timer_previa.Start()
        else:
            self._atualizar_resumo_e_previa()

    def _conectar_eventos(self):
        self.btn_cat_porta.Click += lambda s, e: self._selecionar_categoria("porta")
        self.btn_cat_janela.Click += lambda s, e: self._selecionar_categoria("janela")
        self.btn_abrir_galeria.Click += self._on_abrir_galeria
        self.btn_fechar_galeria.Click += self._on_fechar_galeria
        self.txt_busca_modelo.TextChanged += self._on_busca_modelo_changed

        self.btn_prev_elev.Click += lambda s, e: self._definir_modo_previa("elevacao")
        self.btn_prev_planta.Click += lambda s, e: self._definir_modo_previa("planta")
        self.btn_prev_3d.Click += lambda s, e: self._definir_modo_previa("3d")
        self.btn_reset_3d.Click += self._on_reset_3d

        self.sld_abertura.ValueChanged += self._on_abertura_changed
        self.cb_macaneta.SelectionChanged += self._on_controle_previa_changed
        self.ck_cat_padrao.Checked += self._on_controle_previa_changed
        self.ck_cat_padrao.Unchecked += self._on_controle_previa_changed
        self.ck_custom.Checked += self._on_controle_previa_changed
        self.ck_custom.Unchecked += self._on_controle_previa_changed
        self.ck_guarnicao.Checked += self._on_controle_previa_changed
        self.ck_guarnicao.Unchecked += self._on_controle_previa_changed
        self.ck_pingadeira.Checked += self._on_controle_previa_changed
        self.ck_pingadeira.Unchecked += self._on_controle_previa_changed

        for tb in (
            self.tb_w, self.tb_h, self.tb_sill, self.tb_folha, self.tb_alt_mac,
            self.tb_bw, self.tb_bd, self.tb_gw, self.tb_ge, self.tb_bandeira_alt,
            self.tb_vw, self.tb_vh, self.tb_vp, self.tb_pivo, self.tb_pux,
            self.tb_grid_h, self.tb_grid_v, self.tb_mold_balc, self.tb_dir,
        ):
            tb.TextChanged += self._on_texto_changed

        self.btn_dir.Click += self._on_dir
        self.btn_cancel.Click += self._on_cancel
        self.btn_ok.Click += self._on_ok

    def _construir_amostras_acabamento(self):
        if WpfButton is None or WpfBorder is None or SolidColorBrush is None:
            return
        self.pnl_amostras_acab.Children.Clear()
        self._botoes_acab = []
        for idx, (_, lbl, rgb) in enumerate(ACABAMENTOS_COR):
            btn = WpfButton()
            btn.Width = 30
            btn.Height = 30
            btn.Margin = WpfThickness(0, 0, 8, 2)
            btn.Padding = WpfThickness(0)
            btn.Cursor = WpfCursors.Hand
            btn.ToolTip = lbl
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(rgb[0]), Byte(rgb[1]), Byte(rgb[2])))
            btn.BorderThickness = WpfThickness(2)
            btn.Tag = idx
            btn.Click += self._on_clique_acabamento
            self.pnl_amostras_acab.Children.Add(btn)
            self._botoes_acab.append(btn)
        self._atualizar_destaque_acabamentos()

    def _atualizar_destaque_acabamentos(self):
        if SolidColorBrush is None or WpfColor is None:
            return
        for idx, btn in enumerate(self._botoes_acab):
            if idx == self._acab_idx:
                btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
                btn.BorderThickness = WpfThickness(3)
            else:
                btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
                btn.BorderThickness = WpfThickness(1.5)
        self.lbl_acab_atual.Text = ACABAMENTOS_COR[self._acab_idx][1]

    def _on_clique_acabamento(self, sender, e):
        try:
            self._acab_idx = int(sender.Tag)
        except Exception:
            return
        self._atualizar_destaque_acabamentos()
        self._atualizar_cabecalho_modelo()
        self._atualizar_resumo_e_previa()

    def _sincronizar_defaults_modelo(self):
        from Snippets import _esquadrias_preview as _prev
        self._suspend_events = True
        try:
            if self._cat_atual == "janela":
                espec = _obter_espec_janela(self._modelo_key)
                self.ck_pingadeira.IsChecked = bool(espec.get("pingadeira_padrao", False))
                self.tb_bd.Text = u"{:.1f}".format(float(espec["prof_marco_cm"])).replace(u".", u",")
                if espec.get("bandeira"):
                    self.tb_bandeira_alt.Text = unicode(int(round(espec.get("bandeira_alt_cm", 40.0))))
            else:
                if _parse_float_br(self.tb_bd.Text, 15.0) < 12.0:
                    self.tb_bd.Text = u"15,0"
            if not bool(self.ck_custom.IsChecked):
                w_def, h_def = _prev._medida_padrao_modelo_cm(self._cat_atual, self._modelo_key)
                self.tb_w.Text = unicode(int(round(w_def)))
                self.tb_h.Text = unicode(int(round(h_def)))
        finally:
            self._suspend_events = False

    def _selecionar_categoria(self, cat):
        if cat == self._cat_atual:
            return
        self._cat_atual = cat
        self._grupo_galeria = u"Todos"
        chaves = [m[0] for m in (PORTA_MODELOS if cat == "porta" else JANELA_MODELOS)]
        if self._modelo_key not in chaves:
            self._modelo_key = chaves[0]
        self._sincronizar_defaults_modelo()
        self._atualizar_estados_campos()
        self._atualizar_cabecalho_modelo()
        self._atualizar_estilos_pilulas()
        self._atualizar_resumo_e_previa()
        if self.brd_galeria_modelos.Visibility == WpfVisibility.Visible:
            self._popular_galeria_modelos()

    def _selecionar_modelo(self, cat, modelo_key):
        self._cat_atual = cat
        self._modelo_key = modelo_key
        self._sincronizar_defaults_modelo()
        self.brd_galeria_modelos.Visibility = WpfVisibility.Collapsed
        self.scr_formulario.Visibility = WpfVisibility.Visible
        self._atualizar_estados_campos()
        self._atualizar_cabecalho_modelo()
        self._atualizar_estilos_pilulas()
        self._atualizar_resumo_e_previa()

    def _modelo_atual(self):
        return self._modelo_key

    def _lista_ferragens_modelo(self, mod):
        if mod == "pivotante":
            return PUXADOR_TIPOS
        if mod in ("correr", "correr_2f", "balcao_correr_2f", "camarao_2f", "camarao_4f"):
            return CONCHA_TIPOS
        return FECHADURA_TIPOS

    def _popular_ferragens(self, mod):
        idx_ant = self.cb_macaneta.SelectedIndex
        if idx_ant >= 0:
            self._mac_idx_pref = idx_ant
        self._suspend_events = True
        try:
            self.cb_macaneta.Items.Clear()
            lista_f = self._lista_ferragens_modelo(mod)
            for _, lbl_f in lista_f:
                self.cb_macaneta.Items.Add(lbl_f)
            self.cb_macaneta.SelectedIndex = max(0, min(len(lista_f) - 1, self._mac_idx_pref))
        finally:
            self._suspend_events = False

    def _atualizar_estados_campos(self):
        from Snippets import _esquadrias_preview as _prev
        eh_porta = (self._cat_atual == "porta")
        mod = self._modelo_atual()
        espec_j = _obter_espec_janela(mod) if not eh_porta else None
        tem_band = bool(espec_j and espec_j.get("bandeira") in ("superior", "inferior"))

        if WpfVisibility is not None:
            vis_p = WpfVisibility.Visible if eh_porta else WpfVisibility.Collapsed
            vis_j = WpfVisibility.Visible if not eh_porta else WpfVisibility.Collapsed
            self.pnl_folha_mac.Visibility = vis_p
            self.pnl_ferragem.Visibility = vis_p
            self.pnl_guarnicao.Visibility = WpfVisibility.Visible
            self.pnl_peitoril.Visibility = vis_j
            self.pnl_janela_opcoes.Visibility = vis_j
            self.pnl_bandeira.Visibility = WpfVisibility.Visible if tem_band else WpfVisibility.Collapsed
            self.pnl_visor.Visibility = WpfVisibility.Visible if (eh_porta and mod == "visor") else WpfVisibility.Collapsed
            self.pnl_pivotante.Visibility = WpfVisibility.Visible if (eh_porta and mod == "pivotante") else WpfVisibility.Collapsed
            self.pnl_balcao.Visibility = WpfVisibility.Visible if (eh_porta and mod in ("balcao_giro_2f", "balcao_correr_2f")) else WpfVisibility.Collapsed
            self.pnl_abertura_previa.Visibility = WpfVisibility.Collapsed if (not eh_porta and mod == "fixa") else WpfVisibility.Visible

        self.ck_guarnicao.Content = u"Guarnição (Larg × Esp cm):" if eh_porta else u"Guarnição Int. (Larg × Esp):"
        self.lbl_marco_dim.Text = u"Marco: Esp. × Larg. Forra (cm):" if eh_porta else u"Marco: Esp. × Profund. (cm):"
        if tem_band:
            self.lbl_bandeira.Text = u"Altura Bandeira Sup. (cm):" if espec_j.get("bandeira") == "superior" else u"Altura Bandeira Inf. (cm):"
        self.tb_alt_mac.IsEnabled = eh_porta
        if eh_porta:
            self._popular_ferragens(mod)
        self.ck_cat_padrao.Content = _prev.formatar_rotulo_catalogo_padrao(self._cat_atual, mod)

    def _atualizar_cabecalho_modelo(self):
        from Snippets import _esquadrias_preview as _prev
        cor_rgb = ACABAMENTOS_COR[self._acab_idx][2]
        titulo = self._modelo_key
        grupo = u"Esquadrias"
        for cat_i, key_i, tit_i, _, grp_i in _prev.CATALOGO_ESQUADRIAS_GALERIA:
            if cat_i == self._cat_atual and key_i == self._modelo_key:
                titulo = tit_i
                grupo = grp_i
                break
        self.lbl_modelo_atual.Text = titulo
        self.lbl_modelo_grupo.Text = u"{} · Clique para escolher na galeria visual".format(grupo)
        try:
            png = _prev.gerar_miniatura_modelo_png(self._cat_atual, self._modelo_key, cor_rgb=cor_rgb, tamanho_px=64)
            bmp = _bytes_png_para_bitmap_wpf_esq(png)
            if bmp is not None:
                self.img_modelo_atual.Source = bmp
        except Exception:
            pass

    def _aplicar_estilo_pilula(self, btn, ativo, eh_header=False):
        if btn is None or WpfColor is None or SolidColorBrush is None:
            return
        if ativo:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
        elif eh_header:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(30), Byte(41), Byte(59)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
        else:
            btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
            btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))

    def _atualizar_estilos_pilulas(self):
        self._aplicar_estilo_pilula(self.btn_cat_porta, self._cat_atual == "porta", eh_header=True)
        self._aplicar_estilo_pilula(self.btn_cat_janela, self._cat_atual == "janela", eh_header=True)
        self._aplicar_estilo_pilula(self.btn_prev_elev, self._modo_previa == "elevacao")
        self._aplicar_estilo_pilula(self.btn_prev_planta, self._modo_previa == "planta")
        self._aplicar_estilo_pilula(self.btn_prev_3d, self._modo_previa == "3d")

        if WpfVisibility is not None:
            eh_3d = (self._modo_previa == "3d")
            self.img_previa.Visibility = WpfVisibility.Collapsed if eh_3d else WpfVisibility.Visible
            self.pnl_viewport_3d.Visibility = WpfVisibility.Visible if eh_3d else WpfVisibility.Collapsed
            self.btn_reset_3d.Visibility = WpfVisibility.Visible if eh_3d else WpfVisibility.Collapsed

    def _definir_modo_previa(self, modo):
        self._modo_previa = modo
        self._atualizar_estilos_pilulas()
        self._atualizar_resumo_e_previa()

    def _on_reset_3d(self, s, e):
        if self._vp3d_ctrl is not None:
            self._vp3d_ctrl.resetar_camera()

    def _on_abrir_galeria(self, s, e):
        self._popular_galeria_modelos()
        self.scr_formulario.Visibility = WpfVisibility.Collapsed
        self.brd_galeria_modelos.Visibility = WpfVisibility.Visible

    def _on_fechar_galeria(self, s, e):
        self.brd_galeria_modelos.Visibility = WpfVisibility.Collapsed
        self.scr_formulario.Visibility = WpfVisibility.Visible

    def _on_busca_modelo_changed(self, s, e):
        self._popular_galeria_modelos()

    def _popular_galeria_modelos(self):
        if WpfButton is None or WpfStackPanel is None or WpfTextBlock is None or WpfWrapPanel is None:
            return
        from Snippets import _esquadrias_preview as _prev

        grupos = [
            u"Todos",
            u"Portas de Giro",
            u"Porta Pivotante",
            u"Portas de Correr",
            u"Portas Camarão",
            u"Portas Balcão",
            u"Janelas de Correr",
            u"Janelas Maxim-ar",
            u"Janelas de Giro",
            u"Outras Janelas",
        ]
        self.pnl_filtros_grupo.Children.Clear()
        for grp in grupos:
            b = WpfButton()
            b.Content = grp
            b.Margin = WpfThickness(0, 0, 6, 6)
            b.Padding = WpfThickness(10, 4, 10, 4)
            b.FontSize = 11
            b.Cursor = WpfCursors.Hand
            b.Tag = grp
            self._aplicar_estilo_pilula(b, grp == self._grupo_galeria)
            b.Click += self._on_filtro_grupo_click
            self.pnl_filtros_grupo.Children.Add(b)

        termo = _sem_acentos_lower(unicode(self.txt_busca_modelo.Text or u"").strip())
        cor_rgb = ACABAMENTOS_COR[self._acab_idx][2]
        self.pnl_cards_galeria.Children.Clear()

        por_grupo = {}
        ordem_grupos = []
        for cat_i, key_i, tit_i, sub_i, grp_i in _prev.CATALOGO_ESQUADRIAS_GALERIA:
            if self._grupo_galeria != u"Todos" and grp_i != self._grupo_galeria:
                continue
            alvo_busca = _sem_acentos_lower(u"{} {} {}".format(tit_i, sub_i, grp_i))
            if termo and termo not in alvo_busca:
                continue
            if grp_i not in por_grupo:
                por_grupo[grp_i] = []
                ordem_grupos.append(grp_i)
            por_grupo[grp_i].append((cat_i, key_i, tit_i, sub_i))

        for grp_nome in ordem_grupos:
            hdr = WpfTextBlock()
            hdr.Text = grp_nome.upper()
            hdr.FontSize = 11
            hdr.FontWeight = WpfFontWeights.Bold
            hdr.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
            hdr.Margin = WpfThickness(0, 6, 0, 6)
            self.pnl_cards_galeria.Children.Add(hdr)

            wrap = WpfWrapPanel()
            for cat_i, key_i, tit_i, sub_i in por_grupo[grp_nome]:
                ativo = (cat_i == self._cat_atual and key_i == self._modelo_key)
                btn = WpfButton()
                btn.Width = 172
                btn.Margin = WpfThickness(0, 0, 8, 8)
                btn.Padding = WpfThickness(8)
                btn.Cursor = WpfCursors.Hand
                btn.HorizontalContentAlignment = WpfHAlign.Stretch
                btn.Tag = (cat_i, key_i)
                if ativo:
                    btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(240), Byte(249), Byte(255)))
                    btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
                    btn.BorderThickness = WpfThickness(2)
                else:
                    btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
                    btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
                    btn.BorderThickness = WpfThickness(1)

                sp = WpfStackPanel()
                brd_img = WpfBorder()
                brd_img.Height = 76
                brd_img.CornerRadius = WpfCornerRadius(6)
                brd_img.Background = SolidColorBrush(WpfColor.FromRgb(Byte(248), Byte(250), Byte(252)))
                brd_img.Margin = WpfThickness(0, 0, 0, 6)
                img = WpfImage()
                img.Stretch = WpfStretch.Uniform
                try:
                    png = _prev.gerar_miniatura_modelo_png(cat_i, key_i, cor_rgb=cor_rgb, tamanho_px=72)
                    bmp = _bytes_png_para_bitmap_wpf_esq(png)
                    if bmp is not None:
                        img.Source = bmp
                except Exception:
                    pass
                brd_img.Child = img
                sp.Children.Add(brd_img)

                t1 = WpfTextBlock()
                t1.Text = tit_i
                t1.FontSize = 12
                t1.FontWeight = WpfFontWeights.SemiBold
                t1.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
                t1.TextWrapping = WpfTextWrap.Wrap
                sp.Children.Add(t1)

                t2 = WpfTextBlock()
                t2.Text = sub_i
                t2.FontSize = 10
                t2.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
                t2.TextWrapping = WpfTextWrap.Wrap
                t2.Margin = WpfThickness(0, 2, 0, 0)
                sp.Children.Add(t2)

                btn.Content = sp
                btn.Click += self._on_card_modelo_click
                wrap.Children.Add(btn)
            self.pnl_cards_galeria.Children.Add(wrap)

    def _on_filtro_grupo_click(self, sender, e):
        try:
            self._grupo_galeria = unicode(sender.Tag)
            self._popular_galeria_modelos()
        except Exception:
            pass

    def _on_card_modelo_click(self, sender, e):
        try:
            cat_i, key_i = sender.Tag
            self._selecionar_modelo(cat_i, key_i)
        except Exception:
            pass

    def _on_abertura_changed(self, s, e):
        if self._suspend_events:
            return
        self._atualizar_resumo_e_previa()

    def _on_controle_previa_changed(self, s, e):
        if self._suspend_events:
            return
        self._atualizar_resumo_e_previa()

    def _on_texto_changed(self, s, e):
        self._agendar_previa()

    def _coletar_opcoes_ui(self, exigir_tipos=False):
        cat = self._cat_atual
        modelo = self._modelo_atual()
        idx_ac = self._acab_idx
        _, nome_mat, cor_rgb = ACABAMENTOS_COR[idx_ac]
        lista_ferr = self._lista_ferragens_modelo(modelo) if cat == "porta" else FECHADURA_TIPOS
        idx_mac = max(0, min(len(lista_ferr) - 1, int(self.cb_macaneta.SelectedIndex)))
        fmt_mac = lista_ferr[idx_mac][0]

        from Snippets import _esquadrias_preview as _prev
        tipos = []
        if bool(self.ck_cat_padrao.IsChecked):
            tipos.extend(_prev._catalogo_padrao_tipos(cat, modelo))

        w_cm = _parse_float_br(self.tb_w.Text, 80.0)
        h_cm = _parse_float_br(self.tb_h.Text, 210.0)
        usar_custom = bool(self.ck_custom.IsChecked)
        if usar_custom:
            if w_cm <= 20.0 or h_cm <= 20.0:
                if exigir_tipos:
                    forms.alert(u"Informe largura e altura personalizadas válidas (> 20 cm).", title=u"Aviso")
                    return None
            else:
                w_c = w_cm / 100.0
                h_c = h_cm / 100.0
                if (w_c, h_c) not in tipos:
                    tipos.append((w_c, h_c))

        if exigir_tipos and not tipos:
            forms.alert(u"Marque o catálogo padrão ou a medida personalizada.", title=u"Aviso")
            return None

        out_dir = unicode(self.tb_dir.Text or u"").strip() or DEFAULT_OUT_DIR
        sill_cm = max(0.0, _parse_float_br(self.tb_sill.Text, 110.0))
        alt_mac_cm = max(75.0, _parse_float_br(self.tb_alt_mac.Text, 110.0))
        return {
            "cat": cat,
            "modelo": modelo,
            "acab_idx": idx_ac,
            "mac_idx": idx_mac,
            "formato_macaneta": fmt_mac,
            "nome_mat": nome_mat,
            "cor_rgb": cor_rgb,
            "tipos": tipos,
            "usar_custom": usar_custom,
            "w_cm": w_cm,
            "h_cm": h_cm,
            "sill_cm": sill_cm,
            "w_custom_cm": w_cm,
            "h_custom_cm": h_cm,
            "sill_m": sill_cm / 100.0,
            "folha_cm": max(2.5, _parse_float_br(self.tb_folha.Text, 3.5)),
            "alt_mac_cm": alt_mac_cm,
            "alt_macaneta_m": alt_mac_cm / 100.0,
            "batente_cm": max(2.0, _parse_float_br(self.tb_bw.Text, 3.0)),
            "prof_batente_cm": max(4.5 if cat == "janela" else 6.0, _parse_float_br(self.tb_bd.Text, 10.0 if cat == "janela" else 15.0)),
            "guarnicao": bool(self.ck_guarnicao.IsChecked),
            "guarn_larg_cm": max(2.0, _parse_float_br(self.tb_gw.Text, 4.0)),
            "guarn_esp_cm": max(0.5, _parse_float_br(self.tb_ge.Text, 1.0)),
            "tem_pingadeira": bool(self.ck_pingadeira.IsChecked),
            "bandeira_alt_cm": max(15.0, _parse_float_br(self.tb_bandeira_alt.Text, 40.0)),
            "visor_larg_cm": max(18.0, _parse_float_br(self.tb_vw.Text, 45.0)),
            "visor_alt_cm": max(20.0, _parse_float_br(self.tb_vh.Text, 55.0)),
            "visor_peit_cm": max(30.0, _parse_float_br(self.tb_vp.Text, 135.0)),
            "visor_mold_cm": 2.0,
            "frisos_qtd": 5,
            "friso_larg_cm": 1.0,
            "recuo_pivo_cm": max(6.0, _parse_float_br(self.tb_pivo.Text, 15.0)),
            "puxador_comp_cm": max(40.0, _parse_float_br(self.tb_pux.Text, 100.0)),
            "grid_cols": max(1, int(round(_parse_float_br(self.tb_grid_h.Text, 2.0)))),
            "grid_rows": max(1, int(round(_parse_float_br(self.tb_grid_v.Text, 5.0)))),
            "balcao_mold_cm": max(4.0, _parse_float_br(self.tb_mold_balc.Text, 10.0)),
            "balcao_trav_cm": 4.0,
            "out_dir": out_dir,
            "inserir": bool(self.ck_inserir.IsChecked),
        }

    def _atualizar_resumo_e_previa(self):
        try:
            from Snippets import _esquadrias_preview as _prev
            op = self._coletar_opcoes_ui(exigir_tipos=False)
            res = _prev.montar_resumo_criacao(op["cat"], op["modelo"], op["tipos"], op)
            self.lbl_resumo_familia.Text = res["nome_familia"]
            self.lbl_resumo_tipos.Text = res["tipos_texto"]
            self.lbl_badge_tipos.Text = u"{} tipo{}".format(res["qtd_tipos"], u"s" if res["qtd_tipos"] != 1 else u"")
            self.lbl_resumo_arq.Text = res["arquitetura"]
            self.lbl_resumo_pasta.Text = res["pasta"]

            ab_frac = max(0.0, min(1.0, float(self.sld_abertura.Value) / 100.0))
            cena = _prev.coletar_cena_esquadria(op["cat"], op["modelo"], op, abertura_frac=ab_frac)
            self.lbl_abertura_val.Text = cena["rotulo_abertura"]

            if self._modo_previa == "3d":
                if self._vp3d_ctrl is not None:
                    self._vp3d_ctrl.definir_cena(
                        cena["solidos_3d"],
                        centro_alvo=cena["centro_3d"],
                        distancia_padrao=cena["dist_3d"],
                    )
            elif self._modo_previa == "planta":
                png = _prev.renderizar_planta_2d_png(cena, largura_px=420, altura_px=350)
                bmp = _bytes_png_para_bitmap_wpf_esq(png)
                if bmp is not None:
                    self.img_previa.Source = bmp
            else:
                png = _prev.renderizar_elevacao_png(cena, largura_px=420, altura_px=350)
                bmp = _bytes_png_para_bitmap_wpf_esq(png)
                if bmp is not None:
                    self.img_previa.Source = bmp
        except Exception:
            pass

    def _on_dir(self, s, e):
        dlg = FolderBrowserDialog()
        if os.path.isdir(unicode(self.tb_dir.Text or u"")):
            dlg.SelectedPath = unicode(self.tb_dir.Text)
        if dlg.ShowDialog() == WinFormsDialogResult.OK:
            self.tb_dir.Text = unicode(dlg.SelectedPath)

    def _on_cancel(self, s, e):
        self.Close()

    def _on_ok(self, s, e):
        op = self._coletar_opcoes_ui(exigir_tipos=True)
        if op is None:
            return
        self.resultado = op
        self.confirmado = True
        self.Close()


class _FamLoadOpts(IFamilyLoadOptions):
    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        source.Value = FamilySource.Family
        overwriteParameterValues.Value = True
        return True


def run_gerador_esquadrias(prefs_override=None):
    _init_ctx()
    prefs = _carregar_prefs()
    if isinstance(prefs_override, dict):
        prefs.update(prefs_override)
    win = GeradorEsquadriasWindow(prefs)
    win.ShowDialog()
    if not win.confirmado:
        return

    op = win.resultado
    receita_esq = {
        "eg_cat": 0 if op["cat"] == "porta" else 1,
        "eg_modelo": op["modelo"],
        "eg_acab": op["acab_idx"],
        "eg_mac": op["mac_idx"],
        "eg_dir": op["out_dir"],
        "eg_w": unicode(int(round(op.get("w_custom_cm", 80.0)))),
        "eg_h": unicode(int(round(op.get("h_custom_cm", 210.0)))),
        "eg_sill": unicode(int(round(op.get("sill_m", 1.10) * 100.0))),
        "eg_folha": u"{:.1f}".format(op["folha_cm"]).replace(u".", u","),
        "eg_hmac": unicode(int(round(op["alt_macaneta_m"] * 100.0))),
        "eg_bw": u"{:.1f}".format(op["batente_cm"]).replace(u".", u","),
        "eg_bd": u"{:.1f}".format(op["prof_batente_cm"]).replace(u".", u","),
        "eg_guarn": op["guarnicao"],
        "eg_gw": u"{:.1f}".format(op["guarn_larg_cm"]).replace(u".", u","),
        "eg_ge": u"{:.1f}".format(op["guarn_esp_cm"]).replace(u".", u","),
        "eg_vw": unicode(int(round(op["visor_larg_cm"]))),
        "eg_vh": unicode(int(round(op["visor_alt_cm"]))),
        "eg_vp": unicode(int(round(op["visor_peit_cm"]))),
        "eg_pivo": unicode(int(round(op["recuo_pivo_cm"]))),
        "eg_pux": unicode(int(round(op["puxador_comp_cm"]))),
        "eg_grid_cols": unicode(int(op.get("grid_cols", 2))),
        "eg_grid_rows": unicode(int(op.get("grid_rows", 5))),
        "eg_balcao_mold": unicode(int(round(op.get("balcao_mold_cm", 10.0)))),
        "eg_ping": bool(op.get("tem_pingadeira", False)),
        "eg_bandeira_alt": unicode(int(round(op.get("bandeira_alt_cm", 40.0)))),
    }
    _salvar_prefs(receita_esq)

    app = doc.Application
    rft_path = _encontrar_rft(op["cat"], app=app)
    if not rft_path or not os.path.exists(rft_path):
        forms.alert(
            u"Template de família (.rft) não encontrado para '{}'. Verifique a pasta configurada em Opções do Revit (FamilyTemplatePath) ou em <Disco>:\\ProgramData\\Autodesk\\RVT <versão>\\Family Templates.".format(op["cat"]),
            title=u"Gerador de Esquadrias",
        )
        return

    rft_gen = _encontrar_rft("generico", app=app)

    if not os.path.isdir(op["out_dir"]):
        os.makedirs(op["out_dir"])

    modelo = op["modelo"]
    nome_fam = _nome_familia_esquadria(op["cat"], modelo)
    out_rfa = os.path.join(op["out_dir"], nome_fam + u".rfa")
    _construir_familia_rfa_multitipo(
        app, rft_path, out_rfa, op["cat"], modelo, op["tipos"], op, rft_gen=rft_gen
    )

    try:
        from Snippets._biblioteca_autobim import registrar_familia_catalogo, salvar_thumb_png
        from Snippets._esquadrias_preview import coletar_cena_esquadria, renderizar_elevacao_png
        cena_p = coletar_cena_esquadria(op["cat"], modelo, op=op, abertura_frac=0.0)
        png_e = renderizar_elevacao_png(cena_p, largura_px=240, altura_px=180)
        thumb_p = salvar_thumb_png(out_rfa, png_e)
        nomes_tipos = [
            _nome_tipo_esquadria(t[0], t[1]) if isinstance(t, (tuple, list)) else unicode(t.get("nome") or u"")
            for t in (op.get("tipos") or [])
        ]
        nomes_tipos = [nm_t for nm_t in nomes_tipos if nm_t]
        dims_str = u", ".join(nomes_tipos[:2])
        if len(nomes_tipos) > 2:
            dims_str += u" (+{})".format(len(nomes_tipos) - 2)
        registrar_familia_catalogo(
            out_rfa,
            origem="esquadrias",
            categoria=u"Portas" if op["cat"] == "porta" else u"Janelas",
            tipo_produto=u"PORTA" if op["cat"] == "porta" else u"JANELA",
            fabricante=u"AutoBIM",
            modelo=modelo,
            dimensoes=dims_str,
            receita=receita_esq,
            thumb_path=thumb_p,
            titulo=nome_fam.replace(u"AutoBIM_", u"").replace(u"_", u" "),
        )
    except Exception:
        pass

    loaded_sym = None
    pref_sym = None
    with Transaction(doc, u"AutoBIM - Carregar Esquadrias") as t:
        _configurar_silenciador_avisos(t)
        t.Start()
        fam_ref = clr.Reference[Family]()
        if doc.LoadFamily(out_rfa, _FamLoadOpts(), fam_ref):
            fam = fam_ref.Value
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
                    nm_sym = _nome_elemento(sym)
                    if any(k in nm_sym for k in ("80x210", "100x210", "160x210", "150x120")):
                        pref_sym = sym
        if op["cat"] == "porta":
            _garantir_subcategoria_giro_tracejada(doc)
            _garantir_subcategoria_proj_abertura_tracejada(doc)
            try:
                cat_gm_doc = doc.Settings.Categories.get_Item(BuiltInCategory.OST_GenericModel)
                if cat_gm_doc is not None:
                    _garantir_subcategoria_giro_tracejada(doc, cat_pai=cat_gm_doc)
            except Exception:
                pass
        else:
            try:
                cat_win_doc = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Windows)
                if cat_win_doc is not None:
                    _garantir_subcategoria_proj_abertura_tracejada(doc, cat_pai=cat_win_doc)
            except Exception:
                pass
        t.Commit()

    alvo_sym = pref_sym if pref_sym is not None else loaded_sym
    if op["inserir"] and alvo_sym is not None:
        try:
            uidoc.PromptForFamilyInstancePlacement(alvo_sym)
        except Exception:
            pass

# -*- coding: utf-8 -*-
"""Paginação de Revestimento em Paredes (Fases 1, 2 e 3).

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
- Fase 1: parede plana vertical, validação de Model Pattern, alinhamento por
  piso acabado, canto ou eixo com deslocamento fino e prévia 2D ao vivo.
- Fase 2: continuidade entre paredes adjacentes (dobra de esquina com fase
  horizontal propagada e mesma cota vertical Z em um único TransactionGroup).
- Fase 3: referência a nichos/aberturas e otimizador automático anti-filetes.
"""

import json
import math
import os
import struct
import zlib

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("System.Drawing")
    clr.AddReference("PresentationFramework")
except Exception:
    pass

try:
    import System.Drawing as SD
    import System.Drawing.Drawing2D as SD2D
    import System.Drawing.Imaging as SDI
    from System.IO import MemoryStream
    HAS_SD = True
except Exception:
    SD = None
    SD2D = None
    SDI = None
    MemoryStream = None
    HAS_SD = False

try:
    from Autodesk.Revit.DB import (
        BoundingBoxXYZ,
        ElementId,
        ElementTransformUtils,
        FailureProcessingResult,
        FailureSeverity,
        FillPatternTarget,
        FilteredElementCollector,
        Floor,
        HostObjectUtils,
        IFailuresPreprocessor,
        InstanceVoidCutUtils,
        IntersectionResultArray,
        Line,
        PlanarFace,
        Reference,
        ReferenceArray,
        Transaction,
        TransactionGroup,
        TransactionStatus,
        Transform,
        ViewFamily,
        ViewFamilyType,
        ViewSection,
        Wall,
        XYZ,
    )
    from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
    HAS_REVIT = True
except Exception:
    BoundingBoxXYZ = None
    ElementId = None
    ElementTransformUtils = None
    FailureProcessingResult = None
    FailureSeverity = None
    FillPatternTarget = None
    FilteredElementCollector = None
    Floor = None
    HostObjectUtils = None
    InstanceVoidCutUtils = None
    IntersectionResultArray = None
    Line = None
    PlanarFace = None
    Reference = None
    ReferenceArray = None
    Transaction = None
    TransactionGroup = None
    TransactionStatus = None
    Transform = None
    ViewFamily = None
    ViewFamilyType = None
    ViewSection = None
    Wall = None
    XYZ = None
    ObjectType = None
    HAS_REVIT = False

    class IFailuresPreprocessor(object):
        pass

    class ISelectionFilter(object):
        pass

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._ui_theme as uit

try:
    reload(uit)
except Exception:
    pass

FT = 1.0 / 0.3048
FT_TO_M = 0.3048
FT_TO_CM = 30.48
CM_TO_FT = 0.01 * FT

# Modos Horizontais (Fase 1 + Fase 3)
MODO_HORIZ_ESQ = "canto_esquerdo"
MODO_HORIZ_CENTRO = "eixo_horizontal"
MODO_HORIZ_DIR = "canto_direito"
MODO_HORIZ_AB_ESQ = "abertura_esq"
MODO_HORIZ_AB_CENTRO = "abertura_centro"
MODO_HORIZ_AB_DIR = "abertura_dir"
MODOS_HORIZ = (
    MODO_HORIZ_ESQ,
    MODO_HORIZ_CENTRO,
    MODO_HORIZ_DIR,
    MODO_HORIZ_AB_ESQ,
    MODO_HORIZ_AB_CENTRO,
    MODO_HORIZ_AB_DIR,
)
ROTULOS_HORIZ = {
    MODO_HORIZ_ESQ: u"Canto esquerdo",
    MODO_HORIZ_CENTRO: u"Eixo (centralizado)",
    MODO_HORIZ_DIR: u"Canto direito",
    MODO_HORIZ_AB_ESQ: u"Borda esquerda do nicho/abertura",
    MODO_HORIZ_AB_CENTRO: u"Eixo do nicho/abertura",
    MODO_HORIZ_AB_DIR: u"Borda direita do nicho/abertura",
}

# Modos Verticais (Fase 1 + Fase 3)
MODO_VERT_PISO = "piso_acabado"
MODO_VERT_BASE = "base_parede"
MODO_VERT_CENTRO = "eixo_vertical"
MODO_VERT_TOPO = "topo_parede"
MODO_VERT_AB_BASE = "abertura_base"
MODO_VERT_AB_CENTRO = "abertura_centro_v"
MODO_VERT_AB_TOPO = "abertura_topo"
MODOS_VERT = (
    MODO_VERT_PISO,
    MODO_VERT_BASE,
    MODO_VERT_CENTRO,
    MODO_VERT_TOPO,
    MODO_VERT_AB_BASE,
    MODO_VERT_AB_CENTRO,
    MODO_VERT_AB_TOPO,
)
ROTULOS_VERT = {
    MODO_VERT_PISO: u"Piso acabado",
    MODO_VERT_BASE: u"Base da parede",
    MODO_VERT_CENTRO: u"Eixo (centralizado)",
    MODO_VERT_TOPO: u"Topo da parede",
    MODO_VERT_AB_BASE: u"Base do nicho/abertura",
    MODO_VERT_AB_CENTRO: u"Eixo do nicho/abertura",
    MODO_VERT_AB_TOPO: u"Topo do nicho/abertura",
}

# Modos de Esquina (Fase 2)
MODO_ESQUINA_CONTINUAR = "continuar_peca"
MODO_ESQUINA_REINICIAR = "reiniciar_esquina"
MODOS_ESQUINA = (MODO_ESQUINA_CONTINUAR, MODO_ESQUINA_REINICIAR)
ROTULOS_ESQUINA = {
    MODO_ESQUINA_CONTINUAR: u"Continuar peça dobrando na esquina",
    MODO_ESQUINA_REINICIAR: u"Reiniciar peça inteira na esquina",
}

SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_paginacao_parede_settings.json")


def carregar_preferencias():
    try:
        if os.path.isfile(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def salvar_preferencias(dados):
    try:
        atual = carregar_preferencias()
        if isinstance(dados, dict):
            atual.update(dados)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# =============================================================================
# FUNÇÕES PURAS — FASE 1, FASE 2 E FASE 3 (SEM REVIT / WPF)
# =============================================================================

def validar_face_e_padrao(info_face):
    """Valida se a face e sua hachura suportam paginação de parede."""
    if not isinstance(info_face, dict):
        return (False, u"Informações da face inválidas.")
    if not info_face.get("eh_planar", False):
        return (
            False,
            u"A face selecionada não é planar.\n\n"
            u"A Paginação de Revestimento suporta apenas paredes planas.",
        )
    if abs(float(info_face.get("normal_z", 1.0))) >= 0.05:
        return (
            False,
            u"A face selecionada não é vertical.\n\n"
            u"Selecione a face lateral plana de uma parede vertical.",
        )
    if not info_face.get("tem_material", False):
        return (
            False,
            u"A face selecionada não possui material associado.\n\n"
            u"Atribua um material com Hachura de Modelo (Model Pattern) e tente novamente.",
        )
    target = unicode(info_face.get("pattern_target") or u"").lower()
    if target != u"model":
        if target == u"drafting":
            return (
                False,
                u"O material '{0}' usa Hachura de Desenho (Drafting Pattern).\n\n"
                u"Apenas hachuras do tipo 'Modelo' (Model Pattern, ex.: 60×60, 80×80, réguas) "
                u"possuem origem real alinhável no Revit.".format(
                    unicode(info_face.get("material_nome") or u"selecionado")
                ),
            )
        return (
            False,
            u"O material '{0}' não possui Hachura de Modelo (Model Pattern) no primeiro plano da superfície.".format(
                unicode(info_face.get("material_nome") or u"selecionado")
            ),
        )
    if int(info_face.get("grid_count", 0)) <= 0:
        return (
            False,
            u"A hachura '{0}' não possui linhas de grade (FillGrids) alinháveis.".format(
                unicode(info_face.get("pattern_nome") or u"")
            ),
        )
    return (True, u"Hachura de modelo válida para paginação.")


def calcular_ponto_origem_parede(
    u_min,
    u_max,
    z_base,
    z_topo,
    z_piso,
    modo_h,
    modo_v,
    dx_ft=0.0,
    dz_ft=0.0,
    abertura_alvo=None,
):
    """Calcula (u_alvo, z_alvo) exato na face planar da parede."""
    u_min = float(u_min)
    u_max = float(u_max)
    z_base = float(z_base)
    z_topo = float(z_topo)

    ab = abertura_alvo if isinstance(abertura_alvo, dict) else None
    if modo_h == MODO_HORIZ_CENTRO:
        u_alvo = 0.5 * (u_min + u_max)
    elif modo_h == MODO_HORIZ_DIR:
        u_alvo = u_max
    elif modo_h == MODO_HORIZ_AB_ESQ and ab is not None:
        u_alvo = float(ab.get("u_ini", u_min))
    elif modo_h == MODO_HORIZ_AB_CENTRO and ab is not None:
        u_alvo = 0.5 * (float(ab.get("u_ini", u_min)) + float(ab.get("u_fim", u_max)))
    elif modo_h == MODO_HORIZ_AB_DIR and ab is not None:
        u_alvo = float(ab.get("u_fim", u_max))
    else:
        u_alvo = u_min

    if modo_v == MODO_VERT_PISO:
        z_alvo = float(z_piso) if z_piso is not None else z_base
    elif modo_v == MODO_VERT_CENTRO:
        z_alvo = 0.5 * (z_base + z_topo)
    elif modo_v == MODO_VERT_TOPO:
        z_alvo = z_topo
    elif modo_v == MODO_VERT_AB_BASE and ab is not None:
        z_alvo = float(ab.get("z_ini", z_base))
    elif modo_v == MODO_VERT_AB_CENTRO and ab is not None:
        z_alvo = 0.5 * (float(ab.get("z_ini", z_base)) + float(ab.get("z_fim", z_topo)))
    elif modo_v == MODO_VERT_AB_TOPO and ab is not None:
        z_alvo = float(ab.get("z_fim", z_topo))
    else:
        z_alvo = z_base

    return (u_alvo + float(dx_ft), z_alvo + float(dz_ft))


def calcular_deslocamento_eixo(dist, new_dist, tol=1e-3):
    """Classifica o deslocamento de teste de um eixo da hachura."""
    d = float(dist)
    nd = float(new_dist)
    t = float(tol)
    if abs(nd - (d * 0.5)) < t:
        return ("aproximou", -d)
    if abs(nd - (d * 1.5)) < t:
        return ("afastou", d)
    return (None, 0.0)


def calcular_origem_continuacao_esquina(
    dist_ate_esquina,
    mod_h,
    modo_esquina=MODO_ESQUINA_CONTINUAR,
    tol=1e-4,
):
    """Calcula a distância da próxima junta na parede seguinte após uma esquina."""
    m = max(1e-6, float(mod_h))
    if modo_esquina == MODO_ESQUINA_REINICIAR:
        return 0.0
    resto = float(dist_ate_esquina) % m
    if resto <= tol or (m - resto) <= tol:
        return 0.0
    return m - resto


def _dist_xy(p1, p2):
    dx = float(p1[0]) - float(p2[0])
    dy = float(p1[1]) - float(p2[1])
    return math.sqrt(dx * dx + dy * dy)


def planejar_cadeia_paredes(
    faces_info,
    modo_h,
    modo_v,
    dx_ft=0.0,
    dz_ft=0.0,
    modo_esquina=MODO_ESQUINA_CONTINUAR,
    abertura_alvo=None,
    tol_esquina_ft=1.0,
):
    """Planeja a origem (u_alvo, z_alvo) de 1 ou mais paredes em sequência.

    Mantém a cota vertical z0 única em toda a cadeia e, quando paredes
    consecutivas se encontram dentro de tol_esquina_ft, propaga a fase
    horizontal conforme modo_esquina.
    """
    if not faces_info:
        return []

    f0 = faces_info[0]
    u0, z0 = calcular_ponto_origem_parede(
        f0["u_min"],
        f0["u_max"],
        f0["z_base"],
        f0["z_topo"],
        f0.get("z_piso"),
        modo_h,
        modo_v,
        dx_ft=dx_ft,
        dz_ft=dz_ft,
        abertura_alvo=abertura_alvo,
    )
    plano = [{
        "indice": 0,
        "u_alvo": u0,
        "z_alvo": z0,
        "conexao": "origem",
    }]

    for i in range(1, len(faces_info)):
        prev_f = faces_info[i - 1]
        curr_f = faces_info[i]
        prev_u = plano[i - 1]["u_alvo"]
        mod_h_ft = max(1e-4, float(prev_f.get("mod_h_ft", 0.60 * FT)))

        p0_prev = prev_f.get("p_ini_xy")
        p1_prev = prev_f.get("p_fim_xy")
        p0_curr = curr_f.get("p_ini_xy")
        p1_curr = curr_f.get("p_fim_xy")

        melhor = None
        if p0_prev and p1_prev and p0_curr and p1_curr:
            pares = [
                (_dist_xy(p1_prev, p0_curr), "fim_prev", "ini_curr"),
                (_dist_xy(p1_prev, p1_curr), "fim_prev", "fim_curr"),
                (_dist_xy(p0_prev, p0_curr), "ini_prev", "ini_curr"),
                (_dist_xy(p0_prev, p1_curr), "ini_prev", "fim_curr"),
            ]
            pares.sort(key=lambda item: item[0])
            if pares[0][0] <= float(tol_esquina_ft):
                melhor = pares[0]

        if melhor is not None:
            _, lado_prev, lado_curr = melhor
            u_esq_prev = float(prev_f["u_max"]) if lado_prev == "fim_prev" else float(prev_f["u_min"])
            sentido_prev = 1.0 if lado_prev == "fim_prev" else -1.0
            dist_esq = (u_esq_prev - prev_u) * sentido_prev
            offset_esq = calcular_origem_continuacao_esquina(dist_esq, mod_h_ft, modo_esquina=modo_esquina)
            if lado_curr == "ini_curr":
                u_curr = float(curr_f["u_min"]) + offset_esq
            else:
                u_curr = float(curr_f["u_max"]) - offset_esq
            plano.append({
                "indice": i,
                "u_alvo": u_curr,
                "z_alvo": z0,
                "conexao": "esquina_continua",
            })
        else:
            u_curr, _ = calcular_ponto_origem_parede(
                curr_f["u_min"],
                curr_f["u_max"],
                curr_f["z_base"],
                curr_f["z_topo"],
                curr_f.get("z_piso"),
                modo_h,
                modo_v,
                dx_ft=dx_ft,
                dz_ft=0.0,
            )
            plano.append({
                "indice": i,
                "u_alvo": u_curr,
                "z_alvo": z0,
                "conexao": "isolada_mesmo_z",
            })

    return plano


def _gerar_linhas_grade(origem, limite, passo):
    if passo <= 1e-6 or limite <= 1e-6:
        return []
    k_ini = int(math.floor((0.0 - origem) / passo)) - 1
    k_fim = int(math.ceil((limite - origem) / passo)) + 1
    linhas = []
    for k in range(k_ini, k_fim + 1):
        val = origem + k * passo
        if 0.0 <= val <= limite + 1e-6:
            linhas.append(round(val, 4))
    return linhas


def calcular_grade_previa_2d(larg_m, alt_m, mod_h_m, mod_v_m, u_alvo_m, z_alvo_m):
    """Calcula as linhas de junta e diagnostica recortes para a prévia 2D."""
    larg = max(0.2, float(larg_m))
    alt = max(0.2, float(alt_m))
    mh = max(0.05, float(mod_h_m))
    mv = max(0.05, float(mod_v_m))
    uo = float(u_alvo_m)
    zo = float(z_alvo_m)

    lx = _gerar_linhas_grade(uo, larg, mh)
    lz = _gerar_linhas_grade(zo, alt, mv)

    def _pecas_info(linhas, limite, passo):
        bordas = [0.0]
        for v in linhas:
            if 1e-3 < v < limite - 1e-3:
                bordas.append(v)
        bordas.append(limite)
        inteiras = 0
        for i in range(len(bordas) - 1):
            tam = bordas[i + 1] - bordas[i]
            if abs(tam - passo) <= 0.01:
                inteiras += 1
        rec_ini = (len(bordas) >= 2) and (bordas[1] - bordas[0] < passo - 0.01)
        rec_fim = (len(bordas) >= 2) and (bordas[-1] - bordas[-2] < passo - 0.01)
        return (inteiras, rec_ini, rec_fim)

    ph, rec_e, rec_d = _pecas_info(lx, larg, mh)
    pv, rec_b, rec_t = _pecas_info(lz, alt, mv)

    return {
        "linhas_x": lx,
        "linhas_z": lz,
        "pecas_h_inteiras": ph,
        "pecas_v_inteiras": pv,
        "tem_recorte_esq": rec_e,
        "tem_recorte_dir": rec_d,
        "tem_recorte_base": rec_b,
        "tem_recorte_topo": rec_t,
    }


def _menor_faixa_na_borda(pos_borda, linhas, passo):
    """Retorna a menor distância não-nula de uma borda até a junta mais próxima."""
    melhor = passo
    for v in linhas:
        d = abs(v - pos_borda)
        if 0.005 < d < passo - 0.005:
            if d < melhor:
                melhor = d
    return melhor


def avaliar_menor_recorte(
    larg_m,
    alt_m,
    mod_h_m,
    mod_v_m,
    u_alvo_m,
    z_alvo_m,
    aberturas=None,
    limiar_filete=0.20,
):
    """Mede o menor recorte H/V nas bordas da parede e em nichos/aberturas."""
    larg = max(0.2, float(larg_m))
    alt = max(0.2, float(alt_m))
    mh = max(0.05, float(mod_h_m))
    mv = max(0.05, float(mod_v_m))
    grade = calcular_grade_previa_2d(larg, alt, mh, mv, u_alvo_m, z_alvo_m)

    lx = grade["linhas_x"]
    lz = grade["linhas_z"]

    def _medir_eixo(limite, linhas, passo, posicoes_ab):
        candidatos = []
        # Recorte inicial e final da parede
        bordas = [0.0]
        for v in linhas:
            if 1e-3 < v < limite - 1e-3:
                bordas.append(v)
        bordas.append(limite)
        if len(bordas) >= 2:
            for tam in (bordas[1] - bordas[0], bordas[-1] - bordas[-2]):
                if tam > 0.005:
                    candidatos.append(tam if tam < passo - 0.005 else passo)
        # Recortes junto às bordas de aberturas/nichos
        for pos in posicoes_ab:
            if 0.01 < pos < limite - 0.01:
                candidatos.append(_menor_faixa_na_borda(pos, linhas, passo))
        return min(candidatos) if candidatos else passo

    ab_x = []
    ab_z = []
    if aberturas:
        for ab in aberturas:
            if isinstance(ab, dict):
                ab_x.append(float(ab.get("u_ini_m", 0.0)))
                ab_x.append(float(ab.get("u_fim_m", 0.0)))
                ab_z.append(float(ab.get("z_ini_m", 0.0)))
                ab_z.append(float(ab.get("z_fim_m", 0.0)))

    min_h = _medir_eixo(larg, lx, mh, ab_x)
    min_v = _medir_eixo(alt, lz, mv, ab_z)
    lim_h = mh * float(limiar_filete)
    lim_v = mv * float(limiar_filete)

    tem_fh = min_h < lim_h - 1e-4
    tem_fv = min_v < lim_v - 1e-4
    score = min(min_h / mh, min_v / mv) * 100.0 + (min_h / mh + min_v / mv) * 10.0

    return {
        "menor_recorte_h_m": round(min_h, 4),
        "menor_recorte_v_m": round(min_v, 4),
        "tem_filete_h": tem_fh,
        "tem_filete_v": tem_fv,
        "score": round(score, 3),
    }


def sugerir_melhor_origem_sem_filetes(
    larg_m,
    alt_m,
    mod_h_m,
    mod_v_m,
    z_piso_rel_m=0.0,
    aberturas=None,
    avaliar_cadeia=None,
):
    """Testa combinações práticas de origem e devolve a que maximiza o menor recorte."""
    larg = max(0.2, float(larg_m))
    alt = max(0.2, float(alt_m))
    mh = max(0.05, float(mod_h_m))
    mv = max(0.05, float(mod_v_m))

    cands_h = [
        (MODO_HORIZ_ESQ, 0.0),
        (MODO_HORIZ_DIR, 0.0),
        (MODO_HORIZ_CENTRO, 0.0),
        (MODO_HORIZ_CENTRO, 0.5 * mh * 100.0),
    ]
    cands_v = [
        (MODO_VERT_PISO, 0.0),
        (MODO_VERT_BASE, 0.0),
        (MODO_VERT_TOPO, 0.0),
        (MODO_VERT_CENTRO, 0.0),
        (MODO_VERT_CENTRO, 0.5 * mv * 100.0),
    ]

    melhor_h = None
    for m_h, dx_cm in cands_h:
        u_m, _ = calcular_ponto_origem_parede(
            0.0, larg, 0.0, alt, z_piso_rel_m, m_h, MODO_VERT_PISO, dx_ft=dx_cm * 0.01
        )
        if avaliar_cadeia is None:
            av = avaliar_menor_recorte(larg, alt, mh, mv, u_m, 0.0, aberturas=aberturas)
            chave = (not av["tem_filete_h"], av["menor_recorte_h_m"] / mh)
        else:
            chave = avaliar_cadeia(m_h, dx_cm, MODO_VERT_PISO, 0.0, "h")
        if melhor_h is None or chave > melhor_h[0]:
            melhor_h = (chave, m_h, round(dx_cm, 1))

    melhor_v = None
    for m_v, dz_cm in cands_v:
        _, z_m = calcular_ponto_origem_parede(
            0.0, larg, 0.0, alt, z_piso_rel_m, MODO_HORIZ_ESQ, m_v, dz_ft=dz_cm * 0.01
        )
        if avaliar_cadeia is None:
            av = avaliar_menor_recorte(larg, alt, mh, mv, 0.0, z_m, aberturas=aberturas)
            chave = (not av["tem_filete_v"], av["menor_recorte_v_m"] / mv)
        else:
            chave = avaliar_cadeia(melhor_h[1], melhor_h[2], m_v, dz_cm, "v")
        if melhor_v is None or chave > melhor_v[0]:
            melhor_v = (chave, m_v, round(dz_cm, 1))

    u_best, z_best = calcular_ponto_origem_parede(
        0.0,
        larg,
        0.0,
        alt,
        z_piso_rel_m,
        melhor_h[1],
        melhor_v[1],
        dx_ft=melhor_h[2] * 0.01,
        dz_ft=melhor_v[2] * 0.01,
    )
    av_final = avaliar_menor_recorte(larg, alt, mh, mv, u_best, z_best, aberturas=aberturas)
    return {
        "modo_h": melhor_h[1],
        "dx_cm": melhor_h[2],
        "modo_v": melhor_v[1],
        "dz_cm": melhor_v[2],
        "avaliacao": av_final,
    }


def _png_minimo_fallback(w, h, rgb=(248, 250, 252)):
    linha = b"\x00" + bytes(bytearray(rgb) * w)
    raw = linha * h

    def _chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 6))
        + _chunk(b"IEND", b"")
    )


def renderizar_previa_parede_png(dados):
    """Renderiza prévia 2D da elevação da parede com grade, aberturas e origem."""
    larg_m = max(0.5, float(dados.get("larg_m", 3.60)))
    alt_m = max(0.5, float(dados.get("alt_m", 2.70)))
    mod_h_m = max(0.05, float(dados.get("mod_h_m", 0.60)))
    mod_v_m = max(0.05, float(dados.get("mod_v_m", 0.60)))
    z_piso_rel_m = float(dados.get("z_piso_rel_m", 0.0))
    modo_h = dados.get("modo_h", MODO_HORIZ_ESQ)
    modo_v = dados.get("modo_v", MODO_VERT_PISO)
    dx_cm = float(dados.get("dx_cm", 0.0))
    dz_cm = float(dados.get("dz_cm", 0.0))
    aberturas = dados.get("aberturas") or []
    ab_alvo = dados.get("abertura_alvo")

    origem = dados.get("origem_m")
    if origem is None:
        origem = calcular_ponto_origem_parede(
            0.0, larg_m, 0.0, alt_m, z_piso_rel_m, modo_h, modo_v,
            dx_ft=dx_cm * 0.01, dz_ft=dz_cm * 0.01, abertura_alvo=ab_alvo,
        )
    u_alvo_m, z_alvo_m = origem
    grade = calcular_grade_previa_2d(larg_m, alt_m, mod_h_m, mod_v_m, u_alvo_m, z_alvo_m)
    av = avaliar_menor_recorte(larg_m, alt_m, mod_h_m, mod_v_m, u_alvo_m, z_alvo_m, aberturas=aberturas)

    resumo = u"H: {0} | V: {1} · Recorte mín.: {2:.0f}×{3:.0f} cm".format(
        ROTULOS_HORIZ.get(modo_h, modo_h),
        ROTULOS_VERT.get(modo_v, modo_v),
        av["menor_recorte_h_m"] * 100.0,
        av["menor_recorte_v_m"] * 100.0,
    )
    if dados.get("parede_num"):
        resumo = u"Parede {0} · {1} abertura(s) · {2}".format(dados["parede_num"], len(aberturas), resumo)
    if av["tem_filete_h"] or av["tem_filete_v"]:
        resumo += u" · ⚠ Filete (<20%)"
    if abs(dx_cm) >= 0.05 or abs(dz_cm) >= 0.05:
        resumo += u" · Δ({0:.1f}; {1:.1f}) cm".format(dx_cm, dz_cm).replace(u".", u",")

    W, H = 360, 260
    if not HAS_SD:
        return (_png_minimo_fallback(W, H), resumo)

    bmp = SD.Bitmap(W, H)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        pad_x, pad_top, pad_bot = 34, 24, 38
        area_w = float(W - 2 * pad_x)
        area_h = float(H - pad_top - pad_bot)
        escala = min(area_w / larg_m, area_h / alt_m)
        rw = larg_m * escala
        rh = alt_m * escala
        ox = pad_x + 0.5 * (area_w - rw)
        oy = pad_top + 0.5 * (area_h - rh)

        br_wall = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        g.FillRectangle(br_wall, float(ox), float(oy), float(rw), float(rh))
        br_wall.Dispose()

        pen_grid = SD.Pen(SD.Color.FromArgb(148, 163, 184), 1.0)
        for lx in grade["linhas_x"]:
            px = ox + lx * escala
            g.DrawLine(pen_grid, float(px), float(oy), float(px), float(oy + rh))
        for lz in grade["linhas_z"]:
            py = oy + rh - lz * escala
            g.DrawLine(pen_grid, float(ox), float(py), float(ox + rw), float(py))
        pen_grid.Dispose()

        # Aberturas / nichos
        if aberturas:
            br_ab = SD.SolidBrush(SD.Color.FromArgb(215, 226, 232, 240))
            pen_ab = SD.Pen(SD.Color.FromArgb(71, 85, 105), 1.5)
            pen_ab.DashStyle = SD2D.DashStyle.Dash
            for ab in aberturas:
                if not isinstance(ab, dict):
                    continue
                ax0 = ox + max(0.0, float(ab.get("u_ini_m", 0.0))) * escala
                ax1 = ox + min(larg_m, float(ab.get("u_fim_m", 0.0))) * escala
                az0 = oy + rh - max(0.0, float(ab.get("z_ini_m", 0.0))) * escala
                az1 = oy + rh - min(alt_m, float(ab.get("z_fim_m", 0.0))) * escala
                aw = max(2.0, ax1 - ax0)
                ah = max(2.0, az0 - az1)
                g.FillRectangle(br_ab, float(ax0), float(az1), float(aw), float(ah))
                g.DrawRectangle(pen_ab, float(ax0), float(az1), float(aw), float(ah))
            pen_ab.Dispose()
            br_ab.Dispose()

        if -0.05 <= z_piso_rel_m <= alt_m:
            py_piso = oy + rh - z_piso_rel_m * escala
            pen_piso = SD.Pen(SD.Color.FromArgb(22, 163, 74), 2.0)
            pen_piso.DashStyle = SD2D.DashStyle.Dash
            g.DrawLine(pen_piso, float(ox - 10), float(py_piso), float(ox + rw + 10), float(py_piso))
            pen_piso.Dispose()

        pen_b = SD.Pen(SD.Color.FromArgb(15, 23, 42), 2.0)
        g.DrawRectangle(pen_b, float(ox), float(oy), float(rw), float(rh))
        pen_b.Dispose()

        tx = ox + max(0.0, min(larg_m, u_alvo_m)) * escala
        ty = oy + rh - max(0.0, min(alt_m, z_alvo_m)) * escala
        pen_orig = SD.Pen(SD.Color.FromArgb(2, 132, 199), 2.0)
        g.DrawLine(pen_orig, float(ox), float(ty), float(ox + rw), float(ty))
        g.DrawLine(pen_orig, float(tx), float(oy), float(tx), float(oy + rh))
        pen_orig.Dispose()

        br_orig = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        g.FillEllipse(br_orig, float(tx - 5.0), float(ty - 5.0), 10.0, 10.0)
        br_orig.Dispose()

        fnt = uit.criar_fonte_sd(8.5) if hasattr(uit, "criar_fonte_sd") else SD.Font("Segoe UI", 8.5)
        br_txt = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
        g.DrawString(
            u"{0:.2f} m × {1:.2f} m".format(larg_m, alt_m).replace(u".", u","),
            fnt,
            br_txt,
            float(ox),
            float(oy + rh + 10),
        )
        br_txt.Dispose()
        fnt.Dispose()

        ms = MemoryStream()
        bmp.Save(ms, SDI.ImageFormat.Png)
        return (bytes(ms.ToArray()), resumo)
    finally:
        g.Dispose()
        bmp.Dispose()


def preparar_previas_cadeia(faces_info, plano):
    """Entrega a mesma origem usada na aplicação, em coordenadas locais da elevação."""
    previas = []
    for item in plano:
        idx = item["indice"]
        face = faces_info[idx]
        u_min, z_base = face["u_min"], face["z_base"]
        z_piso = face.get("z_piso")
        previas.append({
            "parede_num": idx + 1,
            "larg_m": (face["u_max"] - u_min) * FT_TO_M,
            "alt_m": (face["z_topo"] - z_base) * FT_TO_M,
            "mod_h_m": face.get("mod_h_m", 0.60),
            "mod_v_m": face.get("mod_v_m", 0.60),
            "z_piso_rel_m": ((z_piso if z_piso is not None else z_base) - z_base) * FT_TO_M,
            "origem_m": ((item["u_alvo"] - u_min) * FT_TO_M, (item["z_alvo"] - z_base) * FT_TO_M),
            "aberturas": face.get("aberturas", []),
        })
    return previas


# =============================================================================
# MOTOR REVIT
# =============================================================================

class _WallFaceFilter(ISelectionFilter):
    def AllowElement(self, elem):
        return isinstance(elem, Wall)

    def AllowReference(self, ref, pt):
        return True


class _SilentFailures(IFailuresPreprocessor):
    def PreprocessFailures(self, failuresAccessor):
        try:
            failures = failuresAccessor.GetFailureMessages()
            if not failures or len(failures) == 0:
                return FailureProcessingResult.Continue
            for f in failures:
                if f.GetSeverity() == FailureSeverity.Warning:
                    failuresAccessor.DeleteWarning(f)
                else:
                    return FailureProcessingResult.ProceedWithRollBack
        except Exception:
            pass
        return FailureProcessingResult.Continue


def _make_tx(doc, nome):
    t = Transaction(doc, nome)
    fho = t.GetFailureHandlingOptions()
    fho.SetFailuresPreprocessor(_SilentFailures())
    fho.SetClearAfterRollback(True)
    t.SetFailureHandlingOptions(fho)
    return t


def _estimar_modulos_fill_grids(grids):
    esp_vals = []
    for g in grids:
        try:
            off = float(g.Offset)
            if off > 1e-4:
                esp_vals.append(off * FT_TO_M)
        except Exception:
            pass
    if not esp_vals:
        return (0.60, 0.60)
    if len(esp_vals) == 1:
        return (esp_vals[0], esp_vals[0])
    return (esp_vals[0], esp_vals[1])


def obter_info_face_parede(doc, wall, face_ref):
    """Extrai geometria, extremidades XY, material, padrão e StableRepresentation."""
    info = {
        "eh_planar": False,
        "normal_z": 1.0,
        "tem_material": False,
        "material_nome": u"",
        "pattern_target": u"",
        "pattern_nome": u"",
        "grid_count": 0,
        "mod_h_m": 0.60,
        "mod_v_m": 0.60,
        "mod_h_ft": 0.60 * FT,
        "u_min": 0.0,
        "u_max": 10.0,
        "z_base": 0.0,
        "z_topo": 9.0,
        "z_piso": None,
        "p_ini_xy": None,
        "p_fim_xy": None,
        "face_origin": None,
        "face_ref": face_ref,
        "normal": None,
        "u_vec": None,
        "stable_bases": [],
        "fill_grids": [],
        "wall": wall,
    }
    try:
        face_obj = wall.GetGeometryObjectFromReference(face_ref)
    except Exception:
        face_obj = None
    if not isinstance(face_obj, PlanarFace):
        return info

    normal = face_obj.FaceNormal.Normalize()
    info["eh_planar"] = True
    info["normal_z"] = float(normal.Z)
    info["normal"] = normal
    info["face_origin"] = face_obj.Origin

    u_vec = XYZ.BasisZ.CrossProduct(normal)
    if u_vec.GetLength() < 1e-6:
        u_vec = XYZ.BasisX
    else:
        u_vec = u_vec.Normalize()
    info["u_vec"] = u_vec

    u_vals = []
    z_vals = []
    try:
        for loop in face_obj.GetEdgesAsCurveLoops():
            for crv in loop:
                for pt in (crv.GetEndPoint(0), crv.GetEndPoint(1)):
                    v = pt - face_obj.Origin
                    u_vals.append(float(v.DotProduct(u_vec)))
                    z_vals.append(float(pt.Z))
    except Exception:
        pass
    if u_vals and z_vals:
        info["u_min"] = min(u_vals)
        info["u_max"] = max(u_vals)
        info["z_base"] = min(z_vals)
        info["z_topo"] = max(z_vals)
        p_ini = face_obj.Origin + u_vec * info["u_min"]
        p_fim = face_obj.Origin + u_vec * info["u_max"]
        info["p_ini_xy"] = (float(p_ini.X), float(p_ini.Y))
        info["p_fim_xy"] = (float(p_fim.X), float(p_fim.Y))

    try:
        s_rep = face_ref.ConvertToStableRepresentation(doc)
        if s_rep:
            info["stable_bases"].append(s_rep)
    except Exception:
        pass

    mat_id = face_obj.MaterialElementId
    if mat_id is None or mat_id == ElementId.InvalidElementId:
        return info
    mat = doc.GetElement(mat_id)
    if mat is None:
        return info
    info["tem_material"] = True
    info["material_nome"] = unicode(mat.Name or u"")

    pat_id = mat.SurfaceForegroundPatternId
    pat_el = doc.GetElement(pat_id) if (pat_id and pat_id != ElementId.InvalidElementId) else None
    if pat_el is None:
        return info

    fp = pat_el.GetFillPattern()
    info["pattern_nome"] = unicode(fp.Name or u"")
    if fp.Target == FillPatternTarget.Model:
        info["pattern_target"] = u"model"
    elif fp.Target == FillPatternTarget.Drafting:
        info["pattern_target"] = u"drafting"
    else:
        info["pattern_target"] = u"other"

    grids = list(fp.GetFillGrids())
    info["fill_grids"] = grids
    info["grid_count"] = len(grids)
    mh, mv = _estimar_modulos_fill_grids(grids)
    info["mod_h_m"] = mh
    info["mod_v_m"] = mv
    info["mod_h_ft"] = mh * FT
    return info


def detectar_z_piso_adjacente(doc, normal, pt_mid, z_base):
    """Procura o topo do piso acabado mais próximo à frente da face da parede."""
    px = pt_mid.X + normal.X * 0.25 * FT
    py = pt_mid.Y + normal.Y * 0.25 * FT
    z_min = float(z_base) - 0.15 * FT
    z_max = float(z_base) + 0.50 * FT
    melhor_z = None
    melhor_dist = 1e9
    raio = Line.CreateBound(XYZ(px, py, z_min), XYZ(px, py, z_max))
    for fl in FilteredElementCollector(doc).OfClass(Floor).WhereElementIsNotElementType():
        try:
            bb = fl.get_BoundingBox(None)
            if bb is None:
                continue
            if px < bb.Min.X - 0.05 or px > bb.Max.X + 0.05 or py < bb.Min.Y - 0.05 or py > bb.Max.Y + 0.05:
                continue
            if bb.Max.Z < z_min or bb.Min.Z > z_max:
                continue
            for ref in HostObjectUtils.GetTopFaces(fl):
                face = fl.GetGeometryObjectFromReference(ref)
                pontos = clr.Reference[IntersectionResultArray]()
                face.Intersect(raio, pontos)
                if pontos.Value is None:
                    continue
                for ponto in pontos.Value:
                    z = float(ponto.XYZPoint.Z)
                    d = abs(z - float(z_base))
                    if z_min <= z <= z_max and d < melhor_dist:
                        melhor_dist = d
                        melhor_z = z
        except Exception:
            continue
    if melhor_z is not None:
        return (melhor_z, True)
    return (float(z_base), False)


def _limites_arestas_de_corte(wall, info):
    """Projeta as arestas do recorte e ignora o perímetro externo da face."""
    face = wall.GetGeometryObjectFromReference(info["face_ref"])
    origin, u_vec = info["face_origin"], info["u_vec"]
    tol = 1e-4
    arestas = []
    for loop in face.GetEdgesAsCurveLoops():
        for curva in loop:
            pontos = list(curva.Tessellate())
            us = [float((p - origin).DotProduct(u_vec)) for p in pontos]
            zs = [float(p.Z) for p in pontos]
            u_ini, u_fim = min(us), max(us)
            z_ini, z_fim = min(zs), max(zs)
            if any(abs(u_ini - borda) < tol and abs(u_fim - borda) < tol
                   for borda in (info["u_min"], info["u_max"])):
                continue
            if any(abs(z_ini - borda) < tol and abs(z_fim - borda) < tol
                   for borda in (info["z_base"], info["z_topo"])):
                continue
            arestas.append((u_ini, u_fim, z_ini, z_fim))
    return arestas


def detectar_aberturas_na_face(doc, wall, info_face):
    """Detecta portas, janelas, nichos e aberturas hospedadas na parede."""
    aberturas = []
    if wall is None or info_face.get("face_origin") is None or info_face.get("u_vec") is None:
        return aberturas

    origin = info_face["face_origin"]
    u_vec = info_face["u_vec"]
    u_min = float(info_face["u_min"])
    z_base = float(info_face["z_base"])
    try:
        ins_ids = list(wall.FindInserts(True, True, False, False))
    except Exception:
        ins_ids = []
    vazios_ids = set()
    arestas_de_corte = []
    try:
        if InstanceVoidCutUtils.CanBeCutWithVoid(wall):
            vazios = list(InstanceVoidCutUtils.GetCuttingVoidInstances(wall))
            vazios_ids.update(vazios)
            ins_ids.extend(vazios)
        if vazios_ids:
            arestas_de_corte = _limites_arestas_de_corte(wall, info_face)
    except Exception:
        pass

    idx = 0
    vistos = set()
    for iid in ins_ids:
        if iid in vistos:
            continue
        vistos.add(iid)
        el = doc.GetElement(iid)
        if el is None:
            continue
        bb = None
        try:
            bb = el.get_BoundingBox(None)
        except Exception:
            bb = None
        if bb is None:
            continue
        cantos = [
            XYZ(bb.Min.X, bb.Min.Y, bb.Min.Z),
            XYZ(bb.Max.X, bb.Min.Y, bb.Min.Z),
            XYZ(bb.Min.X, bb.Max.Y, bb.Min.Z),
            XYZ(bb.Max.X, bb.Max.Y, bb.Min.Z),
        ]
        us = [float((c - origin).DotProduct(u_vec)) for c in cantos]
        u_ini = min(us)
        u_fim = max(us)
        z_ini = float(bb.Min.Z)
        z_fim = float(bb.Max.Z)
        if (u_fim - u_ini) < 0.15 or (z_fim - z_ini) < 0.15:
            continue
        # A caixa pode passar pela face oposta por causa de planos de referência da família.
        # Exija uma aresta de corte dentro da projeção para confirmar a abertura nessa face.
        tol = 1e-4
        if iid in vazios_ids and not any(
            u0 <= u_fim + tol and u1 >= u_ini - tol and z0 <= z_fim + tol and z1 >= z_ini - tol
            for u0, u1, z0, z1 in arestas_de_corte
        ):
            continue
        idx += 1
        cat_nome = u"Abertura"
        try:
            if el.Category is not None and el.Category.Name:
                cat_nome = unicode(el.Category.Name)
        except Exception:
            pass
        aberturas.append({
            "rotulo": u"{0} {1}".format(cat_nome, idx),
            "u_ini": u_ini,
            "u_fim": u_fim,
            "z_ini": z_ini,
            "z_fim": z_fim,
            "u_ini_m": (u_ini - u_min) * FT_TO_M,
            "u_fim_m": (u_fim - u_min) * FT_TO_M,
            "z_ini_m": (z_ini - z_base) * FT_TO_M,
            "z_fim_m": (z_fim - z_base) * FT_TO_M,
        })
    return aberturas


def _obter_ou_criar_vista_alinhada(doc, active_view, face_origin, face_normal, u_vec, u_min, u_max, z_base, z_topo):
    try:
        if isinstance(active_view, ViewSection):
            vd = active_view.ViewDirection
            if abs(vd.DotProduct(face_normal)) > 0.99:
                return (active_view, False)
    except Exception:
        pass

    vft_sec = None
    for vft in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if vft.ViewFamily == ViewFamily.Section:
            vft_sec = vft
            break
    if vft_sec is None:
        return (None, False)

    u_mid = 0.5 * (u_min + u_max)
    z_mid = 0.5 * (z_base + z_topo)
    larg = max(1.0, abs(u_max - u_min))
    alt = max(1.0, abs(z_topo - z_base))

    centro = XYZ(
        face_origin.X + u_vec.X * u_mid,
        face_origin.Y + u_vec.Y * u_mid,
        z_mid,
    )
    tf = Transform.Identity
    tf.Origin = centro + face_normal * (1.0 * FT)
    tf.BasisX = u_vec
    tf.BasisY = XYZ.BasisZ
    tf.BasisZ = face_normal

    bb = BoundingBoxXYZ()
    bb.Transform = tf
    bb.Min = XYZ(-larg * 0.6, -alt * 0.6, -2.5 * FT)
    bb.Max = XYZ(larg * 0.6, alt * 0.6, 0.5 * FT)

    with _make_tx(doc, u"Criar Vista Temporária de Paginação") as t_v:
        t_v.Start()
        sec = ViewSection.CreateSection(doc, vft_sec.Id, bb)
        t_v.Commit()
    return (sec, True)


def _alinhar_uma_face_dentro_tg(doc, active_view, info_face, pt_origem):
    normal = info_face["normal"]
    u_vec = info_face["u_vec"]
    face_origin = info_face["face_origin"]
    stable_bases = info_face["stable_bases"]
    grid_count = max(1, int(info_face["grid_count"]))

    vista_uso, criada_temp = _obter_ou_criar_vista_alinhada(
        doc,
        active_view,
        face_origin,
        normal,
        u_vec,
        info_face["u_min"],
        info_face["u_max"],
        info_face["z_base"],
        info_face["z_topo"],
    )
    if vista_uso is None:
        return 0

    eixos_alinhados = 0
    direcoes = [u_vec, XYZ.BasisZ]
    max_idx = max(grid_count * 4 + 2, 10)

    try:
        for d_vec in direcoes:
            if eixos_alinhados >= grid_count:
                break
            n_vec = d_vec.CrossProduct(normal).Normalize()

            hatch_refs = []
            for s_base in stable_bases:
                for idx in range(1, max_idx):
                    chave = u"{0}/{1}".format(s_base, idx)
                    try:
                        rh = Reference.ParseFromStableRepresentation(doc, chave)
                        if rh is not None:
                            hatch_refs.append(rh)
                    except Exception:
                        pass

            for ref_hatch in hatch_refs:
                rp = None
                shift_to_target = None
                ja_alinhado = False

                with _make_tx(doc, u"Localizar Eixo da Hachura") as t1:
                    t1.Start()
                    try:
                        p_a = pt_origem - d_vec * 50.0
                        p_b = pt_origem + d_vec * 50.0
                        rp = doc.Create.NewReferencePlane(p_a, p_b, normal, vista_uso)
                        doc.Regenerate()
                        try:
                            rp_ref = rp.GetReference()
                        except Exception:
                            rp_ref = Reference.ParseFromStableRepresentation(
                                doc, u"{0}:0:SURFACE".format(rp.UniqueId)
                            )

                        ra_d = ReferenceArray()
                        ra_d.Append(rp_ref)
                        ra_d.Append(ref_hatch)
                        ln_perp = Line.CreateBound(pt_origem, pt_origem + n_vec * 10.0)
                        dim1 = doc.Create.NewDimension(vista_uso, ln_perp, ra_d)
                        doc.Regenerate()
                        dist = dim1.Value if dim1 is not None else None
                        if dim1 is not None:
                            doc.Delete(dim1.Id)
                        if dist is None:
                            t1.RollBack()
                            continue

                        if dist < 1e-4:
                            passo_t = 0.25
                            ElementTransformUtils.MoveElement(doc, rp.Id, n_vec * passo_t)
                            doc.Regenerate()
                            ra_d2 = ReferenceArray()
                            ra_d2.Append(rp_ref)
                            ra_d2.Append(ref_hatch)
                            dim2 = doc.Create.NewDimension(vista_uso, ln_perp, ra_d2)
                            doc.Regenerate()
                            dist_t = dim2.Value if dim2 is not None else None
                            if dim2 is not None:
                                doc.Delete(dim2.Id)
                            t1.RollBack()
                            if dist_t is not None and abs(dist_t - passo_t) < 1e-3:
                                ja_alinhado = True
                            else:
                                continue
                        else:
                            ElementTransformUtils.MoveElement(doc, rp.Id, n_vec * (dist * 0.5))
                            doc.Regenerate()
                            ra_d2 = ReferenceArray()
                            ra_d2.Append(rp_ref)
                            ra_d2.Append(ref_hatch)
                            dim2 = doc.Create.NewDimension(vista_uso, ln_perp, ra_d2)
                            doc.Regenerate()
                            new_dist = dim2.Value if dim2 is not None else None
                            if dim2 is not None:
                                doc.Delete(dim2.Id)
                            if new_dist is None:
                                t1.RollBack()
                                continue
                            tipo_mov, fator = calcular_deslocamento_eixo(dist, new_dist)
                            if tipo_mov is None:
                                t1.RollBack()
                                continue
                            if tipo_mov == "aproximou":
                                ElementTransformUtils.MoveElement(doc, rp.Id, n_vec * (dist * 0.5))
                            else:
                                ElementTransformUtils.MoveElement(doc, rp.Id, -n_vec * (dist * 1.5))
                            shift_to_target = n_vec * fator
                            doc.Regenerate()
                            t1.Commit()
                    except Exception:
                        if t1.HasStarted():
                            t1.RollBack()
                        rp = None
                        shift_to_target = None

                if ja_alinhado:
                    eixos_alinhados += 1
                    break
                if rp is None or shift_to_target is None or not rp.IsValidObject:
                    continue

                alinhou = False
                with _make_tx(doc, u"Vincular Eixo da Hachura") as t2:
                    t2.Start()
                    try:
                        r_plane = rp.GetReference()
                        doc.Create.NewAlignment(vista_uso, r_plane, ref_hatch)
                        if t2.Commit() == TransactionStatus.Committed:
                            alinhou = True
                    except Exception:
                        if t2.HasStarted():
                            t2.RollBack()

                moveu = False
                if alinhou:
                    with _make_tx(doc, u"Deslocar Eixo da Hachura") as t3:
                        t3.Start()
                        try:
                            ElementTransformUtils.MoveElement(doc, rp.Id, shift_to_target)
                            if t3.Commit() == TransactionStatus.Committed:
                                moveu = True
                        except Exception:
                            if t3.HasStarted():
                                t3.RollBack()

                with _make_tx(doc, u"Limpar Plano Temporário") as t4:
                    t4.Start()
                    try:
                        if rp.IsValidObject:
                            doc.Delete(rp.Id)
                        t4.Commit()
                    except Exception:
                        if t4.HasStarted():
                            t4.RollBack()

                if moveu:
                    eixos_alinhados += 1
                    break
    finally:
        if criada_temp and vista_uso is not None and vista_uso.IsValidObject:
            with _make_tx(doc, u"Remover Vista Temporária") as t_rm:
                t_rm.Start()
                try:
                    doc.Delete(vista_uso.Id)
                    t_rm.Commit()
                except Exception:
                    if t_rm.HasStarted():
                        t_rm.RollBack()

    return eixos_alinhados


def alinhar_paginacao_face_parede(doc, active_view, info_face, pt_origem):
    """Alinha os eixos da hachura de modelo de uma única face planar."""
    tg = TransactionGroup(doc, u"AutoBIM - Paginação de Revestimento")
    tg.Start()
    try:
        eixos = _alinhar_uma_face_dentro_tg(doc, active_view, info_face, pt_origem)
        tg.Assimilate()
        return eixos
    except Exception:
        if tg.HasStarted():
            tg.RollBack()
        raise


def alinhar_cadeia_faces_parede(doc, active_view, faces_info, plano_cadeia):
    """Alinha uma ou mais paredes em um único TransactionGroup (1 Ctrl+Z)."""
    res = {"paredes_ok": 0, "paredes_falha": 0, "eixos_total": 0}
    tg = TransactionGroup(doc, u"AutoBIM - Paginação de Revestimento")
    if tg.Start() != TransactionStatus.Started:
        raise RuntimeError(u"Não foi possível iniciar o alinhamento das paredes.")
    try:
        for item in plano_cadeia:
            idx = int(item["indice"])
            info = faces_info[idx]
            pt_orig = XYZ(
                info["face_origin"].X + info["u_vec"].X * float(item["u_alvo"]),
                info["face_origin"].Y + info["u_vec"].Y * float(item["u_alvo"]),
                float(item["z_alvo"]),
            )
            eixos = _alinhar_uma_face_dentro_tg(doc, active_view, info, pt_orig)
            if eixos > 0:
                res["paredes_ok"] += 1
                res["eixos_total"] += eixos
            else:
                res["paredes_falha"] += 1
        if tg.Assimilate() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não confirmou o alinhamento das paredes.")
    except Exception:
        if tg.HasStarted():
            tg.RollBack()
        raise
    return res


# =============================================================================
# JANELA WPF (2 COLUNAS — TEMA AUTOBIM)
# =============================================================================

XAML_PAGINACAO_PAREDE = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"Paginação de Revestimento em Paredes",
    titulo_header=u"Paginação de Revestimento",
    subtitulo_header=u"Alinhe 1 ou mais paredes em sequência, com continuidade nas esquinas e anti-filetes.",
    conteudo_esq_xaml=u"""        <Border Background="#F0F9FF" BorderBrush="#0284C7" BorderThickness="3,0,0,0" CornerRadius="6" Padding="10,8" Margin="0,0,0,10">
            <TextBlock x:Name="tx_info_face" TextWrapping="Wrap" Foreground="#0C4A6E" FontSize="11.5"/>
        </Border>

        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
            <StackPanel>
                <TextBlock Text="ALINHAMENTO HORIZONTAL E VERTICAL" Style="{StaticResource SecTitle}"/>
                <TextBlock Text="Horizontal (largura)" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_modo_h" Height="26" Margin="0,0,0,6"/>
                <TextBlock Text="Vertical (altura)" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_modo_v" Height="26" Margin="0,0,0,8"/>

                <Grid>
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="10"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0">
                        <TextBlock Text="Desloc. X (cm)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_dx" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="0"/>
                    </StackPanel>
                    <StackPanel Grid.Column="2">
                        <TextBlock Text="Desloc. Z (cm)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_dz" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="0"/>
                    </StackPanel>
                </Grid>
            </StackPanel>
        </Border>

        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10">
            <StackPanel>
                <TextBlock Text="ESQUINAS, NICHOS E OTIMIZADOR" Style="{StaticResource SecTitle}"/>
                <TextBlock Text="Nicho ou abertura de referência da primeira parede" Style="{StaticResource FieldLabel}" TextWrapping="Wrap"/>
                <ComboBox x:Name="cb_abertura" Height="26" Margin="0,0,0,8"/>
                <TextBlock Text="Continuidade nas esquinas (2+ paredes)" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_esquina" Height="26" Margin="0,0,0,10"/>
                <TextBlock Text="Parede na prévia" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_parede_previa" Height="26" Margin="0,0,0,10"/>
                <Button x:Name="btn_otimizar" Content="Sugerir origem sem filetes" Height="28"
                        Background="#E0F2FE" BorderBrush="#0284C7" Foreground="#0C4A6E"
                        FontWeight="SemiBold" Cursor="Hand"/>
            </StackPanel>
        </Border>""",
    texto_ok=u"Alinhar Paginação",
    nome_btn_cancel=u"btn_cancel",
    badge_header=u"Paginação",
    largura=880,
    altura=600,
    titulo_preview=u"ELEVAÇÃO ESQUEMÁTICA DA PAREDE",
)


def _abrir_janela(faces_info, prefs):
    win = forms.WPFWindow(XAML_PAGINACAO_PAREDE, literal_string=True)
    estado = {"confirmado": False, "resultado": {}}
    f0 = faces_info[0]
    aberturas = f0["aberturas"]

    cb_h = win.FindName("cb_modo_h")
    cb_v = win.FindName("cb_modo_v")
    cb_ab = win.FindName("cb_abertura")
    cb_esq = win.FindName("cb_esquina")
    cb_parede = win.FindName("cb_parede_previa")
    tb_dx = win.FindName("tb_dx")
    tb_dz = win.FindName("tb_dz")
    tx_info = win.FindName("tx_info_face")
    btn_otimizar = win.FindName("btn_otimizar")

    for i, face in enumerate(faces_info, 1):
        cb_parede.Items.Add(u"Parede {0} · {1}".format(i, face["material_nome"]))
    cb_parede.SelectedIndex = 0
    cb_parede.IsEnabled = len(faces_info) > 1

    for m in MODOS_HORIZ:
        cb_h.Items.Add(ROTULOS_HORIZ[m])
    for m in MODOS_VERT:
        cb_v.Items.Add(ROTULOS_VERT[m])
    for m in MODOS_ESQUINA:
        cb_esq.Items.Add(ROTULOS_ESQUINA[m])

    if aberturas:
        for ab in aberturas:
            cb_ab.Items.Add(ab["rotulo"])
        cb_ab.SelectedIndex = 0
        cb_ab.IsEnabled = True
    else:
        cb_ab.Items.Add(u"(Nenhum nicho/abertura detectado)")
        cb_ab.SelectedIndex = 0
        cb_ab.IsEnabled = False

    cb_esq.IsEnabled = len(faces_info) >= 2
    esq_pref = prefs.get("modo_esquina", MODO_ESQUINA_CONTINUAR)
    cb_esq.SelectedIndex = MODOS_ESQUINA.index(esq_pref) if esq_pref in MODOS_ESQUINA else 0

    mh_pref = prefs.get("modo_h", MODO_HORIZ_ESQ)
    mv_pref = prefs.get("modo_v", MODO_VERT_PISO)
    cb_h.SelectedIndex = MODOS_HORIZ.index(mh_pref) if mh_pref in MODOS_HORIZ else 0
    cb_v.SelectedIndex = MODOS_VERT.index(mv_pref) if mv_pref in MODOS_VERT else 0
    tb_dx.Text = unicode(prefs.get("dx_cm", u"0"))
    tb_dz.Text = unicode(prefs.get("dz_cm", u"0"))

    def _opcoes():
        return {
            "modo_h": MODOS_HORIZ[max(0, cb_h.SelectedIndex)],
            "modo_v": MODOS_VERT[max(0, cb_v.SelectedIndex)],
            "modo_esquina": MODOS_ESQUINA[max(0, cb_esq.SelectedIndex)],
            "dx_cm": uit.parse_float_br(tb_dx.Text, 0.0),
            "dz_cm": uit.parse_float_br(tb_dz.Text, 0.0),
        }

    def _plano(opcoes):
        idx = cb_ab.SelectedIndex
        return planejar_cadeia_paredes(
            faces_info, opcoes["modo_h"], opcoes["modo_v"],
            dx_ft=opcoes["dx_cm"] * CM_TO_FT, dz_ft=opcoes["dz_cm"] * CM_TO_FT,
            modo_esquina=opcoes["modo_esquina"],
            abertura_alvo=aberturas[idx] if 0 <= idx < len(aberturas) else None,
        )

    def _render_previa():
        opcoes = _opcoes()
        idx = max(0, cb_parede.SelectedIndex)
        face = faces_info[idx]
        dados = preparar_previas_cadeia(faces_info, _plano(opcoes))[idx]
        dados.update(opcoes)
        tx_info.Text = u"Parede {0} de {1} · {2}\n{3} · {4}".format(
            idx + 1, len(faces_info), face["material_nome"], face["pattern_nome"],
            u"piso adjacente detectado" if face.get("piso_ok") else u"sem piso adjacente",
        )
        return renderizar_previa_parede_png(dados)

    def _on_otimizar(sender, args):
        opcoes = _opcoes()
        primeira = preparar_previas_cadeia(faces_info, _plano(opcoes))[0]

        def _avaliar(modo_h, dx_cm, modo_v, dz_cm, eixo):
            candidata = dict(opcoes, modo_h=modo_h, dx_cm=dx_cm, modo_v=modo_v, dz_cm=dz_cm)
            fracoes = []
            for dados in preparar_previas_cadeia(faces_info, _plano(candidata)):
                u, z = dados["origem_m"]
                av = avaliar_menor_recorte(dados["larg_m"], dados["alt_m"], dados["mod_h_m"], dados["mod_v_m"],
                                          u, z, aberturas=dados["aberturas"])
                fracao = av["menor_recorte_{0}_m".format(eixo)] / max(0.05, dados["mod_{0}_m".format(eixo)])
                fracoes.append((not av["tem_filete_{0}".format(eixo)], fracao))
            return min(fracoes)

        sug = sugerir_melhor_origem_sem_filetes(
            primeira["larg_m"], primeira["alt_m"], primeira["mod_h_m"], primeira["mod_v_m"],
            z_piso_rel_m=primeira["z_piso_rel_m"],
            aberturas=aberturas,
            avaliar_cadeia=_avaliar,
        )
        cb_h.SelectedIndex = MODOS_HORIZ.index(sug["modo_h"])
        cb_v.SelectedIndex = MODOS_VERT.index(sug["modo_v"])
        tb_dx.Text = unicode(sug["dx_cm"]).replace(u".", u",")
        tb_dz.Text = unicode(sug["dz_cm"]).replace(u".", u",")

    btn_otimizar.Click += _on_otimizar

    uit.conectar_preview_ao_vivo(
        win,
        _render_previa,
        controles_texto=(tb_dx, tb_dz),
        controles_combo=(cb_h, cb_v, cb_ab, cb_esq, cb_parede),
    )

    def _on_ok(sender, args):
        estado["resultado"] = _opcoes()
        estado["plano"] = _plano(estado["resultado"])
        estado["confirmado"] = True
        win.Close()

    win.FindName("btn_ok").Click += _on_ok
    win.FindName("btn_cancel").Click += lambda s, e: win.Close()
    win.ShowDialog()
    return estado


def run(doc, uidoc, view):
    """Ponto de entrada do comando Paginação de Revestimento em Paredes."""
    if not HAS_REVIT:
        return

    try:
        with forms.WarningBar(title=u"Clique em 1 ou mais faces planas de parede em sequência e clique em Finish"):
            refs = uidoc.Selection.PickObjects(
                ObjectType.Face,
                _WallFaceFilter(),
                u"Selecione as faces planas de parede (na ordem das esquinas)",
            )
    except Exception:
        return

    if not refs or len(refs) == 0:
        return

    faces_info = []
    for face_ref in refs:
        wall = doc.GetElement(face_ref.ElementId)
        if wall is None:
            continue
        info = obter_info_face_parede(doc, wall, face_ref)
        ok, msg = validar_face_e_padrao(info)
        if not ok:
            forms.alert(msg, title=u"Paginação de Revestimento")
            return
        u_mid = 0.5 * (info["u_min"] + info["u_max"])
        pt_mid = XYZ(
            info["face_origin"].X + info["u_vec"].X * u_mid,
            info["face_origin"].Y + info["u_vec"].Y * u_mid,
            info["z_base"],
        )
        z_piso_ft, piso_ok = detectar_z_piso_adjacente(doc, info["normal"], pt_mid, info["z_base"])
        info["z_piso"] = z_piso_ft
        info["piso_ok"] = piso_ok
        info["aberturas"] = detectar_aberturas_na_face(doc, wall, info)
        faces_info.append(info)

    if not faces_info:
        return

    prefs = carregar_preferencias()
    estado = _abrir_janela(faces_info, prefs)
    if not estado["confirmado"]:
        return

    res = estado["resultado"]
    salvar_preferencias({
        "modo_h": res["modo_h"],
        "modo_v": res["modo_v"],
        "modo_esquina": res["modo_esquina"],
        "dx_cm": unicode(res["dx_cm"]).replace(u".", u","),
        "dz_cm": unicode(res["dz_cm"]).replace(u".", u","),
    })

    out = alinhar_cadeia_faces_parede(doc, view, faces_info, estado["plano"])
    if out["paredes_ok"] == 0:
        forms.alert(
            u"Não foi possível alinhar automaticamente os eixos desta hachura nas faces selecionadas.",
            title=u"Paginação de Revestimento",
        )
    else:
        msg = u"Paginação concluída!\n\n✔ Paredes alinhadas: {0}\n✔ Eixos ajustados: {1}".format(
            out["paredes_ok"], out["eixos_total"]
        )
        if out["paredes_falha"] > 0:
            msg += u"\n⚠ Paredes sem alinhamento: {0}".format(out["paredes_falha"])
        forms.alert(msg, title=u"Paginação de Revestimento", warn_icon=(out["paredes_falha"] > 0))

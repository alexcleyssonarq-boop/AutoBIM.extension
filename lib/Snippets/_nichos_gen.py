# -*- coding: utf-8 -*-
"""Gerador de Nichos Paramétricos (núcleo puro + motor de famílias .rfa).

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
Gera famílias wall-based (fallback face-based) com parâmetros de INSTÂNCIA:
Largura, Altura, Profundidade, espessuras de caixa/fundo, moldura e materiais.
"""

import json
import os
import re

from Snippets._rfa_save import salvar_e_fechar_familia_seguro

try:
    unicode
except NameError:
    unicode = str

try:
    from Autodesk.Revit.DB import (
        BuiltInCategory,
        BuiltInParameter,
        Color,
        CombinableElementArray,
        CurveArrArray,
        CurveArray,
        Element,
        FamilySource,
        FilteredElementCollector,
        IFamilyLoadOptions,
        Line,
        Material,
        Plane,
        ReferenceArray,
        ReferencePlane,
        SaveAsOptions,
        SketchPlane,
        Solid,
        SolidSolidCutUtils,
        SubTransaction,
        Transaction,
        View,
        ViewType,
        Wall,
        XYZ,
    )
    HAS_REVIT = True
except Exception:
    BuiltInCategory = None
    BuiltInParameter = None
    Color = None
    CombinableElementArray = None
    CurveArrArray = None
    CurveArray = None
    Element = None
    FamilySource = None
    FilteredElementCollector = None
    Line = None
    Material = None
    Plane = None
    ReferenceArray = None
    ReferencePlane = None
    SaveAsOptions = None
    SketchPlane = None
    Solid = None
    SolidSolidCutUtils = None
    SubTransaction = None
    Transaction = None
    View = None
    ViewType = None
    Wall = None
    XYZ = None
    HAS_REVIT = False

    class IFamilyLoadOptions(object):
        pass

from Snippets import _viewport3d_wpf as vp3d

EXT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PASTA_FAMILIAS_NICHOS = os.path.join(EXT_ROOT, "generated_families", "Nichos")
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_nichos_gen_settings.json")

CM_TO_FT = 0.01 / 0.3048
MM_TO_FT = 0.001 / 0.3048

PRESETS_NICHOS = [
    {
        "id": "box_padrao",
        "rotulo": u"Box / Banheiro",
        "descricao": u"Horizontal 60 × 35 × 10 cm com moldura",
        "cfg": {
            "largura_cm": 60.0,
            "altura_cm": 35.0,
            "profundidade_cm": 10.0,
            "peitoril_cm": 110.0,
            "parede_ref_cm": 15.0,
            "com_caixa": True,
            "esp_caixa_cm": 1.5,
            "esp_fundo_cm": 1.5,
            "com_moldura": True,
            "larg_moldura_cm": 2.5,
            "proj_moldura_cm": 1.5,
            "borda_moldura": "reta",
            "qtd_prateleiras": 0,
            "esp_prateleira_cm": 1.5,
            "recuo_prateleira_cm": 1.0,
            "com_led": False,
        },
    },
    {
        "id": "box_vertical",
        "rotulo": u"Banheiro Vertical",
        "descricao": u"Vertical 35 × 80 × 10 cm com 2 prateleiras",
        "cfg": {
            "largura_cm": 35.0,
            "altura_cm": 80.0,
            "profundidade_cm": 10.0,
            "peitoril_cm": 100.0,
            "parede_ref_cm": 15.0,
            "com_caixa": True,
            "esp_caixa_cm": 1.5,
            "esp_fundo_cm": 1.5,
            "com_moldura": True,
            "larg_moldura_cm": 2.0,
            "proj_moldura_cm": 1.2,
            "borda_moldura": "reta",
            "qtd_prateleiras": 2,
            "esp_prateleira_cm": 1.5,
            "recuo_prateleira_cm": 1.0,
            "com_led": False,
        },
    },
    {
        "id": "sala_decorativo",
        "rotulo": u"Sala Decorativo",
        "descricao": u"Amplo 120 × 45 × 15 cm com LED",
        "cfg": {
            "largura_cm": 120.0,
            "altura_cm": 45.0,
            "profundidade_cm": 15.0,
            "peitoril_cm": 120.0,
            "parede_ref_cm": 20.0,
            "com_caixa": True,
            "esp_caixa_cm": 2.0,
            "esp_fundo_cm": 1.5,
            "com_moldura": True,
            "larg_moldura_cm": 3.0,
            "proj_moldura_cm": 2.0,
            "borda_moldura": "rebaixada",
            "qtd_prateleiras": 0,
            "esp_prateleira_cm": 1.5,
            "recuo_prateleira_cm": 1.0,
            "com_led": True,
        },
    },
    {
        "id": "cozinha_apoio",
        "rotulo": u"Cozinha / Apoio",
        "descricao": u"Borda seca 90 × 40 × 12 cm com 1 prateleira",
        "cfg": {
            "largura_cm": 90.0,
            "altura_cm": 40.0,
            "profundidade_cm": 12.0,
            "peitoril_cm": 105.0,
            "parede_ref_cm": 15.0,
            "com_caixa": True,
            "esp_caixa_cm": 2.0,
            "esp_fundo_cm": 1.5,
            "com_moldura": False,
            "larg_moldura_cm": 2.5,
            "proj_moldura_cm": 1.5,
            "borda_moldura": "reta",
            "qtd_prateleiras": 1,
            "esp_prateleira_cm": 1.5,
            "recuo_prateleira_cm": 1.0,
            "com_led": False,
        },
    },
]

COR_PAREDE_REF = (203, 213, 225)
COR_CAIXA_DEFAULT = (226, 232, 240)
COR_FUNDO_DEFAULT = (196, 206, 219)
COR_MOLDURA_DEFAULT = (241, 245, 249)
COR_PRATELEIRA_DEFAULT = (214, 219, 226)
COR_LED_DEFAULT = (253, 224, 71)


# ==============================================================================
# UTILITÁRIOS E PREFERÊNCIAS
# ==============================================================================

def _to_float(valor, padrao, minimo=None, maximo=None):
    if valor is None:
        num = float(padrao)
    else:
        try:
            txt = unicode(valor).strip().replace(u",", u".")
            num = float(txt)
        except Exception:
            num = float(padrao)
    if minimo is not None and num < float(minimo):
        num = float(minimo)
    if maximo is not None and num > float(maximo):
        num = float(maximo)
    return round(num, 2)


def _to_int(valor, padrao, minimo=None, maximo=None):
    if valor is None:
        num = int(padrao)
    else:
        try:
            num = int(round(float(unicode(valor).strip().replace(u",", u"."))))
        except Exception:
            num = int(padrao)
    if minimo is not None and num < int(minimo):
        num = int(minimo)
    if maximo is not None and num > int(maximo):
        num = int(maximo)
    return num


def _to_bool(valor, padrao=False):
    if valor is None:
        return bool(padrao)
    if isinstance(valor, bool):
        return valor
    txt = unicode(valor).strip().lower()
    if txt in (u"1", u"true", u"sim", u"yes", u"on"):
        return True
    if txt in (u"0", u"false", u"nao", u"não", u"no", u"off", u""):
        return False
    return bool(valor)


def _sanitizar_nome_arquivo(texto):
    s = unicode(texto or u"").strip()
    s = re.sub(r'[\\/:*?"<>|]+', u"-", s)
    s = re.sub(r"\s+", u" ", s).strip()
    return s


def _fmt_num_nome(val):
    fv = float(val)
    if abs(fv - round(fv)) < 1e-6:
        return unicode(int(round(fv)))
    return (u"%.1f" % fv).replace(u".", u",")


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


def obter_preset_nicho(preset_id):
    pid = unicode(preset_id or u"").strip().lower()
    for item in PRESETS_NICHOS:
        if item["id"] == pid:
            return dict(item["cfg"])
    return dict(PRESETS_NICHOS[0]["cfg"])


# ==============================================================================
# NÚCLEO PURO (TESTÁVEL EM CPYTHON SEM REVIT)
# ==============================================================================

def normalizar_receita_nicho(cfg=None):
    """Normaliza e limita parâmetros da receita do nicho paramétrico (em cm)."""
    src = cfg if isinstance(cfg, dict) else {}
    borda_raw = unicode(src.get("borda_moldura") or u"reta").strip().lower()
    borda = u"rebaixada" if borda_raw in (u"rebaixada", u"bisotada", u"chanfrada", u"degrau") else u"reta"

    mat_caixa = unicode(src.get("mat_caixa") or u"").strip()
    mat_fundo = unicode(src.get("mat_fundo") or u"").strip()
    mat_moldura = unicode(src.get("mat_moldura") or u"").strip()
    mat_prateleira = unicode(src.get("mat_prateleira") or u"").strip()
    mesmo_mat_fundo = _to_bool(src.get("mesmo_mat_fundo"), True)

    rec = {
        "largura_cm": _to_float(src.get("largura_cm"), 60.0, 15.0, 300.0),
        "altura_cm": _to_float(src.get("altura_cm"), 35.0, 15.0, 280.0),
        "profundidade_cm": _to_float(src.get("profundidade_cm"), 10.0, 4.0, 45.0),
        "peitoril_cm": _to_float(src.get("peitoril_cm"), 110.0, 0.0, 250.0),
        "parede_ref_cm": _to_float(src.get("parede_ref_cm"), 15.0, 9.0, 40.0),
        "com_caixa": _to_bool(src.get("com_caixa"), True),
        "esp_caixa_cm": _to_float(src.get("esp_caixa_cm"), 1.5, 0.5, 5.0),
        "esp_fundo_cm": _to_float(src.get("esp_fundo_cm"), 1.5, 0.5, 5.0),
        "com_moldura": _to_bool(src.get("com_moldura"), True),
        "larg_moldura_cm": _to_float(src.get("larg_moldura_cm"), 2.5, 1.0, 10.0),
        "proj_moldura_cm": _to_float(src.get("proj_moldura_cm"), 1.5, 0.3, 6.0),
        "borda_moldura": borda,
        "qtd_prateleiras": _to_int(src.get("qtd_prateleiras"), 0, 0, 5),
        "esp_prateleira_cm": _to_float(src.get("esp_prateleira_cm"), 1.5, 0.8, 4.0),
        "recuo_prateleira_cm": _to_float(src.get("recuo_prateleira_cm"), 1.0, 0.0, 5.0),
        "com_led": _to_bool(src.get("com_led"), False),
        "mat_caixa": mat_caixa,
        "mat_fundo": mat_caixa if mesmo_mat_fundo else mat_fundo,
        "mesmo_mat_fundo": mesmo_mat_fundo,
        "mat_moldura": mat_moldura,
        "mat_prateleira": mat_prateleira,
        "salvar_biblioteca": _to_bool(src.get("salvar_biblioteca"), True),
        "nome_familia": _sanitizar_nome_arquivo(src.get("nome_familia") or u""),
    }

    if not rec["nome_familia"]:
        rec["nome_familia"] = gerar_nome_familia_nicho(rec)
    elif not rec["nome_familia"].lower().startswith(u"autobim_nicho"):
        rec["nome_familia"] = _sanitizar_nome_arquivo(u"AutoBIM_NICHO - " + rec["nome_familia"])

    return rec


def gerar_nome_familia_nicho(cfg):
    """Gera nome legível e sanitizado para a família .rfa do nicho."""
    src = cfg if isinstance(cfg, dict) else {}
    larg = _to_float(src.get("largura_cm"), 60.0, 15.0, 300.0)
    alt = _to_float(src.get("altura_cm"), 35.0, 15.0, 280.0)
    prof = _to_float(src.get("profundidade_cm"), 10.0, 4.0, 45.0)
    com_mold = _to_bool(src.get("com_moldura"), True)
    qtd_p = _to_int(src.get("qtd_prateleiras"), 0, 0, 5)
    com_led = _to_bool(src.get("com_led"), False)

    sufixos = []
    if com_mold:
        sufixos.append(u"Com Moldura")
    else:
        sufixos.append(u"Borda Seca")
    if qtd_p == 1:
        sufixos.append(u"1 Prat")
    elif qtd_p > 1:
        sufixos.append(u"%d Prat" % qtd_p)
    if com_led:
        sufixos.append(u"LED")

    nome = u"AutoBIM_NICHO - %sx%sx%s cm - %s" % (
        _fmt_num_nome(larg),
        _fmt_num_nome(alt),
        _fmt_num_nome(prof),
        u" - ".join(sufixos),
    )
    return _sanitizar_nome_arquivo(nome)


def calcular_geometria_nicho(cfg):
    """Calcula dimensões úteis internas, posições de prateleiras, alertas e índices."""
    rec = normalizar_receita_nicho(cfg)
    larg = rec["largura_cm"]
    alt = rec["altura_cm"]
    prof = rec["profundidade_cm"]
    parede = rec["parede_ref_cm"]

    esp_c = rec["esp_caixa_cm"] if rec["com_caixa"] else 0.0
    esp_f = rec["esp_fundo_cm"] if rec["com_caixa"] else 0.0

    larg_int = larg - 2.0 * esp_c
    alt_int = alt - 2.0 * esp_c
    prof_int = prof - esp_f

    alertas = []
    valido = True

    if prof >= parede:
        alertas.append(
            u"Profundidade (%.1f cm) >= parede de referência (%.1f cm): o nicho pode vazar para o lado oposto."
            % (prof, parede)
        )
    elif prof >= parede - 1.5:
        alertas.append(
            u"Folga traseira baixa (%.1f cm) na parede de %.1f cm; recomenda-se ao menos 1,5 cm."
            % (parede - prof, parede)
        )

    if larg_int < 6.0 or alt_int < 6.0:
        valido = False
        alertas.append(
            u"Vão interno muito estreito (%.1f × %.1f cm); mínimo recomendado é 6,0 × 6,0 cm."
            % (larg_int, alt_int)
        )
    elif larg_int < 8.0 or alt_int < 8.0:
        alertas.append(
            u"Vão interno reduzido (%.1f × %.1f cm); revise a espessura da caixa."
            % (larg_int, alt_int)
        )

    if prof_int < 2.0:
        valido = False
        alertas.append(
            u"Profundidade útil interna muito pequena (%.1f cm); reduza a espessura do fundo ou aumente a profundidade."
            % prof_int
        )

    prateleiras_z = []
    qtd_p = rec["qtd_prateleiras"]
    esp_p = rec["esp_prateleira_cm"]
    espaco_livre_v = 0.0
    if qtd_p > 0 and alt_int > 0.0:
        espaco_total_liv = alt_int - qtd_p * esp_p
        espaco_livre_v = espaco_total_liv / float(qtd_p + 1)
        if espaco_livre_v < 5.0:
            alertas.append(
                u"Vão entre prateleiras muito baixo (%.1f cm); reduza a quantidade ou aumente a altura."
                % espaco_livre_v
            )
        if espaco_livre_v > 0.5:
            for i in range(1, qtd_p + 1):
                z_base = esp_c + i * espaco_livre_v + (i - 1) * esp_p
                prateleiras_z.append(round(z_base, 2))
        else:
            valido = False

    mold_ext_l = larg + (2.0 * rec["larg_moldura_cm"] if rec["com_moldura"] else 0.0)
    mold_ext_h = alt + (2.0 * rec["larg_moldura_cm"] if rec["com_moldura"] else 0.0)

    area_abertura_m2 = round((larg / 100.0) * (alt / 100.0), 4)
    volume_corte_m3 = round((larg / 100.0) * (alt / 100.0) * (prof / 100.0), 5)

    return {
        "receita": rec,
        "vao_ext": {
            "largura_cm": round(larg, 2),
            "altura_cm": round(alt, 2),
            "profundidade_cm": round(prof, 2),
        },
        "vao_int": {
            "larg_int_cm": round(max(0.0, larg_int), 2),
            "alt_int_cm": round(max(0.0, alt_int), 2),
            "prof_int_cm": round(max(0.0, prof_int), 2),
        },
        "moldura_ext": {
            "largura_cm": round(mold_ext_l, 2),
            "altura_cm": round(mold_ext_h, 2),
        },
        "esp_caixa_efet_cm": round(esp_c, 2),
        "esp_fundo_efet_cm": round(esp_f, 2),
        "prateleiras_z_cm": prateleiras_z,
        "espaco_entre_prateleiras_cm": round(espaco_livre_v, 2),
        "area_abertura_m2": area_abertura_m2,
        "volume_corte_m3": volume_corte_m3,
        "alertas": alertas,
        "valido": bool(valido),
    }


def gerar_solidos_3d_nicho(cfg, incluir_parede_ref=True):
    """Gera malhas 3D em unidades de pés (compatíveis com _viewport3d_wpf).

    Sistema local (Z-up, face frontal da parede em Y = 0, parede avança para +Y):
    - X: [-larg/2, +larg/2]
    - Y: [0, +prof] (moldura em [-proj_mold, 0])
    - Z: [0, +alt]
    """
    geom = calcular_geometria_nicho(cfg)
    rec = geom["receita"]

    larg = rec["largura_cm"] * CM_TO_FT
    alt = rec["altura_cm"] * CM_TO_FT
    prof = rec["profundidade_cm"] * CM_TO_FT
    parede = max(rec["parede_ref_cm"], rec["profundidade_cm"] + 2.0) * CM_TO_FT
    esp_c = geom["esp_caixa_efet_cm"] * CM_TO_FT
    esp_f = geom["esp_fundo_efet_cm"] * CM_TO_FT

    hx = larg * 0.5
    solidos = []

    if incluir_parede_ref:
        marg_x = max(18.0 * CM_TO_FT, larg * 0.30)
        marg_z = max(18.0 * CM_TO_FT, alt * 0.30)
        # Parede frontal recortada ao redor do vão do nicho (4 blocos = sem z-fighting)
        pos_pf, idx_pf = vp3d.malha_caixa_com_furo_xz_3d(
            -hx - marg_x, hx + marg_x,
            0.0, prof,
            -marg_z, alt + marg_z,
            -hx, hx, 0.0, alt,
        )
        solidos.append((pos_pf, idx_pf, COR_PAREDE_REF, 0.38))
        # Parede atrás do nicho (quando profundidade < espessura da parede)
        if parede > prof + 1e-4:
            pos_pt, idx_pt = vp3d.malha_caixa_3d(
                -hx - marg_x, hx + marg_x,
                prof, parede,
                -marg_z, alt + marg_z,
            )
            solidos.append((pos_pt, idx_pt, COR_PAREDE_REF, 0.32))

    # Caixa interna monolítica + Fundo
    if rec["com_caixa"] and esp_c > 1e-4:
        fx0 = -hx + esp_c
        fx1 = hx - esp_c
        fz0 = esp_c
        fz1 = alt - esp_c
        if fx1 > fx0 + 1e-4 and fz1 > fz0 + 1e-4:
            pos_cx, idx_cx = vp3d.malha_caixa_com_furo_xz_3d(
                -hx, hx, 0.0, prof, 0.0, alt,
                fx0, fx1, fz0, fz1,
            )
            solidos.append((pos_cx, idx_cx, COR_CAIXA_DEFAULT, 1.0))

            if esp_f > 1e-4 and prof > esp_f + 1e-4:
                pos_fd, idx_fd = vp3d.malha_caixa_3d(
                    fx0, fx1, prof - esp_f, prof, fz0, fz1
                )
                solidos.append((pos_fd, idx_fd, COR_FUNDO_DEFAULT, 1.0))
            elif esp_f > 1e-4:
                pos_fd, idx_fd = vp3d.malha_caixa_3d(
                    fx0, fx1, 0.0, prof, fz0, fz1
                )
                solidos.append((pos_fd, idx_fd, COR_FUNDO_DEFAULT, 1.0))

    # Moldura frontal monolítica
    if rec["com_moldura"]:
        lm = rec["larg_moldura_cm"] * CM_TO_FT
        pm = rec["proj_moldura_cm"] * CM_TO_FT
        fx0 = -hx + (esp_c if rec["com_caixa"] else 0.0)
        fx1 = hx - (esp_c if rec["com_caixa"] else 0.0)
        fz0 = esp_c if rec["com_caixa"] else 0.0
        fz1 = alt - (esp_c if rec["com_caixa"] else 0.0)
        if fx1 > fx0 + 1e-4 and fz1 > fz0 + 1e-4:
            if rec["borda_moldura"] == u"rebaixada" and pm > 0.6 * CM_TO_FT and lm > 1.2 * CM_TO_FT:
                pm_mid = pm * 0.5
                pos_m1, idx_m1 = vp3d.malha_caixa_com_furo_xz_3d(
                    -hx - lm, hx + lm, -pm_mid, 0.0, -lm, alt + lm,
                    fx0, fx1, fz0, fz1,
                )
                solidos.append((pos_m1, idx_m1, COR_MOLDURA_DEFAULT, 1.0))
                lm2 = lm * 0.55
                pos_m2, idx_m2 = vp3d.malha_caixa_com_furo_xz_3d(
                    -hx - lm2, hx + lm2, -pm, -pm_mid, -lm2, alt + lm2,
                    fx0, fx1, fz0, fz1,
                )
                solidos.append((pos_m2, idx_m2, COR_MOLDURA_DEFAULT, 1.0))
            else:
                pos_m, idx_m = vp3d.malha_caixa_com_furo_xz_3d(
                    -hx - lm, hx + lm, -pm, 0.0, -lm, alt + lm,
                    fx0, fx1, fz0, fz1,
                )
                solidos.append((pos_m, idx_m, COR_MOLDURA_DEFAULT, 1.0))

    # Prateleiras internas
    y_prat_ini = min(prof - 0.5 * CM_TO_FT, rec["recuo_prateleira_cm"] * CM_TO_FT)
    y_prat_fim = max(y_prat_ini + 0.5 * CM_TO_FT, prof - esp_f)
    px0 = -hx + esp_c
    px1 = hx - esp_c
    esp_p = rec["esp_prateleira_cm"] * CM_TO_FT
    if px1 > px0 + 1e-4 and y_prat_fim > y_prat_ini + 1e-4:
        for z_cm in geom["prateleiras_z_cm"]:
            pz0 = z_cm * CM_TO_FT
            pz1 = pz0 + esp_p
            pos_p, idx_p = vp3d.malha_caixa_3d(px0, px1, y_prat_ini, y_prat_fim, pz0, pz1)
            solidos.append((pos_p, idx_p, COR_PRATELEIRA_DEFAULT, 1.0))

    # Filete de LED superior interno
    if rec["com_led"] and px1 > px0 + 1e-4:
        lz1 = alt - esp_c
        lz0 = max(esp_c, lz1 - 1.0 * CM_TO_FT)
        ly0 = min(prof - 0.5 * CM_TO_FT, 1.5 * CM_TO_FT)
        ly1 = min(prof - esp_f, ly0 + 1.2 * CM_TO_FT)
        if lz1 > lz0 + 1e-4 and ly1 > ly0 + 1e-4:
            pos_l, idx_l = vp3d.malha_caixa_3d(px0, px1, ly0, ly1, lz0, lz1)
            solidos.append((pos_l, idx_l, COR_LED_DEFAULT, 1.0))

    return solidos


# ==============================================================================
# MOTOR REVIT (FAMÍLIA .RFA COM PARÂMETROS DE INSTÂNCIA)
# ==============================================================================

class _FamLoadOpts(IFamilyLoadOptions):
    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        try:
            source.Value = FamilySource.Family
        except Exception:
            pass
        overwriteParameterValues.Value = True
        return True


def listar_materiais_projeto(doc):
    """Retorna lista ordenada de nomes de materiais do documento ativo."""
    nomes = []
    if not HAS_REVIT or doc is None:
        return nomes
    vistos = set()
    try:
        for mat in FilteredElementCollector(doc).OfClass(Material):
            try:
                nm = unicode(mat.Name or u"").strip()
            except Exception:
                nm = u""
            if nm and nm.lower() not in vistos:
                vistos.add(nm.lower())
                nomes.append(nm)
    except Exception:
        pass
    nomes.sort(key=lambda s: s.lower())
    return nomes


def _copiar_ou_criar_material_fam(fdoc, src_doc, nome_mat, rgb_fallback=(226, 232, 240)):
    """Garante um material dentro de fdoc copiando cor/transparência do src_doc se existir."""
    nome_limpo = unicode(nome_mat or u"").strip()
    if not nome_limpo:
        nome_limpo = u"AutoBIM - Nicho Acabamento"

    for m in FilteredElementCollector(fdoc).OfClass(Material):
        try:
            if unicode(m.Name).strip().lower() == nome_limpo.lower():
                return m
        except Exception:
            pass

    rgb = rgb_fallback
    transp = 0
    shininess = 24
    if src_doc is not None:
        try:
            for ms in FilteredElementCollector(src_doc).OfClass(Material):
                if unicode(ms.Name).strip().lower() == nome_limpo.lower():
                    c = ms.Color
                    if c is not None and c.IsValid:
                        rgb = (int(c.Red), int(c.Green), int(c.Blue))
                    transp = int(getattr(ms, "Transparency", 0) or 0)
                    shininess = int(getattr(ms, "Shininess", 24) or 24)
                    break
        except Exception:
            pass

    try:
        mid = Material.Create(fdoc, nome_limpo)
        mat = fdoc.GetElement(mid)
        if mat is not None:
            mat.Color = Color(int(rgb[0]), int(rgb[1]), int(rgb[2]))
            try:
                mat.Transparency = transp
            except Exception:
                pass
            try:
                mat.Shininess = shininess
            except Exception:
                pass
            return mat
    except Exception:
        pass
    return None


def _vincular_material_extrusao(fdoc, extrusao, fam_param):
    if extrusao is None or fam_param is None:
        return
    try:
        pm = extrusao.get_Parameter(BuiltInParameter.MATERIAL_ID_PARAM)
        if pm is not None and not pm.IsReadOnly:
            fdoc.FamilyManager.AssociateElementParameterToFamilyParameter(pm, fam_param)
    except Exception:
        pass


def _criar_extrusao_vazia_xz(fdoc, x0, x1, z0, z1, y0, y1):
    ca = CurveArray()
    p0 = XYZ(x0, y0, z0)
    p1 = XYZ(x1, y0, z0)
    p2 = XYZ(x1, y0, z1)
    p3 = XYZ(x0, y0, z1)
    ca.Append(Line.CreateBound(p0, p1))
    ca.Append(Line.CreateBound(p1, p2))
    ca.Append(Line.CreateBound(p2, p3))
    ca.Append(Line.CreateBound(p3, p0))
    caa = CurveArrArray()
    caa.Append(ca)
    sp = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisY, XYZ(0.0, y0, 0.0)))
    return fdoc.FamilyCreate.NewExtrusion(False, caa, sp, max(1.0 * MM_TO_FT, float(y1 - y0)))


def _encontrar_face_extrusao(extrusao, eixo, valor_alvo, tol=1e-3):
    """Retorna a face planar de uma extrusão cuja normal é paralela a eixo ('x','y','z')."""
    if extrusao is None:
        return None
    from Autodesk.Revit.DB import Options as RevitOptions
    opt = RevitOptions()
    opt.ComputeReferences = True
    try:
        geom = extrusao.get_Geometry(opt)
        if geom is None:
            return None
        for obj in geom:
            if isinstance(obj, Solid) and obj.Faces is not None:
                for face in obj.Faces:
                    try:
                        n = face.FaceNormal
                        org = face.Origin
                        if eixo == "x" and abs(abs(n.X) - 1.0) < 0.05 and abs(org.X - valor_alvo) < tol:
                            return face
                        if eixo == "y" and abs(abs(n.Y) - 1.0) < 0.05 and abs(org.Y - valor_alvo) < tol:
                            return face
                        if eixo == "z" and abs(abs(n.Z) - 1.0) < 0.05 and abs(org.Z - valor_alvo) < tol:
                            return face
                    except Exception:
                        continue
    except Exception:
        pass
    return None


def _encontrar_face_parede_y(host_wall, y_alvo, tol=1e-3):
    if host_wall is None:
        return None
    from Autodesk.Revit.DB import Options as RevitOptions
    opt = RevitOptions()
    opt.ComputeReferences = True
    try:
        geom = host_wall.get_Geometry(opt)
        if geom is None:
            return None
        for obj in geom:
            if isinstance(obj, Solid) and obj.Faces is not None:
                for face in obj.Faces:
                    try:
                        n = face.FaceNormal
                        org = face.Origin
                        if abs(abs(n.Y) - 1.0) < 0.05 and abs(org.Y - y_alvo) < tol:
                            return face
                    except Exception:
                        continue
    except Exception:
        pass
    return None


def _alinhar_seguro(fdoc, vista, ref1, ref2):
    if vista is None or ref1 is None or ref2 is None:
        return None
    try:
        return fdoc.FamilyCreate.NewAlignment(vista, ref1, ref2)
    except Exception:
        return None


def _criar_cota_rp(fdoc, vista, linha_cota, ref_planes, fam_param=None, eq=False):
    if vista is None or not ref_planes or len(ref_planes) < 2:
        return None
    try:
        ra = ReferenceArray()
        for rp in ref_planes:
            if rp is None:
                return None
            ra.Append(rp.GetReference())
        dim = fdoc.FamilyCreate.NewDimension(vista, linha_cota, ra)
        if dim is not None:
            if eq:
                try:
                    dim.AreSegmentsEqual = True
                except Exception:
                    pass
            elif fam_param is not None:
                try:
                    dim.FamilyLabel = fam_param
                except Exception:
                    pass
        return dim
    except Exception:
        return None


def _localizar_vistas_template(fdoc):
    vista_planta = None
    vista_elev = None
    for v in FilteredElementCollector(fdoc).OfClass(View):
        try:
            if v.IsTemplate:
                continue
            vt = v.ViewType
            if vt == ViewType.FloorPlan and vista_planta is None:
                vista_planta = v
            elif vt == ViewType.Elevation:
                nm = unicode(v.Name or u"").lower()
                if u"coloc" in nm or u"placement" in nm or u"front" in nm:
                    vista_elev = v
                elif vista_elev is None and abs(abs(v.ViewDirection.Y) - 1.0) < 0.1:
                    vista_elev = v
        except Exception:
            continue
    return vista_planta, vista_elev


def _encontrar_rp_centro_x(fdoc):
    for rp in FilteredElementCollector(fdoc).OfClass(ReferencePlane):
        try:
            n = rp.Normal
            if abs(abs(n.X) - 1.0) < 0.05:
                return rp
        except Exception:
            continue
    return None


def _construir_nicho_no_fdoc(fdoc, src_doc, rec):
    """Constrói geometria, vazio, parâmetros de instância e simbologia 2D em fdoc."""
    from Snippets import _esquadrias_gen as _eg

    geom = calcular_geometria_nicho(rec)
    if not geom["valido"]:
        raise ValueError(u" ".join(geom["alertas"]) or u"Dimensões inválidas para o nicho.")

    # Permite corte adicional por vazio em revestimentos sobrepostos (InstanceVoidCutUtils)
    try:
        p_cut = fdoc.OwnerFamily.get_Parameter(BuiltInParameter.FAMILY_ALLOW_CUT_WITH_VOIDS)
        if p_cut is not None and not p_cut.IsReadOnly:
            p_cut.Set(1)
    except Exception:
        pass

    walls = list(FilteredElementCollector(fdoc).OfClass(Wall))
    host_wall = walls[0] if walls else None
    bb_wall = host_wall.get_BoundingBox(None) if host_wall is not None else None
    y_face = float(bb_wall.Min.Y) if bb_wall is not None else -0.25

    rp_centro = _encontrar_rp_centro_x(fdoc)
    x_c = float(rp_centro.BubbleEnd.X) if rp_centro is not None else 0.0
    vista_planta, vista_elev = _localizar_vistas_template(fdoc)

    # Valores em pés
    larg = rec["largura_cm"] * CM_TO_FT
    alt = rec["altura_cm"] * CM_TO_FT
    prof = rec["profundidade_cm"] * CM_TO_FT
    esp_c = geom["esp_caixa_efet_cm"] * CM_TO_FT
    esp_f = geom["esp_fundo_efet_cm"] * CM_TO_FT
    lm = rec["larg_moldura_cm"] * CM_TO_FT
    pm = rec["proj_moldura_cm"] * CM_TO_FT

    hx = larg * 0.5
    x0 = x_c - hx
    x1 = x_c + hx
    z0 = 0.0
    z1 = alt
    y0 = y_face
    y1 = y_face + prof

    # Parâmetros de INSTÂNCIA (conforme escolha do usuário)
    p_larg = _eg._criar_param_comprimento(fdoc, u"Largura", larg, grupo_tipo="geometry", is_instance=True)
    p_alt = _eg._criar_param_comprimento(fdoc, u"Altura", alt, grupo_tipo="geometry", is_instance=True)
    p_prof = _eg._criar_param_comprimento(fdoc, u"Profundidade", prof, grupo_tipo="geometry", is_instance=True)

    if rec["com_caixa"]:
        _eg._criar_param_comprimento(fdoc, u"Espessura da Caixa", esp_c, grupo_tipo="geometry", is_instance=True)
        _eg._criar_param_comprimento(fdoc, u"Espessura do Fundo", esp_f, grupo_tipo="geometry", is_instance=True)
    if rec["com_moldura"]:
        _eg._criar_param_comprimento(fdoc, u"Largura da Moldura", lm, grupo_tipo="geometry", is_instance=True)
        _eg._criar_param_comprimento(fdoc, u"Projeção da Moldura", pm, grupo_tipo="geometry", is_instance=True)

    # Materiais + parâmetros de material de INSTÂNCIA
    m_caixa = _copiar_ou_criar_material_fam(fdoc, src_doc, rec["mat_caixa"] or u"AutoBIM - Nicho Caixa", COR_CAIXA_DEFAULT)
    p_mat_caixa = _eg._criar_param_material(fdoc, u"Material da Caixa", m_caixa, is_instance=True)

    if rec["mesmo_mat_fundo"]:
        m_fundo = m_caixa
        p_mat_fundo = p_mat_caixa
    else:
        m_fundo = _copiar_ou_criar_material_fam(fdoc, src_doc, rec["mat_fundo"] or u"AutoBIM - Nicho Fundo", COR_FUNDO_DEFAULT)
        p_mat_fundo = _eg._criar_param_material(fdoc, u"Material do Fundo", m_fundo, is_instance=True)

    p_mat_mold = None
    if rec["com_moldura"]:
        m_mold = _copiar_ou_criar_material_fam(fdoc, src_doc, rec["mat_moldura"] or u"AutoBIM - Nicho Moldura", COR_MOLDURA_DEFAULT)
        p_mat_mold = _eg._criar_param_material(fdoc, u"Material da Moldura", m_mold, is_instance=True)

    p_mat_prat = None
    if rec["qtd_prateleiras"] > 0:
        m_prat = _copiar_ou_criar_material_fam(fdoc, src_doc, rec["mat_prateleira"] or u"AutoBIM - Nicho Prateleira", COR_PRATELEIRA_DEFAULT)
        p_mat_prat = _eg._criar_param_material(fdoc, u"Material das Prateleiras", m_prat, is_instance=True)

    p_mat_led = None
    if rec["com_led"]:
        m_led = _copiar_ou_criar_material_fam(fdoc, src_doc, u"AutoBIM - Nicho LED", COR_LED_DEFAULT)
        p_mat_led = _eg._criar_param_material(fdoc, u"Material do LED", m_led, is_instance=True)

    # Planos de referência e cotas paramétricas
    rp_esq = rp_dir = rp_base = rp_topo = rp_face = rp_fundo = None
    if vista_planta is not None:
        rp_esq = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x0, y0 - 0.8, 0.0), XYZ(x0, y1 + 0.8, 0.0), XYZ.BasisZ, vista_planta
        )
        rp_esq.Name = u"RP_Nicho_Esq"
        rp_dir = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x1, y0 - 0.8, 0.0), XYZ(x1, y1 + 0.8, 0.0), XYZ.BasisZ, vista_planta
        )
        rp_dir.Name = u"RP_Nicho_Dir"
        rp_face = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x0 - 0.8, y0, 0.0), XYZ(x1 + 0.8, y0, 0.0), XYZ.BasisZ, vista_planta
        )
        rp_face.Name = u"RP_Nicho_Face"
        rp_fundo = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x0 - 0.8, y1, 0.0), XYZ(x1 + 0.8, y1, 0.0), XYZ.BasisZ, vista_planta
        )
        rp_fundo.Name = u"RP_Nicho_Fundo"

        # Necessário antes de NewDimension / NewAlignment nos planos recém-criados
        fdoc.Regenerate()

        # Alinha RP_Nicho_Face à face real da parede amostra
        face_w = _encontrar_face_parede_y(host_wall, y0)
        if face_w is not None:
            _alinhar_seguro(fdoc, vista_planta, face_w.Reference, rp_face.GetReference())

        # Cotas EQ e Largura em planta
        if rp_centro is not None:
            _criar_cota_rp(
                fdoc, vista_planta,
                Line.CreateBound(XYZ(x0, y0 - 0.45, 0.0), XYZ(x1, y0 - 0.45, 0.0)),
                [rp_esq, rp_centro, rp_dir],
                eq=True,
            )
        _criar_cota_rp(
            fdoc, vista_planta,
            Line.CreateBound(XYZ(x0, y0 - 0.72, 0.0), XYZ(x1, y0 - 0.72, 0.0)),
            [rp_esq, rp_dir],
            fam_param=p_larg,
        )
        # Cota de Profundidade em planta
        _criar_cota_rp(
            fdoc, vista_planta,
            Line.CreateBound(XYZ(x1 + 0.45, y0, 0.0), XYZ(x1 + 0.45, y1, 0.0)),
            [rp_face, rp_fundo],
            fam_param=p_prof,
        )

    if vista_elev is not None:
        rp_base = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x0 - 0.6, y0, z0), XYZ(x1 + 0.6, y0, z0), XYZ.BasisY, vista_elev
        )
        rp_base.Name = u"RP_Nicho_Base"
        rp_topo = fdoc.FamilyCreate.NewReferencePlane(
            XYZ(x0 - 0.6, y0, z1), XYZ(x1 + 0.6, y0, z1), XYZ.BasisY, vista_elev
        )
        rp_topo.Name = u"RP_Nicho_Topo"
        fdoc.Regenerate()
        _criar_cota_rp(
            fdoc, vista_elev,
            Line.CreateBound(XYZ(x1 + 0.42, y0, z0), XYZ(x1 + 0.42, y0, z1)),
            [rp_base, rp_topo],
            fam_param=p_alt,
        )

    # 1) Extrusão Vazia (recorte raso na parede hospedeira via InstanceVoidCutUtils no projeto)
    # Estende 1 mm para fora da face de colocação evitando face coplanar no corte.
    void_ext = _criar_extrusao_vazia_xz(fdoc, x0, x1, z0, z1, y0 - 1.0 * MM_TO_FT, y1)
    fdoc.Regenerate()

    # Trava as faces do vazio nos planos de referência (para flexar na instância)
    if void_ext is not None:
        if vista_planta is not None:
            for eixo, alvo, rp in (("x", x0, rp_esq), ("x", x1, rp_dir), ("y", y1, rp_fundo)):
                f_v = _encontrar_face_extrusao(void_ext, eixo, alvo)
                if f_v is not None and rp is not None:
                    _alinhar_seguro(fdoc, vista_planta, rp.GetReference(), f_v.Reference)
        if vista_elev is not None:
            for alvo, rp in ((z0, rp_base), (z1, rp_topo)):
                f_v = _encontrar_face_extrusao(void_ext, "z", alvo)
                if f_v is not None and rp is not None:
                    _alinhar_seguro(fdoc, vista_elev, rp.GetReference(), f_v.Reference)

    # 2) Caixa interna monolítica (2 loops no plano XZ, sem linhas de emenda)
    fx0 = x0 + (esp_c if rec["com_caixa"] else 0.0)
    fx1 = x1 - (esp_c if rec["com_caixa"] else 0.0)
    fz0 = z0 + (esp_c if rec["com_caixa"] else 0.0)
    fz1 = z1 - (esp_c if rec["com_caixa"] else 0.0)

    if rec["com_caixa"] and esp_c > 1e-4 and fx1 > fx0 + 1e-4 and fz1 > fz0 + 1e-4:
        ex_caixa = _eg._criar_extrusao_xz_com_furo(fdoc, x0, x1, z0, z1, fx0, fx1, fz0, fz1, y0, y1)
        _vincular_material_extrusao(fdoc, ex_caixa, p_mat_caixa)
        if ex_caixa is not None:
            fdoc.Regenerate()
            if vista_planta is not None:
                for eixo, alvo, rp in (("x", x0, rp_esq), ("x", x1, rp_dir), ("y", y0, rp_face), ("y", y1, rp_fundo)):
                    fc = _encontrar_face_extrusao(ex_caixa, eixo, alvo)
                    if fc is not None and rp is not None:
                        _alinhar_seguro(fdoc, vista_planta, rp.GetReference(), fc.Reference)
            if vista_elev is not None:
                for alvo, rp in ((z0, rp_base), (z1, rp_topo)):
                    fc = _encontrar_face_extrusao(ex_caixa, "z", alvo)
                    if fc is not None and rp is not None:
                        _alinhar_seguro(fdoc, vista_elev, rp.GetReference(), fc.Reference)

        # Fundo interno
        yf0 = max(y0, y1 - esp_f)
        if esp_f > 1e-4 and y1 > yf0 + 1e-4:
            ex_fundo = _eg._criar_extrusao_xz(fdoc, fx0, fx1, yf0, y1, fz0, fz1)
            _vincular_material_extrusao(fdoc, ex_fundo, p_mat_fundo)
            if ex_fundo is not None:
                fdoc.Regenerate()
                if vista_planta is not None and rp_fundo is not None:
                    ff = _encontrar_face_extrusao(ex_fundo, "y", y1)
                    if ff is not None:
                        _alinhar_seguro(fdoc, vista_planta, rp_fundo.GetReference(), ff.Reference)

    # 3) Moldura frontal monolítica
    if rec["com_moldura"] and fx1 > fx0 + 1e-4 and fz1 > fz0 + 1e-4:
        if rec["borda_moldura"] == u"rebaixada" and pm > 0.6 * CM_TO_FT and lm > 1.2 * CM_TO_FT:
            pm_mid = pm * 0.5
            ex_m1 = _eg._criar_extrusao_xz_com_furo(
                fdoc, x0 - lm, x1 + lm, z0 - lm, z1 + lm, fx0, fx1, fz0, fz1, y0 - pm_mid, y0
            )
            _vincular_material_extrusao(fdoc, ex_m1, p_mat_mold)
            lm2 = lm * 0.55
            ex_m2 = _eg._criar_extrusao_xz_com_furo(
                fdoc, x0 - lm2, x1 + lm2, z0 - lm2, z1 + lm2, fx0, fx1, fz0, fz1, y0 - pm, y0 - pm_mid
            )
            _vincular_material_extrusao(fdoc, ex_m2, p_mat_mold)
            if ex_m1 is not None and vista_planta is not None and rp_face is not None:
                fdoc.Regenerate()
                fm1 = _encontrar_face_extrusao(ex_m1, "y", y0)
                if fm1 is not None:
                    _alinhar_seguro(fdoc, vista_planta, rp_face.GetReference(), fm1.Reference)
        else:
            ex_m = _eg._criar_extrusao_xz_com_furo(
                fdoc, x0 - lm, x1 + lm, z0 - lm, z1 + lm, fx0, fx1, fz0, fz1, y0 - pm, y0
            )
            _vincular_material_extrusao(fdoc, ex_m, p_mat_mold)
            if ex_m is not None and vista_planta is not None and rp_face is not None:
                fdoc.Regenerate()
                fm = _encontrar_face_extrusao(ex_m, "y", y0)
                if fm is not None:
                    _alinhar_seguro(fdoc, vista_planta, rp_face.GetReference(), fm.Reference)

    # 4) Prateleiras internas
    y_prat_ini = min(y1 - 0.5 * CM_TO_FT, y0 + rec["recuo_prateleira_cm"] * CM_TO_FT)
    y_prat_fim = max(y_prat_ini + 0.5 * CM_TO_FT, y1 - esp_f)
    esp_p = rec["esp_prateleira_cm"] * CM_TO_FT
    if fx1 > fx0 + 1e-4 and y_prat_fim > y_prat_ini + 1e-4:
        for z_cm in geom["prateleiras_z_cm"]:
            pz0 = z0 + z_cm * CM_TO_FT
            pz1 = pz0 + esp_p
            ex_p = _eg._criar_extrusao_xz(fdoc, fx0, fx1, y_prat_ini, y_prat_fim, pz0, pz1)
            _vincular_material_extrusao(fdoc, ex_p, p_mat_prat)

    # 5) Filete de LED opcional
    if rec["com_led"] and fx1 > fx0 + 1e-4:
        lz1 = fz1
        lz0 = max(fz0, lz1 - 1.0 * CM_TO_FT)
        ly0 = min(y1 - 0.5 * CM_TO_FT, y0 + 1.5 * CM_TO_FT)
        ly1 = min(y1 - esp_f, ly0 + 1.2 * CM_TO_FT)
        if lz1 > lz0 + 1e-4 and ly1 > ly0 + 1e-4:
            ex_led = _eg._criar_extrusao_xz(fdoc, fx0, fx1, ly0, ly1, lz0, lz1)
            _vincular_material_extrusao(fdoc, ex_led, p_mat_led)

    # 6) Representação 2D tracejada em planta (SymbolicCurve)
    try:
        cat_pai = fdoc.OwnerFamily.FamilyCategory
        sub_tr = _eg._garantir_subcategoria_tracejada(
            fdoc, u"AutoBIM_Nicho_Projecao", u"AutoBIM_Nicho_Tracejado",
            cor_rgb=(55, 65, 81), cat_pai=cat_pai, dash_mm=2.5, space_mm=1.5
        )
        sp_planta = SketchPlane.Create(fdoc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
        pts_2d = [
            XYZ(x0, y0, 0.0),
            XYZ(x1, y0, 0.0),
            XYZ(x1, y1, 0.0),
            XYZ(x0, y1, 0.0),
        ]
        for i in range(4):
            pa = pts_2d[i]
            pb = pts_2d[(i + 1) % 4]
            if pa.DistanceTo(pb) > 1e-4:
                sc = fdoc.FamilyCreate.NewSymbolicCurve(Line.CreateBound(pa, pb), sp_planta)
                if sub_tr is not None:
                    _eg._aplicar_subcat_curva(sc, sub_tr)
    except Exception:
        pass


def aplicar_corte_nicho_hospedeira(doc, inst, parede=None):
    """Aplica InstanceVoidCutUtils entre a instância do nicho e sua parede hospedeira."""
    if not HAS_REVIT or doc is None or inst is None:
        return False
    from Autodesk.Revit.DB import InstanceVoidCutUtils as IVC
    alvo = parede if parede is not None else getattr(inst, "Host", None)
    if alvo is None:
        return False
    try:
        if not IVC.CanBeCutWithVoid(alvo):
            return False
        if not IVC.IsVoidInstanceCuttingElement(inst):
            return False
        if IVC.InstanceVoidCutExists(alvo, inst):
            return True
        IVC.AddInstanceVoidCut(doc, alvo, inst)
        return True
    except Exception:
        return False


def aplicar_corte_nichos_na_vista(doc, view):
    """Aplica corte por vazio em todas as instâncias AutoBIM_NICHO hospedadas na vista."""
    if not HAS_REVIT or doc is None or view is None:
        return {"cortados": 0, "ja_ok": 0}
    from Autodesk.Revit.DB import FamilyInstance, InstanceVoidCutUtils as IVC
    cortados = 0
    ja_ok = 0
    tx = Transaction(doc, u"AutoBIM - Recortar Nichos nas Paredes")
    tx.Start()
    try:
        for inst in FilteredElementCollector(doc, view.Id).OfClass(FamilyInstance):
            try:
                fam_nm = unicode(inst.Symbol.Family.Name or u"").lower()
            except Exception:
                fam_nm = u""
            if not fam_nm.startswith(u"autobim_nicho"):
                continue
            host = getattr(inst, "Host", None)
            if host is None:
                continue
            if IVC.InstanceVoidCutExists(host, inst):
                ja_ok += 1
            elif aplicar_corte_nicho_hospedeira(doc, inst, host):
                cortados += 1
        tx.Commit()
    except Exception:
        if tx.HasStarted():
            tx.RollBack()
        raise
    return {"cortados": cortados, "ja_ok": ja_ok}


def construir_familia_nicho_revit(doc, cfg, pasta_saida=None, registrar_catalogo=True):
    """Cria, salva, carrega no projeto e registra na Biblioteca a família .rfa do nicho."""
    if not HAS_REVIT or doc is None:
        return {"ok": False, "error": u"Revit API indisponível."}

    rec = normalizar_receita_nicho(cfg)
    geom = calcular_geometria_nicho(rec)
    if not geom["valido"]:
        return {"ok": False, "error": u" ".join(geom["alertas"]) or u"Dimensões inválidas."}

    from Snippets import _conversor_blocos as _cb
    app = doc.Application
    rft_path, tipo_hosp = _cb._encontrar_rft_hospedeiro(app, cat_key="generico", modo_insercao="parede")
    if not rft_path or not os.path.isfile(rft_path):
        rft_path, tipo_hosp = _cb._encontrar_rft_hospedeiro(app, cat_key="generico", modo_insercao="face")
    if not rft_path or not os.path.isfile(rft_path):
        return {"ok": False, "error": u"Template .rft de família com base na parede ou face não encontrado."}

    pasta = pasta_saida or PASTA_FAMILIAS_NICHOS
    if not os.path.isdir(pasta):
        os.makedirs(pasta)

    nome_fam = rec["nome_familia"]
    caminho_rfa = os.path.join(pasta, nome_fam + u".rfa")

    fdoc = app.NewFamilyDocument(rft_path)
    fdoc_fechado = False
    try:
        tx_f = Transaction(fdoc, u"AutoBIM - Gerar Nicho Paramétrico")
        tx_f.Start()
        try:
            _construir_nicho_no_fdoc(fdoc, doc, rec)
            tx_f.Commit()
        except Exception:
            if tx_f.HasStarted():
                tx_f.RollBack()
            raise

        salvar_e_fechar_familia_seguro(fdoc, caminho_rfa, save_as_options_cls=SaveAsOptions)
        fdoc_fechado = True
    finally:
        if not fdoc_fechado:
            try:
                fdoc.Close(False)
            except Exception:
                pass

    fam_loaded = None
    sub_tx_criado = False
    tx_doc = None
    if doc.IsModifiable:
        sub = SubTransaction(doc)
        sub.Start()
        tx_doc = sub
        sub_tx_criado = True
    else:
        tx_doc = Transaction(doc, u"AutoBIM - Carregar Nicho")
        tx_doc.Start()

    try:
        ok_load, fam_ref = doc.LoadFamily(caminho_rfa, _FamLoadOpts())
        if ok_load and fam_ref is not None:
            fam_loaded = fam_ref
        else:
            from Autodesk.Revit.DB import Family
            for f in FilteredElementCollector(doc).OfClass(Family):
                try:
                    if unicode(f.Name).strip().lower() == nome_fam.lower():
                        fam_loaded = f
                        break
                except Exception:
                    continue
        if fam_loaded is None:
            raise RuntimeError(u"Não foi possível carregar a família '%s' no projeto." % nome_fam)

        symbol = None
        for sid in fam_loaded.GetFamilySymbolIds():
            sym = doc.GetElement(sid)
            if sym is not None:
                if not sym.IsActive:
                    sym.Activate()
                symbol = sym
                break
        tx_doc.Commit()
    except Exception as exc:
        try:
            if sub_tx_criado:
                tx_doc.RollBack()
            elif tx_doc.HasStarted():
                tx_doc.RollBack()
        except Exception:
            pass
        return {"ok": False, "error": unicode(exc)}

    if registrar_catalogo and rec.get("salvar_biblioteca", True):
        try:
            from Snippets import _biblioteca_autobim as _bib
            dim_txt = u"%sx%sx%s cm" % (
                _fmt_num_nome(rec["largura_cm"]),
                _fmt_num_nome(rec["altura_cm"]),
                _fmt_num_nome(rec["profundidade_cm"]),
            )
            _bib.registrar_familia_catalogo(
                caminho_rfa=caminho_rfa,
                origem="nichos",
                categoria=u"Nichos",
                tipo_produto=u"NICHO",
                dimensoes=dim_txt,
                receita=rec,
                titulo=nome_fam.replace(u"AutoBIM_NICHO - ", u""),
            )
        except Exception:
            pass

    return {
        "ok": True,
        "caminho_rfa": caminho_rfa,
        "nome_familia": nome_fam,
        "tipo_hospedeiro": tipo_hosp,
        "family": fam_loaded,
        "symbol": symbol,
        "receita": rec,
        "geometria": geom,
    }

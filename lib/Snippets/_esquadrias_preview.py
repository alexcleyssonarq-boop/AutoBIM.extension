# -*- coding: utf-8 -*-
"""Motor de previa ao vivo (Elevacao, Planta 2D, 3D Interativo) e miniaturas
para o Gerador Parametrico de Esquadrias - AutoBIM.
"""

import math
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
except Exception:
    pass

try:
    from System import Array
    import System.Drawing as SD
    import System.Drawing.Drawing2D as SD2D
    import System.Drawing.Imaging as SDI
    from System.IO import MemoryStream
    HAS_SYSTEM_DRAWING = True
except Exception:
    Array = None
    SD = None
    SD2D = None
    SDI = None
    MemoryStream = None
    HAS_SYSTEM_DRAWING = False

from Snippets import _viewport3d_wpf as _vp3d


FT = 1.0 / 0.3048
CM = 1.0 / 30.48
MM = 1.0 / 304.8

_CACHE_MINIATURAS = {}


# ==============================================================================
# CATALOGO VISUAL AGRUPADO (10 PORTAS + 4 JANELAS)
# ==============================================================================

CATALOGO_ESQUADRIAS_GALERIA = [
    ("porta", "lisa", u"Giro - 1 Folha Lisa", u"Folha lisa com marco em L, guarnição 45° e maçaneta.", u"Portas de Giro"),
    ("porta", "frisada", u"Giro - 1 Folha Frisada", u"Folha com frisos horizontais em baixo-relevo.", u"Portas de Giro"),
    ("porta", "visor", u"Giro - 1 Folha com Visor", u"Folha com abertura envidraçada e moldura chanfrada 45°.", u"Portas de Giro"),
    ("porta", "pivotante", u"Pivotante - 1 Folha", u"Eixo pivô deslocado, batedores e puxador barra inox.", u"Porta Pivotante"),
    ("porta", "correr", u"Correr - 1 Folha", u"Folha deslizante sobre trilho aparente com bandô e concha.", u"Portas de Correr"),
    ("porta", "correr_2f", u"Correr - 2 Folhas", u"Duas folhas envidraçadas com transpasse central e soleira.", u"Portas de Correr"),
    ("porta", "camarao_2f", u"Camarão - 2 Folhas", u"Duas folhas articuladas que dobram em chevron.", u"Portas Camarão"),
    ("porta", "camarao_4f", u"Camarão - 4 Folhas", u"Quatro folhas articuladas abrindo do centro às laterais.", u"Portas Camarão"),
    ("porta", "balcao_giro_2f", u"Balcão Giro - 2 Folhas", u"Folhas duplas de giro com vidro e grade configurável.", u"Portas Balcão"),
    ("porta", "balcao_correr_2f", u"Balcão Correr - 2 Folhas", u"Folhas duplas de correr com vidro, grade e soleira.", u"Portas Balcão"),
    ("janela", "correr_2f", u"Correr - 2 Folhas", u"Duas folhas de vidro deslizantes em caixilho duplo.", u"Janelas"),
    ("janela", "maxim_ar", u"Maxim-ar", u"Folha única basculante com projeção inferior para fora.", u"Janelas"),
    ("janela", "fixa", u"Fixa / Vidro", u"Quadro fixo envidraçado sem folha móvel.", u"Janelas"),
    ("janela", "basculante", u"Basculante", u"Folha única pivotada horizontalmente no centro.", u"Janelas"),
]


def _eg():
    from Snippets import _esquadrias_gen as eg
    return eg


def _medida_padrao_modelo_cm(cat, modelo):
    if cat == "janela":
        return (150.0, 120.0)
    if modelo == "pivotante":
        return (100.0, 210.0)
    if modelo in ("correr_2f", "balcao_giro_2f", "balcao_correr_2f", "camarao_4f"):
        return (160.0, 210.0)
    return (80.0, 210.0)


def _catalogo_padrao_tipos(cat, modelo):
    if cat == "porta":
        if modelo == "pivotante":
            return [(0.80, 2.10), (0.90, 2.10), (1.00, 2.10), (1.20, 2.10)]
        if modelo in ("correr_2f", "balcao_giro_2f", "balcao_correr_2f"):
            return [(1.40, 2.10), (1.60, 2.10), (2.00, 2.10)]
        if modelo == "camarao_4f":
            return [(1.40, 2.10), (1.60, 2.10), (1.80, 2.10)]
        return [(0.70, 2.10), (0.80, 2.10), (0.90, 2.10)]
    return [(1.20, 1.20), (1.50, 1.20), (2.00, 1.20)]


def _malha_cilindro_y(cx, cz, raio, y0, y1, segs=10):
    pts_xz = []
    for i in range(segs):
        ang = 2.0 * math.pi * float(i) / float(segs)
        pts_xz.append((float(cx) + float(raio) * math.cos(ang), float(cz) + float(raio) * math.sin(ang)))
    return _vp3d.malha_poligono_xz_3d(pts_xz, y0, y1)


def _solido_de_item_ferragem(item_f):
    t = item_f.get("tipo", "box")
    if t == "poly":
        return _vp3d.malha_poligono_xz_3d(item_f["pts_xz"], item_f["y0"], item_f["y1"])
    if t == "cilindro_y":
        return _malha_cilindro_y(item_f["cx"], item_f["cz"], item_f["r"], item_f["y0"], item_f["y1"])
    return _vp3d.malha_caixa_3d(*item_f["box"])


def _escurecer_rgb(rgb, delta):
    return (
        max(0, min(255, int(rgb[0]) + int(delta))),
        max(0, min(255, int(rgb[1]) + int(delta))),
        max(0, min(255, int(rgb[2]) + int(delta))),
    )


# ==============================================================================
# COLETA DE CENA 3D E PLANO PARAMETRICO
# ==============================================================================

def coletar_cena_esquadria(cat, modelo, op=None, abertura_frac=0.0):
    """Monta plano geometrico, solidos 3D e metadados de cotas para previa ao vivo."""
    eg = _eg()
    op = dict(op or {})
    ab = max(0.0, min(1.0, float(abertura_frac)))

    w_def, h_def = _medida_padrao_modelo_cm(cat, modelo)
    usar_custom = op.get("usar_custom", True)
    w_cm = float(op.get("w_cm", w_def)) if (usar_custom and float(op.get("w_cm", 0.0) or 0.0) > 20.0) else w_def
    h_cm = float(op.get("h_cm", h_def)) if (usar_custom and float(op.get("h_cm", 0.0) or 0.0) > 20.0) else h_def
    w_m = w_cm / 100.0
    h_m = h_cm / 100.0
    sill_cm = max(0.0, float(op.get("sill_cm", 110.0)))
    sill_m = sill_cm / 100.0

    cor_rgb = tuple(op.get("cor_rgb", (165, 118, 84)))
    cor_marco = _escurecer_rgb(cor_rgb, -14)
    cor_friso = _escurecer_rgb(cor_rgb, -28)
    cor_parede = (224, 229, 236)
    cor_metal = (192, 198, 206)
    cor_vidro = (176, 220, 240)

    folha_cm = max(2.5, float(op.get("folha_cm", 3.5)))
    batente_cm = max(2.0, float(op.get("batente_cm", 3.0)))
    prof_batente_cm = max(6.0, float(op.get("prof_batente_cm", 15.0)))
    guarnicao = bool(op.get("guarnicao", True))
    guarn_larg_cm = max(2.0, float(op.get("guarn_larg_cm", 4.0)))
    guarn_esp_cm = max(0.5, float(op.get("guarn_esp_cm", 1.0)))
    fmt_mac = op.get("formato_macaneta", "quadrada")
    alt_mac_m = max(0.75, float(op.get("alt_mac_cm", 110.0)) / 100.0)
    vw_cm = max(18.0, float(op.get("visor_larg_cm", 45.0)))
    vh_cm = max(20.0, float(op.get("visor_alt_cm", 55.0)))
    vp_cm = max(30.0, float(op.get("visor_peit_cm", 135.0)))
    recuo_pivo_cm = max(6.0, float(op.get("recuo_pivo_cm", 15.0)))
    pux_comp_cm = max(40.0, float(op.get("puxador_comp_cm", 100.0)))
    grid_cols = max(1, int(op.get("grid_cols", 2)))
    grid_rows = max(1, int(op.get("grid_rows", 5)))
    balcao_mold_cm = max(4.0, float(op.get("balcao_mold_cm", 10.0)))

    solidos_3d = []
    rotulo_abertura = u"Fechada (0%)"

    if cat == "porta":
        plano = eg._planejar_caixas_porta(
            w_m,
            h_m,
            modelo=modelo,
            folha_cm=folha_cm,
            batente_cm=batente_cm,
            prof_batente_cm=prof_batente_cm,
            guarnicao=guarnicao,
            guarn_larg_cm=guarn_larg_cm,
            guarn_esp_cm=guarn_esp_cm,
            formato_macaneta=fmt_mac,
            alt_macaneta_m=alt_mac_m,
            visor_larg_cm=vw_cm,
            visor_alt_cm=vh_cm,
            visor_peit_cm=vp_cm,
            recuo_pivo_cm=recuo_pivo_cm,
            puxador_comp_cm=pux_comp_cm,
            grid_cols=grid_cols,
            grid_rows=grid_rows,
            balcao_mold_cm=balcao_mold_cm,
        )
        met = plano["metricas"]
        W_b = plano["w_ft"]
        H_b = plano["h_ft"]
        by0 = plano["by0"]
        by1 = plano["by1"]

        # Trecho de parede ao redor do vao bruto
        marg_x = max(1.0, W_b * 0.28)
        topo_p = H_b + max(1.0, H_b * 0.14)
        for bx0, bx1, bz0, bz1 in (
            (-W_b * 0.5 - marg_x, -W_b * 0.5, 0.0, topo_p),
            (W_b * 0.5, W_b * 0.5 + marg_x, 0.0, topo_p),
            (-W_b * 0.5, W_b * 0.5, H_b, topo_p),
        ):
            pos, idx = _vp3d.malha_caixa_3d(bx0, bx1, by0, by1, bz0, bz1)
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_parede, "alpha": 255})

        # Batente / Marco
        for m_xy in plano.get("batente_montantes_xy", []):
            pos, idx = _vp3d.malha_poligono_xy_3d(m_xy["pts_xy"], m_xy["z0"], m_xy["z1"])
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})
        for cx in plano.get("batente_travessa", []):
            pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})

        # Batedores da pivotante
        for b in plano.get("batedores_pivotante", []):
            pos, idx = _vp3d.malha_caixa_3d(*b["box"])
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})

        # Trilho / Bando / Soleira
        for tr in plano.get("trilho_sistema", []):
            if tr.get("pts_xy"):
                pos, idx = _vp3d.malha_poligono_xy_3d(tr["pts_xy"], tr["z0"], tr["z1"])
            else:
                pos, idx = _vp3d.malha_caixa_3d(*tr["box"])
            cor_tr = cor_metal if tr.get("mat") == "metal" else cor_marco
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_tr, "alpha": 255, "especular": (tr.get("mat") == "metal")})

        # Guarnicoes chanfradas a 45 graus
        if guarnicao:
            for item_g in plano.get("guarnicoes_chanfro_45", []):
                pos, idx = _vp3d.malha_poligono_xz_3d(item_g["pts_xz"], item_g["y0"], item_g["y1"])
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})

        # Coleta pecas moveis (folha, molduras, vidro, ferragem) com animacao de abertura
        eh_cam = modelo in ("camarao_2f", "camarao_4f")
        if eh_cam:
            ang_cam_deg = 75.0 * ab
            xL_stop = -met["w_livre_ft"] * 0.5 + met["folga_inst"]
            xR_stop = met["w_livre_ft"] * 0.5 - met["folga_inst"]
            wf = met["folha_w_ft"]
            ft = met["ft_ft"]
            z0_f, z1_f = plano["z_l0"], plano["z_l1"]
            polys_e, _ = eg._par_camarao_polys_2d(xL_stop, 1.0, wf, ft, y_eixo=0.0, ang_graus=ang_cam_deg)
            polys_cam = list(polys_e)
            if modelo == "camarao_4f":
                polys_d, _ = eg._par_camarao_polys_2d(xR_stop, -1.0, wf, ft, y_eixo=0.0, ang_graus=ang_cam_deg)
                polys_cam.extend(polys_d)
            for p_cam in polys_cam:
                pos, idx = _vp3d.malha_poligono_xy_3d(p_cam, z0_f, z1_f)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_rgb, "alpha": 255})
            # Concha acompanha a juncao da folha 2
            ang_cam_rad = math.radians(ang_cam_deg)
            dx_concha = wf * math.cos(ang_cam_rad) * 2.0 - wf * 2.0
            for item_f in plano.get("ferragem", []):
                pos, idx = _solido_de_item_ferragem(item_f)
                if ab > 1e-4:
                    pos = _vp3d.transladar_malha(pos, dx_concha, 0.0, 0.0)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_metal, "alpha": 255, "especular": True})
            rotulo_abertura = u"Dobrada ({}%)".format(int(round(ang_cam_deg))) if ab > 0.0 else u"Fechada (0°)"
        else:
            pecas_moveis = []
            for cx in plano.get("folha", []):
                cor_p = cor_friso if (len(cx) > 10 and cx[10] == "friso") else cor_rgb
                cx_m = 0.5 * (cx[0] + cx[1])
                pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
                pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_p, "alpha": 255, "especular": False, "cx": cx_m})
            for m_poly in plano.get("molduras_visor", []):
                xs = [pt[0] for pt in m_poly["pts_xz"]]
                cx_m = 0.5 * (min(xs) + max(xs))
                pos, idx = _vp3d.malha_poligono_xz_3d(m_poly["pts_xz"], m_poly["y0"], m_poly["y1"])
                pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255, "especular": False, "cx": cx_m})
            for cx in plano.get("vidro", []):
                cx_m = 0.5 * (cx[0] + cx[1])
                pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
                pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_vidro, "alpha": 115, "especular": True, "cx": cx_m})
            for item_f in plano.get("ferragem", []):
                pos, idx = _solido_de_item_ferragem(item_f)
                cx_m = 0.0
                if item_f.get("tipo") == "box":
                    cx_m = 0.5 * (item_f["box"][0] + item_f["box"][1])
                elif item_f.get("tipo") == "cilindro_y":
                    cx_m = float(item_f["cx"])
                elif item_f.get("tipo") == "poly":
                    xs = [pt[0] for pt in item_f["pts_xz"]]
                    cx_m = 0.5 * (min(xs) + max(xs))
                pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_metal, "alpha": 255, "especular": True, "cx": cx_m})

            # Aplica transformacao de abertura
            if modelo in ("lisa", "frisada", "visor"):
                ang_deg = 90.0 * ab
                ang_rad = math.radians(ang_deg)
                px, py = plano["x_l0"], plano["by1"]
                for pm in pecas_moveis:
                    if ab > 1e-4:
                        pm["posicoes"] = _vp3d.rotacionar_malha_z(pm["posicoes"], px, py, ang_rad)
                rotulo_abertura = u"{}°".format(int(round(ang_deg)))
            elif modelo == "balcao_giro_2f":
                ang_deg = 90.0 * ab
                ang_rad = math.radians(ang_deg)
                px_e, py_e = -met["w_livre_ft"] * 0.5, plano["by1"]
                px_d, py_d = met["w_livre_ft"] * 0.5, plano["by1"]
                for pm in pecas_moveis:
                    if ab > 1e-4:
                        if pm["cx"] <= 0.0:
                            pm["posicoes"] = _vp3d.rotacionar_malha_z(pm["posicoes"], px_e, py_e, ang_rad)
                        else:
                            pm["posicoes"] = _vp3d.rotacionar_malha_z(pm["posicoes"], px_d, py_d, -ang_rad)
                rotulo_abertura = u"{}°".format(int(round(ang_deg)))
            elif modelo == "pivotante":
                ang_deg = 75.0 * ab
                ang_rad = math.radians(ang_deg)
                px = plano["x_l0"] + met["recuo_pivo_ft"]
                for pm in pecas_moveis:
                    if ab > 1e-4:
                        pm["posicoes"] = _vp3d.rotacionar_malha_z(pm["posicoes"], px, 0.0, ang_rad)
                rotulo_abertura = u"{}°".format(int(round(ang_deg)))
            elif modelo == "correr":
                dx_s = 0.85 * met["folha_w_ft"] * ab
                for pm in pecas_moveis:
                    if ab > 1e-4:
                        pm["posicoes"] = _vp3d.transladar_malha(pm["posicoes"], dx_s, 0.0, 0.0)
                rotulo_abertura = u"{}% aberta".format(int(round(ab * 100.0)))
            elif modelo in ("correr_2f", "balcao_correr_2f"):
                dx_s = 0.85 * max(0.0, met["w_livre_ft"] - met["folha_w_ft"]) * ab
                for pm in pecas_moveis:
                    if ab > 1e-4 and pm["cx"] < -1e-4:
                        pm["posicoes"] = _vp3d.transladar_malha(pm["posicoes"], dx_s, 0.0, 0.0)
                rotulo_abertura = u"{}% aberta".format(int(round(ab * 100.0)))

            for pm in pecas_moveis:
                solidos_3d.append({
                    "posicoes": pm["posicoes"],
                    "indices": pm["indices"],
                    "rgb": pm["rgb"],
                    "alpha": pm["alpha"],
                    "especular": pm["especular"],
                })

        cotas = {
            "w_livre_cm": w_cm,
            "h_livre_cm": h_cm,
            "w_bruto_cm": met["w_bruto_ft"] / CM,
            "h_bruto_cm": met["h_bruto_ft"] / CM,
            "bd_cm": prof_batente_cm,
            "sill_cm": 0.0,
        }
        centro_3d = (0.0, 0.0, H_b * 0.5)
        dist_3d = max(W_b, H_b) * 1.65

    else:
        plano = eg._planejar_caixas_janela(
            w_m,
            h_m,
            sill_m=sill_m,
            modelo=modelo,
            perfil_cm=batente_cm,
            prof_marco_cm=min(prof_batente_cm, 12.0),
        )
        W = plano["w_ft"]
        H = plano["h_ft"]
        Z0 = plano["z0_ft"]
        Z1 = Z0 + H
        bd = max(5.0, min(prof_batente_cm, 12.0)) * CM
        by0, by1 = -bd * 0.5, bd * 0.5
        marg_x = max(1.0, W * 0.25)
        topo_p = Z1 + max(0.8, H * 0.25)

        for bx0, bx1, bz0, bz1 in (
            (-W * 0.5 - marg_x, -W * 0.5, 0.0, topo_p),
            (W * 0.5, W * 0.5 + marg_x, 0.0, topo_p),
            (-W * 0.5, W * 0.5, Z1, topo_p),
            (-W * 0.5, W * 0.5, 0.0, Z0),
        ):
            if bz1 > bz0 + 1e-4:
                pos, idx = _vp3d.malha_caixa_3d(bx0, bx1, by0, by1, bz0, bz1)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_parede, "alpha": 255})

        for cx in plano.get("batente", []):
            pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})

        pecas_j = []
        for cx in plano.get("folha", []):
            pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
            ym = 0.5 * (cx[2] + cx[3])
            pecas_j.append({"posicoes": pos, "indices": idx, "rgb": cor_rgb, "alpha": 255, "especular": False, "ym": ym})
        for cx in plano.get("vidro", []):
            pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
            ym = 0.5 * (cx[2] + cx[3])
            pecas_j.append({"posicoes": pos, "indices": idx, "rgb": cor_vidro, "alpha": 115, "especular": True, "ym": ym})

        if modelo == "correr_2f":
            dx_j = 0.85 * (W * 0.5 - plano["bw_ft"]) * ab
            for pj in pecas_j:
                if ab > 1e-4 and pj["ym"] < 0.0:
                    pj["posicoes"] = _vp3d.transladar_malha(pj["posicoes"], dx_j, 0.0, 0.0)
            rotulo_abertura = u"{}% aberta".format(int(round(ab * 100.0)))
        elif modelo in ("maxim_ar", "basculante"):
            ang_j = 35.0 * ab
            rotulo_abertura = u"{}°".format(int(round(ang_j)))
            if ab > 1e-4:
                # Deslocamento sutil em +Y para ilustrar abertura basculante/maxim-ar no 3D
                dy_j = (H * 0.16) * ab
                for pj in pecas_j:
                    pj["posicoes"] = _vp3d.transladar_malha(pj["posicoes"], 0.0, dy_j, 0.0)
        else:
            rotulo_abertura = u"Fixa"

        for pj in pecas_j:
            solidos_3d.append({
                "posicoes": pj["posicoes"],
                "indices": pj["indices"],
                "rgb": pj["rgb"],
                "alpha": pj["alpha"],
                "especular": pj["especular"],
            })

        cotas = {
            "w_livre_cm": w_cm,
            "h_livre_cm": h_cm,
            "w_bruto_cm": w_cm,
            "h_bruto_cm": h_cm,
            "bd_cm": prof_batente_cm,
            "sill_cm": sill_cm,
        }
        centro_3d = (0.0, 0.0, Z0 + H * 0.5)
        dist_3d = max(W, H + Z0 * 0.35) * 1.75

    return {
        "cat": cat,
        "modelo": modelo,
        "plano": plano,
        "solidos_3d": solidos_3d,
        "cor_rgb": cor_rgb,
        "cor_marco": cor_marco,
        "cor_friso": cor_friso,
        "cor_parede": cor_parede,
        "cor_metal": cor_metal,
        "cor_vidro": cor_vidro,
        "guarnicao": guarnicao,
        "abertura_frac": ab,
        "rotulo_abertura": rotulo_abertura,
        "cotas": cotas,
        "centro_3d": centro_3d,
        "dist_3d": dist_3d,
    }


# ==============================================================================
# RESUMO "VAI SER CRIADO"
# ==============================================================================

def montar_resumo_criacao(cat, modelo, tipos=None, op=None):
    """Monta strings do card 'Vai ser criado' para exibicao em tempo real."""
    eg = _eg()
    op = op or {}
    nome_fam = eg._nome_familia_esquadria(cat, modelo)
    lista_t = list(tipos or [])
    if not lista_t:
        lista_t = _catalogo_padrao_tipos(cat, modelo)
    tipos_nomes = [eg._nome_tipo_esquadria(w_m, h_m) for (w_m, h_m) in lista_t]
    if len(tipos_nomes) > 5:
        tipos_txt = u", ".join(tipos_nomes[:5]) + u" (+{})".format(len(tipos_nomes) - 5)
    else:
        tipos_txt = u", ".join(tipos_nomes)
    arq = u"Família única multitipo (4 subfamílias aninhadas)" if cat == "porta" else u"Família única multitipo (OST_Windows)"
    pasta = unicode(op.get("out_dir") or eg.DEFAULT_OUT_DIR)
    return {
        "nome_familia": nome_fam + u".rfa",
        "tipos_texto": tipos_txt,
        "qtd_tipos": len(tipos_nomes),
        "arquitetura": arq,
        "pasta": pasta,
    }


# ==============================================================================
# FALLBACK PNG PYTHON PURO (PARA AMBIENTES SEM SYSTEM.DRAWING)
# ==============================================================================

def _png_chunk(tag, dados):
    return (
        struct.pack(">I", len(dados))
        + tag
        + dados
        + struct.pack(">I", zlib.crc32(tag + dados) & 0xFFFFFFFF)
    )


def _codificar_png_rgb(largura, altura, buf_rgb):
    raw_rows = bytearray()
    stride = largura * 3
    for y in range(altura):
        raw_rows.append(0)
        ini = y * stride
        raw_rows.extend(buf_rgb[ini:ini + stride])
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _px_rect(buf, w, h, x0, y0, x1, y1, rgb):
    xa = max(0, min(w - 1, int(round(min(x0, x1)))))
    xb = max(0, min(w - 1, int(round(max(x0, x1)))))
    ya = max(0, min(h - 1, int(round(min(y0, y1)))))
    yb = max(0, min(h - 1, int(round(max(y0, y1)))))
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    for py in range(ya, yb + 1):
        row_off = py * w * 3
        for px in range(xa, xb + 1):
            idx = row_off + px * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b


def _px_line(buf, w, h, x0, y0, x1, y1, rgb):
    ix0, iy0 = int(round(x0)), int(round(y0))
    ix1, iy1 = int(round(x1)), int(round(y1))
    dx = abs(ix1 - ix0)
    dy = abs(iy1 - iy0)
    sx = 1 if ix0 < ix1 else -1
    sy = 1 if iy0 < iy1 else -1
    err = dx - dy
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    while True:
        if 0 <= ix0 < w and 0 <= iy0 < h:
            idx = (iy0 * w + ix0) * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
        if ix0 == ix1 and iy0 == iy1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            ix0 += sx
        if e2 < dx:
            err += dx
            iy0 += sy


# ==============================================================================
# RENDERIZACAO 2D (SYSTEM.DRAWING + FALLBACK PYTHON PURO)
# ==============================================================================

def _sd_cor(rgb, alpha=255):
    return SD.Color.FromArgb(int(alpha), int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _sd_pointf_array(pts_px):
    pts = [SD.PointF(float(x), float(y)) for (x, y) in pts_px]
    if Array is not None:
        return Array[SD.PointF](pts)
    return pts


def _sd_bitmap_para_png_bytes(bmp):
    ms = MemoryStream()
    try:
        bmp.Save(ms, SDI.ImageFormat.Png)
        return bytes(bytearray(ms.ToArray()))
    finally:
        ms.Dispose()


def _transform_2d(xmin, xmax, ymin, ymax, px_w, px_h, pad=38.0):
    span_x = max(1e-3, float(xmax - xmin))
    span_y = max(1e-3, float(ymax - ymin))
    esc = min((px_w - 2.0 * pad) / span_x, (px_h - 2.0 * pad) / span_y)
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    ox = px_w * 0.5
    oy = px_h * 0.5

    def to_px(x, y):
        return (ox + (float(x) - cx) * esc, oy - (float(y) - cy) * esc)

    return to_px, esc


def _desenhar_cota_sd(g, font, x0, y0, x1, y1, texto, cor_cota):
    pen = SD.Pen(cor_cota, 1.0)
    brush = SD.SolidBrush(cor_cota)
    try:
        g.DrawLine(pen, float(x0), float(y0), float(x1), float(y1))
        g.DrawLine(pen, float(x0 - 3), float(y0 + 3), float(x0 + 3), float(y0 - 3))
        g.DrawLine(pen, float(x1 - 3), float(y1 + 3), float(x1 + 3), float(y1 - 3))
        sz = g.MeasureString(texto, font)
        mx = 0.5 * (x0 + x1) - sz.Width * 0.5
        my = 0.5 * (y0 + y1) - sz.Height * 0.5
        bg = SD.SolidBrush(SD.Color.FromArgb(235, 248, 250, 252))
        try:
            g.FillRectangle(bg, float(mx - 3), float(my - 1), float(sz.Width + 6), float(sz.Height + 2))
        finally:
            bg.Dispose()
        g.DrawString(texto, font, brush, float(mx), float(my))
    finally:
        pen.Dispose()
        brush.Dispose()


def renderizar_elevacao_png(cena, largura_px=420, altura_px=400):
    """Renderiza vista frontal colorida em escala real com cotas e linhas ABNT."""
    w_px = max(120, int(largura_px))
    h_px = max(120, int(altura_px))
    plano = cena["plano"]
    cat = cena["cat"]
    modelo = cena["modelo"]
    cotas = cena["cotas"]

    if cat == "porta":
        W_b = plano["w_ft"]
        H_b = plano["h_ft"]
        marg = max(0.8, W_b * 0.25)
        xmin, xmax = -W_b * 0.5 - marg, W_b * 0.5 + marg
        zmin, zmax = -0.35, H_b + max(0.6, H_b * 0.14)
    else:
        W_b = plano["w_ft"]
        H_b = plano["h_ft"]
        Z0 = plano["z0_ft"]
        marg = max(0.8, W_b * 0.24)
        xmin, xmax = -W_b * 0.5 - marg, W_b * 0.5 + marg
        zmin, zmax = 0.0, Z0 + H_b + max(0.6, H_b * 0.22)

    to_px, esc = _transform_2d(xmin, xmax, zmin, zmax, w_px, h_px, pad=40.0)

    if not HAS_SYSTEM_DRAWING:
        buf = bytearray([248, 250, 252] * (w_px * h_px))
        # Parede e folha simplificadas no fallback Python puro
        p0 = to_px(xmin + 0.1, max(0.0, zmin))
        p1 = to_px(xmax - 0.1, zmax - 0.1)
        _px_rect(buf, w_px, h_px, p0[0], p1[1], p1[0], p0[1], cena["cor_parede"])
        for cx in plano.get("folha", []):
            a = to_px(cx[0], cx[4])
            b = to_px(cx[1], cx[5])
            _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena["cor_rgb"])
        for cx in plano.get("vidro", []):
            a = to_px(cx[0], cx[4])
            b = to_px(cx[1], cx[5])
            _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena["cor_vidro"])
        return _codificar_png_rgb(w_px, h_px, buf)

    bmp = SD.Bitmap(w_px, h_px)
    try:
        g = SD.Graphics.FromImage(bmp)
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        # Fundo de parede + hachura diagonal leve
        pw0, pz1 = to_px(xmin, zmax)
        pw1, pz0 = to_px(xmax, 0.0)
        b_par = SD.SolidBrush(_sd_cor(cena["cor_parede"]))
        p_par = SD.Pen(SD.Color.FromArgb(180, 190, 204), 1.0)
        p_hatch = SD.Pen(SD.Color.FromArgb(208, 215, 225), 1.0)
        try:
            g.FillRectangle(b_par, float(pw0), float(pz1), float(pw1 - pw0), float(pz0 - pz1))
            step = 18
            span = int((pw1 - pw0) + (pz0 - pz1))
            for k in range(0, span, step):
                g.DrawLine(p_hatch, float(pw0 + k), float(pz1), float(pw0), float(pz1 + k))
            g.DrawRectangle(p_par, float(pw0), float(pz1), float(pw1 - pw0), float(pz0 - pz1))
        finally:
            b_par.Dispose()
            p_par.Dispose()
            p_hatch.Dispose()

        # Linha de piso
        p_piso = SD.Pen(SD.Color.FromArgb(71, 85, 105), 2.0)
        try:
            g.DrawLine(p_piso, float(pw0 - 10), float(pz0), float(pw1 + 10), float(pz0))
        finally:
            p_piso.Dispose()

        pen_cont = SD.Pen(SD.Color.FromArgb(51, 65, 85), 1.1)
        b_marco = SD.SolidBrush(_sd_cor(cena["cor_marco"]))
        b_folha = SD.SolidBrush(_sd_cor(cena["cor_rgb"]))
        b_friso = SD.SolidBrush(_sd_cor(cena["cor_friso"]))
        b_vidro = SD.SolidBrush(_sd_cor(cena["cor_vidro"], 210))
        b_metal = SD.SolidBrush(_sd_cor(cena["cor_metal"]))

        try:
            def _fill_box_xz(x0, x1, z0, z1, brush):
                pa = to_px(x0, z1)
                pb = to_px(x1, z0)
                w_r = max(1.0, pb[0] - pa[0])
                h_r = max(1.0, pb[1] - pa[1])
                g.FillRectangle(brush, float(pa[0]), float(pa[1]), float(w_r), float(h_r))
                g.DrawRectangle(pen_cont, float(pa[0]), float(pa[1]), float(w_r), float(h_r))

            # Guarnicoes chanfradas 45° (apenas lado int para elevacao)
            if cat == "porta" and cena["guarnicao"]:
                for item_g in plano.get("guarnicoes_chanfro_45", []):
                    if item_g.get("lado") != "int":
                        continue
                    pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in item_g["pts_xz"]])
                    g.FillPolygon(b_marco, pts_sd)
                    g.DrawPolygon(pen_cont, pts_sd)

            # Batente / Marco
            for cx in plano.get("batente", []):
                _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_marco)

            # Batedores da pivotante
            for b in plano.get("batedores_pivotante", []):
                bx0, bx1, _, _, bz0, bz1 = b["box"]
                _fill_box_xz(bx0, bx1, bz0, bz1, b_marco)

            # Trilho / Bando
            for tr in plano.get("trilho_sistema", []):
                bx0, bx1, _, _, bz0, bz1 = tr["box"]
                _fill_box_xz(bx0, bx1, bz0, bz1, b_metal if tr.get("mat") == "metal" else b_marco)

            # Folha(s) + Frisos
            for cx in plano.get("folha", []):
                eh_fr = (len(cx) > 10 and cx[10] == "friso")
                _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_friso if eh_fr else b_folha)

            # Vidro + reflexo diagonal suave
            pen_refl = SD.Pen(SD.Color.FromArgb(145, 255, 255, 255), 1.4)
            try:
                for cx in plano.get("vidro", []):
                    _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_vidro)
                    pa = to_px(cx[0], cx[5])
                    pb = to_px(cx[1], cx[4])
                    vw = pb[0] - pa[0]
                    vh = pb[1] - pa[1]
                    if vw > 10 and vh > 10:
                        g.DrawLine(pen_refl, float(pa[0] + vw * 0.2), float(pa[1] + vh * 0.65), float(pa[0] + vw * 0.65), float(pa[1] + vh * 0.2))
                        g.DrawLine(pen_refl, float(pa[0] + vw * 0.35), float(pa[1] + vh * 0.8), float(pa[0] + vw * 0.8), float(pa[1] + vh * 0.35))
            finally:
                pen_refl.Dispose()

            # Molduras do visor
            for m_poly in plano.get("molduras_visor", []):
                pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in m_poly["pts_xz"]])
                g.FillPolygon(b_marco, pts_sd)

            # Ferragem
            for item_f in plano.get("ferragem", []):
                tf = item_f.get("tipo")
                if tf == "box":
                    bx0, bx1, _, _, bz0, bz1 = item_f["box"]
                    _fill_box_xz(bx0, bx1, bz0, bz1, b_metal)
                elif tf == "cilindro_y":
                    pc = to_px(item_f["cx"], item_f["cz"])
                    rr = max(2.0, item_f["r"] * esc)
                    g.FillEllipse(b_metal, float(pc[0] - rr), float(pc[1] - rr), float(2 * rr), float(2 * rr))
                    g.DrawEllipse(pen_cont, float(pc[0] - rr), float(pc[1] - rr), float(2 * rr), float(2 * rr))
                elif tf == "poly":
                    pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in item_f["pts_xz"]])
                    g.FillPolygon(b_metal, pts_sd)
                    g.DrawPolygon(pen_cont, pts_sd)

            # Linhas ABNT tracejadas de abertura em elevacao
            pen_abnt = SD.Pen(SD.Color.FromArgb(30, 64, 175), 1.2)
            pen_abnt.DashStyle = SD2D.DashStyle.Dash
            pen_seta = SD.Pen(SD.Color.FromArgb(30, 64, 175), 1.3)
            try:
                if cat == "porta":
                    s2d = plano.get("simbologia_2d", {})
                    for (ax, az), (bx, bz) in s2d.get("linhas_elevacao", []):
                        pa = to_px(ax, az)
                        pb = to_px(bx, bz)
                        g.DrawLine(pen_abnt, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                    for (ax, az), (bx, bz) in s2d.get("linhas_elevacao_solidas", []):
                        pa = to_px(ax, az)
                        pb = to_px(bx, bz)
                        g.DrawLine(pen_seta, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                else:
                    Z0_j = plano["z0_ft"]
                    Z1_j = Z0_j + plano["h_ft"]
                    Zm_j = 0.5 * (Z0_j + Z1_j)
                    W_j = plano["w_ft"]
                    if modelo == "maxim_ar":
                        for pA, pB in (((-W_j * 0.44, Z1_j - 0.1), (0.0, Z0_j + 0.1)), ((W_j * 0.44, Z1_j - 0.1), (0.0, Z0_j + 0.1))):
                            pa, pb = to_px(*pA), to_px(*pB)
                            g.DrawLine(pen_abnt, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                    elif modelo == "basculante":
                        for pA, pB in (((-W_j * 0.44, Zm_j), (0.0, Z1_j - 0.1)), ((W_j * 0.44, Zm_j), (0.0, Z1_j - 0.1))):
                            pa, pb = to_px(*pA), to_px(*pB)
                            g.DrawLine(pen_abnt, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                    elif modelo == "correr_2f":
                        pa, pb = to_px(-W_j * 0.32, Zm_j), to_px(-W_j * 0.08, Zm_j)
                        g.DrawLine(pen_seta, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
                        g.DrawLine(pen_seta, float(pb[0]), float(pb[1]), float(pb[0] - 5), float(pb[1] - 4))
                        g.DrawLine(pen_seta, float(pb[0]), float(pb[1]), float(pb[0] - 5), float(pb[1] + 4))
            finally:
                pen_abnt.Dispose()
                pen_seta.Dispose()

            # Cotas externas (Largura, Altura e Peitoril)
            fnt = SD.Font("Segoe UI", 8.0, SD.FontStyle.Bold)
            cor_cota = SD.Color.FromArgb(2, 132, 199)
            try:
                w_lbl = u"{:.0f} cm".format(cotas["w_livre_cm"])
                h_lbl = u"{:.0f} cm".format(cotas["h_livre_cm"])
                if cat == "porta":
                    c_wl = to_px(-plano["w_livre_ft"] * 0.5, -0.18)
                    c_wr = to_px(plano["w_livre_ft"] * 0.5, -0.18)
                    _desenhar_cota_sd(g, fnt, c_wl[0], c_wl[1], c_wr[0], c_wr[1], w_lbl, cor_cota)
                    c_hb = to_px(W_b * 0.5 + 0.35, 0.0)
                    c_ht = to_px(W_b * 0.5 + 0.35, plano["h_livre_ft"])
                    _desenhar_cota_sd(g, fnt, c_hb[0], c_hb[1], c_ht[0], c_ht[1], h_lbl, cor_cota)
                else:
                    Z0_j = plano["z0_ft"]
                    Z1_j = Z0_j + plano["h_ft"]
                    c_wl = to_px(-W_b * 0.5, Z1_j + 0.32)
                    c_wr = to_px(W_b * 0.5, Z1_j + 0.32)
                    _desenhar_cota_sd(g, fnt, c_wl[0], c_wl[1], c_wr[0], c_wr[1], w_lbl, cor_cota)
                    c_hb = to_px(W_b * 0.5 + 0.32, Z0_j)
                    c_ht = to_px(W_b * 0.5 + 0.32, Z1_j)
                    _desenhar_cota_sd(g, fnt, c_hb[0], c_hb[1], c_ht[0], c_ht[1], h_lbl, cor_cota)
                    if cotas["sill_cm"] > 1.0:
                        c_sb = to_px(-W_b * 0.5 - 0.32, 0.0)
                        c_st = to_px(-W_b * 0.5 - 0.32, Z0_j)
                        _desenhar_cota_sd(g, fnt, c_sb[0], c_sb[1], c_st[0], c_st[1], u"P:{:.0f}".format(cotas["sill_cm"]), cor_cota)
            finally:
                fnt.Dispose()
        finally:
            pen_cont.Dispose()
            b_marco.Dispose()
            b_folha.Dispose()
            b_friso.Dispose()
            b_vidro.Dispose()
            b_metal.Dispose()
            g.Dispose()

        return _sd_bitmap_para_png_bytes(bmp)
    finally:
        bmp.Dispose()


def renderizar_planta_2d_png(cena, largura_px=420, altura_px=400):
    """Renderiza corte horizontal em Planta 2D com parede, marco, guarnicoes e arcos ABNT."""
    w_px = max(120, int(largura_px))
    h_px = max(120, int(altura_px))
    plano = cena["plano"]
    cat = cena["cat"]
    modelo = cena["modelo"]
    ab = cena["abertura_frac"]
    cotas = cena["cotas"]

    if cat == "porta":
        W_b = plano["w_ft"]
        W_l = plano["w_livre_ft"]
        by0, by1 = plano["by0"], plano["by1"]
        marg_x = max(0.7, W_b * 0.25)
        xmin, xmax = -W_b * 0.5 - marg_x, W_b * 0.5 + marg_x
        ymin = min(by0 - 0.6, -W_l * 0.35)
        ymax = max(by1 + W_l + 0.5, by1 + 1.2)
    else:
        W_b = plano["w_ft"]
        bd = max(5.0, min(cotas["bd_cm"], 12.0)) * CM
        by0, by1 = -bd * 0.5, bd * 0.5
        marg_x = max(0.7, W_b * 0.25)
        xmin, xmax = -W_b * 0.5 - marg_x, W_b * 0.5 + marg_x
        ymin, ymax = -1.6, 1.6

    to_px, esc = _transform_2d(xmin, xmax, ymin, ymax, w_px, h_px, pad=36.0)

    if not HAS_SYSTEM_DRAWING:
        buf = bytearray([248, 250, 252] * (w_px * h_px))
        pa = to_px(xmin, by1)
        pb = to_px(-W_b * 0.5, by0)
        _px_rect(buf, w_px, h_px, pa[0], pa[1], pb[0], pb[1], cena["cor_parede"])
        pc = to_px(W_b * 0.5, by1)
        pd = to_px(xmax, by0)
        _px_rect(buf, w_px, h_px, pc[0], pc[1], pd[0], pd[1], cena["cor_parede"])
        return _codificar_png_rgb(w_px, h_px, buf)

    bmp = SD.Bitmap(w_px, h_px)
    try:
        g = SD.Graphics.FromImage(bmp)
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        b_par = SD.SolidBrush(_sd_cor(cena["cor_parede"]))
        p_par = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.4)
        b_marco = SD.SolidBrush(_sd_cor(cena["cor_marco"]))
        b_folha = SD.SolidBrush(_sd_cor(cena["cor_rgb"]))
        p_cont = SD.Pen(SD.Color.FromArgb(30, 41, 59), 1.2)
        p_arc = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.4)
        p_arc.DashStyle = SD2D.DashStyle.Dash

        try:
            # Paredes esquerda e direita
            for wx0, wx1 in ((xmin, -W_b * 0.5), (W_b * 0.5, xmax)):
                pa = to_px(wx0, by1)
                pb = to_px(wx1, by0)
                g.FillRectangle(b_par, float(pa[0]), float(pa[1]), float(pb[0] - pa[0]), float(pb[1] - pa[1]))
                g.DrawRectangle(p_par, float(pa[0]), float(pa[1]), float(pb[0] - pa[0]), float(pb[1] - pa[1]))

            if cat == "porta":
                # Montantes do marco em XY
                for m_xy in plano.get("batente_montantes_xy", []):
                    pts_sd = _sd_pointf_array([to_px(px, py) for (px, py) in m_xy["pts_xy"]])
                    g.FillPolygon(b_marco, pts_sd)
                    g.DrawPolygon(p_cont, pts_sd)

                # Guarnicoes em planta (montantes verticais)
                if cena["guarnicao"]:
                    for cx in plano.get("guarnicoes_vert", []):
                        pa = to_px(cx[0], cx[3])
                        pb = to_px(cx[1], cx[2])
                        g.FillRectangle(b_marco, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))

                # Batedores da pivotante
                for b in plano.get("batedores_pivotante", []):
                    if b.get("peca") == "vert":
                        bx0, bx1, by0_b, by1_b, _, _ = b["box"]
                        pa = to_px(bx0, by1_b)
                        pb = to_px(bx1, by0_b)
                        g.FillRectangle(b_marco, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))

                # Arcos tracejados ABNT da simbologia 2D
                s2d = plano.get("simbologia_2d", {})
                for arc in s2d.get("arcos", []):
                    p_s, p_e, p_m = arc
                    # Aproxima arco por 24 segmentos via circunferencia pelos 3 pontos ou centro
                    ax, ay = p_s
                    bx, by = p_e
                    mx, my = p_m
                    # Centro aproximado usando formulas do modelo
                    if modelo == "pivotante":
                        xp = plano["x_l0"] + plano["metricas"]["recuo_pivo_ft"]
                        cx_a, cy_a = xp, 0.0
                    elif modelo == "balcao_giro_2f":
                        cx_a = -plano["w_livre_ft"] * 0.5 if ax < 0.0 else plano["w_livre_ft"] * 0.5
                        cy_a = by1
                    else:
                        cx_a, cy_a = plano["x_l0"], by1
                    r_a = math.hypot(ax - cx_a, ay - cy_a)
                    a0 = math.atan2(ay - cy_a, ax - cx_a)
                    a1 = math.atan2(by - cy_a, bx - cx_a)
                    am = math.atan2(my - cy_a, mx - cx_a)
                    # Escolhe sentido que passa mais perto de am
                    da = a1 - a0
                    while da > math.pi:
                        da -= 2.0 * math.pi
                    while da < -math.pi:
                        da += 2.0 * math.pi
                    pts_arc = []
                    for k in range(25):
                        t_k = float(k) / 24.0
                        ang_k = a0 + da * t_k
                        pts_arc.append(to_px(cx_a + r_a * math.cos(ang_k), cy_a + r_a * math.sin(ang_k)))
                    g.DrawLines(p_arc, _sd_pointf_array(pts_arc))

                # Folhas 2D animadas conforme slider de abertura
                met = plano["metricas"]
                ft = met["ft_ft"]
                if modelo in ("lisa", "frisada", "visor"):
                    ang = math.radians(90.0 * ab)
                    x0_f, x1_f = plano["x_l0"], plano["x_l1"]
                    fy0_f, fy1_f = by1 - ft, by1
                    pts_loc = [(x0_f, fy0_f), (x1_f, fy0_f), (x1_f, fy1_f), (x0_f, fy1_f)]
                    c, s = math.cos(ang), math.sin(ang)
                    px_p, py_p = x0_f, by1
                    pts_rot = _sd_pointf_array([to_px(px_p + (px - px_p) * c - (py - py_p) * s, py_p + (px - px_p) * s + (py - py_p) * c) for (px, py) in pts_loc])
                    g.FillPolygon(b_folha, pts_rot)
                    g.DrawPolygon(p_cont, pts_rot)
                elif modelo == "balcao_giro_2f":
                    ang = math.radians(90.0 * ab)
                    c, s = math.cos(ang), math.sin(ang)
                    wf = met["folha_w_ft"]
                    fh = 0.5 * met["fresta_ft"]
                    for lado, pivo_x, sinal, xa, xb in (
                        ("e", -met["w_livre_ft"] * 0.5, 1.0, -fh - wf, -fh),
                        ("d", met["w_livre_ft"] * 0.5, -1.0, fh, fh + wf),
                    ):
                        pts_l = [(xa, by1 - ft), (xb, by1 - ft), (xb, by1), (xa, by1)]
                        a_r = ang * sinal
                        ca, sa = math.cos(a_r), math.sin(a_r)
                        pts_r = _sd_pointf_array([to_px(pivo_x + (px - pivo_x) * ca - (py - by1) * sa, by1 + (px - pivo_x) * sa + (py - by1) * ca) for (px, py) in pts_l])
                        g.FillPolygon(b_folha, pts_r)
                        g.DrawPolygon(p_cont, pts_r)
                elif modelo == "pivotante":
                    ang = math.radians(75.0 * ab)
                    c, s = math.cos(ang), math.sin(ang)
                    px_p = plano["x_l0"] + met["recuo_pivo_ft"]
                    pts_l = [(plano["x_l0"], -ft * 0.5), (plano["x_l1"], -ft * 0.5), (plano["x_l1"], ft * 0.5), (plano["x_l0"], ft * 0.5)]
                    pts_r = _sd_pointf_array([to_px(px_p + (px - px_p) * c - py * s, (px - px_p) * s + py * c) for (px, py) in pts_l])
                    g.FillPolygon(b_folha, pts_r)
                    g.DrawPolygon(p_cont, pts_r)
                elif modelo in ("camarao_2f", "camarao_4f"):
                    eg = _eg()
                    ang_c = 75.0 * ab
                    xL_s = -met["w_livre_ft"] * 0.5 + met["folga_inst"]
                    xR_s = met["w_livre_ft"] * 0.5 - met["folga_inst"]
                    polys, _ = eg._par_camarao_polys_2d(xL_s, 1.0, met["folha_w_ft"], ft, y_eixo=0.0, ang_graus=ang_c)
                    if modelo == "camarao_4f":
                        polys_d, _ = eg._par_camarao_polys_2d(xR_s, -1.0, met["folha_w_ft"], ft, y_eixo=0.0, ang_graus=ang_c)
                        polys.extend(polys_d)
                    for poly in polys:
                        pts_sd = _sd_pointf_array([to_px(px, py) for (px, py) in poly])
                        g.FillPolygon(b_folha, pts_sd)
                        g.DrawPolygon(p_cont, pts_sd)
                elif modelo == "correr":
                    dx_s = 0.85 * met["folha_w_ft"] * ab
                    fy0_c = by1 + 2.0 * CM
                    pa = to_px(plano["x_l0"] + dx_s, fy0_c + ft)
                    pb = to_px(plano["x_l1"] + dx_s, fy0_c)
                    g.FillRectangle(b_folha, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                    g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                    if s2d.get("seta"):
                        (sx0, sy0), (sx1, sy1) = s2d["seta"]
                        sa, sb = to_px(sx0, sy0), to_px(sx1, sy1)
                        g.DrawLine(p_arc, float(sa[0]), float(sa[1]), float(sb[0]), float(sb[1]))
                elif modelo in ("correr_2f", "balcao_correr_2f"):
                    dx_s = 0.85 * max(0.0, met["w_livre_ft"] - met["folha_w_ft"]) * ab
                    trans = met["transpasse_ft"]
                    f_specs = [
                        (-met["w_livre_ft"] * 0.5 + dx_s, 0.5 * trans + dx_s, -2.2 * CM),
                        (-0.5 * trans, met["w_livre_ft"] * 0.5, 2.2 * CM),
                    ]
                    for fx0, fx1, fyc in f_specs:
                        pa = to_px(fx0, fyc + ft * 0.5)
                        pb = to_px(fx1, fyc - ft * 0.5)
                        g.FillRectangle(b_folha, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
            else:
                for cx in plano.get("batente", [])[:2]:
                    pa = to_px(cx[0], cx[3])
                    pb = to_px(cx[1], cx[2])
                    g.FillRectangle(b_marco, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                    g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                for cx in plano.get("vidro", []):
                    pa = to_px(cx[0], cx[3])
                    pb = to_px(cx[1], cx[2])
                    g.DrawLine(p_arc, float(pa[0]), float(0.5 * (pa[1] + pb[1])), float(pb[0]), float(0.5 * (pa[1] + pb[1])))

            # Cotas em planta
            fnt = SD.Font("Segoe UI", 8.0, SD.FontStyle.Bold)
            cor_cota = SD.Color.FromArgb(2, 132, 199)
            try:
                c_wl = to_px(-cotas["w_livre_cm"] * 0.5 * CM, by0 - 0.38)
                c_wr = to_px(cotas["w_livre_cm"] * 0.5 * CM, by0 - 0.38)
                _desenhar_cota_sd(g, fnt, c_wl[0], c_wl[1], c_wr[0], c_wr[1], u"Vão {:.0f} cm".format(cotas["w_livre_cm"]), cor_cota)
            finally:
                fnt.Dispose()
        finally:
            b_par.Dispose()
            p_par.Dispose()
            b_marco.Dispose()
            b_folha.Dispose()
            p_cont.Dispose()
            p_arc.Dispose()
            g.Dispose()

        return _sd_bitmap_para_png_bytes(bmp)
    finally:
        bmp.Dispose()


def gerar_miniatura_modelo_png(cat, modelo, cor_rgb=(165, 118, 84), tamanho_px=72):
    """Gera miniatura estilizada em PNG para um dos 14 modelos (com cache)."""
    sz = max(32, int(tamanho_px))
    key = (cat, modelo, tuple(cor_rgb), sz)
    if key in _CACHE_MINIATURAS:
        return _CACHE_MINIATURAS[key]

    if not HAS_SYSTEM_DRAWING:
        buf = bytearray([248, 250, 252] * (sz * sz))
        _px_rect(buf, sz, sz, 10, 8, sz - 10, sz - 8, _escurecer_rgb(cor_rgb, -18))
        _px_rect(buf, sz, sz, 14, 12, sz - 14, sz - 10, cor_rgb)
        if cat == "janela" or "balcao" in modelo or modelo in ("visor", "correr_2f"):
            _px_rect(buf, sz, sz, 18, 16, sz - 18, int(sz * 0.55), (176, 220, 240))
        out = _codificar_png_rgb(sz, sz, buf)
        _CACHE_MINIATURAS[key] = out
        return out

    bmp = SD.Bitmap(sz, sz)
    try:
        g = SD.Graphics.FromImage(bmp)
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        b_marco = SD.SolidBrush(_sd_cor(_escurecer_rgb(cor_rgb, -20)))
        b_folha = SD.SolidBrush(_sd_cor(cor_rgb))
        b_vidro = SD.SolidBrush(SD.Color.FromArgb(220, 176, 220, 240))
        p_esc = SD.Pen(SD.Color.FromArgb(30, 41, 59), 1.1)
        p_abnt = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.1)
        p_abnt.DashStyle = SD2D.DashStyle.Dash

        try:
            if cat == "porta":
                x0, y0, x1, y1 = sz * 0.22, sz * 0.10, sz * 0.78, sz * 0.90
                if modelo in ("correr_2f", "balcao_giro_2f", "balcao_correr_2f", "camarao_4f"):
                    x0, x1 = sz * 0.12, sz * 0.88
                g.FillRectangle(b_marco, float(x0), float(y0), float(x1 - x0), float(y1 - y0))
                g.DrawRectangle(p_esc, float(x0), float(y0), float(x1 - x0), float(y1 - y0))
                fx0, fy0, fx1, fy1 = x0 + 4, y0 + 4, x1 - 4, y1
                g.FillRectangle(b_folha, float(fx0), float(fy0), float(fx1 - fx0), float(fy1 - fy0))
                g.DrawRectangle(p_esc, float(fx0), float(fy0), float(fx1 - fx0), float(fy1 - fy0))

                if modelo == "frisada":
                    for i in range(1, 5):
                        zy = fy0 + (fy1 - fy0) * (0.18 + i * 0.14)
                        g.DrawLine(p_esc, float(fx0 + 2), float(zy), float(fx1 - 2), float(zy))
                elif modelo == "visor":
                    g.FillRectangle(b_vidro, float(fx0 + 5), float(fy0 + 6), float(fx1 - fx0 - 10), float((fy1 - fy0) * 0.34))
                    g.DrawRectangle(p_esc, float(fx0 + 5), float(fy0 + 6), float(fx1 - fx0 - 10), float((fy1 - fy0) * 0.34))
                elif modelo == "pivotante":
                    xp = fx0 + (fx1 - fx0) * 0.24
                    g.DrawLine(p_abnt, float(xp), float(fy0), float(fx1), float(0.5 * (fy0 + fy1)))
                    g.DrawLine(p_abnt, float(xp), float(fy1), float(fx1), float(0.5 * (fy0 + fy1)))
                    g.DrawLine(p_abnt, float(xp), float(fy0), float(fx0), float(0.5 * (fy0 + fy1)))
                    g.DrawLine(p_abnt, float(xp), float(fy1), float(fx0), float(0.5 * (fy0 + fy1)))
                elif modelo == "correr":
                    g.FillRectangle(b_marco, float(x0 - 3), float(y0 - 3), float((x1 - x0) * 1.35), 5.0)
                    ym = 0.5 * (fy0 + fy1)
                    g.DrawLine(p_abnt, float(fx0 + 6), float(ym), float(fx1 - 6), float(ym))
                elif modelo in ("correr_2f", "balcao_giro_2f", "balcao_correr_2f"):
                    xm = 0.5 * (fx0 + fx1)
                    g.DrawLine(p_esc, float(xm), float(fy0), float(xm), float(fy1))
                    for sx0, sx1 in ((fx0 + 4, xm - 3), (xm + 3, fx1 - 4)):
                        g.FillRectangle(b_vidro, float(sx0), float(fy0 + 5), float(sx1 - sx0), float(fy1 - fy0 - 10))
                        g.DrawRectangle(p_esc, float(sx0), float(fy0 + 5), float(sx1 - sx0), float(fy1 - fy0 - 10))
                        if "balcao" in modelo:
                            for r in range(1, 4):
                                yr = fy0 + 5 + (fy1 - fy0 - 10) * (float(r) / 4.0)
                                g.DrawLine(p_esc, float(sx0), float(yr), float(sx1), float(yr))
                elif modelo in ("camarao_2f", "camarao_4f"):
                    n_c = 4 if modelo == "camarao_4f" else 2
                    w_c = (fx1 - fx0) / float(n_c)
                    for i in range(1, n_c):
                        xi = fx0 + i * w_c
                        g.DrawLine(p_esc, float(xi), float(fy0), float(xi), float(fy1))
                    g.DrawLine(p_abnt, float(fx0), float(fy0), float(fx0 + w_c), float(0.5 * (fy0 + fy1)))
                    g.DrawLine(p_abnt, float(fx0), float(fy1), float(fx0 + w_c), float(0.5 * (fy0 + fy1)))
                else:
                    g.DrawLine(p_abnt, float(fx0), float(fy0), float(fx1), float(0.5 * (fy0 + fy1)))
                    g.DrawLine(p_abnt, float(fx0), float(fy1), float(fx1), float(0.5 * (fy0 + fy1)))
            else:
                x0, y0, x1, y1 = sz * 0.14, sz * 0.24, sz * 0.86, sz * 0.76
                g.FillRectangle(b_marco, float(x0), float(y0), float(x1 - x0), float(y1 - y0))
                g.DrawRectangle(p_esc, float(x0), float(y0), float(x1 - x0), float(y1 - y0))
                g.FillRectangle(b_vidro, float(x0 + 4), float(y0 + 4), float(x1 - x0 - 8), float(y1 - y0 - 8))
                g.DrawRectangle(p_esc, float(x0 + 4), float(y0 + 4), float(x1 - x0 - 8), float(y1 - y0 - 8))
                if modelo == "correr_2f":
                    xm = 0.5 * (x0 + x1)
                    g.DrawLine(p_esc, float(xm), float(y0 + 4), float(xm), float(y1 - 4))
                elif modelo == "maxim_ar":
                    g.DrawLine(p_abnt, float(x0 + 4), float(y0 + 4), float(0.5 * (x0 + x1)), float(y1 - 4))
                    g.DrawLine(p_abnt, float(x1 - 4), float(y0 + 4), float(0.5 * (x0 + x1)), float(y1 - 4))
                elif modelo == "basculante":
                    ym = 0.5 * (y0 + y1)
                    g.DrawLine(p_abnt, float(x0 + 4), float(ym), float(0.5 * (x0 + x1)), float(y0 + 4))
                    g.DrawLine(p_abnt, float(x1 - 4), float(ym), float(0.5 * (x0 + x1)), float(y0 + 4))
        finally:
            b_marco.Dispose()
            b_folha.Dispose()
            b_vidro.Dispose()
            p_esc.Dispose()
            p_abnt.Dispose()
            g.Dispose()

        out = _sd_bitmap_para_png_bytes(bmp)
        _CACHE_MINIATURAS[key] = out
        return out
    finally:
        bmp.Dispose()

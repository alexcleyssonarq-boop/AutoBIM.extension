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
# CATALOGO VISUAL AGRUPADO (10 PORTAS + 21 JANELAS)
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
    # Janelas de Correr (7)
    ("janela", "correr_2f", u"Correr - 2 Folhas", u"Duas folhas de vidro deslizantes em 2 vias.", u"Janelas de Correr"),
    ("janela", "correr_2f_veneziana", u"Correr - 2 Folhas Veneziana", u"Duas folhas em madeira com aletas de veneziana.", u"Janelas de Correr"),
    ("janela", "correr_3f", u"Correr - 3 Folhas (3 Vias)", u"Três folhas de vidro em 3 vias (2 móveis e 1 fixa).", u"Janelas de Correr"),
    ("janela", "correr_3f_2vias_lat", u"Correr - 3 Folhas (2 Vias Lat.)", u"Folha central fixa, laterais móveis e pingadeira.", u"Janelas de Correr"),
    ("janela", "correr_4f_2vias", u"Correr - 4 Folhas (2 Vias)", u"Quatro folhas de vidro com abertura central em 2 vias.", u"Janelas de Correr"),
    ("janela", "correr_4f_veneziana_2vias", u"Correr - 4 Folhas Veneziana", u"Quatro folhas em madeira com veneziana em 2 vias.", u"Janelas de Correr"),
    ("janela", "correr_5f", u"Correr - 5 Folhas", u"Cinco folhas moduladas em faixa com pingadeira.", u"Janelas de Correr"),
    # Janelas Maxim-ar (5)
    ("janela", "maxim_ar", u"Maxim-ar - 1 Folha", u"Folha única projetante com alavanca inferior.", u"Janelas Maxim-ar"),
    ("janela", "maxim_ar_2f", u"Maxim-ar - 2 Folhas", u"Dois módulos projetantes lado a lado com montante.", u"Janelas Maxim-ar"),
    ("janela", "maxim_ar_3f", u"Maxim-ar - 3 Folhas", u"Três módulos projetantes no mesmo marco.", u"Janelas Maxim-ar"),
    ("janela", "maxim_ar_4f", u"Maxim-ar - 4 Folhas", u"Quatro módulos projetantes em faixa horizontal.", u"Janelas Maxim-ar"),
    ("janela", "maxim_ar_band_inf_1f", u"Maxim-ar + Bandeira Inferior", u"Folha superior projetante e bandeira inferior fixa.", u"Janelas Maxim-ar"),
    # Janelas de Giro (4)
    ("janela", "giro_2f", u"Giro - 2 Folhas Veneziana", u"Duas folhas de abrir em veneziana com fecho central.", u"Janelas de Giro"),
    ("janela", "giro_band_sup_2f_veneziana", u"Giro 2F Veneziana + Bandeira", u"Duas folhas em veneziana com bandeira superior fixa.", u"Janelas de Giro"),
    ("janela", "giro_band_sup_3f", u"Giro 3F Vidro + Bandeira", u"Três folhas envidraçadas de abrir com bandeira superior.", u"Janelas de Giro"),
    ("janela", "giro_band_sup_4f_veneziana", u"Giro 4F Veneziana + Bandeira", u"Quatro folhas em veneziana com bandeira superior.", u"Janelas de Giro"),
    # Outras Janelas (5)
    ("janela", "fixa", u"Fixa - 1 Folha", u"Quadro fixo envidraçado para iluminação natural.", u"Outras Janelas"),
    ("janela", "guilhotina_2f", u"Guilhotina - 2 Folhas", u"Duas folhas verticais com folha inferior deslizante.", u"Outras Janelas"),
    ("janela", "pivotante_1f", u"Pivotante - 1 Folha", u"Folha única envidraçada com pivô vertical central.", u"Outras Janelas"),
    ("janela", "oscilobatente_1f", u"Oscilobatente - 1 Folha", u"Dupla abertura: giro lateral e tombamento superior.", u"Outras Janelas"),
    ("janela", "basculante", u"Basculante - 1 Folha", u"Folha única com eixo basculante horizontal central.", u"Outras Janelas"),
]


def _eg():
    from Snippets import _esquadrias_gen as eg
    return eg


def _medida_padrao_modelo_cm(cat, modelo):
    if cat == "janela":
        cat_pad = _catalogo_padrao_tipos("janela", modelo)
        w_m, h_m = cat_pad[len(cat_pad) // 2]
        return (round(float(w_m) * 100.0, 1), round(float(h_m) * 100.0, 1))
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
    espec = _eg()._obter_espec_janela(modelo)
    return list(espec.get("catalogo_padrao") or [(1.20, 1.00), (1.50, 1.20), (2.00, 1.20)])


def formatar_rotulo_catalogo_padrao(cat, modelo):
    tipos = _catalogo_padrao_tipos(cat, modelo)
    alturas = set([int(round(float(h_m) * 100.0)) for (_, h_m) in tipos])
    if len(alturas) == 1:
        h_cm = next(iter(alturas))
        larguras = u" / ".join([unicode(int(round(float(w_m) * 100.0))) for (w_m, _) in tipos])
        return u"Gerar catálogo padrão ({} × {} cm)".format(larguras, h_cm)
    pares = u", ".join([
        u"{}×{}".format(int(round(float(w_m) * 100.0)), int(round(float(h_m) * 100.0)))
        for (w_m, h_m) in tipos
    ])
    return u"Gerar catálogo padrão ({} cm)".format(pares)


def _rotacionar_malha_x(posicoes, pivo_y, pivo_z, ang_rad):
    c = math.cos(float(ang_rad))
    s = math.sin(float(ang_rad))
    py = float(pivo_y)
    pz = float(pivo_z)
    out = []
    for x, y, z in posicoes:
        dy = float(y) - py
        dz = float(z) - pz
        out.append((float(x), py + dy * c - dz * s, pz + dy * s + dz * c))
    return out


def _deslocamento_correr_janela(f_esp, plano, ab):
    if not f_esp.get("movel") or ab <= 1e-4:
        return 0.0
    eg = _eg()
    espec = plano["espec"]
    fator = eg._fator_deslocamento_folha_lote2("", "correr", f_esp.get("idx", 0), f_esp, espec)
    if fator == 0:
        return 0.0
    fw = f_esp["fx1"] - f_esp["fx0"]
    if espec.get("n_folhas") == 3 and espec.get("vias") == 2:
        curso = max(0.0, (plano["metricas"]["w_luz_ft"] - 2.0 * fw) * 0.5)
    else:
        curso = max(0.0, fw - plano["metricas"]["sobrep_ft"])
    return float(fator) * curso * float(ab)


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
    cor_pedra = (202, 204, 208)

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
            furos_folha = plano.get("folhas_com_furo") or (
                [plano["folha_com_furo"]] if plano.get("folha_com_furo") is not None else []
            )
            if furos_folha:
                for furo in furos_folha:
                    fx0, fx1, fy0_f, fy1_f, fz0_f, fz1_f, vx0_f, vx1_f, vz0_f, vz1_f = furo
                    cx_m = 0.5 * (fx0 + fx1)
                    pos, idx = _vp3d.malha_caixa_com_furo_xz_3d(
                        fx0, fx1, fy0_f, fy1_f, fz0_f, fz1_f, vx0_f, vx1_f, vz0_f, vz1_f
                    )
                    pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_rgb, "alpha": 255, "especular": False, "cx": cx_m})
                for cx in plano.get("folha", []):
                    if len(cx) > 10 and cx[10] in ("travessa_v", "travessa_h"):
                        cx_m = 0.5 * (cx[0] + cx[1])
                        pos, idx = _vp3d.malha_caixa_3d(*cx[:6])
                        pecas_moveis.append({"posicoes": pos, "indices": idx, "rgb": cor_rgb, "alpha": 255, "especular": False, "cx": cx_m})
            else:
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
                ang_deg = 90.0 * ab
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
        espec = eg._obter_espec_janela(modelo)
        prof_m_cm = max(float(espec["prof_marco_cm"]), float(op.get("prof_batente_cm", espec["prof_marco_cm"])))
        plano = eg._planejar_caixas_janela(
            w_m,
            h_m,
            sill_m=sill_m,
            modelo=modelo,
            perfil_cm=batente_cm,
            prof_marco_cm=prof_m_cm,
            bandeira_alt_cm=op.get("bandeira_alt_cm"),
            guarnicao=guarnicao,
            guarn_larg_cm=guarn_larg_cm,
            guarn_esp_cm=guarn_esp_cm,
            tem_pingadeira=op.get("tem_pingadeira"),
        )
        W = plano["w_ft"]
        H = plano["h_ft"]
        Z0 = plano["z0_ft"]
        Z1 = Z0 + H
        met_j = plano["metricas"]
        bd_m = float(plano["bd_ft"])
        bw_m = float(met_j["bw_ft"])
        ge_m = float(met_j["ge_ft"])
        gw_m = float(met_j["gw_ft"])
        bd_w = max(bd_m, 12.0 * CM)
        by0, by1 = -bd_w * 0.5, bd_w * 0.5
        dy_win = by1 - bd_m * 0.5
        marg_x = max(1.0, W * 0.25)
        topo_p = Z1 + max(0.8, H * 0.25)

        pos_par, idx_par = _vp3d.malha_caixa_com_furo_xz_3d(
            -W * 0.5 - marg_x, W * 0.5 + marg_x, by0, by1, 0.0, topo_p,
            -W * 0.5, W * 0.5, Z0, Z1,
        )
        solidos_3d.append({"posicoes": pos_par, "indices": idx_par, "rgb": cor_parede, "alpha": 255})

        bat_list = plano.get("batente", [])
        if bat_list:
            pos_m, idx_m = _vp3d.malha_caixa_com_furo_xz_3d(
                -W * 0.5, W * 0.5, by1 - bd_m, by1, Z0, Z1,
                -W * 0.5 + bw_m, W * 0.5 - bw_m, Z0 + bw_m, Z1 - bw_m,
            )
            solidos_3d.append({"posicoes": pos_m, "indices": idx_m, "rgb": cor_marco, "alpha": 255})
            for cx in bat_list[4:]:
                pos, idx = _vp3d.malha_caixa_3d(
                    cx[0], cx[1], cx[2] + dy_win, cx[3] + dy_win, cx[4], cx[5]
                )
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_marco, "alpha": 255})

        if guarnicao and plano.get("guarnicoes"):
            desl_g = min(2.0 * CM, bw_m)
            fx0_g = -W * 0.5 + desl_g
            fx1_g = W * 0.5 - desl_g
            fz0_g = Z0 + desl_g
            fz1_g = Z1 - desl_g
            pos_g, idx_g = _vp3d.malha_caixa_com_furo_xz_3d(
                fx0_g - gw_m, fx1_g + gw_m, by1, by1 + ge_m, fz0_g - gw_m, fz1_g + gw_m,
                fx0_g, fx1_g, fz0_g, fz1_g,
            )
            solidos_3d.append({"posicoes": pos_g, "indices": idx_g, "rgb": cor_marco, "alpha": 255})

        ping_proj = float(met_j.get("ping_proj_ft", 0.0))
        for cx in plano.get("pingadeira", []):
            py0_p = min(by0 - ping_proj, cx[2] + dy_win)
            py1_p = max(by0, by1 - bd_m)
            pos, idx = _vp3d.malha_caixa_3d(cx[0], cx[1], py0_p, py1_p, cx[4], cx[5])
            solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_pedra, "alpha": 255})

        tipo_ab = espec["tipo_abertura"]
        ferragem_por_folha = {}
        for item_f in plano.get("ferragem", []):
            f_idx = item_f.get("folha_idx")
            ferragem_por_folha.setdefault(f_idx, []).append(item_f)

        if tipo_ab == "correr":
            rotulo_abertura = u"{}% aberta".format(int(round(ab * 100.0)))
        elif tipo_ab == "guilhotina":
            rotulo_abertura = u"{}% aberta".format(int(round(ab * 100.0)))
        elif tipo_ab == "maxim_ar":
            rotulo_abertura = u"{}°".format(int(round(35.0 * ab)))
        elif tipo_ab == "basculante":
            rotulo_abertura = u"{}°".format(int(round(40.0 * ab)))
        elif tipo_ab == "giro":
            rotulo_abertura = u"{}°".format(int(round(85.0 * ab)))
        elif tipo_ab == "pivotante":
            rotulo_abertura = u"{}°".format(int(round(90.0 * ab)))
        elif tipo_ab == "oscilobatente":
            rotulo_abertura = u"Tombada {}°".format(int(round(25.0 * ab))) if ab > 1e-4 else u"0°"
        else:
            rotulo_abertura = u"Fixa"

        def _animar_pos_folha(pos_list, f_esp):
            if ab <= 1e-4 or f_esp.get("eh_bandeira") or not f_esp.get("movel"):
                return pos_list
            fy0_s = float(f_esp["fy0"]) + dy_win
            fy1_s = float(f_esp["fy1"]) + dy_win
            if tipo_ab == "correr":
                dx = _deslocamento_correr_janela(f_esp, plano, ab)
                return _vp3d.transladar_malha(pos_list, dx, 0.0, 0.0)
            if tipo_ab == "guilhotina":
                dz = max(0.0, (f_esp["fz1"] - f_esp["fz0"]) - plano["metricas"]["sobrep_ft"]) * ab
                return _vp3d.transladar_malha(pos_list, 0.0, 0.0, dz)
            if tipo_ab == "maxim_ar":
                return _rotacionar_malha_x(pos_list, fy0_s, f_esp["fz1"], -math.radians(35.0 * ab))
            if tipo_ab == "basculante":
                ym_f = 0.5 * (fy0_s + fy1_s)
                zm_f = 0.5 * (f_esp["fz0"] + f_esp["fz1"])
                return _rotacionar_malha_x(pos_list, ym_f, zm_f, -math.radians(40.0 * ab))
            if tipo_ab == "giro":
                sent = 1.0 if f_esp.get("sentido", 1) >= 0 else -1.0
                px = f_esp["fx0"] if sent > 0 else f_esp["fx1"]
                py = fy1_s
                return _vp3d.rotacionar_malha_z(pos_list, px, py, sent * math.radians(85.0 * ab))
            if tipo_ab == "pivotante":
                px = 0.5 * (f_esp["fx0"] + f_esp["fx1"])
                py = 0.5 * (fy0_s + fy1_s)
                return _vp3d.rotacionar_malha_z(pos_list, px, py, math.radians(90.0 * ab))
            if tipo_ab == "oscilobatente":
                return _rotacionar_malha_x(pos_list, fy1_s, f_esp["fz0"], -math.radians(25.0 * ab))
            return pos_list

        folhas_espec = plano.get("folhas_espec", [])
        for f_esp in folhas_espec:
            fx0_f = float(f_esp["fx0"])
            fx1_f = float(f_esp["fx1"])
            fy0_f = float(f_esp["fy0"]) + dy_win
            fy1_f = float(f_esp["fy1"]) + dy_win
            fz0_f = float(f_esp["fz0"])
            fz1_f = float(f_esp["fz1"])
            if f_esp.get("caixas_moldura"):
                mw_f = min(float(f_esp.get("mold_ft", 0.0)), (fx1_f - fx0_f) * 0.30, (fz1_f - fz0_f) * 0.30)
                pos, idx = _vp3d.malha_caixa_com_furo_xz_3d(
                    fx0_f, fx1_f, fy0_f, fy1_f, fz0_f, fz1_f,
                    fx0_f + mw_f, fx1_f - mw_f, fz0_f + mw_f, fz1_f - mw_f,
                )
                pos = _animar_pos_folha(pos, f_esp)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_rgb, "alpha": 255, "especular": False})
            for cx in f_esp.get("caixas_aletas", []):
                pos, idx = _vp3d.malha_caixa_3d(cx[0], cx[1], cx[2] + dy_win, cx[3] + dy_win, cx[4], cx[5])
                pos = _animar_pos_folha(pos, f_esp)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_friso, "alpha": 255, "especular": False})
            for cx in f_esp.get("caixas_vidro", []):
                pos, idx = _vp3d.malha_caixa_3d(cx[0], cx[1], cx[2] + dy_win, cx[3] + dy_win, cx[4], cx[5])
                pos = _animar_pos_folha(pos, f_esp)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_vidro, "alpha": 115, "especular": True})
            for item_f in ferragem_por_folha.get(f_esp.get("idx"), []):
                pos, idx = _solido_de_item_ferragem(item_f)
                pos = _vp3d.transladar_malha(pos, 0.0, dy_win, 0.0)
                pos = _animar_pos_folha(pos, f_esp)
                solidos_3d.append({"posicoes": pos, "indices": idx, "rgb": cor_metal, "alpha": 255, "especular": True})

        cotas = {
            "w_livre_cm": w_cm,
            "h_livre_cm": h_cm,
            "w_bruto_cm": w_cm,
            "h_bruto_cm": h_cm,
            "bd_cm": plano["bd_ft"] / CM,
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
        "cor_pedra": cor_pedra,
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
    arq = u"Família única multitipo (4 subfamílias aninhadas)" if cat == "porta" else u"Família única multitipo (5 subfamílias aninhadas)"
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
        for cx in plano.get("batente", []):
            a = to_px(cx[0], cx[4])
            b = to_px(cx[1], cx[5])
            _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena["cor_marco"])
        for cx in plano.get("pingadeira", []):
            a = to_px(cx[0], cx[4])
            b = to_px(cx[1], cx[5])
            _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena.get("cor_pedra", (202, 204, 208)))
        set_al_fb = set([cx[:6] for cx in plano.get("aletas_veneziana", [])])
        furos_fb = plano.get("folhas_com_furo") or (
            [plano["folha_com_furo"]] if plano.get("folha_com_furo") is not None else []
        )
        if cat == "porta" and furos_fb:
            for furo in furos_fb:
                a = to_px(furo[0], furo[4])
                b = to_px(furo[1], furo[5])
                _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena["cor_rgb"])
            for cx in plano.get("folha", []):
                if len(cx) > 10 and cx[10] in ("travessa_v", "travessa_h"):
                    a = to_px(cx[0], cx[4])
                    b = to_px(cx[1], cx[5])
                    _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cena["cor_rgb"])
        else:
            for cx in plano.get("folha", []):
                a = to_px(cx[0], cx[4])
                b = to_px(cx[1], cx[5])
                cor_f = cena["cor_friso"] if (cx[:6] in set_al_fb) else cena["cor_rgb"]
                _px_rect(buf, w_px, h_px, a[0], b[1], b[0], a[1], cor_f)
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
        b_pedra = SD.SolidBrush(_sd_cor(cena.get("cor_pedra", (202, 204, 208))))

        try:
            def _fill_box_xz(x0, x1, z0, z1, brush):
                pa = to_px(x0, z1)
                pb = to_px(x1, z0)
                w_r = max(1.0, pb[0] - pa[0])
                h_r = max(1.0, pb[1] - pa[1])
                g.FillRectangle(brush, float(pa[0]), float(pa[1]), float(w_r), float(h_r))
                g.DrawRectangle(pen_cont, float(pa[0]), float(pa[1]), float(w_r), float(h_r))

            def _fill_box_xz_sem_borda(x0, x1, z0, z1, brush):
                pa = to_px(x0, z1)
                pb = to_px(x1, z0)
                w_r = max(1.0, pb[0] - pa[0])
                h_r = max(1.0, pb[1] - pa[1])
                g.FillRectangle(brush, float(pa[0]), float(pa[1]), float(w_r), float(h_r))

            def _contorno_box_xz(x0, x1, z0, z1):
                pa = to_px(x0, z1)
                pb = to_px(x1, z0)
                w_r = max(1.0, pb[0] - pa[0])
                h_r = max(1.0, pb[1] - pa[1])
                g.DrawRectangle(pen_cont, float(pa[0]), float(pa[1]), float(w_r), float(h_r))

            # Guarnicoes chanfradas 45° (portas) ou guarnicao interior 4 lados (janelas)
            if cat == "porta" and cena["guarnicao"]:
                for item_g in plano.get("guarnicoes_chanfro_45", []):
                    if item_g.get("lado") != "int":
                        continue
                    pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in item_g["pts_xz"]])
                    g.FillPolygon(b_marco, pts_sd)
                    g.DrawPolygon(pen_cont, pts_sd)
            elif cat == "janela" and cena["guarnicao"]:
                for cx in plano.get("guarnicoes", []):
                    _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_marco)

            # Pingadeira externa (janelas)
            if cat == "janela":
                for cx in plano.get("pingadeira", []):
                    _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_pedra)

            # Batente / Marco (sem emendas nos 4 cantos em janelas)
            if cat == "janela":
                bat_j = plano.get("batente", [])
                for cx in bat_j[:4]:
                    _fill_box_xz_sem_borda(cx[0], cx[1], cx[4], cx[5], b_marco)
                bw_j = float(plano["bw_ft"])
                Z0_b = float(plano["z0_ft"])
                Z1_b = float(plano["z1_ft"])
                _contorno_box_xz(-W_b * 0.5, W_b * 0.5, Z0_b, Z1_b)
                _contorno_box_xz(-W_b * 0.5 + bw_j, W_b * 0.5 - bw_j, Z0_b + bw_j, Z1_b - bw_j)
                for cx in bat_j[4:]:
                    _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_marco)
            else:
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

            # Folha(s) + Frisos / Aletas de Veneziana
            set_aletas = set([cx[:6] for cx in plano.get("aletas_veneziana", [])])
            furos_elev = plano.get("folhas_com_furo") or (
                [plano["folha_com_furo"]] if plano.get("folha_com_furo") is not None else []
            )
            if cat == "porta" and furos_elev:
                for furo in furos_elev:
                    _fill_box_xz(furo[0], furo[1], furo[4], furo[5], b_folha)
                for cx in plano.get("folha", []):
                    if len(cx) > 10 and cx[10] in ("travessa_v", "travessa_h"):
                        _fill_box_xz(cx[0], cx[1], cx[4], cx[5], b_folha)
            elif cat == "janela" and plano.get("folhas_espec"):
                for f_esp in plano.get("folhas_espec", []):
                    for cx_m in f_esp.get("caixas_moldura", []):
                        _fill_box_xz_sem_borda(cx_m[0], cx_m[1], cx_m[4], cx_m[5], b_folha)
                    fx0_f, fx1_f = float(f_esp["fx0"]), float(f_esp["fx1"])
                    fz0_f, fz1_f = float(f_esp["fz0"]), float(f_esp["fz1"])
                    mw_f = min(float(f_esp.get("mold_ft", 0.0)), (fx1_f - fx0_f) * 0.30, (fz1_f - fz0_f) * 0.30)
                    _contorno_box_xz(fx0_f, fx1_f, fz0_f, fz1_f)
                    if fx1_f - mw_f > fx0_f + mw_f + 1e-4 and fz1_f - mw_f > fz0_f + mw_f + 1e-4:
                        _contorno_box_xz(fx0_f + mw_f, fx1_f - mw_f, fz0_f + mw_f, fz1_f - mw_f)
                    for cx_a in f_esp.get("caixas_aletas", []):
                        _fill_box_xz(cx_a[0], cx_a[1], cx_a[4], cx_a[5], b_friso)
            else:
                for cx in plano.get("folha", []):
                    eh_fr = (len(cx) > 10 and cx[10] == "friso") or (cx[:6] in set_aletas)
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

            # Molduras do visor (preenchimento + contorno retangular externo/interno sem linhas na folha)
            mold_vis = plano.get("molduras_visor", [])
            if mold_vis:
                for m_poly in mold_vis:
                    pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in m_poly["pts_xz"]])
                    g.FillPolygon(b_marco, pts_sd)
                vb_m = plano.get("visor_bounds")
                if vb_m is not None:
                    vx0_m, vx1_m, vz0_m, vz1_m = vb_m
                    all_mx = [pt[0] for mp in mold_vis for pt in mp["pts_xz"]]
                    all_mz = [pt[1] for mp in mold_vis for pt in mp["pts_xz"]]
                    if all_mx and all_mz:
                        pa_e = to_px(min(all_mx), max(all_mz))
                        pb_e = to_px(max(all_mx), min(all_mz))
                        g.DrawRectangle(pen_cont, float(pa_e[0]), float(pa_e[1]), max(1.0, float(pb_e[0] - pa_e[0])), max(1.0, float(pb_e[1] - pa_e[1])))
                    pa_i = to_px(vx0_m, vz1_m)
                    pb_i = to_px(vx1_m, vz0_m)
                    g.DrawRectangle(pen_cont, float(pa_i[0]), float(pa_i[1]), max(1.0, float(pb_i[0] - pa_i[0])), max(1.0, float(pb_i[1] - pa_i[1])))

            # Ferragem
            for item_f in plano.get("ferragem", []):
                tf = item_f.get("tipo")
                if tf == "cilindro_y":
                    pc = to_px(item_f["cx"], item_f["cz"])
                    rr = max(2.0, item_f["r"] * esc)
                    g.FillEllipse(b_metal, float(pc[0] - rr), float(pc[1] - rr), float(2 * rr), float(2 * rr))
                    g.DrawEllipse(pen_cont, float(pc[0] - rr), float(pc[1] - rr), float(2 * rr), float(2 * rr))
                elif tf == "poly":
                    pts_sd = _sd_pointf_array([to_px(px, pz) for (px, pz) in item_f["pts_xz"]])
                    g.FillPolygon(b_metal, pts_sd)
                    g.DrawPolygon(pen_cont, pts_sd)
                elif "box" in item_f:
                    bx0, bx1, _, _, bz0, bz1 = item_f["box"]
                    _fill_box_xz(bx0, bx1, bz0, bz1, b_metal)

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
                    simb = plano.get("simbologia", {})
                    pen_uso = pen_seta if simb.get("tipo") in ("correr", "guilhotina") else pen_abnt
                    for ax, az, bx, bz in simb.get("linhas_elevacao", []):
                        pa = to_px(ax, az)
                        pb = to_px(bx, bz)
                        g.DrawLine(pen_uso, float(pa[0]), float(pa[1]), float(pb[0]), float(pb[1]))
            finally:
                pen_abnt.Dispose()
                pen_seta.Dispose()

            # Cotas externas (Largura, Altura e Peitoril)
            try:
                from Snippets._ui_theme import criar_fonte_sd
                fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
            except Exception:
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
            b_pedra.Dispose()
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
        bd_m = float(plano["bd_ft"])
        bd_w = max(bd_m, 12.0 * CM)
        by0_w, by1_w = -bd_w * 0.5, bd_w * 0.5
        by0, by1 = by0_w, by1_w
        marg_x = max(0.7, W_b * 0.25)
        xmin, xmax = -W_b * 0.5 - marg_x, W_b * 0.5 + marg_x
        raios_arc = [float(a.get("raio", 0.0)) for a in plano.get("simbologia", {}).get("arcos_planta", [])]
        r_max = max(raios_arc) if raios_arc else 0.45
        ymin = min(by0_w - 0.65, -r_max - 0.45)
        ymax = max(by1_w + r_max + 0.45, 1.25)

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
        b_vidro = SD.SolidBrush(_sd_cor(cena["cor_vidro"], 200))
        b_pedra = SD.SolidBrush(_sd_cor(cena.get("cor_pedra", (202, 204, 208))))
        b_peit = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
        p_cont = SD.Pen(SD.Color.FromArgb(30, 41, 59), 1.2)
        p_leve = SD.Pen(SD.Color.FromArgb(148, 163, 184), 0.9)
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
                    ang = math.radians(90.0 * ab)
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
                met_j = plano["metricas"]
                bd_m_pl = float(plano["bd_ft"])
                bw_m_pl = float(met_j["bw_ft"])
                ge_m_pl = float(met_j["ge_ft"])
                gw_m_pl = float(met_j["gw_ft"])
                ping_proj_pl = float(met_j.get("ping_proj_ft", 0.0))
                dy_win = by1 - bd_m_pl * 0.5

                # Projecao da pingadeira em -Y (face externa)
                for cx in plano.get("pingadeira", []):
                    py0_p = min(by0 - ping_proj_pl, cx[2] + dy_win)
                    py1_p = max(by0, by1 - bd_m_pl)
                    pa = to_px(cx[0], py1_p)
                    pb = to_px(cx[1], py0_p)
                    g.FillRectangle(b_pedra, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                    g.DrawRectangle(p_leve, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))

                # Peitoril/soleira do vao
                pa_v = to_px(-W_b * 0.5, by1)
                pb_v = to_px(W_b * 0.5, by0)
                g.FillRectangle(b_peit, float(pa_v[0]), float(pa_v[1]), max(2.0, float(pb_v[0] - pa_v[0])), max(2.0, float(pb_v[1] - pa_v[1])))
                g.DrawRectangle(p_leve, float(pa_v[0]), float(pa_v[1]), max(2.0, float(pb_v[0] - pa_v[0])), max(2.0, float(pb_v[1] - pa_v[1])))

                # Montantes do marco (laterais + intermediarios verticais de Maxim-ar)
                bat_list = plano.get("batente", [])
                for idx_b, cx in enumerate(bat_list):
                    if idx_b < 2 or ((cx[5] - cx[4]) > 0.25 and (cx[1] - cx[0]) < W_b * 0.5):
                        pa = to_px(cx[0], cx[3] + dy_win)
                        pb = to_px(cx[1], cx[2] + dy_win)
                        g.FillRectangle(b_marco, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))

                # Guarnicoes laterais estritamente fora da face interior (+Y), sobrepostas 2 cm sobre o marco
                if cena["guarnicao"]:
                    desl_g = min(2.0 * CM, bw_m_pl)
                    for gx0, gx1 in (
                        (-W_b * 0.5 + desl_g - gw_m_pl, -W_b * 0.5 + desl_g),
                        (W_b * 0.5 - desl_g, W_b * 0.5 - desl_g + gw_m_pl),
                    ):
                        pa = to_px(gx0, by1 + ge_m_pl)
                        pb = to_px(gx1, by1)
                        g.FillRectangle(b_marco, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))

                # Trilhos continuos e setas sutis na face externa (-Y na previa 2D)
                simb_j = plano.get("simbologia", {})
                tipo_ab_j = simb_j.get("tipo", "fixa")
                for tx0, ty0, tx1, ty1 in simb_j.get("linhas_trilho_planta", []):
                    pa_t = to_px(tx0, ty0 + dy_win)
                    pb_t = to_px(tx1, ty1 + dy_win)
                    g.DrawLine(p_leve, float(pa_t[0]), float(pa_t[1]), float(pb_t[0]), float(pb_t[1]))

                setas_pl = simb_j.get("setas_planta", [])
                if setas_pl:
                    y_base_sp = float(setas_pl[0][1])
                    y_ext_prev = by0 - 2.2 * CM
                    for sx0, sy0, sx1, sy1 in setas_pl:
                        pa_s = to_px(sx0, y_ext_prev + (float(sy0) - y_base_sp))
                        pb_s = to_px(sx1, y_ext_prev + (float(sy1) - y_base_sp))
                        g.DrawLine(p_leve, float(pa_s[0]), float(pa_s[1]), float(pb_s[0]), float(pb_s[1]))

                # Arcos tracejados ABNT da simbologia em planta
                for arc_j in simb_j.get("arcos_planta", []):
                    cx_a = float(arc_j["cx"])
                    cy_a = float(arc_j["cy"]) + dy_win
                    r_a = float(arc_j["raio"])
                    a0 = float(arc_j["ang0"])
                    a1 = float(arc_j["ang1"])
                    pts_a = []
                    for k in range(21):
                        ang_k = a0 + (a1 - a0) * (float(k) / 20.0)
                        pts_a.append(to_px(cx_a + r_a * math.cos(ang_k), cy_a + r_a * math.sin(ang_k)))
                    g.DrawLines(p_arc, _sd_pointf_array(pts_a))

                # Folha aberta 2D em planta quando fechada (giro / oscilobatente / pivotante)
                if tipo_ab_j in ("giro", "oscilobatente", "pivotante") and ab <= 0.01:
                    for fx0_a, fy0_a, fx1_a, fy1_a in simb_j.get("folhas_abertas_planta", []):
                        pa_f = to_px(fx0_a, fy0_a + dy_win)
                        pb_f = to_px(fx1_a, fy1_a + dy_win)
                        g.DrawLine(p_cont, float(pa_f[0]), float(pa_f[1]), float(pb_f[0]), float(pb_f[1]))

                # Folhas principais (animadas conforme slider)
                for f_esp in plano.get("folhas_espec", []):
                    if f_esp.get("eh_bandeira"):
                        continue
                    fx0, fx1 = float(f_esp["fx0"]), float(f_esp["fx1"])
                    fy0, fy1 = float(f_esp["fy0"]) + dy_win, float(f_esp["fy1"]) + dy_win
                    eh_ven = (f_esp.get("painel") == "veneziana")
                    b_miolo = b_folha if eh_ven else b_vidro
                    mold_f = min(float(f_esp.get("mold_ft", 0.0)), (fx1 - fx0) * 0.28)
                    sent_f = 1.0 if f_esp.get("sentido", 1) >= 0 else -1.0

                    if tipo_ab_j == "correr":
                        dx_j = _deslocamento_correr_janela(f_esp, plano, ab)
                        pa = to_px(fx0 + dx_j, fy1)
                        pb = to_px(fx1 + dx_j, fy0)
                        g.FillRectangle(b_miolo, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        if mold_f > 1e-4:
                            for mx0, mx1 in ((fx0 + dx_j, fx0 + dx_j + mold_f), (fx1 + dx_j - mold_f, fx1 + dx_j)):
                                pm0, pm1 = to_px(mx0, fy1), to_px(mx1, fy0)
                                g.FillRectangle(b_folha, float(pm0[0]), float(pm0[1]), max(2.0, float(pm1[0] - pm0[0])), max(2.0, float(pm1[1] - pm0[1])))
                    elif tipo_ab_j in ("giro", "oscilobatente"):
                        ang_max = 85.0 if tipo_ab_j == "giro" else 55.0
                        ang_r = sent_f * math.radians(ang_max * ab)
                        ca, sa = math.cos(ang_r), math.sin(ang_r)
                        fe_f = fy1 - fy0
                        px_p = fx0 if sent_f > 0 else fx1
                        py_p = by1
                        if ab > 0.01:
                            pa_c = to_px(fx0, fy1)
                            pb_c = to_px(fx1, fy0)
                            g.FillRectangle(b_miolo, float(pa_c[0]), float(pa_c[1]), max(2.0, float(pb_c[0] - pa_c[0])), max(2.0, float(pb_c[1] - pa_c[1])))
                            g.DrawRectangle(p_cont, float(pa_c[0]), float(pa_c[1]), max(2.0, float(pb_c[0] - pa_c[0])), max(2.0, float(pb_c[1] - pa_c[1])))
                        pts_loc = [(fx0, py_p - fe_f), (fx1, py_p - fe_f), (fx1, py_p), (fx0, py_p)]
                        pts_rot = _sd_pointf_array([
                            to_px(px_p + (px - px_p) * ca - (py - py_p) * sa, py_p + (px - px_p) * sa + (py - py_p) * ca)
                            for (px, py) in pts_loc
                        ])
                        g.FillPolygon(b_miolo, pts_rot)
                        g.DrawPolygon(p_cont, pts_rot)
                    elif tipo_ab_j == "pivotante":
                        ang_r = math.radians(90.0 * ab)
                        ca, sa = math.cos(ang_r), math.sin(ang_r)
                        px_p = 0.5 * (fx0 + fx1)
                        py_p = 0.5 * (fy0 + fy1)
                        pts_loc = [(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1)]
                        pts_rot = _sd_pointf_array([
                            to_px(px_p + (px - px_p) * ca - (py - py_p) * sa, py_p + (px - px_p) * sa + (py - py_p) * ca)
                            for (px, py) in pts_loc
                        ])
                        g.FillPolygon(b_miolo, pts_rot)
                        g.DrawPolygon(p_cont, pts_rot)
                    elif tipo_ab_j in ("maxim_ar", "basculante"):
                        pa = to_px(fx0, fy1)
                        pb = to_px(fx1, fy0)
                        g.FillRectangle(b_miolo, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        if ab > 0.01:
                            fh_t = float(f_esp["fz1"]) - float(f_esp["fz0"])
                            proj_t = fh_t * math.sin(math.radians(45.0 * ab))
                            if tipo_ab_j == "basculante":
                                y_p0, y_p1 = -0.5 * proj_t, 0.5 * proj_t
                            else:
                                y_p0, y_p1 = -proj_t, 0.0
                            p_a = to_px(fx0, y_p1)
                            p_b = to_px(fx1, y_p0)
                            g.DrawRectangle(p_arc, float(p_a[0]), float(p_a[1]), max(2.0, float(p_b[0] - p_a[0])), max(2.0, float(p_b[1] - p_a[1])))
                    else:
                        # fixa, guilhotina, maxim_ar, basculante
                        pa = to_px(fx0, fy1)
                        pb = to_px(fx1, fy0)
                        g.FillRectangle(b_miolo, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        g.DrawRectangle(p_cont, float(pa[0]), float(pa[1]), max(2.0, float(pb[0] - pa[0])), max(2.0, float(pb[1] - pa[1])))
                        if not eh_ven:
                            ym_p = 0.5 * (pa[1] + pb[1])
                            g.DrawLine(p_arc, float(pa[0]), float(ym_p), float(pb[0]), float(ym_p))
                        if tipo_ab_j in ("maxim_ar", "basculante") and ab > 1e-4:
                            proj_y = (float(f_esp["fz1"]) - float(f_esp["fz0"])) * (0.35 * ab)
                            pp0 = to_px(fx0, fy0)
                            pp1 = to_px(fx1, fy0 - proj_y)
                            g.DrawRectangle(p_arc, float(pp0[0]), float(pp0[1]), max(2.0, float(pp1[0] - pp0[0])), max(2.0, float(pp1[1] - pp0[1])))

            # Cotas em planta
            try:
                from Snippets._ui_theme import criar_fonte_sd
                fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
            except Exception:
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
            b_vidro.Dispose()
            b_pedra.Dispose()
            b_peit.Dispose()
            p_cont.Dispose()
            p_leve.Dispose()
            p_arc.Dispose()
            g.Dispose()

        return _sd_bitmap_para_png_bytes(bmp)
    finally:
        bmp.Dispose()


def gerar_miniatura_modelo_png(cat, modelo, cor_rgb=(165, 118, 84), tamanho_px=72):
    """Gera miniatura estilizada em PNG para um dos 31 modelos (com cache)."""
    sz = max(32, int(tamanho_px))
    key = (cat, modelo, tuple(cor_rgb), sz)
    if key in _CACHE_MINIATURAS:
        return _CACHE_MINIATURAS[key]

    espec_j = _eg()._obter_espec_janela(modelo) if cat == "janela" else None

    if not HAS_SYSTEM_DRAWING:
        buf = bytearray([248, 250, 252] * (sz * sz))
        if cat == "janela":
            n_f = int(espec_j["n_folhas"])
            x0, x1 = (int(sz * 0.08), int(sz * 0.92)) if n_f >= 3 else (int(sz * 0.14), int(sz * 0.86))
            y0, y1 = int(sz * 0.22), int(sz * 0.78)
            _px_rect(buf, sz, sz, x0, y0, x1, y1, _escurecer_rgb(cor_rgb, -18))
            cor_miolo = cor_rgb if espec_j["painel"] == "veneziana" else (176, 220, 240)
            _px_rect(buf, sz, sz, x0 + 3, y0 + 3, x1 - 3, y1 - 3, cor_miolo)
            if espec_j["painel"] == "veneziana":
                for ry in range(y0 + 6, y1 - 4, 4):
                    _px_line(buf, sz, sz, x0 + 4, ry, x1 - 4, ry, _escurecer_rgb(cor_rgb, -32))
            if n_f > 1 and espec_j["tipo_abertura"] != "guilhotina":
                for i in range(1, n_f):
                    xi = x0 + 3 + int((x1 - x0 - 6) * float(i) / float(n_f))
                    _px_line(buf, sz, sz, xi, y0 + 3, xi, y1 - 3, (30, 41, 59))
        else:
            _px_rect(buf, sz, sz, 10, 8, sz - 10, sz - 8, _escurecer_rgb(cor_rgb, -18))
            _px_rect(buf, sz, sz, 14, 12, sz - 14, sz - 10, cor_rgb)
            if "balcao" in modelo or modelo in ("visor", "correr_2f"):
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
                n_f = int(espec_j["n_folhas"])
                tipo_ab = espec_j["tipo_abertura"]
                eh_ven = (espec_j["painel"] == "veneziana")
                bandeira = espec_j.get("bandeira")
                sentidos = espec_j["sentidos"]
                moveis = espec_j["moveis"]

                if n_f >= 3:
                    x0, y0, x1, y1 = sz * 0.08, sz * 0.24, sz * 0.92, sz * 0.76
                elif modelo in ("guilhotina_2f", "pivotante_1f", "oscilobatente_1f", "maxim_ar_band_inf_1f"):
                    x0, y0, x1, y1 = sz * 0.22, sz * 0.13, sz * 0.78, sz * 0.87
                else:
                    x0, y0, x1, y1 = sz * 0.14, sz * 0.22, sz * 0.86, sz * 0.78

                if espec_j.get("pingadeira_padrao"):
                    b_pedra_m = SD.SolidBrush(SD.Color.FromArgb(202, 204, 208))
                    try:
                        g.FillRectangle(b_pedra_m, float(x0 - 2), float(y1), float(x1 - x0 + 4), 4.0)
                        g.DrawRectangle(p_esc, float(x0 - 2), float(y1), float(x1 - x0 + 4), 4.0)
                    finally:
                        b_pedra_m.Dispose()

                g.FillRectangle(b_marco, float(x0), float(y0), float(x1 - x0), float(y1 - y0))
                g.DrawRectangle(p_esc, float(x0), float(y0), float(x1 - x0), float(y1 - y0))

                ix0, iy0, ix1, iy1 = x0 + 3.5, y0 + 3.5, x1 - 3.5, y1 - 3.5
                fy0_m, fy1_m = iy0, iy1
                if bandeira == "superior":
                    bh = (iy1 - iy0) * 0.26
                    g.FillRectangle(b_vidro, float(ix0), float(iy0), float(ix1 - ix0), float(bh))
                    g.DrawRectangle(p_esc, float(ix0), float(iy0), float(ix1 - ix0), float(bh))
                    g.FillRectangle(b_marco, float(ix0), float(iy0 + bh), float(ix1 - ix0), 2.5)
                    fy0_m = iy0 + bh + 2.5
                elif bandeira == "inferior":
                    bh = (iy1 - iy0) * 0.26
                    by_b = iy1 - bh
                    g.FillRectangle(b_vidro, float(ix0), float(by_b), float(ix1 - ix0), float(bh))
                    g.DrawRectangle(p_esc, float(ix0), float(by_b), float(ix1 - ix0), float(bh))
                    g.FillRectangle(b_marco, float(ix0), float(by_b - 2.5), float(ix1 - ix0), 2.5)
                    fy1_m = by_b - 2.5

                if tipo_ab == "guilhotina":
                    ym_g = 0.5 * (fy0_m + fy1_m)
                    g.FillRectangle(b_vidro, float(ix0), float(fy0_m), float(ix1 - ix0), float(fy1_m - fy0_m))
                    g.DrawRectangle(p_esc, float(ix0), float(fy0_m), float(ix1 - ix0), float(fy1_m - fy0_m))
                    g.DrawLine(p_esc, float(ix0), float(ym_g), float(ix1), float(ym_g))
                    xm_g = 0.5 * (ix0 + ix1)
                    g.DrawLine(p_abnt, float(xm_g), float(fy1_m - 3), float(xm_g), float(ym_g + 3))
                    g.DrawLine(p_abnt, float(xm_g), float(ym_g + 3), float(xm_g - 3), float(ym_g + 6))
                    g.DrawLine(p_abnt, float(xm_g), float(ym_g + 3), float(xm_g + 3), float(ym_g + 6))
                else:
                    fw_m = (ix1 - ix0) / float(max(1, n_f))
                    b_miolo_m = b_folha if eh_ven else b_vidro
                    for i_f in range(n_f):
                        sx0 = ix0 + i_f * fw_m
                        sx1 = sx0 + fw_m
                        g.FillRectangle(b_miolo_m, float(sx0), float(fy0_m), float(sx1 - sx0), float(fy1_m - fy0_m))
                        if eh_ven:
                            z_a = fy0_m + 3.5
                            while z_a < fy1_m - 2.0:
                                g.DrawLine(p_esc, float(sx0 + 1.5), float(z_a), float(sx1 - 1.5), float(z_a))
                                z_a += 4.2
                        g.DrawRectangle(p_esc, float(sx0), float(fy0_m), float(sx1 - sx0), float(fy1_m - fy0_m))

                        if not moveis[i_f]:
                            continue
                        xm_f = 0.5 * (sx0 + sx1)
                        ym_f = 0.5 * (fy0_m + fy1_m)
                        if tipo_ab == "correr":
                            dir_x = -1.0 if sentidos[i_f] < 0 else 1.0
                            ax = xm_f - dir_x * min(fw_m * 0.25, 5.0)
                            bx = xm_f + dir_x * min(fw_m * 0.25, 5.0)
                            g.DrawLine(p_abnt, float(ax), float(ym_f), float(bx), float(ym_f))
                            g.DrawLine(p_abnt, float(bx), float(ym_f), float(bx - dir_x * 2.5), float(ym_f - 2.5))
                            g.DrawLine(p_abnt, float(bx), float(ym_f), float(bx - dir_x * 2.5), float(ym_f + 2.5))
                        elif tipo_ab == "maxim_ar":
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(fy0_m + 1.5), float(xm_f), float(fy1_m - 1.5))
                            g.DrawLine(p_abnt, float(sx1 - 1.5), float(fy0_m + 1.5), float(xm_f), float(fy1_m - 1.5))
                        elif tipo_ab == "basculante":
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(ym_f), float(xm_f), float(fy0_m + 1.5))
                            g.DrawLine(p_abnt, float(sx1 - 1.5), float(ym_f), float(xm_f), float(fy0_m + 1.5))
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(ym_f), float(xm_f), float(fy1_m - 1.5))
                            g.DrawLine(p_abnt, float(sx1 - 1.5), float(ym_f), float(xm_f), float(fy1_m - 1.5))
                        elif tipo_ab == "giro":
                            if sentidos[i_f] >= 0:
                                g.DrawLine(p_abnt, float(sx0 + 1.0), float(fy0_m + 1.0), float(sx1 - 1.0), float(ym_f))
                                g.DrawLine(p_abnt, float(sx0 + 1.0), float(fy1_m - 1.0), float(sx1 - 1.0), float(ym_f))
                            else:
                                g.DrawLine(p_abnt, float(sx1 - 1.0), float(fy0_m + 1.0), float(sx0 + 1.0), float(ym_f))
                                g.DrawLine(p_abnt, float(sx1 - 1.0), float(fy1_m - 1.0), float(sx0 + 1.0), float(ym_f))
                        elif tipo_ab == "pivotante":
                            g.DrawLine(p_abnt, float(xm_f), float(fy0_m + 1.5), float(sx1 - 1.5), float(ym_f))
                            g.DrawLine(p_abnt, float(xm_f), float(fy1_m - 1.5), float(sx1 - 1.5), float(ym_f))
                            g.DrawLine(p_abnt, float(xm_f), float(fy0_m + 1.5), float(sx0 + 1.5), float(ym_f))
                            g.DrawLine(p_abnt, float(xm_f), float(fy1_m - 1.5), float(sx0 + 1.5), float(ym_f))
                        elif tipo_ab == "oscilobatente":
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(fy0_m + 1.5), float(sx1 - 1.5), float(ym_f))
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(fy1_m - 1.5), float(sx1 - 1.5), float(ym_f))
                            g.DrawLine(p_abnt, float(sx0 + 1.5), float(fy1_m - 1.5), float(xm_f), float(fy0_m + 1.5))
                            g.DrawLine(p_abnt, float(sx1 - 1.5), float(fy1_m - 1.5), float(xm_f), float(fy0_m + 1.5))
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

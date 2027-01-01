# -*- coding: utf-8 -*-
"""Prévia 2D esquemática ao vivo para o Gerador de Nichos Paramétricos.

Modos: "elevacao", "corte" e "planta".
Separa cálculo puro de layout (testável em CPython) da renderização System.Drawing.
"""

import Snippets._nichos_gen as ng
import Snippets._ui_theme as uit

try:
    unicode
except NameError:
    unicode = str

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
    from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
    HAS_WPF_IMG = True
except Exception:
    BitmapCacheOption = None
    BitmapImage = None
    HAS_WPF_IMG = False


def _fmt_cm(val):
    fv = float(val)
    if abs(fv - round(fv)) < 1e-4:
        return u"%d cm" % int(round(fv))
    return (u"%.1f cm" % fv).replace(u".", u",")


def calcular_layout_previa_2d(cfg, modo="elevacao", largura_px=420, altura_px=310):
    """Calcula retângulos e cotas normalizados (px) para Elevação, Corte ou Planta."""
    geom = ng.calcular_geometria_nicho(cfg)
    rec = geom["receita"]
    modo_l = unicode(modo or u"elevacao").strip().lower()
    if modo_l not in (u"elevacao", u"corte", u"planta"):
        modo_l = u"elevacao"

    w_px = float(max(240, int(largura_px)))
    h_px = float(max(200, int(altura_px)))
    marg_l = 52.0
    marg_r = 46.0
    marg_t = 40.0
    marg_b = 50.0
    area_w = w_px - marg_l - marg_r
    area_h = h_px - marg_t - marg_b

    larg = rec["largura_cm"]
    alt = rec["altura_cm"]
    prof = rec["profundidade_cm"]
    parede = rec["parede_ref_cm"]
    esp_c = geom["esp_caixa_efet_cm"]
    esp_f = geom["esp_fundo_efet_cm"]
    lm = rec["larg_moldura_cm"] if rec["com_moldura"] else 0.0
    pm = rec["proj_moldura_cm"] if rec["com_moldura"] else 0.0

    cotas = []
    rects = {}
    prateleiras = []

    if modo_l == u"elevacao":
        tot_w = larg + 2.0 * lm + 28.0
        tot_h = alt + 2.0 * lm + 24.0
        esc = min(area_w / max(1.0, tot_w), area_h / max(1.0, tot_h))
        cx = marg_l + area_w * 0.5
        cy = marg_t + area_h * 0.5

        def _rx(x_cm):
            return cx + x_cm * esc

        def _ry(z_cm):
            return cy + (alt * 0.5 - z_cm) * esc

        rects["parede"] = (
            _rx(-larg * 0.5 - lm - 14.0), _ry(alt + lm + 12.0),
            tot_w * esc, tot_h * esc,
        )
        if rec["com_moldura"]:
            rects["moldura"] = (
                _rx(-larg * 0.5 - lm), _ry(alt + lm),
                (larg + 2.0 * lm) * esc, (alt + 2.0 * lm) * esc,
            )
        rects["vao_ext"] = (
            _rx(-larg * 0.5), _ry(alt),
            larg * esc, alt * esc,
        )
        rects["vao_int"] = (
            _rx(-larg * 0.5 + esp_c), _ry(alt - esp_c),
            max(1.0, (larg - 2.0 * esp_c) * esc),
            max(1.0, (alt - 2.0 * esp_c) * esc),
        )
        if rec["com_led"]:
            rects["led"] = (
                _rx(-larg * 0.5 + esp_c), _ry(alt - esp_c),
                max(1.0, (larg - 2.0 * esp_c) * esc),
                max(3.0, 1.2 * esc),
            )
        for z_cm in geom["prateleiras_z_cm"]:
            prateleiras.append((
                _rx(-larg * 0.5 + esp_c),
                _ry(z_cm + rec["esp_prateleira_cm"]),
                max(1.0, (larg - 2.0 * esp_c) * esc),
                max(2.0, rec["esp_prateleira_cm"] * esc),
            ))
        cotas.append({
            "texto": u"L = " + _fmt_cm(larg),
            "p1": (_rx(-larg * 0.5), _ry(-lm) + 18.0),
            "p2": (_rx(larg * 0.5), _ry(-lm) + 18.0),
        })
        cotas.append({
            "texto": u"H = " + _fmt_cm(alt),
            "p1": (_rx(-larg * 0.5 - lm) - 20.0, _ry(0.0)),
            "p2": (_rx(-larg * 0.5 - lm) - 20.0, _ry(alt)),
        })

    elif modo_l == u"corte":
        span_y = max(parede, prof) + pm + 10.0
        tot_h = alt + 2.0 * lm + 26.0
        esc = min(area_w / max(1.0, span_y), area_h / max(1.0, tot_h))
        cx = marg_l + area_w * 0.5
        cy = marg_t + area_h * 0.5
        y_mid = (max(parede, prof) - pm) * 0.5

        def _cx(y_cm):
            return cx + (y_cm - y_mid) * esc

        def _cy(z_cm):
            return cy + (alt * 0.5 - z_cm) * esc

        rects["parede"] = (
            _cx(0.0), _cy(alt + lm + 13.0),
            parede * esc, tot_h * esc,
        )
        rects["recorte"] = (
            _cx(0.0), _cy(alt),
            prof * esc, alt * esc,
        )
        rects["vao_int"] = (
            _cx(0.0), _cy(alt - esp_c),
            max(1.0, (prof - esp_f) * esc),
            max(1.0, (alt - 2.0 * esp_c) * esc),
        )
        if rec["com_moldura"]:
            rects["moldura_sup"] = (_cx(-pm), _cy(alt + lm), pm * esc, (lm + esp_c) * esc)
            rects["moldura_inf"] = (_cx(-pm), _cy(esp_c), pm * esc, (lm + esp_c) * esc)
        if rec["com_led"]:
            rects["led"] = (_cx(1.5), _cy(alt - esp_c), max(3.0, 1.2 * esc), max(3.0, 1.0 * esc))
        for z_cm in geom["prateleiras_z_cm"]:
            y_ini = min(prof - 0.5, rec["recuo_prateleira_cm"])
            y_fim = max(y_ini + 0.5, prof - esp_f)
            prateleiras.append((
                _cx(y_ini),
                _cy(z_cm + rec["esp_prateleira_cm"]),
                max(2.0, (y_fim - y_ini) * esc),
                max(2.0, rec["esp_prateleira_cm"] * esc),
            ))
        cotas.append({
            "texto": u"Prof = " + _fmt_cm(prof),
            "p1": (_cx(0.0), _cy(-lm) + 18.0),
            "p2": (_cx(prof), _cy(-lm) + 18.0),
        })
        cotas.append({
            "texto": u"Parede = " + _fmt_cm(parede),
            "p1": (_cx(0.0), _cy(alt + lm + 13.0) - 14.0),
            "p2": (_cx(parede), _cy(alt + lm + 13.0) - 14.0),
        })

    else:  # planta
        tot_w = larg + 2.0 * lm + 34.0
        span_y = max(parede, prof) + pm + 14.0
        esc = min(area_w / max(1.0, tot_w), area_h / max(1.0, span_y))
        cx = marg_l + area_w * 0.5
        cy = marg_t + area_h * 0.5
        y_mid = (max(parede, prof) - pm) * 0.5

        def _px(x_cm):
            return cx + x_cm * esc

        def _py(y_cm):
            return cy + (y_mid - y_cm) * esc

        rects["parede"] = (
            _px(-larg * 0.5 - lm - 17.0), _py(parede),
            tot_w * esc, parede * esc,
        )
        rects["recorte"] = (
            _px(-larg * 0.5), _py(prof),
            larg * esc, prof * esc,
        )
        rects["vao_int"] = (
            _px(-larg * 0.5 + esp_c), _py(prof - esp_f),
            max(1.0, (larg - 2.0 * esp_c) * esc),
            max(1.0, (prof - esp_f) * esc),
        )
        if rec["com_moldura"]:
            rects["moldura"] = (
                _px(-larg * 0.5 - lm), _py(0.0),
                (larg + 2.0 * lm) * esc, max(2.0, pm * esc),
            )
        cotas.append({
            "texto": u"L = " + _fmt_cm(larg),
            "p1": (_px(-larg * 0.5), _py(-pm) + 20.0),
            "p2": (_px(larg * 0.5), _py(-pm) + 20.0),
        })
        cotas.append({
            "texto": u"Prof = " + _fmt_cm(prof),
            "p1": (_px(larg * 0.5 + lm) + 20.0, _py(0.0)),
            "p2": (_px(larg * 0.5 + lm) + 20.0, _py(prof)),
        })

    return {
        "modo": modo_l,
        "largura_px": int(w_px),
        "altura_px": int(h_px),
        "rects": rects,
        "prateleiras": prateleiras,
        "cotas": cotas,
        "alertas": geom["alertas"],
        "valido": geom["valido"],
        "receita": rec,
        "geometria": geom,
    }


def _color(r, g, b, a=255):
    return SD.Color.FromArgb(int(a), int(r), int(g), int(b))


def _draw_dim_line(g, font, pen, brush, p1, p2, texto):
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    g.DrawLine(pen, x1, y1, x2, y2)
    eh_horiz = abs(x2 - x1) >= abs(y2 - y1)
    tick = 4.0
    if eh_horiz:
        g.DrawLine(pen, x1, y1 - tick, x1, y1 + tick)
        g.DrawLine(pen, x2, y2 - tick, x2, y2 + tick)
        tam = g.MeasureString(texto, font)
        g.DrawString(texto, font, brush, (x1 + x2 - tam.Width) * 0.5, y1 + 4.0)
    else:
        g.DrawLine(pen, x1 - tick, y1, x1 + tick, y1)
        g.DrawLine(pen, x2 - tick, y2, x2 + tick, y2)
        tam = g.MeasureString(texto, font)
        g.DrawString(texto, font, brush, x1 - tam.Width * 0.5, (y1 + y2 - tam.Height) * 0.5 - 12.0)


def renderizar_previa_nicho(cfg, modo="elevacao", largura_px=420, altura_px=310):
    """Renderiza BitmapImage WPF para a prévia 2D do nicho."""
    if not HAS_SD or not HAS_WPF_IMG:
        return None

    layout = calcular_layout_previa_2d(cfg, modo=modo, largura_px=largura_px, altura_px=altura_px)
    w = layout["largura_px"]
    h = layout["altura_px"]
    rects = layout["rects"]

    bmp = SD.Bitmap(w, h)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(_color(248, 250, 252))

        br_parede = SD.SolidBrush(_color(226, 232, 240))
        br_hatch = SD2D.HatchBrush(SD2D.HatchStyle.BackwardDiagonal, _color(180, 194, 210), _color(226, 232, 240))
        br_caixa = SD.SolidBrush(_color(203, 213, 225))
        br_vao = SD.SolidBrush(_color(255, 255, 255))
        br_mold = SD.SolidBrush(_color(15, 23, 42, 30))
        br_prat = SD.SolidBrush(_color(148, 163, 184))
        br_led = SD.SolidBrush(_color(250, 204, 21))
        br_txt = SD.SolidBrush(_color(15, 23, 42))
        br_muted = SD.SolidBrush(_color(71, 85, 105))
        br_alerta = SD.SolidBrush(_color(185, 28, 28))

        pen_borda = SD.Pen(_color(100, 116, 139), 1.2)
        pen_forte = SD.Pen(_color(15, 23, 42), 1.4)
        pen_dim = SD.Pen(_color(2, 132, 199), 1.2)
        pen_alerta = SD.Pen(_color(220, 38, 38), 1.6)
        pen_dash = SD.Pen(_color(2, 132, 199), 1.2)
        pen_dash.DashStyle = SD2D.DashStyle.Dash

        font_tit = uit.criar_fonte_sd(9.0, SD.FontStyle.Bold)
        font_dim = uit.criar_fonte_sd(8.2, SD.FontStyle.Regular)

        # Parede
        if "parede" in rects:
            x, y, rw, rh = rects["parede"]
            g.FillRectangle(br_hatch if layout["modo"] in (u"corte", u"planta") else br_parede, x, y, rw, rh)
            g.DrawRectangle(pen_borda, x, y, rw, rh)

        # Moldura
        if "moldura" in rects:
            x, y, rw, rh = rects["moldura"]
            g.FillRectangle(br_mold, x, y, rw, rh)
            g.DrawRectangle(pen_forte, x, y, rw, rh)

        # Vão externo / recorte
        for chave in ("vao_ext", "recorte"):
            if chave in rects:
                x, y, rw, rh = rects[chave]
                g.FillRectangle(br_caixa, x, y, rw, rh)
                g.DrawRectangle(pen_alerta if (layout["alertas"] and layout["modo"] == u"corte") else pen_forte, x, y, rw, rh)
                if layout["modo"] == u"planta":
                    g.DrawRectangle(pen_dash, x + 1, y + 1, max(1.0, rw - 2), max(1.0, rh - 2))

        # Vão interno
        if "vao_int" in rects:
            x, y, rw, rh = rects["vao_int"]
            g.FillRectangle(br_vao, x, y, rw, rh)
            g.DrawRectangle(pen_borda, x, y, rw, rh)

        # Moldura no corte
        for chave in ("moldura_sup", "moldura_inf"):
            if chave in rects:
                x, y, rw, rh = rects[chave]
                g.FillRectangle(br_mold, x, y, rw, rh)
                g.DrawRectangle(pen_forte, x, y, rw, rh)

        # Prateleiras
        for px, py, pw, ph in layout["prateleiras"]:
            g.FillRectangle(br_prat, px, py, pw, ph)
            g.DrawRectangle(pen_forte, px, py, pw, ph)

        # LED
        if "led" in rects:
            x, y, rw, rh = rects["led"]
            g.FillRectangle(br_led, x, y, rw, rh)

        # Cotas
        for c in layout["cotas"]:
            _draw_dim_line(g, font_dim, pen_dim, br_txt, c["p1"], c["p2"], c["texto"])

        # Título superior
        titulos = {
            u"elevacao": u"ELEVAÇÃO FRONTAL",
            u"corte": u"CORTE LATERAL (YZ)",
            u"planta": u"PLANTA BAIXA (XY)",
        }
        g.DrawString(titulos.get(layout["modo"], u"PRÉVIA"), font_tit, br_muted, 12.0, 9.0)

        if layout["alertas"]:
            g.DrawString(u"⚠ Verifique profundidade / vão interno", font_dim, br_alerta, 12.0, float(h - 20))
        else:
            rec = layout["receita"]
            rod = u"Peitoril ref.: %s  |  Instância: L × H × Prof" % _fmt_cm(rec["peitoril_cm"])
            g.DrawString(rod, font_dim, br_muted, 12.0, float(h - 20))

        ms = MemoryStream()
        bmp.Save(ms, SDI.ImageFormat.Png)
        ms.Position = 0
        img = BitmapImage()
        img.BeginInit()
        img.CacheOption = BitmapCacheOption.OnLoad
        img.StreamSource = ms
        img.EndInit()
        img.Freeze()
        ms.Close()
        return img
    finally:
        g.Dispose()
        bmp.Dispose()

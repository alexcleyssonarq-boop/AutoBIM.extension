# -*- coding: utf-8 -*-
"""Prévia 2D (Planta com cotas externas e Corte Longitudinal) para Rampas NBR 9050."""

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

import Snippets._ui_theme as uit

try:
    reload(uit)
except Exception:
    pass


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


def _fmt_resumo(dados):
    status = u"Conforme NBR 9050" if dados.get("conforme_nbr9050") else u"Revisar NBR 9050"
    inc_txt = u"{0:.2f}".format(float(dados.get("inclinacao_pct", 0.0))).replace(u".", u",")
    return u"{0} · {1} seg. × {2:.0f} cm · i = {3}% · Planta: {4:.0f}×{5:.0f} cm".format(
        status,
        dados.get("num_segmentos", 1),
        dados.get("comp_seg_cm", 0.0),
        inc_txt,
        dados.get("total_x_cm", 0.0),
        dados.get("total_y_cm", 0.0),
    )


def renderizar_planta_rampa_png(dados):
    """Renderiza a planta esquemática da rampa com seta de subida e cotas totais em cm."""
    resumo = _fmt_resumo(dados)
    W, H = 380, 260
    if not HAS_SD:
        return (_png_minimo_fallback(W, H), resumo)

    total_x = max(1.0, float(dados.get("total_x_cm", 120.0)))
    total_y = max(1.0, float(dados.get("total_y_cm", 120.0)))
    pecas = dados.get("pecas") or []

    bmp = SD.Bitmap(W, H)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        pad_l, pad_r, pad_t, pad_b = 46, 22, 24, 40
        area_w = float(W - pad_l - pad_r)
        area_h = float(H - pad_t - pad_b)
        escala = min(area_w / total_x, area_h / total_y)
        rw = total_x * escala
        rh = total_y * escala
        ox = pad_l + 0.5 * (area_w - rw)
        oy = pad_t + 0.5 * (area_h - rh)

        br_rampa = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        br_pat = SD.SolidBrush(SD.Color.FromArgb(224, 242, 254))
        pen_borda = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.6)
        pen_seta = SD.Pen(SD.Color.FromArgb(2, 132, 199), 2.0)
        br_seta = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        pen_cota = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.0)
        br_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        fnt = uit.criar_fonte_sd(8.0) if hasattr(uit, "criar_fonte_sd") else SD.Font("Segoe UI", 8.0)

        for pc in pecas:
            x0 = ox + float(pc["x0"]) * escala
            y0 = oy + rh - float(pc["y1"]) * escala
            pw = max(2.0, (float(pc["x1"]) - float(pc["x0"])) * escala)
            ph = max(2.0, (float(pc["y1"]) - float(pc["y0"])) * escala)
            g.FillRectangle(br_pat if pc["tipo"] == "patamar" else br_rampa, float(x0), float(y0), float(pw), float(ph))
            g.DrawRectangle(pen_borda, float(x0), float(y0), float(pw), float(ph))

            if pc["tipo"] == "rampa":
                cx = x0 + 0.5 * pw
                cy = y0 + 0.5 * ph
                dx = float(pc.get("dir_x", 1.0))
                dy = -float(pc.get("dir_y", 0.0))  # eixo Y invertido em tela
                comp_seta = max(8.0, min(pw, ph) * 0.35 + max(pw, ph) * 0.25) * 0.6
                sx0 = cx - dx * comp_seta * 0.5
                sy0 = cy - dy * comp_seta * 0.5
                sx1 = cx + dx * comp_seta * 0.5
                sy1 = cy + dy * comp_seta * 0.5
                g.DrawLine(pen_seta, float(sx0), float(sy0), float(sx1), float(sy1))
                # Ponta da seta
                px = -dy
                py = dx
                g.DrawLine(pen_seta, float(sx1), float(sy1), float(sx1 - dx * 5.0 + px * 3.5), float(sy1 - dy * 5.0 + py * 3.5))
                g.DrawLine(pen_seta, float(sx1), float(sy1), float(sx1 - dx * 5.0 - px * 3.5), float(sy1 - dy * 5.0 - py * 3.5))

        # Cotas totais externas (X abaixo, Y à esquerda)
        cy_cota = oy + rh + 12.0
        g.DrawLine(pen_cota, float(ox), float(cy_cota), float(ox + rw), float(cy_cota))
        g.DrawLine(pen_cota, float(ox), float(cy_cota - 4.0), float(ox), float(cy_cota + 4.0))
        g.DrawLine(pen_cota, float(ox + rw), float(cy_cota - 4.0), float(ox + rw), float(cy_cota + 4.0))
        g.DrawString(
            u"{0:.0f} cm".format(total_x), fnt, br_txt, float(ox + rw * 0.5 - 20.0), float(cy_cota + 3.0)
        )

        cx_cota = ox - 12.0
        g.DrawLine(pen_cota, float(cx_cota), float(oy), float(cx_cota), float(oy + rh))
        g.DrawLine(pen_cota, float(cx_cota - 4.0), float(oy), float(cx_cota + 4.0), float(oy))
        g.DrawLine(pen_cota, float(cx_cota - 4.0), float(oy + rh), float(cx_cota + 4.0), float(oy + rh))
        g.DrawString(
            u"{0:.0f}".format(total_y), fnt, br_txt, float(max(2.0, cx_cota - 32.0)), float(oy + rh * 0.5 - 7.0)
        )

        fnt.Dispose()
        br_txt.Dispose()
        pen_cota.Dispose()
        br_seta.Dispose()
        pen_seta.Dispose()
        pen_borda.Dispose()
        br_pat.Dispose()
        br_rampa.Dispose()

        ms = MemoryStream()
        bmp.Save(ms, SDI.ImageFormat.Png)
        return (bytes(ms.ToArray()), resumo)
    finally:
        g.Dispose()
        bmp.Dispose()


def renderizar_corte_rampa_png(dados):
    """Renderiza o perfil longitudinal esquemático (lances inclinados + patamares)."""
    resumo = _fmt_resumo(dados)
    W, H = 380, 260
    if not HAS_SD:
        return (_png_minimo_fallback(W, H), resumo)

    desnivel = max(1.0, float(dados.get("desnivel_cm", 80.0)))
    num_seg = max(1, int(dados.get("num_segmentos", 1)))
    comp_seg = max(10.0, float(dados.get("comp_seg_cm", 960.0)))
    h_seg = desnivel / float(num_seg)
    pat = max(80.0, float(dados.get("patamar_cm", 120.0)))
    comp_tot = num_seg * comp_seg + max(0, num_seg - 1) * pat

    bmp = SD.Bitmap(W, H)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
        g.Clear(SD.Color.FromArgb(248, 250, 252))

        pad_x, pad_t, pad_b = 40, 30, 44
        area_w = float(W - 2 * pad_x)
        area_h = float(H - pad_t - pad_b)
        sx = area_w / comp_tot
        sy = area_h / max(desnivel, 40.0)
        ox = float(pad_x)
        oy_base = float(H - pad_b)

        pen_base = SD.Pen(SD.Color.FromArgb(203, 213, 225), 1.0)
        pen_base.DashStyle = SD2D.DashStyle.Dash
        g.DrawLine(pen_base, ox, oy_base, ox + area_w, oy_base)
        pen_base.Dispose()

        pen_rampa = SD.Pen(SD.Color.FromArgb(2, 132, 199), 3.0)
        pen_pat = SD.Pen(SD.Color.FromArgb(15, 23, 42), 3.0)
        br_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        fnt = uit.criar_fonte_sd(8.5) if hasattr(uit, "criar_fonte_sd") else SD.Font("Segoe UI", 8.5)

        cx = 0.0
        cz = 0.0
        for i in range(num_seg):
            x0 = ox + cx * sx
            y0 = oy_base - cz * sy
            cx += comp_seg
            cz += h_seg
            x1 = ox + cx * sx
            y1 = oy_base - cz * sy
            g.DrawLine(pen_rampa, float(x0), float(y0), float(x1), float(y1))
            if i < num_seg - 1:
                cx += pat
                x2 = ox + cx * sx
                g.DrawLine(pen_pat, float(x1), float(y1), float(x2), float(y1))

        # Linha vertical do desnível total
        pen_cota = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.0)
        xr = ox + area_w + 8.0
        yt = oy_base - desnivel * sy
        g.DrawLine(pen_cota, float(xr), float(oy_base), float(xr), float(yt))
        g.DrawString(
            u"H = {0:.0f} cm".format(desnivel), fnt, br_txt, ox, float(pad_t - 16.0)
        )
        g.DrawString(
            u"i = {0:.2f}% ({1} lance(s), h = {2:.1f} cm)".format(
                float(dados.get("inclinacao_pct", 8.33)), num_seg, h_seg
            ).replace(u".", u","),
            fnt,
            br_txt,
            ox,
            float(oy_base + 12.0),
        )

        pen_cota.Dispose()
        fnt.Dispose()
        br_txt.Dispose()
        pen_pat.Dispose()
        pen_rampa.Dispose()

        ms = MemoryStream()
        bmp.Save(ms, SDI.ImageFormat.Png)
        return (bytes(ms.ToArray()), resumo)
    finally:
        g.Dispose()
        bmp.Dispose()

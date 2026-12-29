# -*- coding: utf-8 -*-
"""Corte e cena de uma amostra do tipo, sem instâncias no documento."""
from Snippets import _ui_theme as tema
from Snippets import _viewport3d_wpf as vp

AZUL = (2, 132, 199)
CINZA = (100, 116, 139)
CLARO = (163, 187, 206)


def _pecas(p):
    if p["modo"] == "escada":
        for i in range(min(5, p["n"] - 1)):
            for nome, perfil in p["perfis"].items():
                nivel = (i + 1) * p["espelho"] - (p["esp_piso"] if nome == "espelho" else 0)
                pts = [(x + i * p["piso"], z + nivel) for x, z in perfil["pontos"]]
                yield pts, AZUL if nome == "nariz" else CINZA if nome == "piso" else CLARO, 0, 0
        x = min(5, p["n"] - 1) * p["piso"]
        z = (min(5, p["n"] - 1) + 1) * p["espelho"]
        yield [(x, z), (x + 44, z), (x + 44, z - p["patamar"]), (x, z - p["patamar"])], CLARO, 0, 0
        yield [(x, z), (x, z - p["espelho"]), (x + p["esp_espelho"], z - p["espelho"]),
               (x + p["esp_espelho"], z)], CINZA, 0, 0
    else:
        barras = [(z, False) for z in [p["topo"]] + p["alturas"]]
        for z, apoio in barras + [(p["alto"], True), (p["baixo"], True)]:
            x0, x1 = (-p["inicio"], 180 + p["fim"]) if apoio else (0, 180)
            h = p["altura_secao"]
            yield [(x0, z), (x1, z), (x1, z - h), (x0, z - h)], AZUL if apoio else CINZA, (
                p["folga"] + p["diametro"] if apoio else 0), z


def cena(p):
    solidos = []
    for pts, cor, offset, z in _pecas(p):
        if p["modo"] == "escada":
            pos, idx = vp.malha_poligono_xz_3d(pts, 0, p["largura"])
        else:
            secao = [(y, z + dz) for y, dz in p["perfis"]["barra"]["pontos"]]
            coords, idx = vp.malha_poligono_xz_3d(secao, pts[0][0], pts[1][0])
            pos = [(x, -y, altura) for y, x, altura in coords]
        for lateral in ((-offset, offset) if offset else (0,)):
            solidos.append(dict(posicoes=[(x / 100., (y + lateral) / 100., h / 100.) for x, y, h in pos],
                                indices=idx, rgb=cor, alpha=255))
    a, b, c, d, e, f = vp.calcular_bbox_solidos(solidos)
    return dict(solidos_3d=solidos, centro_3d=((a + b) / 2, (c + d) / 2, (e + f) / 2),
                dist_3d=2.1 * max(b - a, d - c, f - e))


def resumo(p):
    if p["modo"] == "escada":
        texto = (u"{n} espelhos de {espelho:.2f} cm  ·  Piso {piso:.2f} cm\n"
                 u"Blondel   2e + p = {passo:.2f} cm\n"
                 u"Limites do tipo   e ≤ {espelho:.2f}  ·  p ≥ {piso:.2f} cm").format(**p)
    else:
        texto = (u"Topo {topo:g} cm  ·  {travessas} travessas\n"
                 u"Corrimãos {alto:g} e {baixo:g} cm\nExtensões {inicio:g} / {fim:g} cm").format(**p)
    return texto.replace(".", ",") + u"\n" + (
        u"\n".join(p["avisos"]) or u"Dentro das faixas dimensionais verificadas.")


def imagem(p):
    w, h = 400, 298
    formas = list(_pecas(p))
    xmin = min(x for pts, _, _, _ in formas for x, z in pts)
    xmax = max(x for pts, _, _, _ in formas for x, z in pts)
    zmax = max(z for pts, _, _, _ in formas for x, z in pts)
    escala = min(310. / (xmax - xmin), 205. / zmax)

    def pixel(x, z):
        return (200 + (x - (xmin + xmax) / 2) * escala, 149 + (zmax / 2 - z) * escala)

    if not tema.HAS_SYSTEM_DRAWING:
        buf = tema._fallback_buf(w, h)
        for pts, cor, _, _ in formas:
            for a, b in zip(pts, pts[1:] + pts[:1]):
                tema._px_line(buf, w, h, *pixel(*a) + pixel(*b) + (cor,))
        return tema._codificar_png_rgb(w, h, buf), resumo(p)

    sd = tema.SD
    bmp = sd.Bitmap(w, h)
    g = sd.Graphics.FromImage(bmp)
    font = sd.Font("Segoe UI", 9.0)
    try:
        g.Clear(tema._sd_cor((248, 250, 252)))
        g.SmoothingMode = tema.SD2D.SmoothingMode.AntiAlias
        for pts, cor, _, _ in formas:
            brush = sd.SolidBrush(tema._sd_cor(cor))
            try:
                g.FillPolygon(brush, tema._sd_pointf_array([pixel(x, z) for x, z in pts]))
            finally:
                brush.Dispose()

        def cota(a, b, valor):
            tema._desenhar_cota_sd(g, font, a[0], a[1], b[0], b[1], u"{:.2f}".format(valor).replace(".", ","))

        if p["modo"] == "escada":
            cota((pixel(0, 0)[0], 270), (pixel(p["piso"], 0)[0], 270), p["piso"])
            cota((25, pixel(0, 0)[1]), (25, pixel(0, p["espelho"])[1]), p["espelho"])
        else:
            g.DrawLine(sd.Pens.LightSlateGray, 40., pixel(0, 0)[1], 360., pixel(0, 0)[1])
            for x, nome in [(25, "baixo"), (375, "alto")]:
                cota((x, pixel(0, 0)[1]), (x, pixel(0, p[nome])[1]), p[nome])
        return tema._sd_bitmap_para_png_bytes(bmp), resumo(p)
    finally:
        font.Dispose()
        g.Dispose()
        bmp.Dispose()

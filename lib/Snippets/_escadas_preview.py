# -*- coding: utf-8 -*-
"""Corte e cena de uma amostra do tipo, sem instâncias no documento."""
from Snippets import _ui_theme as tema
from Snippets import _viewport3d_wpf as vp

AZUL = (2, 132, 199)
CINZA = (100, 116, 139)
VIDRO = (132, 199, 223)
CLARO = (163, 187, 206)


def _pecas(p):
    lista = []
    if p["modo"] == "escada":
        for i in range(min(5, p["n"] - 1)):
            for nome, perfil in p["perfis"].items():
                nivel = (i + 1) * p["espelho"] - (p["esp_piso"] if nome == "espelho" else 0)
                pts = [(x + i * p["piso"], z + nivel) for x, z in perfil["pontos"]]
                lista.append((pts, AZUL if nome == "nariz" else CINZA if nome == "piso" else CLARO, 0, 0))
        x = min(5, p["n"] - 1) * p["piso"]
        z = (min(5, p["n"] - 1) + 1) * p["espelho"]
        lista.append(([(x, z), (x + 44, z), (x + 44, z - p["patamar"]), (x, z - p["patamar"])], CLARO, 0, 0))
        lista.append(([(x, z), (x, z - p["espelho"]), (x + p["esp_espelho"], z - p["espelho"]),
                       (x + p["esp_espelho"], z)], CINZA, 0, 0))
    else:
        for x0, x1, z0, z1, cor, profundidade in _preenchimento(p):
            lista.append(([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], cor, profundidade, None))
        comprimento = p.get("comprimento", 180)
        barras = [(z, False) for z in [p["topo"]] + p["alturas"]]
        for z, apoio in barras + [(p["alto"], True), (p["baixo"], True)]:
            x0, x1 = (-p["inicio"], comprimento + p["fim"]) if apoio else (0, comprimento)
            h = p["altura_secao"]
            lista.append(([(x0, z), (x1, z), (x1, z - h), (x0, z - h)], AZUL if apoio else CINZA, (
                p["folga"] + p["diametro"] if apoio else 0), z))
    return lista


def _preenchimento(p):
    lista = []
    if "preset" not in p:
        return lista
    h = p["topo"] - p["altura_secao"]
    vidro = p["preset"] == "vidro"
    largura, profundidade = (1.2, 5.) if vidro else (2.5, 2.5)
    for i in range(p["modulos"] + 1):
        x = i * p["passo_modulo"]
        if i and vidro:
            lista.append((x - p["passo_modulo"], x, 10, h - 10, VIDRO, 0.5))
        lista.append((x - largura / 2, x + largura / 2, 0, h, CINZA, profundidade))
    return lista


def _volumes(p):
    lista = []
    z = 0.
    meio = p["largura"] / 2.
    for indice, (inicio, fim, n) in enumerate(p["lances"]):
        x, y = inicio
        dx = (fim[0] - x) / (n - 1)
        dy = (fim[1] - y) / (n - 1)
        for i in range(n - 1):
            z += p["espelho"]
            a, b = (0, meio) if dx else (meio, 0)
            lista.append((min(x, x + dx) - a, max(x, x + dx) + a,
                          min(y, y + dy) - b, max(y, y + dy) + b, z - p["espelho"], z,
                          CINZA if i % 2 else CLARO))
            x, y = x + dx, y + dy
        z += p["espelho"]
        if not indice and p["plataforma"]:
            x0, x1, y0, y1 = p["plataforma"]
            lista.append((x0, x1, min(y0, y1), max(y0, y1), z - p["patamar"], z, AZUL))
    return lista


def cena(p):
    solidos = []
    if "lances" in p:
        for x0, x1, y0, y1, z0, z1, cor in _volumes(p):
            tema._add_caixa_3d(solidos, x0 / 100., x1 / 100., y0 / 100., y1 / 100., z0 / 100., z1 / 100., cor)
    for pts, cor, offset, z in (() if "lances" in p else _pecas(p)):
        if z is None:
            t = offset / 200.  # Meia profundidade em metros.
            tema._add_caixa_3d(solidos, pts[0][0] / 100., pts[1][0] / 100., -t, t,
                               pts[0][1] / 100., pts[2][1] / 100., cor)
            if cor == VIDRO:
                solidos[-1]["alpha"] = 115
            continue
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


def _limites_planta(volumes):
    return (min(v[0] for v in volumes), max(v[1] for v in volumes),
            min(v[2] for v in volumes), max(v[3] for v in volumes))


def _medida_cm(valor):
    return u"{:.2f}".format(valor).rstrip("0").rstrip(".").replace(".", ",")


def _resumo_planta(p, limites):
    xmin, xmax, ymin, ymax = limites
    linhas = [u"Total em planta  {} × {} cm".format(_medida_cm(xmax - xmin), _medida_cm(ymax - ymin))]
    if p["plataforma"]:
        x0, x1, y0, y1 = p["plataforma"]
        linhas.append(u"Patamar  {} × {} cm".format(_medida_cm(x1 - x0), _medida_cm(abs(y1 - y0))))
    if p["layout"] == "U":
        eixos = [inicio[1] for inicio, _, _ in p["lances"]]
        vao = abs(eixos[1] - eixos[0]) - p["largura"]
        linhas.append(u"Vão entre lances  {} cm".format(_medida_cm(vao)))
    return u"\n".join(linhas)


def resumo(p, limites_planta=None):
    if p["modo"] == "escada":
        limites = dict(p, limite_espelho=p.get("limite_espelho", p["espelho"]),
                       minimo_piso=p.get("minimo_piso", p["piso"]))
        texto = (u"{n} espelhos de {espelho:.2f} cm  ·  Piso {piso:.2f} cm\n"
                 u"Blondel   2e + p = {passo:.2f} cm\n"
                 u"Limites do tipo   e ≤ {limite_espelho:.2f}  ·  p ≥ {minimo_piso:.2f} cm").format(**limites)
    else:
        texto = (u"Topo {topo:g} cm  ·  {travessas} travessas\n"
                 u"Corrimãos {alto:g} e {baixo:g} cm\nExtensões {inicio:g} / {fim:g} cm").format(**p)
    texto = texto.replace(".", ",")
    if "lances" in p:
        limites_planta = limites_planta or _limites_planta(_volumes(p))
        texto = _resumo_planta(p, limites_planta) + u"\n" + texto
    return texto + u"\n" + (
        u"\n".join(p["avisos"]) or u"Dentro das faixas dimensionais verificadas.")


def _cotas_planta_sd(g, esquerda, topo, largura, altura, dx, dy):
    sd = tema.SD
    direita, baixo = esquerda + largura, topo + altura
    eixo_x, eixo_y = 77., 258.
    pen = sd.Pen(tema._sd_cor(AZUL), 1.1)
    brush = sd.SolidBrush(tema._sd_cor(AZUL))
    font = tema.criar_fonte_sd(10.0)
    try:
        for x in (esquerda, direita):
            g.DrawLine(sd.Pens.LightSlateGray, float(x), float(baixo + 4), float(x), eixo_y + 4)
            g.DrawLine(pen, float(x - 3), eixo_y + 3, float(x + 3), eixo_y - 3)
        for y in (topo, baixo):
            g.DrawLine(sd.Pens.LightSlateGray, eixo_x - 4, float(y), float(esquerda - 4), float(y))
            g.DrawLine(pen, eixo_x - 3, float(y + 3), eixo_x + 3, float(y - 3))
        g.DrawLine(pen, float(esquerda), eixo_y, float(direita), eixo_y)
        g.DrawLine(pen, eixo_x, float(topo), eixo_x, float(baixo))

        horizontal = _medida_cm(dx) + u" cm"
        vertical = _medida_cm(dy) + u" cm"
        tamanho_x = g.MeasureString(horizontal, font)
        tamanho_y = g.MeasureString(vertical, font)
        g.DrawString(horizontal, font, brush, float(esquerda + (largura - tamanho_x.Width) / 2.), eixo_y + 5)
        g.DrawString(vertical, font, brush, float(eixo_x - tamanho_y.Width - 5),
                     float(topo + (altura - tamanho_y.Height) / 2.))
    finally:
        font.Dispose()
        brush.Dispose()
        pen.Dispose()


def imagem(p):
    w, h = 400, 298
    if "lances" in p:
        volumes = list(_volumes(p))
        limites = _limites_planta(volumes)
        xmin, xmax, ymin, ymax = limites
        dx, dy = xmax - xmin, ymax - ymin
        escala = min(282. / dx, 205. / dy)
        ox = 90. + (282. - dx * escala) / 2.
        oy = 24. + (205. - dy * escala) / 2.
        legenda = p["layout"] + u"  ·  " + resumo(p, limites)
        if not tema.HAS_SYSTEM_DRAWING:
            buf = tema._fallback_buf(w, h)
            for x0, x1, y0, y1, _, _, cor in volumes:
                tema._px_rect(buf, w, h, ox + (x0 - xmin) * escala, oy + (ymax - y1) * escala,
                              ox + (x1 - xmin) * escala, oy + (ymax - y0) * escala, cor)
            return tema._codificar_png_rgb(w, h, buf), legenda
        sd = tema.SD
        bmp = sd.Bitmap(w, h)
        g = sd.Graphics.FromImage(bmp)
        pen_borda = sd.Pen(tema._sd_cor((51, 65, 85)), 0.8)
        pen_eixo = sd.Pen(tema._sd_cor((15, 23, 42)), 1.6)
        try:
            g.Clear(tema._sd_cor((248, 250, 252)))
            g.SmoothingMode = tema.SD2D.SmoothingMode.AntiAlias
            for x0, x1, y0, y1, _, _, cor in volumes:
                rx = float(ox + (x0 - xmin) * escala)
                ry = float(oy + (ymax - y1) * escala)
                rw = float(max((x1 - x0) * escala, 1.0))
                rh = float(max((y1 - y0) * escala, 1.0))
                brush = sd.SolidBrush(tema._sd_cor(cor))
                try:
                    g.FillRectangle(brush, rx, ry, rw, rh)
                    g.DrawRectangle(pen_borda, rx, ry, rw, rh)
                finally:
                    brush.Dispose()
            for inicio, fim, _ in p["lances"]:
                px0 = float(ox + (inicio[0] - xmin) * escala)
                py0 = float(oy + (ymax - inicio[1]) * escala)
                px1 = float(ox + (fim[0] - xmin) * escala)
                py1 = float(oy + (ymax - fim[1]) * escala)
                g.DrawLine(pen_eixo, px0, py0, px1, py1)
                vx, vy = px1 - px0, py1 - py0
                comp = (vx * vx + vy * vy) ** 0.5
                if comp > 1.0:
                    ux, uy = vx / comp, vy / comp
                    tam = min(8.0, comp * 0.25)
                    p_esq = (px1 - ux * tam - uy * tam * 0.55, py1 - uy * tam + ux * tam * 0.55)
                    p_dir = (px1 - ux * tam + uy * tam * 0.55, py1 - uy * tam - ux * tam * 0.55)
                    g.DrawLine(pen_eixo, px1, py1, float(p_esq[0]), float(p_esq[1]))
                    g.DrawLine(pen_eixo, px1, py1, float(p_dir[0]), float(p_dir[1]))
            _cotas_planta_sd(g, ox, oy, dx * escala, dy * escala, dx, dy)
            return tema._sd_bitmap_para_png_bytes(bmp), legenda
        finally:
            pen_eixo.Dispose()
            pen_borda.Dispose()
            g.Dispose()
            bmp.Dispose()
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
    font = tema.criar_fonte_sd(9.0)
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

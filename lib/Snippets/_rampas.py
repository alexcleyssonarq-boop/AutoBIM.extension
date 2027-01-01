# -*- coding: utf-8 -*-
"""Calculadora e geometria de Rampas (ABNT NBR 9050:2020 — Tabelas 4 e 5).

Módulo puro (compatível com IronPython 2.7 e CPython 3, sem dependência de WPF
ou Revit API). Todas as dimensões são tratadas em centímetros.
"""

import math

try:
    unicode
except NameError:
    unicode = str

REGRA_OBRA_NOVA = "obra_nova"
REGRA_REFORMA = "reforma"
REGRAS = (REGRA_OBRA_NOVA, REGRA_REFORMA)

TRACADO_RETA = "reta"
TRACADO_L = "L"
TRACADO_U = "U"
TRACADOS = (TRACADO_RETA, TRACADO_L, TRACADO_U)

GIRO_ESQ = "esquerda"
GIRO_DIR = "direita"
GIROS = (GIRO_ESQ, GIRO_DIR)


def _num_float(valor, nome, minimo=0.0, maximo=50000.0):
    try:
        n = float(unicode(valor).strip().replace(u",", u"."))
    except Exception:
        raise ValueError(u"Informe um número válido para {0}.".format(nome))
    if not (minimo <= n <= maximo):
        raise ValueError(
            u"O valor de {0} deve estar entre {1:g} e {2:g}.".format(nome, minimo, maximo)
        )
    return n


def limites_nbr9050(inclinacao_pct, regra=REGRA_OBRA_NOVA):
    """Retorna os limites da NBR 9050:2020 (Tabela 4 e exceções da Tabela 5).

    Retorna dict: {ok, faixa, h_max_seg_cm, max_segmentos, tabela, motivo}.
    """
    inc = float(inclinacao_pct)
    if inc <= 0.0:
        return {
            "ok": False,
            "faixa": u"inválida",
            "h_max_seg_cm": None,
            "max_segmentos": None,
            "tabela": u"Tabela 4",
            "motivo": u"A inclinação deve ser maior que 0%.",
        }

    # Tolerância numérica de 1e-4 para valores como 8.33
    if inc <= 5.0 + 1e-4:
        return {
            "ok": True,
            "faixa": u"até 5,00%",
            "h_max_seg_cm": 150.0,
            "max_segmentos": None,
            "tabela": u"Tabela 4",
            "motivo": u"",
        }
    if inc <= 6.25 + 1e-4:
        return {
            "ok": True,
            "faixa": u"5,00% < i <= 6,25%",
            "h_max_seg_cm": 100.0,
            "max_segmentos": None,
            "tabela": u"Tabela 4",
            "motivo": u"",
        }
    if inc <= 8.33 + 1e-4:
        return {
            "ok": True,
            "faixa": u"6,25% < i <= 8,33%",
            "h_max_seg_cm": 80.0,
            "max_segmentos": 15,
            "tabela": u"Tabela 4",
            "motivo": u"",
        }

    if regra == REGRA_REFORMA:
        if inc <= 10.0 + 1e-4:
            return {
                "ok": True,
                "faixa": u"8,33% < i <= 10,00%",
                "h_max_seg_cm": 20.0,
                "max_segmentos": 4,
                "tabela": u"Tabela 5",
                "motivo": u"",
            }
        if inc <= 12.5 + 1e-4:
            return {
                "ok": True,
                "faixa": u"10,00% < i <= 12,50%",
                "h_max_seg_cm": 7.5,
                "max_segmentos": 1,
                "tabela": u"Tabela 5",
                "motivo": u"",
            }
        return {
            "ok": False,
            "faixa": u"acima de 12,50%",
            "h_max_seg_cm": None,
            "max_segmentos": None,
            "tabela": u"Tabela 5",
            "motivo": u"Inclinação acima de 12,50% para reforma excepcional (NBR 9050:2020, Tabela 5).",
        }

    return {
        "ok": False,
        "faixa": u"acima de 8,33%",
        "h_max_seg_cm": None,
        "max_segmentos": None,
        "tabela": u"Tabela 4",
        "motivo": u"Inclinação acima de 8,33% para o dimensionamento ordinário (NBR 9050:2020, Tabela 4).",
    }


def sugerir_inclinacao_nbr9050(desnivel_cm, regra=REGRA_OBRA_NOVA):
    """Sugere inclinação pela Tabela 4, inclusive para reformas."""
    h = _num_float(desnivel_cm, u"desnível", minimo=1.0, maximo=20000.0)
    if h <= 1200.0:
        return 8.33
    return 6.25


def _rot_dir(dx, dy, sentido):
    """Gira vetor unitário 90° à esquerda (+1) ou à direita (-1)."""
    if sentido == GIRO_ESQ:
        return (-dy, dx)
    return (dy, -dx)


def _retangulo_ao_longo(x_ini, y_ini, dx, dy, comp, larg, z0, z1, tipo, indice):
    """Cria uma peça retangular (rampa ou patamar) alinhada a (dx, dy)."""
    # Vetor perpendicular à esquerda do avanço
    nx, ny = -dy, dx
    meia = larg * 0.5
    p0 = (x_ini - nx * meia, y_ini - ny * meia)
    p1 = (x_ini + dx * comp - nx * meia, y_ini + dy * comp - ny * meia)
    p2 = (x_ini + dx * comp + nx * meia, y_ini + dy * comp + ny * meia)
    p3 = (x_ini + nx * meia, y_ini + ny * meia)
    xs = [p[0] for p in (p0, p1, p2, p3)]
    ys = [p[1] for p in (p0, p1, p2, p3)]
    return {
        "tipo": tipo,
        "indice": indice,
        "x0": min(xs),
        "y0": min(ys),
        "x1": max(xs),
        "y1": max(ys),
        "z0": float(z0),
        "z1": float(z1),
        "dir_x": float(dx),
        "dir_y": float(dy),
        "comprimento_cm": float(comp),
        "pts": [p0, p1, p2, p3],
    }


def _gerar_pecas(num_seg, comp_seg, h_seg, largura, patamar, tracado, giro, vao_u):
    pecas = [_retangulo_ao_longo(0.0, 0.0, 1.0, 0.0, patamar, largura, 0.0, 0.0, "patamar", 0)]
    x = patamar
    y = 0.0
    dx, dy = 1.0, 0.0
    z = 0.0
    lado_u = 1.0 if giro == GIRO_ESQ else -1.0

    # Em L e U, o patamar precisa comportar a largura da rampa na curva
    pat_curva = max(patamar, largura)

    if tracado == TRACADO_L and num_seg >= 2:
        idx_curva = max(1, num_seg // 2)
    else:
        idx_curva = -1

    for i in range(num_seg):
        z_fim = z + h_seg
        pecas.append(_retangulo_ao_longo(x, y, dx, dy, comp_seg, largura, z, z_fim, "rampa", i + 1))
        x += dx * comp_seg
        y += dy * comp_seg
        z = z_fim

        if i < num_seg - 1:
            if tracado == TRACADO_RETA:
                pecas.append(_retangulo_ao_longo(x, y, dx, dy, patamar, largura, z, z, "patamar", i + 1))
                x += dx * patamar
                y += dy * patamar
            elif tracado == TRACADO_L:
                if (i + 1) == idx_curva:
                    # Patamar quadrado de curva 90°
                    pecas.append(_retangulo_ao_longo(x, y, dx, dy, pat_curva, largura, z, z, "patamar", i + 1))
                    cx = x + dx * (pat_curva * 0.5)
                    cy = y + dy * (pat_curva * 0.5)
                    dx, dy = _rot_dir(dx, dy, giro)
                    x = cx + dx * (largura * 0.5)
                    y = cy + dy * (largura * 0.5)
                else:
                    pecas.append(_retangulo_ao_longo(x, y, dx, dy, patamar, largura, z, z, "patamar", i + 1))
                    x += dx * patamar
                    y += dy * patamar
            else:
                # Traçado em U: alterna a direção a cada segmento
                desl_lat = largura + vao_u
                larg_pat_u = 2.0 * largura + vao_u
                # Os lances seguintes avançam lateralmente sem voltar à mesma faixa.
                c_pat_y = y + lado_u * desl_lat * 0.5
                pecas.append(
                    _retangulo_ao_longo(x, c_pat_y, dx, dy, pat_curva, larg_pat_u, z, z, "patamar", i + 1)
                )
                y += lado_u * desl_lat
                dx, dy = -dx, -dy

    pecas.append(_retangulo_ao_longo(x, y, dx, dy, patamar, largura, z, z, "patamar", num_seg))
    return pecas


def calcular_rampa(
    desnivel_cm,
    inclinacao_pct=8.33,
    largura_cm=120.0,
    patamar_cm=120.0,
    tracado=TRACADO_RETA,
    giro=GIRO_ESQ,
    vao_u_cm=20.0,
    regra=REGRA_OBRA_NOVA,
    reforma_excepcional=False,
):
    """Calcula dimensionamento, conformidade NBR 9050:2020 e geometria 2D/3D."""
    h = _num_float(desnivel_cm, u"desnível", minimo=1.0, maximo=20000.0)
    inc = _num_float(inclinacao_pct, u"inclinação", minimo=0.1, maximo=50.0)
    larg = _num_float(largura_cm, u"largura", minimo=60.0, maximo=1000.0)
    pat = _num_float(patamar_cm, u"patamar", minimo=80.0, maximo=1000.0)
    vao_u = _num_float(vao_u_cm, u"vão em U", minimo=0.0, maximo=500.0)

    if tracado not in TRACADOS:
        tracado = TRACADO_RETA
    if giro not in GIROS:
        giro = GIRO_ESQ
    if regra not in REGRAS:
        regra = REGRA_OBRA_NOVA

    lim = limites_nbr9050(inc, regra=regra)
    avisos = []
    erros_norma = 0

    if not lim["ok"] or lim["h_max_seg_cm"] is None:
        num_seg = 1
        avisos.append(lim["motivo"])
        erros_norma += 1
    else:
        num_seg = max(1, int(math.ceil(h / lim["h_max_seg_cm"] - 1e-8)))

    if tracado != TRACADO_RETA:
        num_seg = max(2, num_seg)
    if lim["max_segmentos"] is not None and num_seg > lim["max_segmentos"]:
        avisos.append(u"O traçado exige {0} segmentos. O máximo é {1} na faixa {2} ({3}).".format(
            num_seg, lim["max_segmentos"], lim["faixa"], lim["tabela"]))
        erros_norma += 1
    if lim["ok"] and lim["tabela"] == u"Tabela 5" and not reforma_excepcional:
        avisos.append(u"A Tabela 5 só se aplica após esgotar as soluções da Tabela 4 na reforma.")
        erros_norma += 1

    h_seg = h / float(num_seg)
    comp_seg = (h_seg * 100.0) / inc
    comp_total_incl = comp_seg * num_seg

    pecas = _gerar_pecas(num_seg, comp_seg, h_seg, larg, pat, tracado, giro, vao_u)

    xs = []
    ys = []
    area_cm2 = 0.0
    for pc in pecas:
        xs.append(pc["x0"])
        xs.append(pc["x1"])
        ys.append(pc["y0"])
        ys.append(pc["y1"])
        area_cm2 += abs((pc["x1"] - pc["x0"]) * (pc["y1"] - pc["y0"]))

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    # Normalizar origem da planta para (0, 0) facilitando prévia e inserção
    if abs(min_x) > 1e-6 or abs(min_y) > 1e-6:
        for pc in pecas:
            pc["x0"] -= min_x
            pc["x1"] -= min_x
            pc["y0"] -= min_y
            pc["y1"] -= min_y
            pc["pts"] = [(px - min_x, py - min_y) for px, py in pc["pts"]]

    total_x = max_x - min_x
    total_y = max_y - min_y

    if larg < 120.0 - 1e-4:
        avisos.append(u"Largura livre mínima obrigatória: 120 cm (NBR 9050:2020, 6.6.2.5).")
        erros_norma += 1
    elif larg < 150.0 - 1e-4:
        avisos.append(u"Largura recomendável de 150 cm (mínimo admissível: 120 cm).")

    if pat < 120.0 - 1e-4:
        avisos.append(u"Patamares devem ter comprimento mínimo de 120 cm na direção do movimento.")
        erros_norma += 1

    avisos.append(
        u"Prever corrimão em 2 alturas (92 e 70 cm, prolongamento >= 30 cm) e guia de balizamento (>= 5 cm)."
    )

    return {
        "desnivel_cm": round(h, 2),
        "inclinacao_pct": round(inc, 2),
        "largura_cm": round(larg, 2),
        "patamar_cm": round(pat, 2),
        "vao_u_cm": round(vao_u, 2),
        "tracado": tracado,
        "giro": giro,
        "regra": regra,
        "tabela_nbr": lim["tabela"],
        "faixa_nbr": lim["faixa"],
        "num_segmentos": num_seg,
        "num_patamares": num_seg + 1,
        "h_seg_cm": round(h_seg, 2),
        "comp_seg_cm": round(comp_seg, 2),
        "comp_total_inclinado_cm": round(comp_total_incl, 2),
        "total_x_cm": round(total_x, 1),
        "total_y_cm": round(total_y, 1),
        "area_m2": round(area_cm2 / 10000.0, 2),
        "pecas": pecas,
        "conforme_nbr9050": erros_norma == 0,
        "avisos": avisos,
    }


LADO_ESQUERDO = "esquerdo"
LADO_DIREITO = "direito"
LADOS_AMBOS = "ambos"
LADOS = (LADO_ESQUERDO, LADO_DIREITO, LADOS_AMBOS)

# NBR 9050:2020: guia de balizamento com altura minima de 5 cm quando nao ha
# parede; corrimao em duas alturas (0,70 m e 0,92 m) com prolongamento
# horizontal minimo de 30 cm nas extremidades.
GUIA_ALTURA_PADRAO_CM = 5.0
CORRIMAO_ALTURAS_PADRAO_CM = (70.0, 92.0)
CORRIMAO_PROLONGAMENTO_PADRAO_CM = 30.0


def _lados_selecionados(lados):
    if lados == LADO_ESQUERDO:
        return (1.0,)
    if lados == LADO_DIREITO:
        return (-1.0,)
    return (1.0, -1.0)


def _centros_peca(pc):
    pts = pc["pts"]
    ini = ((pts[0][0] + pts[3][0]) * 0.5, (pts[0][1] + pts[3][1]) * 0.5)
    fim = ((pts[1][0] + pts[2][0]) * 0.5, (pts[1][1] + pts[2][1]) * 0.5)
    return ini, fim


def planejar_protecoes(
    dados,
    guia=True,
    guia_lados=LADOS_AMBOS,
    guia_altura_cm=GUIA_ALTURA_PADRAO_CM,
    guia_largura_cm=5.0,
    corrimao=True,
    corrimao_lados=LADOS_AMBOS,
    corrimao_alturas_cm=CORRIMAO_ALTURAS_PADRAO_CM,
    corrimao_prolongamento_cm=CORRIMAO_PROLONGAMENTO_PADRAO_CM,
    corrimao_afastamento_cm=5.0,
    corrimao_espessura_cm=4.0,
    poste_espacamento_max_cm=120.0,
):
    """Planeja guias de balizamento e corrimao duplo sobre as pecas da rampa.

    Retorna lista de segmentos em coordenadas locais (cm), cada um com
    tipo ("guia", "corrimao" ou "poste"), lado (+1 esquerdo / -1 direito em
    relacao ao sentido de subida da peca), p0/p1 (x, y, z) da linha de centro
    da base do segmento, altura_cm (topo acima da superficie no inicio) e
    largura_cm (espessura transversal). Segmentos sao por peca (lance ou
    patamar), acompanhando a inclinacao; o corrimao ganha prolongamento
    horizontal nas pecas das extremidades. Modulo puro, sem Revit.
    """
    altura_guia = _num_float(guia_altura_cm, u"altura da guia", minimo=1.0, maximo=60.0)
    largura_guia = _num_float(guia_largura_cm, u"largura da guia", minimo=1.0, maximo=30.0)
    prolong = _num_float(corrimao_prolongamento_cm, u"prolongamento do corrimão",
                         minimo=0.0, maximo=200.0)
    afast = _num_float(corrimao_afastamento_cm, u"afastamento do corrimão",
                       minimo=0.0, maximo=60.0)
    espessura = _num_float(corrimao_espessura_cm, u"espessura do corrimão",
                           minimo=1.0, maximo=15.0)
    espac_poste = _num_float(poste_espacamento_max_cm, u"espaçamento dos postes",
                             minimo=30.0, maximo=400.0)
    alturas = []
    for alt in corrimao_alturas_cm or ():
        alturas.append(_num_float(alt, u"altura do corrimão", minimo=10.0, maximo=200.0))
    alturas = sorted(set(alturas))

    pecas = dados.get("pecas") or []
    largura = float(dados.get("largura_cm") or 120.0)
    segmentos = []
    postes_criados = set()
    curvas = []
    for idx, pc in enumerate(pecas):
        if (pc["tipo"] == "patamar" and 0 < idx < len(pecas) - 1
                and pecas[idx - 1]["tipo"] == "rampa"
                and pecas[idx + 1]["tipo"] == "rampa"):
            anterior, seguinte = pecas[idx - 1], pecas[idx + 1]
            produto = (anterior["dir_x"] * seguinte["dir_x"]
                       + anterior["dir_y"] * seguinte["dir_y"])
            if produto < 0.5:
                curvas.append((idx, produto))
                continue
        dx = float(pc.get("dir_x", 1.0))
        dy = float(pc.get("dir_y", 0.0))
        nx, ny = -dy, dx  # normal a esquerda do sentido de subida
        ini, fim = _centros_peca(pc)
        z0 = float(pc["z0"])
        z1 = float(pc["z1"])
        comp = float(pc.get("comprimento_cm") or 0.0)

        if guia:
            recuo = max(0.0, largura * 0.5 - largura_guia * 0.5)
            for lado in _lados_selecionados(guia_lados):
                sinal = -lado if dados.get("tracado") == TRACADO_U and dx < -0.5 else lado
                segmentos.append({
                    "tipo": "guia",
                    "lado": lado,
                    "peca_tipo": pc["tipo"],
                    "peca_indice": pc["indice"],
                    "p0": (ini[0] + nx * sinal * recuo, ini[1] + ny * sinal * recuo, z0),
                    "p1": (fim[0] + nx * sinal * recuo, fim[1] + ny * sinal * recuo, z1),
                    "altura_cm": altura_guia,
                    "largura_cm": largura_guia,
                })

        if corrimao and alturas:
            recuo_c = max(0.0, largura * 0.5 - afast - espessura * 0.5)
            ext_ini = prolong if idx == 0 else 0.0
            ext_fim = prolong if idx == len(pecas) - 1 else 0.0
            for lado in _lados_selecionados(corrimao_lados):
                sinal = -lado if dados.get("tracado") == TRACADO_U and dx < -0.5 else lado
                bx0 = ini[0] + nx * sinal * recuo_c - dx * ext_ini
                by0 = ini[1] + ny * sinal * recuo_c - dy * ext_ini
                bx1 = fim[0] + nx * sinal * recuo_c + dx * ext_fim
                by1 = fim[1] + ny * sinal * recuo_c + dy * ext_fim
                for alt in alturas:
                    segmentos.append({
                        "tipo": "corrimao",
                        "lado": lado,
                        "peca_tipo": pc["tipo"],
                        "peca_indice": pc["indice"],
                        "p0": (bx0, by0, z0 + alt - espessura),
                        "p1": (bx1, by1, z1 + alt - espessura),
                        "altura_cm": alt,
                        "largura_cm": espessura,
                        "espessura_cm": espessura,
                    })
                # Postes verticais da superficie ate a maior altura
                n_vaos = max(1, int(math.ceil(comp / espac_poste))) if comp > 0 else 1
                for k in range(n_vaos + 1):
                    t = float(k) / float(n_vaos)
                    px = ini[0] + (fim[0] - ini[0]) * t + nx * sinal * recuo_c
                    py = ini[1] + (fim[1] - ini[1]) * t + ny * sinal * recuo_c
                    pz = z0 + (z1 - z0) * t
                    chave_poste = (round(px, 6), round(py, 6), round(pz, 6))
                    if chave_poste in postes_criados:
                        continue
                    postes_criados.add(chave_poste)
                    segmentos.append({
                        "tipo": "poste",
                        "lado": lado,
                        "peca_tipo": pc["tipo"],
                        "peca_indice": pc["indice"],
                        "p0": (px, py, pz),
                        "p1": (px, py, pz + alturas[-1]),
                        "altura_cm": alturas[-1],
                        "largura_cm": espessura,
                        "espessura_cm": espessura,
                    })
    for indice, produto in curvas:
        pat = pecas[indice]
        anterior, seguinte = pecas[indice - 1], pecas[indice + 1]
        for tipo in ("guia", "corrimao"):
            origens = [seg for seg in segmentos
                       if seg["tipo"] == tipo and seg["peca_tipo"] == "rampa"
                       and seg["peca_indice"] == anterior["indice"]]
            for origem in origens:
                alvos = [seg for seg in segmentos
                         if seg["tipo"] == tipo and seg["peca_tipo"] == "rampa"
                         and seg["peca_indice"] == seguinte["indice"]
                         and seg["lado"] == origem["lado"]
                         and seg["altura_cm"] == origem["altura_cm"]]
                if not alvos:
                    continue
                a, b = origem["p1"], alvos[0]["p0"]
                if produto > -0.5:
                    if abs(anterior["dir_x"]) > 0.5:
                        pontos = [a, (b[0], a[1], a[2]), b]
                    else:
                        pontos = [a, (a[0], b[1], a[2]), b]
                else:
                    # Os lados interiores atravessam junto à entrada; os
                    # exteriores contornam a borda oposta do patamar.
                    centro_y = (pat["y0"] + pat["y1"]) * 0.5
                    interno = abs(a[1] - centro_y) < (pat["y1"] - pat["y0"] - largura) * 0.5
                    margem = (largura_guia * 0.5 if tipo == "guia"
                              else afast + espessura * 0.5)
                    comprimento = float(pat["comprimento_cm"])
                    desloc = margem if interno else comprimento - margem
                    xcurva = a[0] + anterior["dir_x"] * desloc
                    pontos = [a, (xcurva, a[1], a[2]),
                              (xcurva, b[1], a[2]), b]
                for p0, p1 in zip(pontos, pontos[1:]):
                    comprimento = math.sqrt(sum((p1[i] - p0[i]) ** 2 for i in range(3)))
                    if comprimento < 1e-6:
                        continue
                    novo = dict(origem)
                    novo.update({"p0": p0, "p1": p1,
                                 "peca_tipo": "patamar", "peca_indice": pat["indice"]})
                    segmentos.append(novo)
                    if tipo == "corrimao" and origem["altura_cm"] == alturas[-1]:
                        n_vaos = max(1, int(math.ceil(comprimento / espac_poste)))
                        for k in range(n_vaos + 1):
                            t = float(k) / n_vaos
                            px = p0[0] + (p1[0] - p0[0]) * t
                            py = p0[1] + (p1[1] - p0[1]) * t
                            pz = float(pat["z0"])
                            chave = (round(px, 6), round(py, 6), round(pz, 6))
                            if chave in postes_criados:
                                continue
                            postes_criados.add(chave)
                            segmentos.append({"tipo": "poste", "lado": origem["lado"],
                                              "peca_tipo": "patamar", "peca_indice": pat["indice"],
                                              "p0": (px, py, pz), "p1": (px, py, pz + alturas[-1]),
                                              "altura_cm": alturas[-1], "largura_cm": espessura,
                                              "espessura_cm": espessura})
    return segmentos


def resumo_protecoes(segmentos):
    """Contagens por tipo para previa/relatorio."""
    resumo = {"guia": 0, "corrimao": 0, "poste": 0}
    for seg in segmentos or []:
        if seg.get("tipo") in resumo:
            resumo[seg["tipo"]] += 1
    return resumo

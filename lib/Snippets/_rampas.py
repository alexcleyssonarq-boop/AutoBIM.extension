# -*- coding: utf-8 -*-
"""Calculadora e geometria de Rampas (ABNT NBR 9050:2020 — Tabelas 5 e 6).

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
    """Retorna os limites da NBR 9050:2020 (Tabela 5: obra nova; Tabela 6: reforma).

    Retorna dict: {ok, faixa, h_max_seg_cm, max_segmentos, tabela, motivo}.
    """
    inc = float(inclinacao_pct)
    if inc <= 0.0:
        return {
            "ok": False,
            "faixa": u"inválida",
            "h_max_seg_cm": None,
            "max_segmentos": None,
            "tabela": u"Tabela 5" if regra == REGRA_OBRA_NOVA else u"Tabela 6",
            "motivo": u"A inclinação deve ser maior que 0%.",
        }

    # Tolerância numérica de 1e-4 para valores como 8.33
    if inc <= 5.0 + 1e-4:
        return {
            "ok": True,
            "faixa": u"até 5,00%",
            "h_max_seg_cm": 150.0,
            "max_segmentos": None,
            "tabela": u"Tabela 5",
            "motivo": u"",
        }
    if inc <= 6.25 + 1e-4:
        return {
            "ok": True,
            "faixa": u"5,00% < i <= 6,25%",
            "h_max_seg_cm": 100.0,
            "max_segmentos": None,
            "tabela": u"Tabela 5",
            "motivo": u"",
        }
    if inc <= 8.33 + 1e-4:
        return {
            "ok": True,
            "faixa": u"6,25% < i <= 8,33%",
            "h_max_seg_cm": 80.0,
            "max_segmentos": 15,
            "tabela": u"Tabela 5",
            "motivo": u"",
        }

    if regra == REGRA_REFORMA:
        if inc <= 10.0 + 1e-4:
            return {
                "ok": True,
                "faixa": u"8,33% < i <= 10,00%",
                "h_max_seg_cm": 20.0,
                "max_segmentos": 4,
                "tabela": u"Tabela 6",
                "motivo": u"",
            }
        if inc <= 12.5 + 1e-4:
            return {
                "ok": True,
                "faixa": u"10,00% < i <= 12,50%",
                "h_max_seg_cm": 7.5,
                "max_segmentos": 1,
                "tabela": u"Tabela 6",
                "motivo": u"",
            }
        return {
            "ok": False,
            "faixa": u"acima de 12,50%",
            "h_max_seg_cm": None,
            "max_segmentos": None,
            "tabela": u"Tabela 6",
            "motivo": u"Inclinação acima do limite máximo de 12,50% para reforma (NBR 9050:2020, Tabela 6).",
        }

    return {
        "ok": False,
        "faixa": u"acima de 8,33%",
        "h_max_seg_cm": None,
        "max_segmentos": None,
        "tabela": u"Tabela 5",
        "motivo": u"Inclinação acima do limite máximo de 8,33% para obra nova (NBR 9050:2020, Tabela 5).",
    }


def sugerir_inclinacao_nbr9050(desnivel_cm, regra=REGRA_OBRA_NOVA):
    """Sugere inclinação conforme NBR 9050:2020 evitando exceder o nº de segmentos."""
    h = _num_float(desnivel_cm, u"desnível", minimo=1.0, maximo=20000.0)
    if regra == REGRA_REFORMA:
        if h <= 7.5:
            return 12.5
        if h <= 80.0:
            return 8.33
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
        "pts": [p0, p1, p2, p3],
    }


def _gerar_pecas(num_seg, comp_seg, h_seg, largura, patamar, tracado, giro, vao_u):
    pecas = []
    x = 0.0
    y = 0.0
    dx, dy = 1.0, 0.0
    z = 0.0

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
                nx, ny = _rot_dir(dx, dy, giro)
                desl_lat = largura + vao_u
                larg_pat_u = 2.0 * largura + vao_u
                # Centro do patamar de retorno deslocado para o lado do giro
                px_ini = x
                py_ini = y
                c_pat_x = px_ini + nx * (desl_lat * 0.5)
                c_pat_y = py_ini + ny * (desl_lat * 0.5)
                pecas.append(
                    _retangulo_ao_longo(c_pat_x, c_pat_y, dx, dy, pat_curva, larg_pat_u, z, z, "patamar", i + 1)
                )
                # Saída do patamar volta no sentido oposto
                x = px_ini + nx * desl_lat
                y = py_ini + ny * desl_lat
                dx, dy = -dx, -dy
                # Próximas curvas em U mantêm o retorno no mesmo lado
                if i % 2 == 1:
                    giro_next = giro
                else:
                    giro_next = GIRO_DIR if giro == GIRO_ESQ else GIRO_ESQ
                giro = giro_next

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
        if lim["max_segmentos"] is not None and num_seg > lim["max_segmentos"]:
            avisos.append(
                u"Exige {0} segmentos (máximo de {1} para faixa {2} na {3}). "
                u"Reduza a inclinação para <= 6,25%.".format(
                    num_seg, lim["max_segmentos"], lim["faixa"], lim["tabela"]
                )
            )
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
        "num_patamares": max(0, num_seg - 1),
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

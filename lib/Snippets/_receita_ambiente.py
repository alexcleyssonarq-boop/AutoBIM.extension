# -*- coding: utf-8 -*-
"""Contrato compartilhado de Receita de Ambiente, geometria 2D e planejador.

Módulo puro (compatível com IronPython 2.7 e CPython 3, sem dependência de WPF
ou Revit API). Reutilizado por Clonar Acabamentos, Presets Locais e Extrator
de Memorial Descritivo.
"""

import json
import math

try:
    unicode
except NameError:
    unicode = str

SCHEMA_VERSION = 1

CATEGORIAS = ("piso", "forro", "revestimento", "rodape")
ROTULOS_CATEGORIA = {
    "piso": u"Piso",
    "forro": u"Forro",
    "revestimento": u"Revestimento",
    "rodape": u"Rodapé",
}

MODO_PORTAS_SEM = "sem"
MODO_PORTAS_SOLEIRA = "soleira"
MODO_PORTAS_CONTINUO = "continuo"
MODOS_PORTAS = (MODO_PORTAS_SEM, MODO_PORTAS_SOLEIRA, MODO_PORTAS_CONTINUO)

ROTULOS_MODO_PORTAS = {
    MODO_PORTAS_SEM: u"Sem tratamento",
    MODO_PORTAS_SOLEIRA: u"Soleira separada",
    MODO_PORTAS_CONTINUO: u"Contínuo",
}

POLITICA_PRESERVAR = "preservar"
POLITICA_SUBSTITUIR = "substituir"

ACAO_CRIAR = "criar"
ACAO_SUBSTITUIR = "substituir"
ACAO_IGNORAR = "ignorar"
ACAO_BLOQUEADO = "bloqueado"


def _to_unicode(val, default=u""):
    if val is None:
        return default
    try:
        return unicode(val)
    except Exception:
        try:
            return str(val).decode("utf-8", "replace")
        except Exception:
            return default


def _to_float(val, default=0.0):
    try:
        if isinstance(val, bool):
            return float(default)
        if isinstance(val, (int, float)):
            return float(val)
        s = _to_unicode(val).strip().replace(u",", u".")
        if not s:
            return float(default)
        return float(s)
    except Exception:
        return float(default)


def _to_bool(val, default=False):
    if val is None:
        return bool(default)
    return bool(val)


def _fmt_num_br(val, casas=2):
    fmt = u"{0:." + unicode(int(casas)) + u"f}"
    return fmt.format(_to_float(val, 0.0)).replace(u".", u",")


def criar_receita_vazia(nome=u"", origem=u"room", room_origem=u""):
    """Cria o dicionário canônico de receita de ambiente sem ElementIds."""
    return {
        "schema_version": SCHEMA_VERSION,
        "meta": {
            "nome": _to_unicode(nome),
            "origem": _to_unicode(origem, u"room"),
            "room_origem": _to_unicode(room_origem),
            "fonte_trecho": u"",
        },
        "piso": {
            "ativo": False,
            "tipo_nome": u"",
            "offset_cm": 0.0,
            "modo_portas": MODO_PORTAS_SEM,
            "contorno": u"finish",
            "soleira_tipo_nome": u"",
        },
        "forro": {
            "ativo": False,
            "tipo_nome": u"",
            "altura_m": 2.60,
            "tabica_cm": 0.0,
        },
        "revestimento": {
            "ativo": False,
            "tipo_nome": u"",
            "altura_m": 2.60,
            "offset_base_m": 0.0,
            "unir_hospedeira": True,
            "desativar_room_bounding": True,
            "origem_parcial": False,
            "cobertura_origem": 1.0,
        },
        "rodape": {
            "ativo": False,
            "modo": u"familia",
            "familia_nome": u"",
            "tipo_nome": u"",
            "altura_cm": 10.0,
            "espessura_cm": 1.5,
            "offset_piso_cm": 0.0,
            "material_nome": u"",
            "cortar_parede": False,
            "unir_hospedeira": True,
            "desativar_room_bounding": True,
        },
        "diagnostico": [],
    }


def normalizar_receita(dados):
    """Garante todas as chaves padrão e tipos seguros em uma receita."""
    if not isinstance(dados, dict):
        dados = {}

    meta_in = dados.get("meta") if isinstance(dados.get("meta"), dict) else {}
    rec = criar_receita_vazia(
        nome=meta_in.get("nome", u""),
        origem=meta_in.get("origem", u"room"),
        room_origem=meta_in.get("room_origem", u""),
    )
    rec["schema_version"] = int(_to_float(dados.get("schema_version", SCHEMA_VERSION), SCHEMA_VERSION))
    rec["meta"]["fonte_trecho"] = _to_unicode(meta_in.get("fonte_trecho", u""))

    piso_in = dados.get("piso") if isinstance(dados.get("piso"), dict) else {}
    modo_portas = _to_unicode(piso_in.get("modo_portas", MODO_PORTAS_SEM)).strip().lower()
    if modo_portas not in MODOS_PORTAS:
        modo_portas = MODO_PORTAS_SEM
    contorno = _to_unicode(piso_in.get("contorno", u"finish")).strip().lower()
    if contorno not in (u"finish", u"center"):
        contorno = u"finish"
    rec["piso"] = {
        "ativo": _to_bool(piso_in.get("ativo", False)),
        "tipo_nome": _to_unicode(piso_in.get("tipo_nome", u"")).strip(),
        "offset_cm": _to_float(piso_in.get("offset_cm", 0.0), 0.0),
        "modo_portas": str(modo_portas),
        "contorno": str(contorno),
        "soleira_tipo_nome": _to_unicode(piso_in.get("soleira_tipo_nome", u"")).strip(),
    }

    forro_in = dados.get("forro") if isinstance(dados.get("forro"), dict) else {}
    rec["forro"] = {
        "ativo": _to_bool(forro_in.get("ativo", False)),
        "tipo_nome": _to_unicode(forro_in.get("tipo_nome", u"")).strip(),
        "altura_m": max(0.10, _to_float(forro_in.get("altura_m", 2.60), 2.60)),
        "tabica_cm": max(0.0, _to_float(forro_in.get("tabica_cm", 0.0), 0.0)),
    }

    rev_in = dados.get("revestimento") if isinstance(dados.get("revestimento"), dict) else {}
    rec["revestimento"] = {
        "ativo": _to_bool(rev_in.get("ativo", False)),
        "tipo_nome": _to_unicode(rev_in.get("tipo_nome", u"")).strip(),
        "altura_m": max(0.05, _to_float(rev_in.get("altura_m", 2.60), 2.60)),
        "offset_base_m": _to_float(rev_in.get("offset_base_m", 0.0), 0.0),
        "unir_hospedeira": _to_bool(rev_in.get("unir_hospedeira", True), True),
        "desativar_room_bounding": _to_bool(rev_in.get("desativar_room_bounding", True), True),
        "origem_parcial": _to_bool(rev_in.get("origem_parcial", False), False),
        "cobertura_origem": max(0.0, min(1.0, _to_float(rev_in.get("cobertura_origem", 1.0), 1.0))),
    }

    rod_in = dados.get("rodape") if isinstance(dados.get("rodape"), dict) else {}
    modo_rod = _to_unicode(rod_in.get("modo", u"familia")).strip().lower()
    if modo_rod not in (u"familia", u"parede"):
        modo_rod = u"familia"
    rec["rodape"] = {
        "ativo": _to_bool(rod_in.get("ativo", False)),
        "modo": str(modo_rod),
        "familia_nome": _to_unicode(rod_in.get("familia_nome", u"")).strip(),
        "tipo_nome": _to_unicode(rod_in.get("tipo_nome", u"")).strip(),
        "altura_cm": max(0.5, _to_float(rod_in.get("altura_cm", 10.0), 10.0)),
        "espessura_cm": max(0.2, _to_float(rod_in.get("espessura_cm", 1.5), 1.5)),
        "offset_piso_cm": _to_float(rod_in.get("offset_piso_cm", 0.0), 0.0),
        "material_nome": _to_unicode(rod_in.get("material_nome", u"")).strip(),
        "cortar_parede": _to_bool(rod_in.get("cortar_parede", False), False),
        "unir_hospedeira": _to_bool(rod_in.get("unir_hospedeira", True), True),
        "desativar_room_bounding": _to_bool(rod_in.get("desativar_room_bounding", True), True),
    }

    diag_in = dados.get("diagnostico")
    if isinstance(diag_in, list):
        rec["diagnostico"] = [_to_unicode(item) for item in diag_in if _to_unicode(item).strip()]
    else:
        rec["diagnostico"] = []

    return rec


def serializar_receita_json(receita):
    """Serializa a receita normalizada para JSON UTF-8 sem ElementIds."""
    norm = normalizar_receita(receita)
    return json.dumps(norm, ensure_ascii=False, indent=2, sort_keys=False)


def desserializar_receita_json(texto):
    """Desserializa uma string JSON em uma receita canônica."""
    if not texto:
        return criar_receita_vazia()
    dados = json.loads(texto)
    return normalizar_receita(dados)


def resumir_receita_categoria(receita, cat):
    """Retorna um texto curto PT-BR descrevendo a categoria da receita."""
    rec = normalizar_receita(receita)
    info = rec.get(cat, {})
    if not info.get("ativo"):
        return u"Não detectado na origem"

    if cat == "piso":
        tipo = info.get("tipo_nome") or u"(sem tipo)"
        off = _to_float(info.get("offset_cm", 0.0), 0.0)
        partes = [tipo]
        if abs(off) >= 0.05:
            partes.append(u"offset {0} cm".format(_fmt_num_br(off, 1)))
        modo = info.get("modo_portas", MODO_PORTAS_SEM)
        partes.append(u"portas: {0}".format(ROTULOS_MODO_PORTAS.get(modo, modo)))
        return u" · ".join(partes)

    if cat == "forro":
        tipo = info.get("tipo_nome") or u"(sem tipo)"
        alt = _fmt_num_br(info.get("altura_m", 2.60), 2)
        tab = _to_float(info.get("tabica_cm", 0.0), 0.0)
        partes = [tipo, u"h = {0} m".format(alt)]
        if tab >= 0.5:
            partes.append(u"tabica {0} cm".format(_fmt_num_br(tab, 1)))
        return u" · ".join(partes)

    if cat == "revestimento":
        tipo = info.get("tipo_nome") or u"(sem tipo)"
        alt = _fmt_num_br(info.get("altura_m", 2.60), 2)
        partes = [tipo, u"h = {0} m".format(alt)]
        off_b = _to_float(info.get("offset_base_m", 0.0), 0.0)
        if abs(off_b) >= 0.005:
            partes.append(u"base {0} m".format(_fmt_num_br(off_b, 2)))
        if info.get("origem_parcial"):
            pct = int(round(_to_float(info.get("cobertura_origem", 0.0), 0.0) * 100.0))
            partes.append(u"origem parcial ({0}%)".format(pct))
        return u" · ".join(partes)

    if cat == "rodape":
        tipo = info.get("tipo_nome") or u"(sem tipo)"
        modo = info.get("modo", u"familia")
        h_cm = _fmt_num_br(info.get("altura_cm", 10.0), 1)
        if modo == u"parede":
            return u"{0} (parede) · h = {1} cm".format(tipo, h_cm)
        fam = info.get("familia_nome") or u""
        rot = u"{0} :: {1}".format(fam, tipo) if fam else tipo
        return u"{0} (família) · h = {1} cm".format(rot, h_cm)

    return u""


# =============================================================================
# GEOMETRIA 2D PURA E CLASSIFICAÇÃO
# =============================================================================

def _pt_xy(p):
    if isinstance(p, (tuple, list)):
        return (float(p[0]), float(p[1]))
    return (float(p.X), float(p.Y))


def ponto_no_poligono_2d(px, py, pts):
    """Teste ray-casting 2D se (px, py) está dentro do polígono pts."""
    if not pts or len(pts) < 3:
        return False
    n = len(pts)
    dentro = False
    j = n - 1
    for i in range(n):
        xi, yi = _pt_xy(pts[i])
        xj, yj = _pt_xy(pts[j])
        if (yi > py) != (yj > py):
            denom = yj - yi
            if abs(denom) > 1e-12:
                x_int = (xj - xi) * (py - yi) / denom + xi
                if px < x_int:
                    dentro = not dentro
        j = i
    return dentro


def _area_assinada_2d(pts):
    if not pts or len(pts) < 3:
        return 0.0
    n = len(pts)
    total = 0.0
    for i in range(n):
        xi, yi = _pt_xy(pts[i])
        xj, yj = _pt_xy(pts[(i + 1) % n])
        total += xi * yj - xj * yi
    return total * 0.5


def _ponto_valido_com_ilhas(px, py, pts, ilhas):
    if not ponto_no_poligono_2d(px, py, pts):
        return False
    if ilhas:
        for ilha in ilhas:
            if ilha and len(ilha) >= 3 and ponto_no_poligono_2d(px, py, ilha):
                return False
    return True


def _dedup_pontos(pontos, tol=0.05):
    unicos = []
    tol2 = tol * tol
    for px, py in pontos:
        ok = True
        for ux, uy in unicos:
            dx = px - ux
            dy = py - uy
            if (dx * dx + dy * dy) <= tol2:
                ok = False
                break
        if ok:
            unicos.append((px, py))
    return unicos


def gerar_pontos_amostra_poligono(pts, ilhas=None, max_pontos=9):
    """Gera pontos garantidamente internos ao polígono (suporta L, U e ilhas)."""
    if not pts or len(pts) < 3:
        return []

    coords = [_pt_xy(p) for p in pts]
    xs = [c[0] for c in coords]
    ys = [c[1] for c in coords]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    larg = max_x - min_x
    alt = max_y - min_y
    if larg < 1e-6 or alt < 1e-6:
        return []

    sinal_ccw = 1.0 if _area_assinada_2d(coords) >= 0.0 else -1.0
    candidatos = []

    # 1) Centroide por shoelace
    area2 = 0.0
    cx = 0.0
    cy = 0.0
    n = len(coords)
    for i in range(n):
        xi, yi = coords[i]
        xj, yj = coords[(i + 1) % n]
        cruz = xi * yj - xj * yi
        area2 += cruz
        cx += (xi + xj) * cruz
        cy += (yi + yj) * cruz
    if abs(area2) > 1e-9:
        pc = (cx / (3.0 * area2), cy / (3.0 * area2))
        if _ponto_valido_com_ilhas(pc[0], pc[1], coords, ilhas):
            candidatos.append(pc)

    # 2) Pontos deslocados para dentro a partir dos pontos médios das arestas
    passo_base = min(larg, alt) * 0.12
    for i in range(n):
        ax, ay = coords[i]
        bx, by = coords[(i + 1) % n]
        dx = bx - ax
        dy = by - ay
        comp = math.sqrt(dx * dx + dy * dy)
        if comp < 1e-6:
            continue
        nx = (-dy / comp) * sinal_ccw
        ny = (dx / comp) * sinal_ccw
        mx = 0.5 * (ax + bx)
        my = 0.5 * (ay + by)
        for fator in (1.0, 0.4, 2.0):
            dist = max(0.05, passo_base * fator)
            px = mx + nx * dist
            py = my + ny * dist
            if _ponto_valido_com_ilhas(px, py, coords, ilhas):
                candidatos.append((px, py))
                break

    # 3) Grade interna 5x5 para garantir boa cobertura em L/U e fallback com ilhas
    grade_n = 5
    for gx in range(1, grade_n + 1):
        for gy in range(1, grade_n + 1):
            px = min_x + larg * (float(gx) / float(grade_n + 1))
            py = min_y + alt * (float(gy) / float(grade_n + 1))
            if _ponto_valido_com_ilhas(px, py, coords, ilhas):
                candidatos.append((px, py))

    unicos = _dedup_pontos(candidatos, tol=max(0.05, min(larg, alt) * 0.05))
    if len(unicos) > max_pontos:
        return unicos[:max_pontos]
    return unicos


def eh_elemento_compartilhado(elem_area, room_area, fator_max=1.35):
    """True quando a área do elemento excede muito a área do ambiente."""
    ea = _to_float(elem_area, 0.0)
    ra = _to_float(room_area, 0.0)
    if ra <= 1e-6:
        return False
    return ea > (ra * float(fator_max))


def pontuar_candidato_piso(cand, room_area, base_z):
    """Desempata laje estrutural × piso acabado.

    cand: dict com chaves is_structural, hit_ratio, elem_area, top_z.
    Retorna (score_float, compartilhado_bool).
    """
    is_struct = bool(cand.get("is_structural", False))
    hit_ratio = max(0.0, min(1.0, _to_float(cand.get("hit_ratio", 0.0), 0.0)))
    elem_area = max(0.0, _to_float(cand.get("elem_area", 0.0), 0.0))
    top_z = _to_float(cand.get("top_z", base_z), base_z)
    ra = max(1e-6, _to_float(room_area, 1.0))

    compartilhado = eh_elemento_compartilhado(elem_area, ra)
    ratio_area = elem_area / ra if elem_area > 0.0 else 1.0
    if ratio_area < 1.0:
        penal_area = (1.0 - ratio_area) * 40.0
    else:
        penal_area = min(120.0, (ratio_area - 1.0) * 35.0)

    dist_z = abs(top_z - _to_float(base_z, 0.0))
    penal_z = min(80.0, dist_z * 25.0)

    score = 0.0
    if not is_struct:
        score += 1000.0
    score += hit_ratio * 300.0
    score -= penal_area
    score -= penal_z
    if compartilhado:
        score -= 100.0

    return (score, compartilhado)


def classificar_parede_acabamento(altura_m, limite_rodape_m=0.30):
    """Classifica uma parede fina como 'rodape' (<= 0,30 m) ou 'revestimento'."""
    if _to_float(altura_m, 0.0) <= float(limite_rodape_m) + 1e-6:
        return "rodape"
    return "revestimento"


def avaliar_segmento_parede_adjacente(
    seg_p0,
    seg_p1,
    inward_xy,
    wall_p0,
    wall_p1,
    wall_width,
    tol_dist_ft=0.18,
    min_overlap_ft=0.65,
    min_overlap_frac=0.30,
):
    """Verifica se um segmento de parede é paralelo, interno e adjacente à aresta.

    Retorna None se não corresponder, ou dict com:
      {"overlap_ft": float, "overlap_frac": float, "perp_dist_ft": float}
    """
    sx0, sy0 = _pt_xy(seg_p0)
    sx1, sy1 = _pt_xy(seg_p1)
    wx0, wy0 = _pt_xy(wall_p0)
    wx1, wy1 = _pt_xy(wall_p1)
    ix, iy = _pt_xy(inward_xy)

    sdx = sx1 - sx0
    sdy = sy1 - sy0
    seg_len = math.sqrt(sdx * sdx + sdy * sdy)
    if seg_len < 1e-6:
        return None
    stx = sdx / seg_len
    sty = sdy / seg_len

    wdx = wx1 - wx0
    wdy = wy1 - wy0
    wall_len = math.sqrt(wdx * wdx + wdy * wdy)
    if wall_len < 1e-6:
        return None
    wtx = wdx / wall_len
    wty = wdy / wall_len

    dot = abs(stx * wtx + sty * wty)
    if dot < 0.98:
        return None

    ilen = math.sqrt(ix * ix + iy * iy)
    if ilen < 1e-6:
        return None
    inx = ix / ilen
    iny = iy / ilen

    # Distância perpendicular do ponto médio do segmento de parede até a aresta do Room
    wmx = 0.5 * (wx0 + wx1)
    wmy = 0.5 * (wy0 + wy1)
    perp = (wmx - sx0) * inx + (wmy - sy0) * iny
    max_perp = max(0.0, _to_float(wall_width, 0.0)) * 0.5 + float(tol_dist_ft)
    if perp < -0.05 or perp > max_perp:
        return None

    # Sobreposição longitudinal projetada no eixo da aresta
    t0 = (wx0 - sx0) * stx + (wy0 - sy0) * sty
    t1 = (wx1 - sx0) * stx + (wy1 - sy0) * sty
    tmin = min(t0, t1)
    tmax = max(t0, t1)
    ov_ini = max(0.0, tmin)
    ov_fim = min(seg_len, tmax)
    overlap_ft = ov_fim - ov_ini
    if overlap_ft <= 0.0:
        return None

    overlap_frac = overlap_ft / seg_len
    lim_min = min(float(min_overlap_ft), seg_len * float(min_overlap_frac))
    if overlap_ft < max(0.10, lim_min):
        return None

    return {
        "overlap_ft": overlap_ft,
        "overlap_frac": overlap_frac,
        "perp_dist_ft": perp,
    }


# =============================================================================
# PLANEJADOR PURO (PRÉVIA ANTES DE QUALQUER TRANSAÇÃO NO REVIT)
# =============================================================================

def _tipo_disponivel(cat, rec_cat, tipos_disponiveis):
    if tipos_disponiveis is None:
        return True
    if cat not in tipos_disponiveis:
        return True
    disponiveis = tipos_disponiveis.get(cat)
    if disponiveis is None:
        return True

    tipo_nome = _to_unicode(rec_cat.get("tipo_nome", u"")).strip()
    if cat == "rodape" and rec_cat.get("modo") == "familia":
        fam_nome = _to_unicode(rec_cat.get("familia_nome", u"")).strip()
        if fam_nome and tipo_nome:
            chave_comp = u"{0} :: {1}".format(fam_nome, tipo_nome)
            return chave_comp in disponiveis
        return tipo_nome in disponiveis

    return tipo_nome in disponiveis


def planejar_aplicacao_receita(
    receita,
    categorias_ativas,
    destinos_inspecionados,
    politica=POLITICA_PRESERVAR,
    tipos_disponiveis=None,
):
    """Calcula a matriz de ações (destino × categoria) sem tocar no Revit.

    destinos_inspecionados: lista de dicts com:
      {
        "room_id": int/str,
        "nome": unicode,
        "area_m2": float,
        "valido": bool,
        "existentes": {
          "piso": {"existe": bool, "element_ids": [...], "compartilhado": bool, "tipo_nome": u""},
          ...
        }
      }
    """
    rec = normalizar_receita(receita)
    pol = POLITICA_SUBSTITUIR if politica == POLITICA_SUBSTITUIR else POLITICA_PRESERVAR
    cats_sel = set(categorias_ativas or [])

    itens = []
    resumo = {
        ACAO_CRIAR: 0,
        ACAO_SUBSTITUIR: 0,
        ACAO_IGNORAR: 0,
        ACAO_BLOQUEADO: 0,
    }
    avisos = []

    if rec.get("revestimento", {}).get("ativo") and "revestimento" in cats_sel:
        if rec["revestimento"].get("origem_parcial"):
            pct = int(round(_to_float(rec["revestimento"].get("cobertura_origem", 0.0), 0.0) * 100.0))
            avisos.append(
                u"Revestimento parcial na origem ({0}% do perímetro) — será aplicado em todo o perímetro do destino.".format(pct)
            )

    for d_msg in rec.get("diagnostico", []):
        avisos.append(d_msg)

    for dest in (destinos_inspecionados or []):
        room_id = dest.get("room_id")
        nome = _to_unicode(dest.get("nome", u"Sem nome"))
        area_m2 = _to_float(dest.get("area_m2", 0.0), 0.0)
        valido = _to_bool(dest.get("valido", area_m2 > 0.0), area_m2 > 0.0) and (area_m2 > 0.0)
        existentes = dest.get("existentes") if isinstance(dest.get("existentes"), dict) else {}

        acoes = {}
        for cat in CATEGORIAS:
            rec_cat = rec.get(cat, {})
            if cat not in cats_sel:
                acoes[cat] = {
                    "acao": ACAO_IGNORAR,
                    "motivo": u"Categoria desmarcada",
                    "tipo_nome": u"",
                    "existentes_ids": [],
                    "compartilhado": False,
                }
                resumo[ACAO_IGNORAR] += 1
                continue

            if not rec_cat.get("ativo"):
                acoes[cat] = {
                    "acao": ACAO_IGNORAR,
                    "motivo": u"Ausente na receita de origem",
                    "tipo_nome": u"",
                    "existentes_ids": [],
                    "compartilhado": False,
                }
                resumo[ACAO_IGNORAR] += 1
                continue

            tipo_nome = _to_unicode(rec_cat.get("tipo_nome", u""))
            if not valido:
                acoes[cat] = {
                    "acao": ACAO_BLOQUEADO,
                    "motivo": u"Ambiente sem área válida",
                    "tipo_nome": tipo_nome,
                    "existentes_ids": [],
                    "compartilhado": False,
                }
                resumo[ACAO_BLOQUEADO] += 1
                continue

            if not _tipo_disponivel(cat, rec_cat, tipos_disponiveis):
                acoes[cat] = {
                    "acao": ACAO_BLOQUEADO,
                    "motivo": u"Tipo não encontrado no projeto: {0}".format(tipo_nome or u"(vazio)"),
                    "tipo_nome": tipo_nome,
                    "existentes_ids": [],
                    "compartilhado": False,
                }
                resumo[ACAO_BLOQUEADO] += 1
                continue

            ex = existentes.get(cat) if isinstance(existentes.get(cat), dict) else {}
            existe = _to_bool(ex.get("existe", False))
            ex_ids = list(ex.get("element_ids") or [])
            compartilhado = _to_bool(ex.get("compartilhado", False))

            if not existe:
                acoes[cat] = {
                    "acao": ACAO_CRIAR,
                    "motivo": u"Será criado",
                    "tipo_nome": tipo_nome,
                    "existentes_ids": [],
                    "compartilhado": False,
                }
                resumo[ACAO_CRIAR] += 1
            elif pol == POLITICA_PRESERVAR:
                acoes[cat] = {
                    "acao": ACAO_IGNORAR,
                    "motivo": u"Já existe (preservado)",
                    "tipo_nome": _to_unicode(ex.get("tipo_nome", tipo_nome)),
                    "existentes_ids": ex_ids,
                    "compartilhado": compartilhado,
                }
                resumo[ACAO_IGNORAR] += 1
            elif compartilhado:
                acoes[cat] = {
                    "acao": ACAO_BLOQUEADO,
                    "motivo": u"Elemento compartilhado — substituição bloqueada",
                    "tipo_nome": _to_unicode(ex.get("tipo_nome", tipo_nome)),
                    "existentes_ids": ex_ids,
                    "compartilhado": True,
                }
                resumo[ACAO_BLOQUEADO] += 1
            else:
                acoes[cat] = {
                    "acao": ACAO_SUBSTITUIR,
                    "motivo": u"Substituirá o existente",
                    "tipo_nome": tipo_nome,
                    "existentes_ids": ex_ids,
                    "compartilhado": False,
                }
                resumo[ACAO_SUBSTITUIR] += 1

        itens.append({
            "room_id": room_id,
            "nome": nome,
            "area_m2": area_m2,
            "valido": valido,
            "acoes": acoes,
        })

    return {
        "itens": itens,
        "resumo": resumo,
        "avisos": avisos,
    }

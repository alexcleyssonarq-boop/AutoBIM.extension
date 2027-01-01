# -*- coding: utf-8 -*-
"""Motor 3D reutilizavel sobre Viewport3D nativo do WPF (.NET Framework / IronPython).

Fornece funcoes puras de geracao e transformacao de malhas triangulares (testaveis
em CPython sem Revit) e a classe ControladorViewport3D para orbit, zoom e pan.
"""

import math

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
    clr.AddReference("WindowsBase")
except Exception:
    pass

try:
    from System import Byte
    from System.Windows.Media import (
        BitmapScalingMode,
        Color as WpfColor,
        Colors as WpfColors,
        EdgeMode,
        ImageBrush,
        RenderOptions,
        SolidColorBrush,
    )
    from System.Windows.Media.Imaging import BitmapImage
    from System.Windows.Media.Media3D import (
        AmbientLight,
        DirectionalLight,
        DiffuseMaterial,
        EmissiveMaterial,
        GeometryModel3D,
        MaterialGroup,
        MeshGeometry3D,
        Model3DGroup,
        ModelVisual3D,
        OrthographicCamera,
        PerspectiveCamera,
        Point3D,
        SpecularMaterial,
        Vector3D,
    )
    from System.Windows import Point as WpfPoint
    from System.Windows.Input import (
        Keyboard as WpfKeyboard,
        ModifierKeys as WpfModifierKeys,
        MouseButton as WpfMouseButton,
    )
    HAS_WPF_3D = True
except Exception:
    Byte = None
    BitmapScalingMode = None
    WpfColor = None
    WpfColors = None
    EdgeMode = None
    ImageBrush = None
    RenderOptions = None
    SolidColorBrush = None
    BitmapImage = None
    AmbientLight = None
    DirectionalLight = None
    DiffuseMaterial = None
    EmissiveMaterial = None
    GeometryModel3D = None
    MaterialGroup = None
    MeshGeometry3D = None
    Model3DGroup = None
    ModelVisual3D = None
    OrthographicCamera = None
    PerspectiveCamera = None
    Point3D = None
    SpecularMaterial = None
    Vector3D = None
    WpfPoint = None
    WpfKeyboard = None
    WpfModifierKeys = None
    WpfMouseButton = None
    HAS_WPF_3D = False


# ==============================================================================
# FUNCOES PURAS DE CAMERA E MALHA (TESTAVEIS EM CPYTHON)
# ==============================================================================

def _normalizar_vec3(vx, vy, vz):
    norm = math.sqrt(vx * vx + vy * vy + vz * vz)
    if norm <= 1e-12:
        return (0.0, 0.0, 1.0)
    return (vx / norm, vy / norm, vz / norm)


def _produto_vetorial(ax, ay, az, bx, by, bz):
    return (
        ay * bz - az * by,
        az * bx - ax * bz,
        ax * by - ay * bx,
    )


def calcular_camera_esferica(centro, distancia, yaw_deg, pitch_deg):
    """Calcula (pos_xyz, look_dir_xyz, up_xyz) em coordenadas esfericas Z-up.

    pitch_deg e limitado a [-85, 85] e distancia minima e 0.5.
    """
    cx, cy, cz = float(centro[0]), float(centro[1]), float(centro[2])
    dist = max(0.5, float(distancia))
    pitch = max(-85.0, min(85.0, float(pitch_deg)))
    yaw_rad = math.radians(float(yaw_deg))
    pitch_rad = math.radians(pitch)

    cp = math.cos(pitch_rad)
    sp = math.sin(pitch_rad)
    cyw = math.cos(yaw_rad)
    syw = math.sin(yaw_rad)

    # Vetor do centro para a camera
    dx = dist * cp * cyw
    dy = dist * cp * syw
    dz = dist * sp

    px, py, pz = cx + dx, cy + dy, cz + dz
    lx, ly, lz = _normalizar_vec3(cx - px, cy - py, cz - pz)

    # Vetor right = look x (0, 0, 1), up = right x look
    rx, ry, rz = _produto_vetorial(lx, ly, lz, 0.0, 0.0, 1.0)
    rx, ry, rz = _normalizar_vec3(rx, ry, rz)
    ux, uy, uz = _produto_vetorial(rx, ry, rz, lx, ly, lz)
    ux, uy, uz = _normalizar_vec3(ux, uy, uz)

    return ((px, py, pz), (lx, ly, lz), (ux, uy, uz))


def enquadramento_bloco(caixa, aspecto, modo, yaw, pitch):
    u"""Ajusta os oito cantos ao campo horizontal de 42 graus com 10% de folga."""
    x0, x1, y0, y1, z0, z1 = caixa
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    largura = 1.1 * max(dx, aspecto * (dz if modo == "frente" else dy))
    _, olhar, cima = calcular_camera_esferica((0, 0, 0), 1, yaw, pitch)
    direita = _produto_vetorial(*(olhar + cima))
    escala = 1.1 / math.tan(math.radians(21.0))
    distancia = 0.5
    for x in (-dx * 0.5, dx * 0.5):
        for y in (-dy * 0.5, dy * 0.5):
            for z in (-dz * 0.5, dz * 0.5):
                u = x * direita[0] + y * direita[1] + z * direita[2]
                v = x * cima[0] + y * cima[1] + z * cima[2]
                prof = x * olhar[0] + y * olhar[1] + z * olhar[2]
                distancia = max(distancia, escala * max(abs(u), aspecto * abs(v)) - prof)
    return distancia, max(0.12, largura)


def malha_caixa_3d(x0, x1, y0, y1, z0, z1):
    """Retorna (posicoes, indices) de um paralelepipedo com 24 vertices (faces separadas)."""
    xa, xb = (float(x0), float(x1)) if x0 <= x1 else (float(x1), float(x0))
    ya, yb = (float(y0), float(y1)) if y0 <= y1 else (float(y1), float(y0))
    za, zb = (float(z0), float(z1)) if z0 <= z1 else (float(z1), float(z0))

    posicoes = [
        # Inferior (Z = za, normal -Z)
        (xa, ya, za), (xa, yb, za), (xb, yb, za), (xb, ya, za),
        # Superior (Z = zb, normal +Z)
        (xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb),
        # Frente (Y = ya, normal -Y)
        (xa, ya, za), (xb, ya, za), (xb, ya, zb), (xa, ya, zb),
        # Tras (Y = yb, normal +Y)
        (xb, yb, za), (xa, yb, za), (xa, yb, zb), (xb, yb, zb),
        # Esquerda (X = xa, normal -X)
        (xa, yb, za), (xa, ya, za), (xa, ya, zb), (xa, yb, zb),
        # Direita (X = xb, normal +X)
        (xb, ya, za), (xb, yb, za), (xb, yb, zb), (xb, ya, zb),
    ]
    indices = []
    for f in range(6):
        b = f * 4
        indices.extend([b, b + 1, b + 2, b, b + 2, b + 3])
    return (posicoes, indices)


def malha_caixa_com_furo_xz_3d(x0, x1, y0, y1, z0, z1, fx0, fx1, fz0, fz1):
    """Retorna (posicoes, indices) de uma placa em XZ com furo retangular interno sem linhas de emenda.

    As faces frontal (normal -Y) e traseira (normal +Y) sao formadas por 8 triangulos coplanares
    cada uma, garantindo que arestas internas tenham dot(n0, n1) == 1.0 e nao gerem vincos.
    """
    xa, xb = (float(x0), float(x1)) if x0 <= x1 else (float(x1), float(x0))
    ya, yb = (float(y0), float(y1)) if y0 <= y1 else (float(y1), float(y0))
    za, zb = (float(z0), float(z1)) if z0 <= z1 else (float(z1), float(z0))
    fxa, fxb = (float(fx0), float(fx1)) if fx0 <= fx1 else (float(fx1), float(fx0))
    fza, fzb = (float(fz0), float(fz1)) if fz0 <= fz1 else (float(fz1), float(fz0))

    if not (fxa > xa + 1e-4 and fxb < xb - 1e-4 and fza > za + 1e-4 and fzb < zb - 1e-4):
        return malha_caixa_3d(xa, xb, ya, yb, za, zb)

    posicoes = []
    indices = []

    # Face frontal (Y = ya, normal -Y): 0..3 externos CCW em XZ, 4..7 internos do furo
    base_f = len(posicoes)
    posicoes.extend([
        (xa, ya, za), (xb, ya, za), (xb, ya, zb), (xa, ya, zb),
        (fxa, ya, fza), (fxb, ya, fza), (fxb, ya, fzb), (fxa, ya, fzb),
    ])
    for a, b, c in (
        (0, 1, 5), (0, 5, 4),
        (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6),
        (3, 0, 4), (3, 4, 7),
    ):
        indices.extend([base_f + a, base_f + b, base_f + c])

    # Face traseira (Y = yb, normal +Y): mesma topologia com orientacao invertida
    base_t = len(posicoes)
    posicoes.extend([
        (xa, yb, za), (xb, yb, za), (xb, yb, zb), (xa, yb, zb),
        (fxa, yb, fza), (fxb, yb, fza), (fxb, yb, fzb), (fxa, yb, fzb),
    ])
    for a, b, c in (
        (0, 5, 1), (0, 4, 5),
        (1, 6, 2), (1, 5, 6),
        (2, 7, 3), (2, 6, 7),
        (3, 4, 0), (3, 7, 4),
    ):
        indices.extend([base_t + a, base_t + b, base_t + c])

    # 4 faces laterais externas + 4 faces internas do tunel do furo
    quads = (
        # Inferior externa (normal -Z)
        [(xa, ya, za), (xa, yb, za), (xb, yb, za), (xb, ya, za)],
        # Superior externa (normal +Z)
        [(xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb)],
        # Esquerda externa (normal -X)
        [(xa, yb, za), (xa, ya, za), (xa, ya, zb), (xa, yb, zb)],
        # Direita externa (normal +X)
        [(xb, ya, za), (xb, yb, za), (xb, yb, zb), (xb, ya, zb)],
        # Tunel esquerda (X = fxa, normal +X)
        [(fxa, ya, fza), (fxa, yb, fza), (fxa, yb, fzb), (fxa, ya, fzb)],
        # Tunel direita (X = fxb, normal -X)
        [(fxb, yb, fza), (fxb, ya, fza), (fxb, ya, fzb), (fxb, yb, fzb)],
        # Tunel inferior (Z = fza, normal +Z)
        [(fxa, ya, fza), (fxb, ya, fza), (fxb, yb, fza), (fxa, yb, fza)],
        # Tunel superior (Z = fzb, normal -Z)
        [(fxa, ya, fzb), (fxa, yb, fzb), (fxb, yb, fzb), (fxb, ya, fzb)],
    )
    for q in quads:
        bq = len(posicoes)
        posicoes.extend(q)
        indices.extend([bq, bq + 1, bq + 2, bq, bq + 2, bq + 3])

    return (posicoes, indices)


def _area_assinada_2d(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += (x1 * y2 - x2 * y1)
    return 0.5 * s


def _ponto_no_triangulo_2d(px, py, ax, ay, bx, by, cx, cy):
    c1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    c2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
    c3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
    return (c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9) or (c1 <= 1e-9 and c2 <= 1e-9 and c3 <= 1e-9)


def _limpar_poligono_2d(pts):
    limpos = []
    for p in pts:
        px, py = float(p[0]), float(p[1])
        if not limpos or math.hypot(px - limpos[-1][0], py - limpos[-1][1]) > 1e-7:
            limpos.append((px, py))
    if len(limpos) > 1 and math.hypot(limpos[0][0] - limpos[-1][0], limpos[0][1] - limpos[-1][1]) <= 1e-7:
        limpos.pop()
    return limpos


def _triangular_poligono_2d(pts):
    """Triangula um poligono simples 2D (convexo ou concavo) via ear-clipping.

    Retorna (pts_ccw, lista_triangulos_indices).
    """
    poly = _limpar_poligono_2d(pts)
    n = len(poly)
    if n < 3:
        return (poly, [])
    if _area_assinada_2d(poly) < 0.0:
        poly = list(reversed(poly))

    if n == 3:
        return (poly, [(0, 1, 2)])

    restantes = list(range(n))
    tris = []
    guard = 0
    max_guard = n * n + 10
    while len(restantes) > 3 and guard < max_guard:
        guard += 1
        m = len(restantes)
        achou = False
        for i in range(m):
            i_prev = restantes[(i - 1) % m]
            i_curr = restantes[i]
            i_next = restantes[(i + 1) % m]
            ax, ay = poly[i_prev]
            bx, by = poly[i_curr]
            cx, cy = poly[i_next]
            cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if cross <= 1e-10:
                continue
            tem_dentro = False
            for j in restantes:
                if j in (i_prev, i_curr, i_next):
                    continue
                px, py = poly[j]
                if _ponto_no_triangulo_2d(px, py, ax, ay, bx, by, cx, cy):
                    tem_dentro = True
                    break
            if not tem_dentro:
                tris.append((i_prev, i_curr, i_next))
                restantes.pop(i)
                achou = True
                break
        if not achou:
            break

    if len(restantes) == 3:
        tris.append((restantes[0], restantes[1], restantes[2]))
    elif len(restantes) > 3 and not tris:
        for i in range(1, len(restantes) - 1):
            tris.append((restantes[0], restantes[i], restantes[i + 1]))

    return (poly, tris)


def malha_poligono_xy_3d(pts_xy, z0, z1):
    """Extrusao em Z de poligono simples no plano XY -> (posicoes, indices)."""
    za, zb = (float(z0), float(z1)) if z0 <= z1 else (float(z1), float(z0))
    poly, tris = _triangular_poligono_2d(pts_xy)
    n = len(poly)
    if n < 3 or not tris:
        return ([], [])

    posicoes = []
    indices = []

    # Tampa inferior (normal -Z)
    base_inf = 0
    for x, y in poly:
        posicoes.append((x, y, za))
    for a, b, c in tris:
        indices.extend([base_inf + a, base_inf + c, base_inf + b])

    # Tampa superior (normal +Z)
    base_sup = len(posicoes)
    for x, y in poly:
        posicoes.append((x, y, zb))
    for a, b, c in tris:
        indices.extend([base_sup + a, base_sup + b, base_sup + c])

    # Laterais
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        b = len(posicoes)
        posicoes.extend([
            (x0, y0, za),
            (x1, y1, za),
            (x1, y1, zb),
            (x0, y0, zb),
        ])
        indices.extend([b, b + 1, b + 2, b, b + 2, b + 3])

    return (posicoes, indices)


def malha_poligono_xz_3d(pts_xz, y0, y1):
    """Extrusao em Y de poligono simples no plano XZ -> (posicoes, indices)."""
    ya, yb = (float(y0), float(y1)) if y0 <= y1 else (float(y1), float(y0))
    poly, tris = _triangular_poligono_2d(pts_xz)
    n = len(poly)
    if n < 3 or not tris:
        return ([], [])

    posicoes = []
    indices = []

    # Face frontal (Y = ya, normal -Y) -> em XZ CCW tem normal +Y, entao (a, b, c) da -Y
    base_f = 0
    for x, z in poly:
        posicoes.append((x, ya, z))
    for a, b, c in tris:
        indices.extend([base_f + a, base_f + b, base_f + c])

    # Face traseira (Y = yb, normal +Y)
    base_t = len(posicoes)
    for x, z in poly:
        posicoes.append((x, yb, z))
    for a, b, c in tris:
        indices.extend([base_t + a, base_t + c, base_t + b])

    # Laterais ao longo de Y
    for i in range(n):
        x0, z0 = poly[i]
        x1, z1 = poly[(i + 1) % n]
        b = len(posicoes)
        posicoes.extend([
            (x0, ya, z0),
            (x0, yb, z0),
            (x1, yb, z1),
            (x1, ya, z1),
        ])
        indices.extend([b, b + 1, b + 2, b, b + 2, b + 3])

    return (posicoes, indices)


def rotacionar_malha_z(posicoes, pivo_x, pivo_y, ang_rad):
    """Rotaciona lista de pontos (x, y, z) em torno do eixo Z passando por (pivo_x, pivo_y)."""
    c = math.cos(float(ang_rad))
    s = math.sin(float(ang_rad))
    px = float(pivo_x)
    py = float(pivo_y)
    out = []
    for x, y, z in posicoes:
        dx = float(x) - px
        dy = float(y) - py
        out.append((px + dx * c - dy * s, py + dx * s + dy * c, float(z)))
    return out


def transladar_malha(posicoes, dx, dy, dz):
    """Translada lista de pontos (x, y, z) por (dx, dy, dz)."""
    tx, ty, tz = float(dx), float(dy), float(dz)
    return [(float(x) + tx, float(y) + ty, float(z) + tz) for (x, y, z) in posicoes]


def calcular_bbox_solidos(lista_solidos):
    """Retorna (x0, x1, y0, y1, z0, z1) englobando todas as posicoes dos solidos ou None."""
    x0 = y0 = z0 = 1e18
    x1 = y1 = z1 = -1e18
    achou = False
    for item in (lista_solidos or []):
        for pt in (item.get("posicoes") or []):
            x, y, z = float(pt[0]), float(pt[1]), float(pt[2])
            achou = True
            if x < x0:
                x0 = x
            if x > x1:
                x1 = x
            if y < y0:
                y0 = y
            if y > y1:
                y1 = y
            if z < z0:
                z0 = z
            if z > z1:
                z1 = z
    return (x0, x1, y0, y1, z0, z1) if achou else None


def extrair_arestas_vinco_malha(posicoes, indices, angulo_vinco_deg=28.0, max_arestas=3000, incluir_normal=False):
    """Extrai indices de arestas de borda e vincos acentuados para contorno nitido no 3D."""
    n_pos = len(posicoes or [])
    n_idx = len(indices or [])
    if n_pos == 0 or n_idx < 3:
        return []

    def _chave_pt(idx):
        p = posicoes[idx]
        return (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4))

    cos_lim = math.cos(math.radians(float(angulo_vinco_deg)))
    arestas_map = {}

    for i in range(0, n_idx - 2, 3):
        a = int(indices[i])
        b = int(indices[i + 1])
        c = int(indices[i + 2])
        if a < 0 or b < 0 or c < 0 or a >= n_pos or b >= n_pos or c >= n_pos:
            continue
        if a == b or b == c or a == c:
            continue
        pa = posicoes[a]
        pb = posicoes[b]
        pc = posicoes[c]
        ux = float(pb[0]) - float(pa[0])
        uy = float(pb[1]) - float(pa[1])
        uz = float(pb[2]) - float(pa[2])
        vx = float(pc[0]) - float(pa[0])
        vy = float(pc[1]) - float(pa[1])
        vz = float(pc[2]) - float(pa[2])
        nx, ny, nz = _produto_vetorial(ux, uy, uz, vx, vy, vz)
        norm_len = math.sqrt(nx * nx + ny * ny + nz * nz)
        if norm_len <= 1e-12:
            continue
        normal = (nx / norm_len, ny / norm_len, nz / norm_len)

        for u_idx, v_idx in ((a, b), (b, c), (c, a)):
            ku = _chave_pt(u_idx)
            kv = _chave_pt(v_idx)
            if ku == kv:
                continue
            chave = (ku, kv) if ku < kv else (kv, ku)
            reg = arestas_map.get(chave)
            if reg is None:
                arestas_map[chave] = [u_idx, v_idx, [normal]]
            else:
                reg[2].append(normal)

    selecionadas = []
    for reg in arestas_map.values():
        u_idx, v_idx, normais = reg
        eh_vinco = False
        if len(normais) == 1:
            eh_vinco = True
        elif len(normais) >= 2:
            n0 = normais[0]
            for nk in normais[1:]:
                dot = n0[0] * nk[0] + n0[1] * nk[1] + n0[2] * nk[2]
                if dot < cos_lim:
                    eh_vinco = True
                    break
        if eh_vinco:
            p0 = posicoes[u_idx]
            p1 = posicoes[v_idx]
            dx = float(p1[0]) - float(p0[0])
            dy = float(p1[1]) - float(p0[1])
            dz = float(p1[2]) - float(p0[2])
            comp2 = dx * dx + dy * dy + dz * dz
            snx = sum(n[0] for n in normais)
            sny = sum(n[1] for n in normais)
            snz = sum(n[2] for n in normais)
            n_med = _normalizar_vec3(snx, sny, snz)
            selecionadas.append((comp2, len(normais) == 1, u_idx, v_idx, n_med))

    if not selecionadas:
        return []

    if max_arestas is not None and len(selecionadas) > int(max_arestas):
        selecionadas.sort(key=lambda item: (1 if item[1] else 0, item[0]), reverse=True)
        selecionadas = selecionadas[:int(max_arestas)]

    if incluir_normal:
        return [(item[2], item[3], item[4]) for item in selecionadas]
    return [(item[2], item[3]) for item in selecionadas]


def malha_arestas_3d(posicoes, arestas, espessura=0.008, bias_normal=0.0):
    """Converte arestas (idx_a, idx_b) em fitas cruzadas 3D com offset opcional contra Z-fighting."""
    if not posicoes or not arestas:
        return ([], [])

    meio = max(1e-5, float(espessura) * 0.5)
    bias = float(bias_normal or 0.0)
    n_pos = len(posicoes)
    out_pos = []
    out_idx = []

    for par in arestas:
        ia, ib = int(par[0]), int(par[1])
        if ia < 0 or ib < 0 or ia >= n_pos or ib >= n_pos or ia == ib:
            continue
        p0 = posicoes[ia]
        p1 = posicoes[ib]
        x0, y0, z0 = float(p0[0]), float(p0[1]), float(p0[2])
        x1, y1, z1 = float(p1[0]), float(p1[1]), float(p1[2])
        if bias > 0.0 and len(par) >= 3 and par[2] is not None:
            nx_b, ny_b, nz_b = par[2]
            x0 += float(nx_b) * bias
            y0 += float(ny_b) * bias
            z0 += float(nz_b) * bias
            x1 += float(nx_b) * bias
            y1 += float(ny_b) * bias
            z1 += float(nz_b) * bias
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        comp = math.sqrt(dx * dx + dy * dy + dz * dz)
        if comp <= 1e-9:
            continue
        ux, uy, uz = dx / comp, dy / comp, dz / comp
        if abs(uz) < 0.9:
            rx, ry, rz = 0.0, 0.0, 1.0
        else:
            rx, ry, rz = 1.0, 0.0, 0.0
        ax, ay, az = _produto_vetorial(ux, uy, uz, rx, ry, rz)
        ax, ay, az = _normalizar_vec3(ax, ay, az)
        bx, by, bz = _produto_vetorial(ux, uy, uz, ax, ay, az)
        bx, by, bz = _normalizar_vec3(bx, by, bz)

        ax *= meio
        ay *= meio
        az *= meio
        bx *= meio
        by *= meio
        bz *= meio

        base = len(out_pos)
        out_pos.extend([
            (x0 - ax, y0 - ay, z0 - az),
            (x0 + ax, y0 + ay, z0 + az),
            (x1 + ax, y1 + ay, z1 + az),
            (x1 - ax, y1 - ay, z1 - az),
            (x0 - bx, y0 - by, z0 - bz),
            (x0 + bx, y0 + by, z0 + bz),
            (x1 + bx, y1 + by, z1 + bz),
            (x1 - bx, y1 - by, z1 - bz),
        ])
        out_idx.extend([
            base, base + 1, base + 2, base, base + 2, base + 3,
            base + 4, base + 5, base + 6, base + 4, base + 6, base + 7,
        ])

    return (out_pos, out_idx)


# ==============================================================================
# CONTROLADOR WPF DE VIEWPORT3D
# ==============================================================================

def resolucao_previa(largura, altura):
    """Limita a imagem temporaria a 3 megapixels, com escala uniforme."""
    if min(largura, altura) < 1:
        return None
    for fator in (3, 2):
        x, y = int(round(largura * fator)), int(round(altura * fator))
        if x * y <= 3000000 and max(x, y) <= 4096:
            return x, y
    return None


class ControladorViewport3D(object):
    """Gerencia cameras 3D/Planta/Frente, estilos visuais, arestas e mouse num Viewport3D."""

    def __init__(self, viewport, host_element=None, ajustar_bloco=False, suavizar=False):
        self.ajustar_bloco = ajustar_bloco
        self.viewport = viewport
        self.host = host_element if host_element is not None else viewport
        self.centro_padrao = (0.0, 0.0, 3.5)
        self.dist_padrao = 11.5
        self.yaw_padrao = -58.0
        self.pitch_padrao = 22.0

        self.centro = list(self.centro_padrao)
        self.distancia = self.dist_padrao
        self.yaw_deg = self.yaw_padrao
        self.pitch_deg = self.pitch_padrao
        self.ortho_width_padrao = 3.0
        self.ortho_width = self.ortho_width_padrao

        self.modo_vista = "3d"  # "3d" | "planta" | "frente"
        self.estilo_visual = "sombreado"  # "sombreado" | "cores_consistentes" | "texturas"
        self.suavizar = suavizar
        self.mostrar_arestas = True
        self._timer = None

        self._modo_arraste = None
        self._ultimo_pt = None
        self._arrastou = False
        self._ultimos_solidos = []
        self._bbox_cena = None
        self._cena_group = None
        self._arestas_group = None
        self._luzes_group = None
        self._camera_persp = None
        self._camera_ortho = None
        self._camera = None

        if HAS_WPF_3D and self.viewport is not None:
            self._inicializar_viewport()
            self._conectar_eventos()
            if suavizar:
                self._preparar_suavizacao()
            if self.ajustar_bloco:
                self.viewport.SizeChanged += self._redimensionar_bloco

    def _preparar_suavizacao(self):
        from System import TimeSpan
        from System.Windows.Controls import Image
        from System.Windows.Media import Stretch
        from System.Windows.Threading import DispatcherTimer

        self._imagem = Image()
        self._imagem.IsHitTestVisible = False
        self._imagem.Margin = self.viewport.Margin
        self._imagem.Stretch = Stretch.Fill
        RenderOptions.SetBitmapScalingMode(self._imagem, BitmapScalingMode.HighQuality)
        filhos = self.host.Children
        filhos.Insert(filhos.IndexOf(self.viewport) + 1, self._imagem)
        self._timer = DispatcherTimer()
        self._timer.Interval = TimeSpan.FromMilliseconds(180)
        self._timer.Tick += self._renderizar_previa
        self.viewport.SizeChanged += self._agendar_previa
        self.viewport.IsVisibleChanged += self._agendar_previa
        self.viewport.Unloaded += self._limpar_previa

    def _limpar_previa(self, sender=None, args=None):
        self._timer.Stop()
        self.viewport.Opacity = 1.0
        self._imagem.Source = None

    def _agendar_previa(self, sender=None, args=None):
        if self._timer is None:
            return
        self._limpar_previa()
        if self.viewport.IsVisible and self._ultimos_solidos:
            self._timer.Start()

    def _renderizar_previa(self, sender, args):
        # A camera e os grupos sao compartilhados, sem duplicar a malha.
        self._timer.Stop()
        vp = self.viewport
        tamanho = resolucao_previa(vp.ActualWidth, vp.ActualHeight)
        if not tamanho or not vp.IsVisible:
            return
        try:
            from System.Windows import Size, Rect
            from System.Windows.Controls import Viewport3D
            from System.Windows.Media import PixelFormats
            from System.Windows.Media.Imaging import RenderTargetBitmap

            x, y = tamanho
            cena = Viewport3D()
            cena.Camera = vp.Camera
            for grupo in (self._luzes_group, self._cena_group, self._arestas_group):
                visual = ModelVisual3D()
                visual.Content = grupo
                cena.Children.Add(visual)
            cena.Measure(Size(x, y))
            cena.Arrange(Rect(0, 0, x, y))
            bmp = RenderTargetBitmap(x, y, 96.0, 96.0, PixelFormats.Pbgra32)
            bmp.Render(cena)
            bmp.Freeze()
            self._imagem.Source = bmp
            vp.Opacity = 0.0
        except Exception:
            # Em caso de falha do renderizador, manter a vista interativa.
            self._limpar_previa()

    def _redimensionar_bloco(self, sender, args):
        if self._bbox_cena and sender.ActualWidth and sender.ActualHeight:
            zoom = self.distancia / self.dist_padrao
            zoom_ortho = self.ortho_width / self.ortho_width_padrao
            self._recalcular_enquadramento_ortho()
            self.distancia = self.dist_padrao * zoom
            self.ortho_width = self.ortho_width_padrao * zoom_ortho
            self.atualizar_camera()

    def _inicializar_viewport(self):
        self._camera_persp = PerspectiveCamera()
        self._camera_persp.FieldOfView = 42.0
        self._camera_persp.NearPlaneDistance = 0.02
        self._camera_persp.FarPlaneDistance = 800.0

        if OrthographicCamera is not None:
            self._camera_ortho = OrthographicCamera()
            self._camera_ortho.NearPlaneDistance = 0.02
            self._camera_ortho.FarPlaneDistance = 800.0
            self._camera_ortho.Width = self.ortho_width
        else:
            self._camera_ortho = self._camera_persp

        self._camera = self._camera_persp
        self.viewport.Camera = self._camera

        try:
            self.viewport.SnapsToDevicePixels = False
            self.viewport.UseLayoutRounding = False
            if RenderOptions is not None:
                if EdgeMode is not None:
                    RenderOptions.SetEdgeMode(self.viewport, EdgeMode.Unspecified)
                if BitmapScalingMode is not None:
                    RenderOptions.SetBitmapScalingMode(self.viewport, BitmapScalingMode.HighQuality)
        except Exception:
            pass

        self.viewport.Children.Clear()

        self._luzes_group = Model3DGroup()
        self._atualizar_iluminacao()
        vis_luzes = ModelVisual3D()
        vis_luzes.Content = self._luzes_group
        self.viewport.Children.Add(vis_luzes)

        self._cena_group = Model3DGroup()
        vis_cena = ModelVisual3D()
        vis_cena.Content = self._cena_group
        self.viewport.Children.Add(vis_cena)

        self._arestas_group = Model3DGroup()
        vis_arestas = ModelVisual3D()
        vis_arestas.Content = self._arestas_group
        self.viewport.Children.Add(vis_arestas)

        self.atualizar_camera()

    def _atualizar_iluminacao(self):
        if not HAS_WPF_3D or self._luzes_group is None:
            return
        self._luzes_group.Children.Clear()
        if self.estilo_visual == "cores_consistentes":
            self._luzes_group.Children.Add(AmbientLight(WpfColor.FromRgb(Byte(242), Byte(242), Byte(242))))
            self._luzes_group.Children.Add(DirectionalLight(
                WpfColor.FromRgb(Byte(24), Byte(24), Byte(24)),
                Vector3D(-0.45, 0.65, -0.60),
            ))
        else:
            self._luzes_group.Children.Add(AmbientLight(WpfColor.FromRgb(Byte(128), Byte(132), Byte(138))))
            self._luzes_group.Children.Add(DirectionalLight(
                WpfColor.FromRgb(Byte(225), Byte(225), Byte(220)),
                Vector3D(-0.45, 0.65, -0.60),
            ))
            self._luzes_group.Children.Add(DirectionalLight(
                WpfColor.FromRgb(Byte(115), Byte(122), Byte(132)),
                Vector3D(0.55, -0.40, -0.35),
            ))

    def _conectar_eventos(self):
        alvo = self.host
        if alvo is None:
            return
        try:
            alvo.MouseLeftButtonDown += self._on_mouse_left_down
            alvo.MouseRightButtonDown += self._on_mouse_right_down
            alvo.MouseDown += self._on_mouse_down
            alvo.MouseUp += self._on_mouse_up
            alvo.MouseMove += self._on_mouse_move
            alvo.MouseWheel += self._on_mouse_wheel
            alvo.MouseLeave += self._on_mouse_leave
        except Exception:
            pass

    def _on_mouse_down(self, sender, e):
        try:
            if WpfMouseButton is not None and e.ChangedButton == WpfMouseButton.Middle:
                self._modo_arraste = "pan"
                self._arrastou = False
                self._ultimo_pt = e.GetPosition(self.host)
                self.host.CaptureMouse()
        except Exception:
            pass

    def _on_mouse_left_down(self, sender, e):
        try:
            mods = WpfKeyboard.Modifiers
            eh_shift = (mods & WpfModifierKeys.Shift) == WpfModifierKeys.Shift
            if self.modo_vista in ("planta", "frente") or eh_shift:
                self._modo_arraste = "pan"
            else:
                self._modo_arraste = "orbit"
            self._arrastou = False
            self._ultimo_pt = e.GetPosition(self.host)
            self.host.CaptureMouse()
        except Exception:
            pass

    def _on_mouse_right_down(self, sender, e):
        try:
            self._modo_arraste = "pan"
            self._arrastou = False
            self._ultimo_pt = e.GetPosition(self.host)
            self.host.CaptureMouse()
        except Exception:
            pass

    def _on_mouse_up(self, sender, e):
        self._encerrar_arraste()

    def _on_mouse_leave(self, sender, e):
        try:
            if self._modo_arraste is not None and not self.host.IsMouseCaptured:
                self._modo_arraste = None
        except Exception:
            pass

    def _encerrar_arraste(self):
        self._modo_arraste = None
        self._ultimo_pt = None
        try:
            if self.host is not None and self.host.IsMouseCaptured:
                self.host.ReleaseMouseCapture()
        except Exception:
            pass

    def _vetores_vista_atual(self):
        if self.modo_vista == "planta":
            return ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0))
        if self.modo_vista == "frente":
            return ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        _, look_d, up_d = calcular_camera_esferica(
            self.centro, self.distancia, self.yaw_deg, self.pitch_deg
        )
        return (look_d, up_d)

    def _on_mouse_move(self, sender, e):
        if self._modo_arraste is None or self._ultimo_pt is None:
            return
        try:
            pt = e.GetPosition(self.host)
            dx = pt.X - self._ultimo_pt.X
            dy = pt.Y - self._ultimo_pt.Y
            if abs(dx) > 1.5 or abs(dy) > 1.5:
                self._arrastou = True
            self._ultimo_pt = pt

            if self._modo_arraste == "orbit":
                self.yaw_deg = (self.yaw_deg - dx * 0.55) % 360.0
                self.pitch_deg = max(-85.0, min(85.0, self.pitch_deg + dy * 0.45))
            elif self._modo_arraste == "pan":
                look_d, up_d = self._vetores_vista_atual()
                rx, ry, rz = _produto_vetorial(
                    look_d[0], look_d[1], look_d[2],
                    up_d[0], up_d[1], up_d[2],
                )
                rx, ry, rz = _normalizar_vec3(rx, ry, rz)
                ref_dist = self.ortho_width if self.modo_vista in ("planta", "frente") else self.distancia
                escala = ref_dist * 0.0022
                self.centro[0] += (-dx * rx + dy * up_d[0]) * escala
                self.centro[1] += (-dx * ry + dy * up_d[1]) * escala
                self.centro[2] += (-dx * rz + dy * up_d[2]) * escala
            self.atualizar_camera()
        except Exception:
            pass

    def _on_mouse_wheel(self, sender, e):
        try:
            delta = float(e.Delta)
            fator = 0.88 if delta > 0 else 1.13
            if self.modo_vista in ("planta", "frente"):
                self.ortho_width = max(0.05, min(200.0, self.ortho_width * fator))
            else:
                self.distancia = max(0.15, min(250.0, self.distancia * fator))
            self.atualizar_camera()
            e.Handled = True
        except Exception:
            pass

    def definir_modo_vista(self, modo):
        modo_norm = str(modo or "3d").lower()
        if modo_norm not in ("3d", "planta", "frente"):
            modo_norm = "3d"
        self.modo_vista = modo_norm
        self._recalcular_enquadramento_ortho()
        self.atualizar_camera()

    def definir_estilo_visual(self, estilo=None, mostrar_arestas=None):
        if estilo is not None:
            est_norm = str(estilo).lower()
            if est_norm in ("sombreado", "cores_consistentes", "texturas"):
                self.estilo_visual = est_norm
        if mostrar_arestas is not None:
            self.mostrar_arestas = bool(mostrar_arestas)
        self._atualizar_iluminacao()
        self._reconstruir_modelos_cena()
        self._agendar_previa()

    def _recalcular_enquadramento_ortho(self):
        if not self._bbox_cena:
            return
        if self.ajustar_bloco:
            w, h = self.viewport.ActualWidth, self.viewport.ActualHeight
            aspecto = float(w) / h if w and h else 1.0
            self.dist_padrao, self.ortho_width_padrao = enquadramento_bloco(
                self._bbox_cena, aspecto, self.modo_vista, self.yaw_padrao, self.pitch_padrao)
            self.ortho_width = self.ortho_width_padrao
            return
        dx = max(0.01, float(self._bbox_cena[3]) - float(self._bbox_cena[0]))
        dy = max(0.01, float(self._bbox_cena[4]) - float(self._bbox_cena[1]))
        dz = max(0.01, float(self._bbox_cena[5]) - float(self._bbox_cena[2]))
        if self.modo_vista == "planta":
            span = max(dx, dy)
        elif self.modo_vista == "frente":
            span = max(dx, dz)
        else:
            span = max(dx, dy, dz)
        self.ortho_width_padrao = max(0.12, span * 1.48)
        self.ortho_width = self.ortho_width_padrao

    def enquadrar(self):
        self.centro = list(self.centro_padrao)
        self.yaw_deg = self.yaw_padrao
        self.pitch_deg = self.pitch_padrao
        self._recalcular_enquadramento_ortho()
        self.distancia = self.dist_padrao
        self.atualizar_camera()

    def atualizar_camera(self):
        self._agendar_previa()
        if not HAS_WPF_3D or self.viewport is None:
            return
        cx, cy, cz = float(self.centro[0]), float(self.centro[1]), float(self.centro[2])

        if self.modo_vista in ("planta", "frente") and self._camera_ortho is not None:
            cam = self._camera_ortho
            dist_cam = max(self.dist_padrao * 2.5, self.ortho_width * 2.5, 5.0)
            cam.NearPlaneDistance = max(0.05, dist_cam * 0.1)
            cam.FarPlaneDistance = max(25.0, dist_cam * 3.5)
            if self.modo_vista == "planta":
                cam.Position = Point3D(cx, cy, cz + dist_cam)
                cam.LookDirection = Vector3D(0.0, 0.0, -1.0)
                cam.UpDirection = Vector3D(0.0, 1.0, 0.0)
            else:
                cam.Position = Point3D(cx, cy - dist_cam, cz)
                cam.LookDirection = Vector3D(0.0, 1.0, 0.0)
                cam.UpDirection = Vector3D(0.0, 0.0, 1.0)
            if hasattr(cam, "Width"):
                cam.Width = float(self.ortho_width)
            self._camera = cam
            if self.viewport.Camera is not cam:
                self.viewport.Camera = cam
            return

        if self._camera_persp is None:
            return
        pos, look_d, up_d = calcular_camera_esferica(
            self.centro, self.distancia, self.yaw_deg, self.pitch_deg
        )
        dist_p = max(0.15, float(self.distancia))
        self._camera_persp.NearPlaneDistance = max(0.05, dist_p * 0.04)
        self._camera_persp.FarPlaneDistance = max(25.0, dist_p * 12.0)
        self._camera_persp.Position = Point3D(pos[0], pos[1], pos[2])
        self._camera_persp.LookDirection = Vector3D(look_d[0], look_d[1], look_d[2])
        self._camera_persp.UpDirection = Vector3D(up_d[0], up_d[1], up_d[2])
        self._camera = self._camera_persp
        if self.viewport.Camera is not self._camera_persp:
            self.viewport.Camera = self._camera_persp

    def resetar_camera(self):
        self.enquadrar()

    def _criar_material_solido(self, item):
        r, g, b = item.get("rgb", (180, 180, 180))
        alpha = int(item.get("alpha", 255))
        cor = WpfColor.FromArgb(Byte(max(0, min(255, alpha))), Byte(int(r)), Byte(int(g)), Byte(int(b)))
        brush = None

        caminho_tex = item.get("caminho_textura")
        if self.estilo_visual == "texturas" and caminho_tex and ImageBrush is not None and BitmapImage is not None:
            try:
                import os
                from System import Uri, UriKind
                if os.path.isfile(caminho_tex):
                    bmp = BitmapImage()
                    bmp.BeginInit()
                    bmp.UriSource = Uri(caminho_tex, UriKind.Absolute)
                    bmp.CacheOption = getattr(bmp.CacheOption, "OnLoad", bmp.CacheOption)
                    bmp.EndInit()
                    try:
                        bmp.Freeze()
                    except Exception:
                        pass
                    brush = ImageBrush(bmp)
                    try:
                        brush.Freeze()
                    except Exception:
                        pass
            except Exception:
                brush = None

        if brush is None:
            brush = SolidColorBrush(cor)
            try:
                brush.Freeze()
            except Exception:
                pass

        mat_grp = MaterialGroup()
        mat_grp.Children.Add(DiffuseMaterial(brush))
        if self.estilo_visual != "cores_consistentes" and item.get("especular"):
            spec_brush = SolidColorBrush(WpfColor.FromArgb(Byte(120), Byte(255), Byte(255), Byte(255)))
            try:
                spec_brush.Freeze()
            except Exception:
                pass
            mat_grp.Children.Add(SpecularMaterial(spec_brush, 45.0))
        return mat_grp

    def _reconstruir_modelos_cena(self, gerar_arestas=True):
        if not HAS_WPF_3D or self._cena_group is None:
            return
        self._cena_group.Children.Clear()
        if self._arestas_group is not None:
            self._arestas_group.Children.Clear()

        espessura_aresta = 0.008
        if self._bbox_cena:
            dx = float(self._bbox_cena[3]) - float(self._bbox_cena[0])
            dy = float(self._bbox_cena[4]) - float(self._bbox_cena[1])
            dz = float(self._bbox_cena[5]) - float(self._bbox_cena[2])
            maior = max(0.05, dx, dy, dz)
            espessura_aresta = max(0.0022, maior * 0.0048)
        bias_aresta = espessura_aresta * 0.65

        if self.suavizar:
            espessura_aresta *= 0.55
            bias_aresta *= 0.55
            cor_aresta = SolidColorBrush(WpfColors.Black)
        else:
            cor_aresta = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
        try:
            cor_aresta.Freeze()
        except Exception:
            pass
        mat_aresta = MaterialGroup()
        mat_aresta.Children.Add(DiffuseMaterial(cor_aresta))
        if EmissiveMaterial is not None:
            mat_aresta.Children.Add(EmissiveMaterial(cor_aresta))

        for item in (self._ultimos_solidos or []):
            pos_list = item.get("posicoes") or []
            idx_list = item.get("indices") or []
            if not pos_list or not idx_list:
                continue

            mesh = MeshGeometry3D()
            for x, y, z in pos_list:
                mesh.Positions.Add(Point3D(float(x), float(y), float(z)))
            for idx in idx_list:
                mesh.TriangleIndices.Add(int(idx))
            uvs = item.get("uvs")
            if uvs and WpfPoint is not None:
                for u, v in uvs:
                    mesh.TextureCoordinates.Add(WpfPoint(float(u), float(v)))

            mat_grp = self._criar_material_solido(item)
            geom_model = GeometryModel3D(mesh, mat_grp)
            geom_model.BackMaterial = mat_grp
            self._cena_group.Children.Add(geom_model)

            if self.mostrar_arestas and gerar_arestas and self._arestas_group is not None:
                arestas = item.get("_arestas_vinco_norm_cache")
                if arestas is None:
                    arestas = extrair_arestas_vinco_malha(pos_list, idx_list, incluir_normal=True)
                    item["_arestas_vinco_norm_cache"] = arestas
                if arestas:
                    a_pos, a_idx = malha_arestas_3d(pos_list, arestas, espessura=espessura_aresta, bias_normal=bias_aresta)
                    if a_pos and a_idx:
                        mesh_a = MeshGeometry3D()
                        for x, y, z in a_pos:
                            mesh_a.Positions.Add(Point3D(float(x), float(y), float(z)))
                        for idx in a_idx:
                            mesh_a.TriangleIndices.Add(int(idx))
                        geom_a = GeometryModel3D(mesh_a, mat_aresta)
                        geom_a.BackMaterial = mat_aresta
                        self._arestas_group.Children.Add(geom_a)

    def definir_cena(self, lista_solidos, centro_alvo=None, distancia_padrao=None, bbox_cena=None, gerar_arestas=True):
        self._ultimos_solidos = list(lista_solidos or [])
        self._bbox_cena = bbox_cena if bbox_cena is not None else calcular_bbox_solidos(self._ultimos_solidos)

        if centro_alvo is not None:
            mudou_alvo = (
                abs(centro_alvo[0] - self.centro_padrao[0]) > 0.25
                or abs(centro_alvo[1] - self.centro_padrao[1]) > 0.25
                or abs(centro_alvo[2] - self.centro_padrao[2]) > 0.25
            )
            self.centro_padrao = (float(centro_alvo[0]), float(centro_alvo[1]), float(centro_alvo[2]))
            if mudou_alvo:
                self.centro = list(self.centro_padrao)
        if distancia_padrao is not None and not self.ajustar_bloco:
            if abs(float(distancia_padrao) - self.dist_padrao) > 0.5:
                self.distancia = float(distancia_padrao)
            self.dist_padrao = float(distancia_padrao)

        zoom = self.distancia / self.dist_padrao if self.ajustar_bloco else 1.0
        self._recalcular_enquadramento_ortho()
        if self.ajustar_bloco:
            self.distancia = self.dist_padrao * zoom
        self._reconstruir_modelos_cena(gerar_arestas=gerar_arestas)
        self.atualizar_camera()

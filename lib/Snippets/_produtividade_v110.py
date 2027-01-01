# -*- coding: utf-8 -*-
"""Automacoes de Produtividade v1.1.0 (AutoBIM):
1. Planta de Forro Automatica (RCP) integrada a Forros por Ambiente
2. Luminarias por Ambiente (familias OST_LightingFixtures carregadas no projeto)
3. Cotar Luminarias (eixos X/Y referenciados as paredes do ambiente + tags opcionais)
4. Afastador de Bolhas de Nivel (desvio / elbow automatico em Cortes e Elevacoes)
5. Modo Corte Pronto (pipeline integrado em 1 clique)
"""

import codecs
import json
import math
import os

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
    from System.Collections.Generic import List
    from Autodesk.Revit.DB import *
    from Autodesk.Revit.DB import BuiltInCategory
    from Autodesk.Revit.DB.Architecture import Room
    from Autodesk.Revit.DB.Structure import StructuralType
    from pyrevit import forms, revit, script
    HAS_REVIT = True
except Exception:
    HAS_REVIT = False
    Element = None
    BuiltInParameter = None
    forms = None
    revit = None
    script = None
    List = list

import Snippets._ui_theme as uit
try:
    reload(uit)
except Exception:
    pass

try:
    import Snippets._ui_search as uis
    try:
        reload(uis)
    except Exception:
        pass
except Exception:
    uis = None


FT = 1.0 / 0.3048
CM = 1.0 / 30.48
MM = 1.0 / 304.8
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_produtividade_v110_settings.json")


def _carregar_prefs():
    try:
        if os.path.exists(SETTINGS_PATH):
            with codecs.open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _salvar_prefs(dados):
    try:
        atual = _carregar_prefs()
        atual.update(dados)
        with codecs.open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _eid_int(eid):
    if eid is None:
        return -1
    if hasattr(eid, "Value"):
        return int(eid.Value)
    return int(eid.IntegerValue)


def _elem_name(el):
    if el is None:
        return u""
    try:
        p = el.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_NAME)
        if p is not None and p.AsString():
            return unicode(p.AsString())
    except Exception:
        pass
    try:
        return unicode(el.Name)
    except Exception:
        return unicode(el)


def _nome_ambiente(room):
    try:
        p = room.get_Parameter(BuiltInParameter.ROOM_NAME)
        n = p.AsString() if p is not None else u""
        num = getattr(room, "Number", u"")
        if num and n:
            return u"{} - {}".format(unicode(num), unicode(n))
        return unicode(n or num or _eid_int(room.Id))
    except Exception:
        return unicode(_eid_int(getattr(room, "Id", None)))


# ==============================================================================
# FUNCOES PURAS DE GEOMETRIA E CALCULO (100% TESTAVEIS SEM REVIT)
# ==============================================================================

def ponto_em_poligono_2d(pt, poligono):
    """Teste ray-casting de ponto (x, y) dentro de poligono fechado 2D."""
    if not poligono or len(poligono) < 3:
        return False
    x = float(pt[0])
    y = float(pt[1])
    dentro = False
    n = len(poligono)
    j = n - 1
    for i in range(n):
        xi = float(poligono[i][0])
        yi = float(poligono[i][1])
        xj = float(poligono[j][0])
        yj = float(poligono[j][1])
        cruza = ((yi > y) != (yj > y))
        if cruza:
            denom = (yj - yi)
            if abs(denom) > 1e-12:
                x_int = (xj - xi) * (y - yi) / denom + xi
                if x < x_int:
                    dentro = not dentro
        j = i
    return dentro


def calcular_grade_luminarias_poligono(
    poligono_xy,
    ilhas_xy=None,
    modo_grade="nxm",
    nx=2,
    ny=2,
    espac_x_ft=6.0,
    espac_y_ft=6.0,
    recuo_borda_ft=1.0,
    rotacao_graus=0.0,
):
    """Calcula grade uniforme de luminarias (d/2 nas pontas, d entre pontos) dentro do poligono."""
    if not poligono_xy or len(poligono_xy) < 3:
        return {"pontos": [], "nx": 0, "ny": 0, "passo_x_ft": 0.0, "passo_y_ft": 0.0, "eixo_rad": 0.0}

    xs = [float(p[0]) for p in poligono_xy]
    ys = [float(p[1]) for p in poligono_xy]
    cx = sum(xs) / float(len(xs))
    cy = sum(ys) / float(len(ys))

    rad = math.radians(float(rotacao_graus or 0.0))
    ca = math.cos(rad)
    sa = math.sin(rad)

    us = []
    vs = []
    for px, py in poligono_xy:
        dx = float(px) - cx
        dy = float(py) - cy
        us.append(dx * ca + dy * sa)
        vs.append(-dx * sa + dy * ca)

    u_min = min(us)
    u_max = max(us)
    v_min = min(vs)
    v_max = max(vs)

    span_u = u_max - u_min
    span_v = v_max - v_min
    rec = max(0.0, float(recuo_borda_ft or 0.0))

    if span_u > 2.0 * rec + 1e-4:
        u_lo = u_min + rec
        u_hi = u_max - rec
    else:
        u_lo = u_min
        u_hi = u_max

    if span_v > 2.0 * rec + 1e-4:
        v_lo = v_min + rec
        v_hi = v_max - rec
    else:
        v_lo = v_min
        v_hi = v_max

    util_u = max(0.01, u_hi - u_lo)
    util_v = max(0.01, v_hi - v_lo)

    modo = unicode(modo_grade or u"nxm").lower()
    if modo in (u"espacamento", u"esp", u"1"):
        ex = max(0.5, float(espac_x_ft or 6.0))
        ey = max(0.5, float(espac_y_ft or 6.0))
        n_x = max(1, int(math.ceil(util_u / ex)))
        n_y = max(1, int(math.ceil(util_v / ey)))
    else:
        n_x = max(1, int(nx or 1))
        n_y = max(1, int(ny or 1))

    passo_u = util_u / float(n_x)
    passo_v = util_v / float(n_y)

    ilhas = list(ilhas_xy or [])
    pts = []
    for j in range(n_y):
        vj = v_lo + (j + 0.5) * passo_v
        for i in range(n_x):
            ui = u_lo + (i + 0.5) * passo_u
            gx = cx + ui * ca - vj * sa
            gy = cy + ui * sa + vj * ca
            if not ponto_em_poligono_2d((gx, gy), poligono_xy):
                continue
            em_ilha = False
            for ilha in ilhas:
                if ponto_em_poligono_2d((gx, gy), ilha):
                    em_ilha = True
                    break
            if not em_ilha:
                pts.append((gx, gy))

    return {
        "pontos": pts,
        "nx": n_x,
        "ny": n_y,
        "passo_x_ft": passo_u,
        "passo_y_ft": passo_v,
        "eixo_rad": rad,
    }


def agrupar_pontos_para_cotas_xy(pontos_xy, eixo_rad=0.0, tol_ft=0.15, todas_fileiras=False):
    """Agrupa pontos de luminarias em fileiras horizontais (X) e colunas verticais (Y)."""
    if not pontos_xy:
        return {"fileiras_x": [], "fileiras_y": []}

    ca = math.cos(float(eixo_rad or 0.0))
    sa = math.sin(float(eixo_rad or 0.0))
    tol = max(0.01, float(tol_ft or 0.15))

    proj = []
    for pt in pontos_xy:
        x = float(pt[0])
        y = float(pt[1])
        u = x * ca + y * sa
        v = -x * sa + y * ca
        proj.append((u, v, (x, y)))

    def _agrupar(chave_grupo, chave_ord):
        ordenados = sorted(proj, key=lambda it: it[chave_grupo])
        grupos = []
        for it in ordenados:
            if not grupos or abs(it[chave_grupo] - grupos[-1]["ref"]) > tol:
                grupos.append({"ref": it[chave_grupo], "itens": [it]})
            else:
                g = grupos[-1]
                g["itens"].append(it)
                g["ref"] = sum([k[chave_grupo] for k in g["itens"]]) / float(len(g["itens"]))
        saida = []
        for g in grupos:
            its = sorted(g["itens"], key=lambda it: it[chave_ord])
            saida.append([k[2] for k in its])
        if todas_fileiras or len(saida) <= 1:
            return saida
        refs = [g["ref"] for g in grupos]
        med = sorted(refs)[len(refs) // 2]
        melhor_idx = 0
        melhor_chave = (-len(grupos[0]["itens"]), abs(grupos[0]["ref"] - med))
        for i in range(1, len(grupos)):
            ch = (-len(grupos[i]["itens"]), abs(grupos[i]["ref"] - med))
            if ch < melhor_chave:
                melhor_chave = ch
                melhor_idx = i
        return [saida[melhor_idx]]

    return {
        "fileiras_x": _agrupar(1, 0),
        "fileiras_y": _agrupar(0, 1),
    }


def calcular_view_range_planta_forro(altura_forro_ft):
    """Calcula View Range ideal para Planta de Forro Refletido (RCP) a partir da altura do forro."""
    h = max(2.0 * FT, float(altura_forro_ft or (2.60 * FT)))
    cut_ft = max(1.20 * FT, min(2.10 * FT, h - 0.35 * FT))
    top_ft = h + 0.60 * FT
    depth_ft = h + 1.00 * FT
    return {
        "cut_ft": cut_ft,
        "top_ft": top_ft,
        "depth_ft": depth_ft,
    }


def calcular_desvios_bolhas_nivel(niveis_z_ft, dist_min_papel_mm=7.5, escala_vista=50):
    """Calcula desvios verticais (elbow) para evitar colisao entre bolhas de nivel."""
    if not niveis_z_ft:
        return []
    dist_min_ft = (max(2.0, float(dist_min_papel_mm or 7.5)) / 304.8) * max(1.0, float(escala_vista or 50))
    ordenados = sorted([(k, float(z)) for k, z in niveis_z_ft], key=lambda it: it[1])
    n = len(ordenados)
    z_bub = [it[1] for it in ordenados]

    # Relaxacao iterativa em clusters mantendo o baricentro de niveis colidentes
    for _ in range(40):
        mudou = False
        i = 0
        while i < n - 1:
            if (z_bub[i + 1] - z_bub[i]) < dist_min_ft - 1e-6:
                j = i + 1
                while j < n - 1 and (z_bub[j + 1] - z_bub[j]) < dist_min_ft - 1e-6:
                    j += 1
                tam = j - i + 1
                centro = sum([ordenados[k][1] for k in range(i, j + 1)]) / float(tam)
                z_ini = centro - 0.5 * (tam - 1) * dist_min_ft
                for k in range(tam):
                    alvo = z_ini + k * dist_min_ft
                    if abs(alvo - z_bub[i + k]) > 1e-6:
                        z_bub[i + k] = alvo
                        mudou = True
                i = j + 1
            else:
                i += 1
        if not mudou:
            break

    saida = []
    for i in range(n):
        chave, z_orig = ordenados[i]
        zb = z_bub[i]
        dz = zb - z_orig
        saida.append({
            "id": chave,
            "z_orig_ft": z_orig,
            "z_bolha_ft": zb,
            "dz_ft": dz,
            "precisa_elbow": abs(dz) > 1e-4,
        })
    return saida


def detectar_modo_hospedagem_luminaria(symbol):
    """Detecta hospedagem de um FamilySymbol de luminaria: 'ceiling', 'face' ou 'level'."""
    if symbol is None:
        return "level"
    fam = getattr(symbol, "Family", None)
    if fam is None:
        return "level"
    pt = str(getattr(fam, "FamilyPlacementType", u"") or u"")
    if "WorkPlaneBased" in pt:
        return "face"
    if "OneLevelBasedHosted" in pt:
        try:
            p = fam.get_Parameter(BuiltInParameter.FAMILY_HOSTED_BY)
            if p is not None:
                val = unicode(p.AsValueString() or u"").lower()
                if u"parede" in val or u"wall" in val:
                    return "face"
        except Exception:
            pass
        return "ceiling"
    return "level"


# ==============================================================================
# XAMLS AUTOBIM DE 2 COLUNAS (COM PREVIA AO VIVO)
# ==============================================================================

XAML_FORROS_AMBIENTE = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"Forros por Ambiente + Planta de Forro (RCP)",
    titulo_header=u"Forros por Ambiente",
    subtitulo_header=u"Cria forros em lote com recuo de tabica e gera/ajusta a Planta de Forro Refletido (RCP) do nível.",
    badge_header=u"Modelagem",
    texto_ok=u"Continuar",
    nome_btn_cancel=u"btn_cancel",
    largura=880,
    altura=560,
    largura_preview=340,
    titulo_preview=u"CORTE E VIEW RANGE RCP",
    legenda_preview=u"Em azul, o plano de corte da Planta de Forro olhando para cima.",
    conteudo_esq_xaml=u"""                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="AMBIENTES E TIPO DE FORRO" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Modo de seleção dos ambientes" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_escopo" Margin="0,2,0,8" Height="27"/>
                            <TextBlock Text="Tipo de Forro" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_ceiling" Margin="0,2,0,8" Height="27"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="135"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Nível de referência" Style="{StaticResource FieldLabel}"/>
                                    <ComboBox x:Name="cb_level" Margin="0,2,0,0" Height="27"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Pé-direito (m)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_altura" Margin="0,2,0,0" Height="27" VerticalContentAlignment="Center" Padding="6,0" Text="2,60"/>
                                </StackPanel>
                            </Grid>
                            <Grid Margin="0,10,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="135"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0" VerticalAlignment="Center">
                                    <TextBlock Text="Recuo perimetral para Tabica / Sanca (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBlock Text="Use 0 para encostar na parede (ex.: 2 ou 3 cm para tabica)." FontSize="10.5" Foreground="#64748B" TextWrapping="Wrap"/>
                                </StackPanel>
                                <TextBox Grid.Column="2" x:Name="tb_tabica" Height="27" VerticalAlignment="Center" VerticalContentAlignment="Center" Padding="6,0" Text="0"/>
                            </Grid>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="PLANTA DE FORRO AUTOMÁTICA (RCP)" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_gerar_rcp" Content="Gerar ou ajustar Planta de Forro Refletido do nível" IsChecked="True" Margin="0,0,0,7"/>
                            <Grid Margin="0,0,0,7">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="165"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Prefixo da vista de forro:" Style="{StaticResource FieldLabel}"/>
                                <TextBox Grid.Column="1" x:Name="tb_prefixo_rcp" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="Forro - "/>
                            </Grid>
                            <CheckBox x:Name="ck_abrir_rcp" Content="Abrir a Planta de Forro automaticamente ao concluir" IsChecked="False"/>
                        </StackPanel>
                    </Border>""",
)

XAML_LUMINARIAS_AMBIENTE = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"AutoBIM - Luminárias por Ambiente",
    titulo_header=u"Luminárias por Ambiente",
    subtitulo_header=u"Distribui automaticamente luminárias carregadas no projeto em grade uniforme com detecção de hospedagem.",
    badge_header=u"Modelagem",
    texto_ok=u"Distribuir Luminárias",
    nome_btn_cancel=u"btn_cancel",
    largura=910,
    altura=650,
    largura_preview=345,
    titulo_preview=u"PRÉVIA DA GRADE EM PLANTA",
    legenda_preview=u"Simulação em sala de referência (4,8 × 3,6 m). Na execução real, respeita o contorno e ilhas do ambiente.",
    conteudo_esq_xaml=u"""                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="AMBIENTES E FAMÍLIA DO PROJETO" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Modo de seleção dos ambientes" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_escopo" Margin="0,2,0,8" Height="27"/>
                            <TextBlock Text="Família / Tipo de Luminária (carregadas no projeto)" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_familia" Margin="0,2,0,4" Height="27"/>
                            <TextBlock Text="A hospedagem (Forro, Face ou Nível) é detectada automaticamente." FontSize="10.5" Foreground="#64748B"/>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="DISTRIBUIÇÃO EM GRADE" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Critério de distribuição" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_modo_grade" Margin="0,2,0,8" Height="27"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="Auto"/>
                                    <RowDefinition Height="Auto"/>
                                </Grid.RowDefinitions>
                                <StackPanel Grid.Row="0" Grid.Column="0" Margin="0,0,0,6">
                                    <TextBlock Text="Colunas (X)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_nx" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="2"/>
                                </StackPanel>
                                <StackPanel Grid.Row="0" Grid.Column="2" Margin="0,0,0,6">
                                    <TextBlock Text="Linhas (Y)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_ny" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="2"/>
                                </StackPanel>
                                <StackPanel Grid.Row="1" Grid.Column="0">
                                    <TextBlock Text="Espaçamento máx. X (m)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_espac_x" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="1,80"/>
                                </StackPanel>
                                <StackPanel Grid.Row="1" Grid.Column="2">
                                    <TextBlock Text="Espaçamento máx. Y (m)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_espac_y" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="1,80"/>
                                </StackPanel>
                            </Grid>
                            <Grid Margin="0,8,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="8"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="8"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Margem (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_margem_cm" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="30"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Altura s/ forro (m)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_altura_m" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="2,60"/>
                                </StackPanel>
                                <StackPanel Grid.Column="4">
                                    <TextBlock Text="Rotação (°)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_rot_graus" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="0"/>
                                </StackPanel>
                            </Grid>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="HOSPEDAGEM E DOCUMENTAÇÃO" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_usar_forro" Content="Alinhar / hospedar automaticamente no forro do ambiente" IsChecked="True" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_cotar_auto" Content="Já cotar as luminárias nos eixos X e Y (referência nas paredes)" IsChecked="False" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_tag_auto" Content="Inserir Tags nas luminárias criadas" IsChecked="False"/>
                        </StackPanel>
                    </Border>""",
)

XAML_COTAR_LUMINARIAS = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"AutoBIM - Cotar Luminárias",
    titulo_header=u"Cotar Luminárias",
    subtitulo_header=u"Gera cadeias de cotas nos eixos X e Y referenciadas às faces internas das paredes do ambiente.",
    badge_header=u"Cotas Automáticas",
    texto_ok=u"Cotar Luminárias",
    nome_btn_cancel=u"btn_cancel",
    largura=880,
    altura=540,
    largura_preview=340,
    titulo_preview=u"PRÉVIA DAS COTAS EM PLANTA",
    legenda_preview=u"Em azul, as cadeias de cotas X e Y entre paredes e centros das luminárias.",
    conteudo_esq_xaml=u"""                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="ESCOPO E EIXOS" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Escopo" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_escopo" Margin="0,2,0,8" Height="27"/>
                            <CheckBox x:Name="ck_eixo_x" Content="Cotar eixo horizontal (X)" IsChecked="True" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_eixo_y" Content="Cotar eixo vertical (Y)" IsChecked="True" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_inserir_tags" Content="Inserir Tags de luminária (caso ainda não tenham)" IsChecked="False"/>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="ESTILO E POSICIONAMENTO" Style="{StaticResource SecTitle}"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="165"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="32"/>
                                    <RowDefinition Height="32"/>
                                    <RowDefinition Height="32"/>
                                </Grid.RowDefinitions>
                                <TextBlock Grid.Row="0" Grid.Column="0" Text="Fileiras a cotar:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Row="0" Grid.Column="1" x:Name="cb_modo_fileiras" Height="26" Margin="0,2"/>
                                <TextBlock Grid.Row="1" Grid.Column="0" Text="Afastamento da cota (cm):" Style="{StaticResource FieldLabel}"/>
                                <TextBox Grid.Row="1" Grid.Column="1" x:Name="tb_offset_cm" Height="26" VerticalContentAlignment="Center" Padding="6,0" Margin="0,2" Text="35"/>
                                <TextBlock Grid.Row="2" Grid.Column="0" Text="Tipo de cota linear:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Row="2" Grid.Column="1" x:Name="cb_tipo_cota" Height="26" Margin="0,2"/>
                            </Grid>
                        </StackPanel>
                    </Border>""",
)

XAML_AFASTADOR_BOLHAS = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"AutoBIM - Afastador de Bolhas de Nível",
    titulo_header=u"Afastador de Bolhas de Nível",
    subtitulo_header=u"Aplica desvio automático (elbow) em níveis próximos que colidem em Cortes e Elevações.",
    badge_header=u"Documentação",
    texto_ok=u"Aplicar na Vista",
    nome_btn_cancel=u"btn_cancel",
    largura=860,
    altura=500,
    largura_preview=340,
    titulo_preview=u"DIAGRAMA DE DESVIO (ELBOW)",
    legenda_preview=u"Em azul, os cotovelos criados para impedir sobreposição entre bolhas próximas.",
    conteudo_esq_xaml=u"""                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="AÇÃO E LADO DOS NÍVEIS" Style="{StaticResource SecTitle}"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="165"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <Grid.RowDefinitions>
                                    <RowDefinition Height="32"/>
                                    <RowDefinition Height="32"/>
                                    <RowDefinition Height="32"/>
                                    <RowDefinition Height="32"/>
                                </Grid.RowDefinitions>
                                <TextBlock Grid.Row="0" Grid.Column="0" Text="Ação:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Row="0" Grid.Column="1" x:Name="cb_acao" Height="26" Margin="0,2"/>
                                <TextBlock Grid.Row="1" Grid.Column="0" Text="Extremidade das bolhas:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Row="1" Grid.Column="1" x:Name="cb_lado_bolha" Height="26" Margin="0,2"/>
                                <TextBlock Grid.Row="2" Grid.Column="0" Text="Dist. mínima no papel (mm):" Style="{StaticResource FieldLabel}"/>
                                <TextBox Grid.Row="2" Grid.Column="1" x:Name="tb_dist_min_mm" Height="26" VerticalContentAlignment="Center" Padding="6,0" Margin="0,2" Text="7,5"/>
                                <TextBlock Grid.Row="3" Grid.Column="0" Text="Comprimento cotovelo (mm):" Style="{StaticResource FieldLabel}"/>
                                <TextBox Grid.Row="3" Grid.Column="1" x:Name="tb_recuo_mm" Height="26" VerticalContentAlignment="Center" Padding="6,0" Margin="0,2" Text="10,0"/>
                            </Grid>
                        </StackPanel>
                    </Border>""",
)

XAML_CORTE_PRONTO = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"AutoBIM - Modo Corte Pronto",
    titulo_header=u"Modo Corte Pronto",
    subtitulo_header=u"Pipeline em 1 clique: aplica View Template, cotas verticais, níveis, tags e organiza as bolhas.",
    badge_header=u"Documentação",
    texto_ok=u"Executar Corte Pronto",
    nome_btn_cancel=u"btn_cancel",
    largura=900,
    altura=590,
    largura_preview=345,
    titulo_preview=u"PIPELINE DO CORTE",
    legenda_preview=u"Os elementos destacados em azul serão aplicados em sequência nesta vista.",
    conteudo_esq_xaml=u"""                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="MODELO DE VISTA (OPCIONAL)" Style="{StaticResource SecTitle}"/>
                            <ComboBox x:Name="cb_template" Height="27"/>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="COTAS E NÍVEIS" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_cp_cotas_ext" Content="Cotas Verticais Externas (lajes, forro, telhado + altura total)" IsChecked="True" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_cp_pe_direito" Content="Pé-Direitos Internos por Ambiente" IsChecked="True" Margin="0,0,0,6"/>
                            <CheckBox x:Name="ck_cp_esquadrias" Content="Cotas de Esquadrias (peitoril, altura e boneca)" IsChecked="True" Margin="0,0,0,6"/>
                            <Grid Margin="0,2,0,8">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="155"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Tipo de cota linear:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Column="1" x:Name="cb_cp_dim_type" Height="26"/>
                            </Grid>
                            <CheckBox x:Name="ck_cp_spot_nivel" Content="Cotas de nível no piso, abaixo da tag do ambiente" IsChecked="True" Margin="0,0,0,6"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="155"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" Text="Tipo de cota de nível:" Style="{StaticResource FieldLabel}"/>
                                <ComboBox Grid.Column="1" x:Name="cb_cp_spot_type" Height="26"/>
                            </Grid>
                        </StackPanel>
                    </Border>
                    <Border Style="{StaticResource Card}">
                        <StackPanel>
                            <TextBlock Text="TAGS E ORGANIZAÇÃO" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_cp_tag_amb" Content="Identificar ambientes sem tag" IsChecked="True" Margin="0,0,0,6"/>
                            <TextBlock Text="Tag de ambiente" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_cp_tag_amb" Height="26" Margin="0,0,0,8"/>
                            <CheckBox x:Name="ck_cp_tag_esq" Content="Identificar portas e janelas sem tag" IsChecked="True" Margin="0,0,0,6"/>
                            <TextBlock Text="Tag de porta" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_cp_tag_porta" Height="26" Margin="0,0,0,8"/>
                            <TextBlock Text="Tag de janela" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_cp_tag_janela" Height="26" Margin="0,0,0,8"/>
                            <CheckBox x:Name="ck_cp_bolhas" Content="Afastar bolhas de nível sobrepostas (elbow automático)" IsChecked="True"/>
                        </StackPanel>
                    </Border>""",
)


# ==============================================================================
# HELPERS REVIT COMPARTILHADOS
# ==============================================================================

def _flatten_curve(curve, z):
    dz = z - curve.GetEndPoint(0).Z
    if abs(dz) < 1e-9:
        return curve
    return curve.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, dz)))


def _extrair_poligonos_room_xy(room):
    """Retorna (outer_xy, ilhas_xy) em coordenadas globais (pes)."""
    bopts = SpatialElementBoundaryOptions()
    bopts.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    seg_lists = room.GetBoundarySegments(bopts)
    if not seg_lists or seg_lists.Count == 0:
        return (None, [])

    loops = []
    for sl in seg_lists:
        pts = []
        for seg in sl:
            c = seg.GetCurve()
            p0 = c.GetEndPoint(0)
            pts.append((float(p0.X), float(p0.Y)))
        if len(pts) >= 3:
            area = 0.0
            n = len(pts)
            for i in range(n):
                p = pts[i]
                q = pts[(i + 1) % n]
                area += p[0] * q[1] - q[0] * p[1]
            loops.append((abs(area * 0.5), pts))
    if not loops:
        return (None, [])
    loops.sort(key=lambda it: it[0], reverse=True)
    return (loops[0][1], [it[1] for it in loops[1:]])


def _encontrar_forro_do_ambiente(doc, room, nivel_elev_ft):
    """Encontra o Ceiling sobre o ambiente (pela BB/centro XY acima do nivel)."""
    bb_r = room.get_BoundingBox(None)
    if bb_r is None:
        return None
    cx = (bb_r.Min.X + bb_r.Max.X) * 0.5
    cy = (bb_r.Min.Y + bb_r.Max.Y) * 0.5
    loc = getattr(room, "Location", None)
    if loc is not None and hasattr(loc, "Point") and loc.Point is not None:
        cx = loc.Point.X
        cy = loc.Point.Y

    z_min = nivel_elev_ft + 1.5 * FT
    z_max = nivel_elev_ft + 6.5 * FT
    candidatos = []
    for c in FilteredElementCollector(doc).OfClass(Ceiling).WhereElementIsNotElementType().ToElements():
        bb_c = c.get_BoundingBox(None)
        if bb_c is None:
            continue
        if bb_c.Min.X - 0.1 <= cx <= bb_c.Max.X + 0.1 and bb_c.Min.Y - 0.1 <= cy <= bb_c.Max.Y + 0.1:
            if z_min <= bb_c.Min.Z <= z_max:
                candidatos.append((bb_c.Min.Z, c))
    if not candidatos:
        return None
    candidatos.sort(key=lambda it: it[0])
    return candidatos[0][1]


def _face_inferior_forro(ceiling):
    """Retorna (face, ref, z_ft) da face inferior do forro para hospedagem por face."""
    opts = Options()
    opts.ComputeReferences = True
    opts.DetailLevel = ViewDetailLevel.Fine
    geom = ceiling.get_Geometry(opts)
    if geom is None:
        return (None, None, None)
    melhor = None
    for obj in geom:
        if isinstance(obj, Solid) and obj.Faces.Size > 0:
            for fc in obj.Faces:
                if isinstance(fc, PlanarFace) and fc.FaceNormal.Z < -0.9 and fc.Reference is not None:
                    z_f = fc.Origin.Z
                    if melhor is None or z_f < melhor[2]:
                        melhor = (fc, fc.Reference, z_f)
    return melhor if melhor is not None else (None, None, None)


def _listar_tipos_cota_linear(doc):
    out = []
    for dt in FilteredElementCollector(doc).OfClass(DimensionType).ToElements():
        try:
            if dt.StyleType == DimensionStyleType.Linear:
                out.append(dt)
        except Exception:
            pass
    out.sort(key=lambda d: _elem_name(d).lower())
    return out


def _listar_tipos_spot_elevation(doc):
    out = []
    for st in FilteredElementCollector(doc).OfClass(SpotDimensionType).ToElements():
        try:
            style_type = getattr(st, "StyleType", None)
            if style_type is not None:
                if style_type == DimensionStyleType.SpotElevation:
                    out.append(st)
            elif st.Category is not None and _eid_int(st.Category.Id) == int(BuiltInCategory.OST_SpotElevations):
                out.append(st)
        except Exception:
            pass
    out.sort(key=lambda d: _elem_name(d).lower())
    return out


def _selecionar_ambientes(doc, uidoc, view, modo_idx):
    """modo_idx=0: checklist da vista ativa; modo_idx=1: selecao manual/pre-selecao."""
    if modo_idx == 0:
        todos = [
            r for r in FilteredElementCollector(doc, view.Id)
            .OfCategory(BuiltInCategory.OST_Rooms)
            .WhereElementIsNotElementType()
            .ToElements()
            if isinstance(r, Room) and getattr(r, "Area", 0.0) > 0
        ]
        if not todos:
            forms.alert(u"Nenhum ambiente encontrado na vista ativa.", exitscript=True)
        mapa = {}
        for r in todos:
            ch = u"{}  ({:.1f} m²)".format(_nome_ambiente(r), r.Area * 0.092903)
            mapa[ch] = r
        escs = forms.SelectFromList.show(
            sorted(mapa.keys()),
            title=u"Selecione os Ambientes",
            button_name=u"Confirmar",
            multiselect=True,
        )
        if not escs:
            script.exit()
        return [mapa[k] for k in escs]

    rooms = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if isinstance(el, Room) and getattr(el, "Area", 0.0) > 0:
            rooms.append(el)
    if not rooms:
        with forms.WarningBar(title=u"Selecione os Ambientes e clique em Finish"):
            rooms = revit.pick_elements_by_category(BuiltInCategory.OST_Rooms)
    return [r for r in (rooms or []) if getattr(r, "Area", 0.0) > 0]


# ==============================================================================
# 1. FORROS POR AMBIENTE + PLANTA DE FORRO AUTOMATICA (RCP)
# ==============================================================================

def criar_ou_ajustar_planta_forro_nivel(doc, nivel, altura_forro_ft, prefixo=u"Forro - "):
    """Cria ou atualiza a Planta de Forro Refletido (CeilingPlan) do nivel com View Range."""
    pref = unicode(prefixo or u"Forro - ")
    nome_alvo = u"{}{}".format(pref, unicode(nivel.Name))

    v_existente = None
    for vp in FilteredElementCollector(doc).OfClass(ViewPlan).ToElements():
        try:
            if (not vp.IsTemplate) and vp.ViewType == ViewType.CeilingPlan:
                if unicode(vp.Name) == nome_alvo:
                    v_existente = vp
                    break
        except Exception:
            pass

    if v_existente is None:
        vft = None
        for t in FilteredElementCollector(doc).OfClass(ViewFamilyType).ToElements():
            if t.ViewFamily == ViewFamily.CeilingPlan:
                vft = t
                break
        if vft is None:
            return None
        v_existente = ViewPlan.Create(doc, vft.Id, nivel.Id)
        try:
            v_existente.Name = nome_alvo
        except Exception:
            pass

    vr_vals = calcular_view_range_planta_forro(altura_forro_ft)
    try:
        vr = v_existente.GetViewRange()
        vr.SetLevelId(PlanViewPlane.CutPlane, nivel.Id)
        vr.SetOffset(PlanViewPlane.CutPlane, vr_vals["cut_ft"])
        vr.SetLevelId(PlanViewPlane.TopClipPlane, nivel.Id)
        vr.SetOffset(PlanViewPlane.TopClipPlane, vr_vals["top_ft"])
        vr.SetLevelId(PlanViewPlane.ViewDepthPlane, nivel.Id)
        vr.SetOffset(PlanViewPlane.ViewDepthPlane, vr_vals["depth_ft"])
        v_existente.SetViewRange(vr)
    except Exception:
        pass
    return v_existente


if HAS_REVIT:
    class ForrosAmbienteWindow(forms.WPFWindow):
        def __init__(self, nomes_forros, nomes_niveis, nivel_vista_idx, prefs):
            forms.WPFWindow.__init__(self, XAML_FORROS_AMBIENTE, literal_string=True)
            from Snippets._ui_theme import padronizar_janela
            padronizar_janela(self)
            self.confirmado = False
            self.resultado = {}

            self._cb_escopo = self.FindName("cb_escopo")
            self._cb_ceiling = self.FindName("cb_ceiling")
            self._cb_level = self.FindName("cb_level")
            self._tb_altura = self.FindName("tb_altura")
            self._tb_tabica = self.FindName("tb_tabica")
            self._ck_rcp = self.FindName("ck_gerar_rcp")
            self._tb_pref_rcp = self.FindName("tb_prefixo_rcp")
            self._ck_abrir_rcp = self.FindName("ck_abrir_rcp")

            for item in (
                u"Listar todos os ambientes da vista ativa (Checklist)",
                u"Selecionar ambientes manualmente na planta",
            ):
                self._cb_escopo.Items.Add(item)
            for n in nomes_niveis:
                self._cb_level.Items.Add(n)

            self._cb_escopo.SelectedIndex = max(0, min(1, int(prefs.get("escopo_idx", 0) or 0)))
            ultimo_forro = prefs.get("ceiling", u"")
            idx_forro = nomes_forros.index(ultimo_forro) if ultimo_forro in nomes_forros else 0
            if uis is not None:
                self._sc_ceiling = uis.SearchableCombo.attach_auto(
                    self._cb_ceiling, nomes_forros, placeholder=u"Pesquisar tipo de forro...", initial_index=idx_forro
                )
            else:
                for nf in nomes_forros:
                    self._cb_ceiling.Items.Add(nf)
                self._cb_ceiling.SelectedIndex = idx_forro
                self._sc_ceiling = None

            self._cb_level.SelectedIndex = max(0, min(max(0, len(nomes_niveis) - 1), nivel_vista_idx))
            self._tb_altura.Text = unicode(prefs.get("altura_m", u"2,60"))
            self._tb_tabica.Text = unicode(prefs.get("tabica_cm", u"0"))
            self._ck_rcp.IsChecked = bool(prefs.get("gerar_rcp", True))
            self._tb_pref_rcp.Text = unicode(prefs.get("prefixo_rcp", u"Forro - "))
            self._ck_abrir_rcp.IsChecked = bool(prefs.get("abrir_rcp", False))

            uit.conectar_preview_ao_vivo(
                self,
                self._render,
                controles_texto=(self._tb_altura, self._tb_tabica, self._tb_pref_rcp),
                controles_check=(self._ck_rcp, self._ck_abrir_rcp),
            )

            self.FindName("btn_ok").Click += self.on_ok
            self.FindName("btn_cancel").Click += self.on_cancel

        def _render(self):
            return uit.renderizar_forro_ambiente_png({
                "altura_m": self._tb_altura.Text,
                "tabica_cm": self._tb_tabica.Text,
                "gerar_rcp": bool(self._ck_rcp.IsChecked),
                "abrir_rcp": bool(self._ck_abrir_rcp.IsChecked),
                "prefixo_rcp": self._tb_pref_rcp.Text,
            })

        def on_cancel(self, sender, args):
            self.confirmado = False
            self.Close()

        def on_ok(self, sender, args):
            try:
                altura_m = uit.parse_float_br(self._tb_altura.Text, -1.0)
                tabica_cm = uit.parse_float_br(self._tb_tabica.Text, -1.0)
            except Exception:
                forms.alert(u"Informe valores numéricos válidos para altura e tabica.")
                return
            if altura_m <= 0.5 or altura_m > 15.0:
                forms.alert(u"Informe uma altura de forro válida (0,5 a 15 m).")
                return
            if tabica_cm < 0 or tabica_cm > 50:
                forms.alert(u"O recuo de tabica deve estar entre 0 e 50 cm.")
                return
            ceil_idx = self._sc_ceiling.selected_index() if self._sc_ceiling is not None else self._cb_ceiling.SelectedIndex
            if ceil_idx < 0:
                forms.alert(u"Selecione o tipo de forro.")
                return
            self.resultado = {
                "escopo_idx": max(0, self._cb_escopo.SelectedIndex),
                "ceiling_idx": ceil_idx,
                "level_idx": max(0, self._cb_level.SelectedIndex),
                "altura_m": altura_m,
                "tabica_cm": tabica_cm,
                "gerar_rcp": bool(self._ck_rcp.IsChecked),
                "prefixo_rcp": unicode(self._tb_pref_rcp.Text or u"Forro - "),
                "abrir_rcp": bool(self._ck_abrir_rcp.IsChecked),
            }
            self.confirmado = True
            self.Close()


# ==============================================================================
# 2. LUMINARIAS POR AMBIENTE (FAMILIAS CARREGADAS NO PROJETO)
# ==============================================================================

if HAS_REVIT:
    class LuminariasAmbienteWindow(forms.WPFWindow):
        def __init__(self, nomes_fams, prefs):
            forms.WPFWindow.__init__(self, XAML_LUMINARIAS_AMBIENTE, literal_string=True)
            from Snippets._ui_theme import padronizar_janela
            padronizar_janela(self)
            self.confirmado = False
            self.resultado = {}

            self._cb_escopo = self.FindName("cb_escopo")
            self._cb_fam = self.FindName("cb_familia")
            self._cb_modo = self.FindName("cb_modo_grade")
            self._tb_nx = self.FindName("tb_nx")
            self._tb_ny = self.FindName("tb_ny")
            self._tb_ex = self.FindName("tb_espac_x")
            self._tb_ey = self.FindName("tb_espac_y")
            self._tb_marg = self.FindName("tb_margem_cm")
            self._tb_alt = self.FindName("tb_altura_m")
            self._tb_rot = self.FindName("tb_rot_graus")
            self._ck_forro = self.FindName("ck_usar_forro")
            self._ck_cotar = self.FindName("ck_cotar_auto")
            self._ck_tag = self.FindName("ck_tag_auto")

            for it in (
                u"Listar ambientes da vista ativa (Checklist)",
                u"Selecionar ambientes manualmente na planta",
            ):
                self._cb_escopo.Items.Add(it)
            self._cb_escopo.SelectedIndex = max(0, min(1, int(prefs.get("lum_escopo", 0) or 0)))

            ultimo_fam = prefs.get("lum_familia", u"")
            idx_fam = nomes_fams.index(ultimo_fam) if ultimo_fam in nomes_fams else 0
            if uis is not None:
                self._sc_fam = uis.SearchableCombo.attach_auto(
                    self._cb_fam, nomes_fams, placeholder=u"Pesquisar família de luminária...", initial_index=idx_fam
                )
            else:
                for nf in nomes_fams:
                    self._cb_fam.Items.Add(nf)
                self._cb_fam.SelectedIndex = idx_fam
                self._sc_fam = None

            for m in (
                u"Quantidade fixa (Colunas × Linhas)",
                u"Por espaçamento máximo entre luminárias (m)",
            ):
                self._cb_modo.Items.Add(m)
            self._cb_modo.SelectedIndex = max(0, min(1, int(prefs.get("lum_modo_grade", 0) or 0)))

            self._tb_nx.Text = unicode(prefs.get("lum_nx", u"2"))
            self._tb_ny.Text = unicode(prefs.get("lum_ny", u"2"))
            self._tb_ex.Text = unicode(prefs.get("lum_ex", u"1,80"))
            self._tb_ey.Text = unicode(prefs.get("lum_ey", u"1,80"))
            self._tb_marg.Text = unicode(prefs.get("lum_marg", u"30"))
            self._tb_alt.Text = unicode(prefs.get("lum_alt", u"2,60"))
            self._tb_rot.Text = unicode(prefs.get("lum_rot", u"0"))
            self._ck_forro.IsChecked = bool(prefs.get("lum_forro", True))
            self._ck_cotar.IsChecked = bool(prefs.get("lum_cotar", False))
            self._ck_tag.IsChecked = bool(prefs.get("lum_tag", False))

            uit.conectar_preview_ao_vivo(
                self,
                self._render,
                controles_texto=(self._tb_nx, self._tb_ny, self._tb_ex, self._tb_ey, self._tb_marg, self._tb_rot),
                controles_combo=(self._cb_modo,),
                controles_check=(self._ck_forro, self._ck_cotar, self._ck_tag),
            )

            self.FindName("btn_ok").Click += self.on_ok
            self.FindName("btn_cancel").Click += self.on_cancel

        def _render(self):
            return uit.renderizar_luminarias_ambiente_png({
                "modo_grade": max(0, self._cb_modo.SelectedIndex),
                "nx": self._tb_nx.Text,
                "ny": self._tb_ny.Text,
                "espac_x_m": self._tb_ex.Text,
                "espac_y_m": self._tb_ey.Text,
                "margem_cm": self._tb_marg.Text,
                "rot_graus": self._tb_rot.Text,
                "usar_forro": bool(self._ck_forro.IsChecked),
                "cotar_auto": bool(self._ck_cotar.IsChecked),
                "tag_auto": bool(self._ck_tag.IsChecked),
            })

        def on_cancel(self, sender, args):
            self.confirmado = False
            self.Close()

        def on_ok(self, sender, args):
            fam_idx = self._sc_fam.selected_index() if self._sc_fam is not None else self._cb_fam.SelectedIndex
            if fam_idx < 0:
                forms.alert(u"Selecione uma família de luminária carregada no projeto.")
                return
            self.resultado = {
                "escopo_idx": max(0, self._cb_escopo.SelectedIndex),
                "fam_idx": fam_idx,
                "modo_grade": max(0, self._cb_modo.SelectedIndex),
                "nx": max(1, int(uit.parse_float_br(self._tb_nx.Text, 2))),
                "ny": max(1, int(uit.parse_float_br(self._tb_ny.Text, 2))),
                "espac_x_m": max(0.4, uit.parse_float_br(self._tb_ex.Text, 1.8)),
                "espac_y_m": max(0.4, uit.parse_float_br(self._tb_ey.Text, 1.8)),
                "margem_cm": max(0.0, uit.parse_float_br(self._tb_marg.Text, 30.0)),
                "altura_m": max(0.5, uit.parse_float_br(self._tb_alt.Text, 2.6)),
                "rot_graus": uit.parse_float_br(self._tb_rot.Text, 0.0),
                "usar_forro": bool(self._ck_forro.IsChecked),
                "cotar_auto": bool(self._ck_cotar.IsChecked),
                "tag_auto": bool(self._ck_tag.IsChecked),
            }
            self.confirmado = True
            self.Close()


def _inserir_luminaria(doc, symbol, nivel, pt_xy, z_fallback_ft, ceiling, face_info, modo_hosp):
    """Insere FamilyInstance de luminaria respeitando hospedagem (Forro, Face ou Nivel)."""
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()

    x, y = float(pt_xy[0]), float(pt_xy[1])
    if modo_hosp == "ceiling" and ceiling is not None:
        z_ins = face_info[2] if (face_info is not None and face_info[2] is not None) else z_fallback_ft
        return doc.Create.NewFamilyInstance(XYZ(x, y, z_ins), symbol, ceiling, StructuralType.NonStructural)

    if modo_hosp == "face" and face_info is not None and face_info[1] is not None:
        return doc.Create.NewFamilyInstance(face_info[1], XYZ(x, y, face_info[2]), XYZ.BasisX, symbol)

    inst = doc.Create.NewFamilyInstance(XYZ(x, y, nivel.Elevation), symbol, nivel, StructuralType.NonStructural)
    if inst is not None:
        off_ft = z_fallback_ft - nivel.Elevation
        for bip in (
            BuiltInParameter.INSTANCE_ELEVATION_PARAM,
            BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM,
        ):
            try:
                p = inst.get_Parameter(bip)
                if p is not None and not p.IsReadOnly:
                    p.Set(off_ft)
                    break
            except Exception:
                pass
    return inst


def _ref_centro_luminaria(inst, eixo):
    """Retorna Reference central da luminaria (eixo='x' -> CenterLeftRight, 'y' -> CenterFrontBack)."""
    if inst is None:
        return None
    tipo = (
        FamilyInstanceReferenceType.CenterLeftRight
        if eixo == "x"
        else FamilyInstanceReferenceType.CenterFrontBack
    )
    try:
        refs = inst.GetReferences(tipo)
        if refs and refs.Count > 0:
            return refs[0]
    except Exception:
        pass
    try:
        refs = inst.GetReferences(FamilyInstanceReferenceType.StrongReference)
        if refs and refs.Count > 0:
            return refs[0]
    except Exception:
        pass
    return None


def _paredes_referencias_por_eixo(doc, room, eixo, coord_ref_xy):
    """Encontra as duas faces internas opostas das paredes do ambiente no eixo X ou Y."""
    bopts = SpatialElementBoundaryOptions()
    bopts.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    seg_lists = room.GetBoundarySegments(bopts)
    if not seg_lists:
        return (None, None)

    bb_r = room.get_BoundingBox(None)
    if bb_r is None:
        return (None, None)
    cx, cy = float(coord_ref_xy[0]), float(coord_ref_xy[1])
    dir_alvo = XYZ.BasisX if eixo == "x" else XYZ.BasisY
    melhor_lo = None
    melhor_hi = None

    vistos = set()
    for sl in seg_lists:
        for seg in sl:
            wid = _eid_int(seg.ElementId)
            if wid < 0 or wid in vistos:
                continue
            vistos.add(wid)
            wl = doc.GetElement(seg.ElementId)
            if not isinstance(wl, Wall):
                continue
            try:
                crv = wl.Location.Curve
                if not isinstance(crv, Line):
                    continue
                wdir = XYZ(crv.Direction.X, crv.Direction.Y, 0.0).Normalize()
                # Parede perpendicular ao eixo da cota
                if abs(wdir.DotProduct(dir_alvo)) > 0.25:
                    continue
                opts = Options()
                opts.ComputeReferences = True
                geom = wl.get_Geometry(opts)
                if geom is None:
                    continue
                for obj in geom:
                    if not isinstance(obj, Solid) or obj.Faces.Size == 0:
                        continue
                    for fc in obj.Faces:
                        if not isinstance(fc, PlanarFace) or fc.Reference is None:
                            continue
                        if abs(fc.FaceNormal.DotProduct(dir_alvo)) < 0.9:
                            continue
                        pos = fc.Origin.X if eixo == "x" else fc.Origin.Y
                        ref_pos = cx if eixo == "x" else cy
                        dist = pos - ref_pos
                        if dist < 0.0:
                            if melhor_lo is None or abs(dist) < abs(melhor_lo[0] - ref_pos):
                                melhor_lo = (pos, fc.Reference)
                        elif dist > 0.0:
                            if melhor_hi is None or abs(dist) < abs(melhor_hi[0] - ref_pos):
                                melhor_hi = (pos, fc.Reference)
            except Exception:
                continue
    return (melhor_lo, melhor_hi)


def _cotar_luminarias_em_ambiente(doc, view, room, luminarias, op, dim_type=None):
    """Cota luminarias de um ambiente nos eixos X e/ou Y referenciando as paredes."""
    if not luminarias:
        return 0
    pts_map = []
    for inst in luminarias:
        loc = getattr(inst, "Location", None)
        if loc is None or not hasattr(loc, "Point") or loc.Point is None:
            continue
        p = loc.Point
        pts_map.append((inst, (float(p.X), float(p.Y)), float(p.Z)))
    if not pts_map:
        return 0

    todas = bool(op.get("todas_fileiras", False))
    offset_ft = max(5.0, float(op.get("offset_cm", 35.0) or 35.0)) * CM
    grp = agrupar_pontos_para_cotas_xy([it[1] for it in pts_map], eixo_rad=0.0, tol_ft=0.25, todas_fileiras=todas)

    def _inst_por_xy(xy):
        for inst, pxy, _ in pts_map:
            if abs(pxy[0] - xy[0]) < 1e-3 and abs(pxy[1] - xy[1]) < 1e-3:
                return inst
        return None

    z_ref = pts_map[0][2]
    criadas = 0
    if op.get("eixo_x", True):
        for row in grp["fileiras_x"]:
            if not row:
                continue
            y_avg = sum([p[1] for p in row]) / float(len(row))
            x_avg = sum([p[0] for p in row]) / float(len(row))
            lo, hi = _paredes_referencias_por_eixo(doc, room, "x", (x_avg, y_avg))
            arr = ReferenceArray()
            if lo is not None:
                arr.Append(lo[1])
            for pxy in row:
                rf = _ref_centro_luminaria(_inst_por_xy(pxy), "x")
                if rf is not None:
                    arr.Append(rf)
            if hi is not None:
                arr.Append(hi[1])
            if arr.Size >= 2:
                x0 = lo[0] if lo is not None else row[0][0] - 1.0
                x1 = hi[0] if hi is not None else row[-1][0] + 1.0
                ln = Line.CreateBound(XYZ(x0, y_avg + offset_ft, z_ref), XYZ(x1, y_avg + offset_ft, z_ref))
                try:
                    if dim_type is not None:
                        doc.Create.NewDimension(view, ln, arr, dim_type)
                    else:
                        doc.Create.NewDimension(view, ln, arr)
                    criadas += 1
                except Exception:
                    pass

    if op.get("eixo_y", True):
        for col in grp["fileiras_y"]:
            if not col:
                continue
            x_avg = sum([p[0] for p in col]) / float(len(col))
            y_avg = sum([p[1] for p in col]) / float(len(col))
            lo, hi = _paredes_referencias_por_eixo(doc, room, "y", (x_avg, y_avg))
            arr = ReferenceArray()
            if lo is not None:
                arr.Append(lo[1])
            for pxy in col:
                rf = _ref_centro_luminaria(_inst_por_xy(pxy), "y")
                if rf is not None:
                    arr.Append(rf)
            if hi is not None:
                arr.Append(hi[1])
            if arr.Size >= 2:
                y0 = lo[0] if lo is not None else col[0][1] - 1.0
                y1 = hi[0] if hi is not None else col[-1][1] + 1.0
                ln = Line.CreateBound(XYZ(x_avg + offset_ft, y0, z_ref), XYZ(x_avg + offset_ft, y1, z_ref))
                try:
                    if dim_type is not None:
                        doc.Create.NewDimension(view, ln, arr, dim_type)
                    else:
                        doc.Create.NewDimension(view, ln, arr)
                    criadas += 1
                except Exception:
                    pass

    return criadas


def _inserir_tag_elemento(doc, view, el, offset_x=0.35, offset_y=0.35):
    try:
        loc = getattr(el, "Location", None)
        if loc is None or not hasattr(loc, "Point") or loc.Point is None:
            return False
        pt = loc.Point + XYZ(offset_x, offset_y, 0.0)
        rf = Reference(el)
        IndependentTag.Create(doc, view.Id, rf, False, TagMode.TM_ADDBY_CATEGORY, TagOrientation.Horizontal, pt)
        return True
    except Exception:
        return False


def run_luminarias_por_ambiente():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView

    if not isinstance(view, ViewPlan):
        forms.alert(u"Execute este comando em uma Planta de Piso ou Planta de Forro (RCP).", title=u"Vista Inválida", exitscript=True)

    syms = list(
        FilteredElementCollector(doc)
        .OfCategory(BuiltInCategory.OST_LightingFixtures)
        .OfClass(FamilySymbol)
        .ToElements()
    )
    if not syms:
        forms.alert(
            u"Nenhuma família de Luminária (OST_LightingFixtures) está carregada neste projeto.\n\n"
            u"Carregue uma família de luminária no Revit (ou pela Biblioteca AutoBIM) e execute novamente.",
            title=u"Luminárias por Ambiente",
            exitscript=True,
        )

    mapa_hosp = {"ceiling": u"Forro", "face": u"Face", "level": u"Nível"}
    syms.sort(key=lambda s: (unicode(s.FamilyName).lower(), _elem_name(s).lower()))
    nomes_fams = [
        u"{} — {} [{}]".format(unicode(s.FamilyName), _elem_name(s), mapa_hosp.get(detectar_modo_hospedagem_luminaria(s), u"Nível"))
        for s in syms
    ]

    prefs = _carregar_prefs()
    win = LuminariasAmbienteWindow(nomes_fams, prefs)
    win.ShowDialog()
    if not win.confirmado:
        script.exit()

    op = win.resultado
    symbol = syms[op["fam_idx"]]
    modo_hosp = detectar_modo_hospedagem_luminaria(symbol)

    _salvar_prefs({
        "lum_escopo": op["escopo_idx"],
        "lum_familia": nomes_fams[op["fam_idx"]],
        "lum_modo_grade": op["modo_grade"],
        "lum_nx": unicode(op["nx"]),
        "lum_ny": unicode(op["ny"]),
        "lum_ex": unicode(op["espac_x_m"]).replace(".", ","),
        "lum_ey": unicode(op["espac_y_m"]).replace(".", ","),
        "lum_marg": unicode(int(round(op["margem_cm"]))),
        "lum_alt": unicode(op["altura_m"]).replace(".", ","),
        "lum_rot": unicode(op["rot_graus"]).replace(".", ","),
        "lum_forro": op["usar_forro"],
        "lum_cotar": op["cotar_auto"],
        "lum_tag": op["tag_auto"],
    })

    rooms = _selecionar_ambientes(doc, uidoc, view, op["escopo_idx"])
    if not rooms:
        forms.alert(u"Nenhum ambiente válido selecionado.", exitscript=True)

    criadas = 0
    cotas_criadas = 0
    tags_criadas = 0
    erros = 0
    dim_types = _listar_tipos_cota_linear(doc) if op["cotar_auto"] else []
    dim_t = dim_types[0] if dim_types else None

    with Transaction(doc, u"AutoBIM - Luminárias por Ambiente") as t:
        t.Start()
        for room in rooms:
            try:
                outer_xy, ilhas_xy = _extrair_poligonos_room_xy(room)
                if not outer_xy:
                    continue
                nivel = doc.GetElement(room.LevelId)
                if nivel is None:
                    continue
                ceiling = _encontrar_forro_do_ambiente(doc, room, nivel.Elevation) if op["usar_forro"] else None
                face_info = _face_inferior_forro(ceiling) if ceiling is not None else None
                z_fallback = (
                    face_info[2]
                    if (face_info is not None and face_info[2] is not None)
                    else (nivel.Elevation + op["altura_m"] * FT)
                )

                grade = calcular_grade_luminarias_poligono(
                    outer_xy,
                    ilhas_xy=ilhas_xy,
                    modo_grade="espacamento" if op["modo_grade"] == 1 else "nxm",
                    nx=op["nx"],
                    ny=op["ny"],
                    espac_x_ft=op["espac_x_m"] * FT,
                    espac_y_ft=op["espac_y_m"] * FT,
                    recuo_borda_ft=op["margem_cm"] * CM,
                    rotacao_graus=op["rot_graus"],
                )
                lums_room = []
                for pxy in grade["pontos"]:
                    inst = _inserir_luminaria(doc, symbol, nivel, pxy, z_fallback, ceiling, face_info, modo_hosp)
                    if inst is not None:
                        lums_room.append(inst)
                        criadas += 1
                        if op["tag_auto"]:
                            if _inserir_tag_elemento(doc, view, inst):
                                tags_criadas += 1
                if op["cotar_auto"] and lums_room:
                    cotas_criadas += _cotar_luminarias_em_ambiente(
                        doc,
                        view,
                        room,
                        lums_room,
                        {"eixo_x": True, "eixo_y": True, "todas_fileiras": False, "offset_cm": 35.0},
                        dim_type=dim_t,
                    )
            except Exception:
                erros += 1
        t.Commit()

    msg = u"Concluído!\n\n✔ Luminárias inseridas: {}\n✔ Hospedagem detectada: {}".format(
        criadas, mapa_hosp.get(modo_hosp, u"Nível")
    )
    if op["cotar_auto"]:
        msg += u"\n✔ Linhas de cota criadas: {}".format(cotas_criadas)
    if op["tag_auto"]:
        msg += u"\n✔ Tags criadas: {}".format(tags_criadas)
    if erros:
        msg += u"\n✘ Ambientes com erro: {}".format(erros)
    forms.alert(msg, title=u"Luminárias por Ambiente", warn_icon=False)


# ==============================================================================
# 3. COTAR LUMINARIAS
# ==============================================================================

if HAS_REVIT:
    class CotarLuminariasWindow(forms.WPFWindow):
        def __init__(self, nomes_dim, prefs):
            forms.WPFWindow.__init__(self, XAML_COTAR_LUMINARIAS, literal_string=True)
            from Snippets._ui_theme import padronizar_janela
            padronizar_janela(self)
            self.confirmado = False
            self.resultado = {}

            self._cb_escopo = self.FindName("cb_escopo")
            self._ck_x = self.FindName("ck_eixo_x")
            self._ck_y = self.FindName("ck_eixo_y")
            self._cb_fil = self.FindName("cb_modo_fileiras")
            self._tb_off = self.FindName("tb_offset_cm")
            self._cb_dt = self.FindName("cb_tipo_cota")
            self._ck_tags = self.FindName("ck_inserir_tags")

            for it in (
                u"Todos os ambientes da vista ativa",
                u"Selecionar ambientes manualmente",
            ):
                self._cb_escopo.Items.Add(it)
            self._cb_escopo.SelectedIndex = max(0, min(1, int(prefs.get("cl_escopo", 0) or 0)))

            for it in (u"Fileira / coluna principal", u"Todas as fileiras e colunas"):
                self._cb_fil.Items.Add(it)
            self._cb_fil.SelectedIndex = max(0, min(1, int(prefs.get("cl_todas", 0) or 0)))

            idx_dt = max(0, min(max(0, len(nomes_dim) - 1), int(prefs.get("cl_dt", 0) or 0)))
            self._sc_dt = uis.SearchableCombo.attach_auto(
                self._cb_dt, nomes_dim, placeholder=u"Pesquisar estilo de cota...", initial_index=idx_dt
            )

            self._ck_x.IsChecked = bool(prefs.get("cl_x", True))
            self._ck_y.IsChecked = bool(prefs.get("cl_y", True))
            self._tb_off.Text = unicode(prefs.get("cl_off", u"35"))
            self._ck_tags.IsChecked = bool(prefs.get("cl_tags", False))

            uit.conectar_preview_ao_vivo(
                self,
                self._render,
                controles_texto=(self._tb_off,),
                controles_combo=(self._cb_fil,),
                controles_check=(self._ck_x, self._ck_y, self._ck_tags),
            )

            self.FindName("btn_ok").Click += self.on_ok
            self.FindName("btn_cancel").Click += self.on_cancel

        def _render(self):
            return uit.renderizar_cotar_luminarias_png({
                "eixo_x": bool(self._ck_x.IsChecked),
                "eixo_y": bool(self._ck_y.IsChecked),
                "todas_fileiras": (self._cb_fil.SelectedIndex == 1),
                "offset_cm": self._tb_off.Text,
                "inserir_tags": bool(self._ck_tags.IsChecked),
            })

        def on_cancel(self, sender, args):
            self.confirmado = False
            self.Close()

        def on_ok(self, sender, args):
            if not (self._ck_x.IsChecked or self._ck_y.IsChecked or self._ck_tags.IsChecked):
                forms.alert(u"Marque ao menos um eixo de cota ou a opção de Tags.")
                return
            if (self._ck_x.IsChecked or self._ck_y.IsChecked) and self._sc_dt.sem_selecao():
                forms.alert(u"Selecione um estilo de cota. Ajuste ou limpe a pesquisa.")
                return
            self.resultado = {
                "escopo_idx": max(0, self._cb_escopo.SelectedIndex),
                "eixo_x": bool(self._ck_x.IsChecked),
                "eixo_y": bool(self._ck_y.IsChecked),
                "todas_fileiras": (self._cb_fil.SelectedIndex == 1),
                "offset_cm": max(5.0, uit.parse_float_br(self._tb_off.Text, 35.0)),
                "dt_idx": self._sc_dt.selected_index(),
                "inserir_tags": bool(self._ck_tags.IsChecked),
            }
            self.confirmado = True
            self.Close()


def run_cotar_luminarias():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView
    if not isinstance(view, ViewPlan):
        forms.alert(u"Execute este comando em uma Planta de Piso ou Planta de Forro (RCP).", title=u"Vista Inválida", exitscript=True)

    dim_types = _listar_tipos_cota_linear(doc)
    nomes_dim = [_elem_name(dt) for dt in dim_types] or [u"(Padrão do projeto)"]
    prefs = _carregar_prefs()
    win = CotarLuminariasWindow(nomes_dim, prefs)
    win.ShowDialog()
    if not win.confirmado:
        script.exit()
    op = win.resultado
    preferencias = {
        "cl_escopo": op["escopo_idx"],
        "cl_x": op["eixo_x"],
        "cl_y": op["eixo_y"],
        "cl_todas": 1 if op["todas_fileiras"] else 0,
        "cl_off": unicode(int(round(op["offset_cm"]))),
        "cl_tags": op["inserir_tags"],
    }
    if op["dt_idx"] >= 0:
        preferencias["cl_dt"] = op["dt_idx"]
    _salvar_prefs(preferencias)

    rooms = _selecionar_ambientes(doc, uidoc, view, op["escopo_idx"])
    lums = list(
        FilteredElementCollector(doc, view.Id)
        .OfCategory(BuiltInCategory.OST_LightingFixtures)
        .WhereElementIsNotElementType()
        .ToElements()
    )
    if not lums:
        forms.alert(u"Nenhuma luminária visível encontrada nesta vista.", exitscript=True)

    dim_t = dim_types[op["dt_idx"]] if 0 <= op["dt_idx"] < len(dim_types) else None
    tagged_ids = set()
    if op["inserir_tags"]:
        for tg in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag).ToElements():
            try:
                for eid in tg.GetTaggedLocalElementIds():
                    tagged_ids.add(_eid_int(eid))
            except Exception:
                pass

    cotas = 0
    tags = 0
    with Transaction(doc, u"AutoBIM - Cotar Luminárias") as t:
        t.Start()
        for room in rooms:
            outer_xy, _ = _extrair_poligonos_room_xy(room)
            if not outer_xy:
                continue
            lums_room = []
            for el in lums:
                loc = getattr(el, "Location", None)
                if loc is None or not hasattr(loc, "Point") or loc.Point is None:
                    continue
                if ponto_em_poligono_2d((loc.Point.X, loc.Point.Y), outer_xy):
                    lums_room.append(el)
            if not lums_room:
                continue
            cotas += _cotar_luminarias_em_ambiente(doc, view, room, lums_room, op, dim_type=dim_t)
            if op["inserir_tags"]:
                for el in lums_room:
                    if _eid_int(el.Id) not in tagged_ids:
                        if _inserir_tag_elemento(doc, view, el):
                            tags += 1
                            tagged_ids.add(_eid_int(el.Id))
        t.Commit()

    forms.alert(
        u"Concluído!\n\n✔ Linhas de cota criadas: {}\n✔ Tags criadas: {}".format(cotas, tags),
        title=u"Cotar Luminárias",
        warn_icon=False,
    )


# ==============================================================================
# 4. AFASTADOR DE BOLHAS DE NIVEL (ELBOW AUTOMATICO)
# ==============================================================================

if HAS_REVIT:
    class AfastadorBolhasWindow(forms.WPFWindow):
        def __init__(self, prefs):
            forms.WPFWindow.__init__(self, XAML_AFASTADOR_BOLHAS, literal_string=True)
            from Snippets._ui_theme import padronizar_janela
            padronizar_janela(self)
            self.confirmado = False
            self.resultado = {}

            self._cb_acao = self.FindName("cb_acao")
            self._cb_lado = self.FindName("cb_lado_bolha")
            self._tb_dist = self.FindName("tb_dist_min_mm")
            self._tb_rec = self.FindName("tb_recuo_mm")

            for it in (u"Afastar bolhas sobrepostas (criar cotovelo)", u"Restaurar alinhamento original"):
                self._cb_acao.Items.Add(it)
            self._cb_acao.SelectedIndex = max(0, min(1, int(prefs.get("ab_reset", 0) or 0)))

            for it in (u"Automático (lados com bolha visível)", u"Somente direita", u"Somente esquerda", u"Ambos os lados"):
                self._cb_lado.Items.Add(it)
            self._cb_lado.SelectedIndex = max(0, min(3, int(prefs.get("ab_lado", 0) or 0)))

            self._tb_dist.Text = unicode(prefs.get("ab_dist", u"7,5"))
            self._tb_rec.Text = unicode(prefs.get("ab_rec", u"10,0"))

            uit.conectar_preview_ao_vivo(
                self,
                self._render,
                controles_texto=(self._tb_dist, self._tb_rec),
                controles_combo=(self._cb_acao, self._cb_lado),
            )

            self.FindName("btn_ok").Click += self.on_ok
            self.FindName("btn_cancel").Click += self.on_cancel

        def _render(self):
            return uit.renderizar_afastador_bolhas_png({
                "lado_bolha": max(0, self._cb_lado.SelectedIndex),
                "dist_min_mm": self._tb_dist.Text,
                "recuo_mm": self._tb_rec.Text,
                "modo_reset": (self._cb_acao.SelectedIndex == 1),
            })

        def on_cancel(self, sender, args):
            self.confirmado = False
            self.Close()

        def on_ok(self, sender, args):
            self.resultado = {
                "modo_reset": (self._cb_acao.SelectedIndex == 1),
                "lado_bolha": max(0, self._cb_lado.SelectedIndex),
                "dist_min_mm": max(2.0, uit.parse_float_br(self._tb_dist.Text, 7.5)),
                "recuo_mm": max(3.0, uit.parse_float_br(self._tb_rec.Text, 10.0)),
            }
            self.confirmado = True
            self.Close()


def _validar_vista_bolhas(view):
    if view is None:
        raise ValueError(u"Nenhuma vista ativa no documento.")
    if HAS_REVIT and "ViewSection" in globals() and not isinstance(view, ViewSection):
        raise ValueError(u"Abra um Corte ou Elevação para organizar as bolhas de nível.")


def _ends_alvo_bolhas(lado_bolha):
    # 1 = somente direita (End1), 2 = somente esquerda (End0);
    # 0 (automatico) e 3 (ambos) tratam os dois lados com bolha visivel.
    if int(lado_bolha or 0) == 1:
        return (DatumEnds.End1,)
    if int(lado_bolha or 0) == 2:
        return (DatumEnds.End0,)
    return (DatumEnds.End0, DatumEnds.End1)


def _xyz_lista(pt):
    if pt is None:
        return None
    return [round(float(pt.X), 9), round(float(pt.Y), 9), round(float(pt.Z), 9)]



def _nome_elemento(el):
    """Nome do elemento sem depender de el.Name.

    Em alguns tipos (ex.: WallType) o acesso a .Name levanta
    AttributeError no IronPython, e getattr(el, "Name", u"") mascara a
    falha devolvendo "". Tenta, nesta ordem: Element.Name.__get__,
    el.Name e os parametros ALL_MODEL_TYPE_NAME/SYMBOL_NAME_PARAM.
    """
    if el is None:
        return u""
    if Element is not None:
        try:
            val = Element.Name.__get__(el)
            if val:
                return unicode(val)
        except Exception:
            pass
    try:
        val = getattr(el, "Name", None)
        if val:
            return unicode(val)
    except Exception:
        pass
    if BuiltInParameter is not None:
        for bip in (BuiltInParameter.ALL_MODEL_TYPE_NAME,
                    BuiltInParameter.SYMBOL_NAME_PARAM):
            try:
                p = el.get_Parameter(bip)
                if p and p.HasValue and p.AsString():
                    return unicode(p.AsString())
            except Exception:
                pass
    return u""


def planejar_afastador_bolhas(doc, view, dist_min_mm=7.5, recuo_mm=10.0, lado_bolha=0, modo_reset=False):
    """Planeja o afastamento de bolhas sem tocar no modelo (somente leitura).

    Devolve itens acionaveis por nivel/extremidade, resumo, o estado
    relevante para o hash da previa MCP e a coleta interna ("_coleta")
    usada por aplicar_plano_bolhas. Valida ViewSection como a UI.
    """
    _validar_vista_bolhas(view)
    dist_min_mm = max(2.0, float(dist_min_mm or 7.5))
    recuo_mm = max(3.0, float(recuo_mm or 10.0))
    lado_bolha = int(lado_bolha or 0)
    modo_reset = bool(modo_reset)
    escala = max(1.0, float(getattr(view, "Scale", 50) or 50))
    recuo_ft = (recuo_mm * MM) * escala

    levels = list(FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements())
    pares = [(lvl, float(lvl.Elevation)) for lvl in levels]
    desvios = calcular_desvios_bolhas_nivel(
        pares, dist_min_papel_mm=dist_min_mm, escala_vista=escala)
    ends_alvo = _ends_alvo_bolhas(lado_bolha)
    rdir = view.RightDirection

    itens = []
    coleta = []
    estado_niveis = []
    estado_extremidades = []
    ignoradas = 0
    for item in desvios:
        lvl = item["id"]
        lvl_id = _eid_int(lvl.Id)
        nome = _elem_name(lvl)
        elevacao_ft = float(lvl.Elevation)
        estado_niveis.append([lvl_id, round(elevacao_ft, 9)])
        dz = 0.0 if modo_reset else float(item["dz_ft"])
        for end in ends_alvo:
            lado = u"esquerda" if end == DatumEnds.End0 else u"direita"
            visivel = False
            pt_end = None
            sinal = -1.0 if end == DatumEnds.End0 else 1.0
            leader = None
            try:
                visivel = bool(lvl.IsBubbleVisibleInView(end, view))
                if visivel:
                    crvs = lvl.GetCurvesInView(DatumExtentType.ViewSpecific, view)
                    if crvs and crvs.Count > 0:
                        crv = crvs[0]
                        p0 = crv.GetEndPoint(0)
                        p1 = crv.GetEndPoint(1)
                        d0 = (p0 - view.Origin).DotProduct(rdir)
                        d1 = (p1 - view.Origin).DotProduct(rdir)
                        if d0 <= d1:
                            pt_end = p0 if end == DatumEnds.End0 else p1
                        else:
                            pt_end = p1 if end == DatumEnds.End0 else p0
                    leader = lvl.GetLeader(end, view)
            except Exception:
                visivel = False
                pt_end = None
                leader = None
            estado_extremidades.append([
                lvl_id, lado, visivel, _xyz_lista(pt_end),
                leader is not None,
                _xyz_lista(getattr(leader, "Elbow", None)) if leader is not None else None,
                _xyz_lista(getattr(leader, "End", None)) if leader is not None else None,
            ])
            if not visivel or pt_end is None:
                ignoradas += 1
                continue
            if modo_reset:
                if leader is None:
                    ignoradas += 1
                    continue
                acao = "realinhar_leader"
            elif not item["precisa_elbow"]:
                ignoradas += 1
                continue
            elif leader is None:
                acao = "criar_leader"
            else:
                acao = "ajustar_leader"
            itens.append({
                "nivel_id": lvl_id,
                "nivel": nome,
                "elevacao_m": round(elevacao_ft * 0.3048, 4),
                "lado": lado,
                "acao": acao,
                "leader_existe": leader is not None,
                "deslocamento_mm_papel": round(dz * 304.8 / escala, 3),
                "deslocamento_ft": round(dz, 9),
            })
            coleta.append({
                "nivel": lvl,
                "nivel_id": lvl_id,
                "nome": nome,
                "end": end,
                "lado": lado,
                "acao": acao,
                "pt_end": pt_end,
                "sinal": sinal,
                "dz_ft": dz,
            })

    return {
        "itens": itens,
        "resumo": {
            "total": len(itens),
            "niveis": len(levels),
            "ignoradas": ignoradas,
            "modo_reset": modo_reset,
            "view": _nome_elemento(view),
            "escala": escala,
        },
        "estado": {
            "view_id": _eid_int(view.Id),
            "escala": escala,
            "dist_min_mm": dist_min_mm,
            "recuo_mm": recuo_mm,
            "lado_bolha": lado_bolha,
            "modo_reset": modo_reset,
            "niveis": sorted(estado_niveis),
            "extremidades": sorted(
                estado_extremidades, key=lambda e: (e[0], e[1])),
        },
        "_coleta": coleta,
        "_recuo_ft": recuo_ft,
    }


def _candidatos_leader_bolha(leader, pt_end, rdir, up, sinal, recuo_ft, dz):
    """Geometrias candidatas (anchor, elbow, end) para o leader.

    Regras do Revit (SetLeader): End sobre a curva do datum na vista,
    Elbow entre End e Anchor, tudo dentro da vista. Anchor e somente
    leitura na API (ponto da bolha, calculado pelo Revit); por isso
    os candidatos com anchor novo podem ser recusados na atribuicao e
    sao tentados em ordem, validados com IsLeaderValid quando houver.
    A geometria padrao do AddLeader/GetLeader e a referencia: o
    deslocamento vertical da bolha entra no Elbow (e no Anchor, se
    gravavel), nunca no End, que precisa ficar sobre a curva.
    """
    anchor0 = getattr(leader, "Anchor", None)
    elbow0 = getattr(leader, "Elbow", None)
    end0 = getattr(leader, "End", None)
    candidatos = []
    if anchor0 is not None and elbow0 is not None and end0 is not None:
        candidatos.append((u"anchor_elbow_deslocados",
                           anchor0 + up * dz, elbow0 + up * dz, end0))
        candidatos.append((u"elbow_deslocado", None,
                           elbow0 + up * dz, end0))
        meio = (anchor0 + end0) * 0.5
        candidatos.append((u"elbow_meio_deslocado", None,
                           meio + up * dz, end0))
    if pt_end is not None:
        elbow_curva = pt_end + rdir * (sinal * recuo_ft * 0.45) + up * dz
        candidatos.append((u"end_na_curva", None, elbow_curva, pt_end))
        candidatos.append((u"end_na_curva_anchor",
                           pt_end + rdir * (sinal * recuo_ft) + up * dz,
                           elbow_curva, pt_end))
    if elbow0 is not None and end0 is not None:
        candidatos.append((u"elbow_metade_deslocamento", None,
                           elbow0 + up * (dz * 0.5), end0))
    return candidatos


def _aplicar_candidato_leader(lvl, end, view, leader, candidato):
    nome, anchor, elbow, fim = candidato
    if anchor is not None:
        leader.Anchor = anchor
    leader.Elbow = elbow
    leader.End = fim
    valido = getattr(lvl, "IsLeaderValid", None)
    if callable(valido) and not valido(end, view, leader):
        raise RuntimeError(u"leader invalido ({0})".format(nome))
    lvl.SetLeader(end, view, leader)
    return nome


def aplicar_plano_bolhas(doc, view, plano):
    """Executa o plano de planejar_afastador_bolhas (dentro de Transaction).

    Erros por extremidade vao para o relatorio, nao sao engolidos.
    """
    _validar_vista_bolhas(view)
    rdir = view.RightDirection
    up = getattr(view, "UpDirection", None) or XYZ(0.0, 0.0, 1.0)
    recuo_ft = float((plano or {}).get("_recuo_ft") or 0.0)
    modo_reset = bool(((plano or {}).get("resumo") or {}).get("modo_reset"))
    aplicados = 0
    erros = []
    resultados = []
    for entrada in ((plano or {}).get("_coleta") or []):
        lvl = entrada["nivel"]
        end = entrada["end"]
        rotulo = u"{0} ({1})".format(entrada["nome"], entrada["lado"])
        try:
            leader = lvl.GetLeader(end, view)
            estrategia = None
            if modo_reset:
                if leader is None:
                    raise RuntimeError(u"leader nao encontrado para realinhar")
                pt_end = entrada["pt_end"]
                # Realinha no eixo vertical da vista: projeta Elbow/End
                # de volta a altura da curva do datum.
                def _realinhar(pt):
                    return pt - up * ((pt - pt_end).DotProduct(up))
                candidatos = [(u"reset_projecao", None,
                               _realinhar(leader.Elbow),
                               _realinhar(leader.End))]
                ultimo_erro = None
                for candidato in candidatos:
                    try:
                        estrategia = _aplicar_candidato_leader(
                            lvl, end, view, leader, candidato)
                        break
                    except Exception as exc:
                        ultimo_erro = exc
                if estrategia is None:
                    raise ultimo_erro
            else:
                if leader is None:
                    leader = lvl.AddLeader(end, view)
                if leader is None:
                    raise RuntimeError(u"Revit nao criou o leader")
                candidatos = _candidatos_leader_bolha(
                    leader, entrada["pt_end"], rdir, up,
                    entrada["sinal"], recuo_ft, entrada["dz_ft"])
                ultimo_erro = None
                for candidato in candidatos:
                    # Geometria fresca a cada tentativa: uma atribuicao
                    # recusada pode deixar o objeto Leader alterado.
                    atual = lvl.GetLeader(end, view) or leader
                    try:
                        estrategia = _aplicar_candidato_leader(
                            lvl, end, view, atual, candidato)
                        leader = atual
                        break
                    except Exception as exc:
                        ultimo_erro = exc
                if estrategia is None:
                    raise ultimo_erro or RuntimeError(
                        u"nenhuma geometria de leader valida")
            aplicados += 1
            aplicado = lvl.GetLeader(end, view) or leader
            resultados.append({
                "nivel_id": entrada["nivel_id"], "lado": entrada["lado"],
                "acao": entrada["acao"], "ok": True,
                "estrategia": estrategia,
                "anchor": _xyz_lista(getattr(aplicado, "Anchor", None)),
                "elbow": _xyz_lista(getattr(aplicado, "Elbow", None)),
                "end": _xyz_lista(getattr(aplicado, "End", None)),
            })
        except Exception as exc:
            erros.append(u"{0}: {1}".format(rotulo, unicode(exc)))
            resultados.append({
                "nivel_id": entrada["nivel_id"], "lado": entrada["lado"],
                "acao": entrada["acao"], "ok": False, "erro": unicode(exc),
            })
    return {"aplicados": aplicados, "erros": erros, "itens": resultados}


def aplicar_afastador_bolhas_na_vista(doc, view, dist_min_mm=7.5, recuo_mm=10.0, lado_bolha=0, modo_reset=False):
    """Aplica ou remove desvios (elbows) em Levels visiveis na ViewSection.

    Compatibilidade com UI/Corte Pronto: devolve a contagem de extremidades
    ajustadas. O relatorio com erros por extremidade esta em
    aplicar_plano_bolhas (usado pela acao MCP com previa).
    """
    plano = planejar_afastador_bolhas(
        doc, view, dist_min_mm=dist_min_mm, recuo_mm=recuo_mm,
        lado_bolha=lado_bolha, modo_reset=modo_reset)
    if not plano["itens"]:
        return 0
    resultado = aplicar_plano_bolhas(doc, view, plano)
    return int(resultado.get("aplicados") or 0)


def run_afastador_bolhas_nivel():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView
    if not isinstance(view, ViewSection):
        forms.alert(u"Abra um Corte ou Elevação para organizar as bolhas de nível.", title=u"Vista Inválida", exitscript=True)

    prefs = _carregar_prefs()
    win = AfastadorBolhasWindow(prefs)
    win.ShowDialog()
    if not win.confirmado:
        script.exit()
    op = win.resultado
    _salvar_prefs({
        "ab_reset": 1 if op["modo_reset"] else 0,
        "ab_lado": op["lado_bolha"],
        "ab_dist": unicode(op["dist_min_mm"]).replace(".", ","),
        "ab_rec": unicode(op["recuo_mm"]).replace(".", ","),
    })

    with Transaction(doc, u"AutoBIM - Afastador de Bolhas de Nível") as t:
        t.Start()
        qtd = aplicar_afastador_bolhas_na_vista(
            doc,
            view,
            dist_min_mm=op["dist_min_mm"],
            recuo_mm=op["recuo_mm"],
            lado_bolha=op["lado_bolha"],
            modo_reset=op["modo_reset"],
        )
        t.Commit()

    if op["modo_reset"]:
        forms.alert(u"Alinhamento restaurado em {} extremidade(s) de nível.".format(qtd), title=u"Afastador de Bolhas")
    else:
        forms.alert(u"Desvio aplicado em {} extremidade(s) de nível com sobreposição.".format(qtd), title=u"Afastador de Bolhas")


# ==============================================================================
# 5. MODO CORTE PRONTO (PIPELINE INTEGRADO EM 1 CLIQUE)
# ==============================================================================

def _tipos_tags_corte(doc):
    tipos = {}
    for chave, categoria in (
        ("amb", BuiltInCategory.OST_RoomTags),
        ("porta", BuiltInCategory.OST_DoorTags),
        ("janela", BuiltInCategory.OST_WindowTags),
    ):
        simbolos = (FilteredElementCollector(doc).OfCategory(categoria)
                    .OfClass(FamilySymbol).ToElements())
        itens = [(u"{} — {}".format(unicode(s.FamilyName), _elem_name(s)), s) for s in simbolos]
        tipos[chave] = sorted(itens, key=lambda item: item[0].lower())
    return tipos


def _limites_caixa_no_eixo(box, eixo):
    valores = [
        box.Transform.OfPoint(XYZ(x, y, z)).DotProduct(eixo)
        for x in (box.Min.X, box.Max.X)
        for y in (box.Min.Y, box.Max.Y)
        for z in (box.Min.Z, box.Max.Z)
    ]
    return min(valores), max(valores)


def centro_trecho_corte(trechos, minimo, maximo):
    """Centro do trecho interno mais largo depois de recortar pela vista."""
    visiveis = [(max(minimo, min(a, b)), min(maximo, max(a, b))) for a, b in trechos]
    if not visiveis:
        return None
    inicio, fim = max(visiveis, key=lambda trecho: trecho[1] - trecho[0])
    return (inicio + fim) * 0.5 if fim > inicio else None


def _ancora_ambiente_corte(room, view, loc, calculador):
    caixa = room.get_BoundingBox(None)
    if caixa is None:
        return loc
    base = XYZ(loc.X, loc.Y, caixa.Min.Z)
    direita = view.RightDirection
    normal = view.ViewDirection
    xmin, xmax = _limites_caixa_no_eixo(caixa, direita)
    vis_min, vis_max = xmin, xmax
    if view.CropBoxActive:
        vis_min, vis_max = _limites_caixa_no_eixo(view.CropBox, direita)
        if xmax <= vis_min or xmin >= vis_max:
            return None
    if xmax - xmin <= 1e-6:
        return base
    try:
        solido = calculador.CalculateSpatialElementGeometry(room).GetGeometry()
        opts = SolidCurveIntersectionOptions()
        altura = min(0.10 * FT, (caixa.Max.Z - caixa.Min.Z) * 0.5)
        sonda = XYZ(base.X, base.Y, base.Z + altura)
        # Em elevação, tente a profundidade do ambiente se o plano não o cortar.
        for profundidade in (view.Origin.DotProduct(normal), sonda.DotProduct(normal)):
            na_vista = sonda + normal * (profundidade - sonda.DotProduct(normal))
            x = na_vista.DotProduct(direita)
            linha = Line.CreateBound(na_vista + direita * (xmin - x), na_vista + direita * (xmax - x))
            segmentos = solido.IntersectWithCurve(linha, opts)
            trechos = [
                (seg.GetEndPoint(0).DotProduct(direita), seg.GetEndPoint(1).DotProduct(direita))
                for seg in (segmentos.GetCurveSegment(i) for i in range(segmentos.SegmentCount))
            ]
            centro = centro_trecho_corte(trechos, vis_min, vis_max)
            if centro is not None:
                ponto = na_vista + direita * (centro - x)
                return XYZ(ponto.X, ponto.Y, caixa.Min.Z)
    except Exception:
        pass
    x_base = base.DotProduct(direita)
    return base if vis_min <= x_base <= vis_max else None


def _faces_piso_corte(doc, view):
    faces = []
    pisos = FilteredElementCollector(doc, view.Id).OfClass(Floor).WhereElementIsNotElementType()
    for piso in pisos:
        try:
            for ref in HostObjectUtils.GetTopFaces(piso):
                face = piso.GetGeometryObjectFromReference(ref)
                if isinstance(face, PlanarFace) and face.FaceNormal.Z > 0.9:
                    faces.append((face, ref))
        except Exception:
            pass
    return faces


def _nivel_no_piso(faces, base, pisos_no_ambiente=None):
    candidatos = []
    for face, ref in faces:
        normal = face.FaceNormal
        dz = (face.Origin - base).DotProduct(normal) / normal.Z
        if abs(dz) > 0.35 * FT:
            continue
        ponto = XYZ(base.X, base.Y, base.Z + dz)
        proj = face.Project(ponto)
        if proj is not None and face.IsInside(proj.UVPoint):
            candidatos.append((ponto, ref))
            if pisos_no_ambiente is not None:
                pisos_no_ambiente.add(_eid_int(ref.ElementId))
    if not candidatos:
        return base, None
    # Um piso de acabamento pode estar sobre a laje no mesmo ponto.
    return max(candidatos, key=lambda item: item[0].Z)


def _ponto_piso_sem_ambiente(face, ref, view):
    limites = face.GetBoundingBox()
    uv = UV((limites.Min.U + limites.Max.U) * 0.5, (limites.Min.V + limites.Max.V) * 0.5)
    meio = face.Evaluate(uv)
    normal = view.ViewDirection
    no_corte = meio + normal * (view.Origin - meio).DotProduct(normal)
    ponto, ref_corte = _nivel_no_piso([(face, ref)], no_corte)
    if ref_corte is not None:
        return ponto
    if face.IsInside(uv):
        return meio
    return None


def _definir_tipo_anotacao(doc, anotacao, tipo):
    if anotacao is None:
        return False
    try:
        if tipo is not None and anotacao.GetTypeId() != tipo.Id:
            anotacao.ChangeTypeId(tipo.Id)
        return True
    except Exception:
        doc.Delete(anotacao.Id)
        return False


def _inserir_tag_esquadria_corte(doc, view, elemento, tipo):
    caixa = elemento.get_BoundingBox(view)
    if caixa is None:
        return False
    centro = caixa.Transform.OfPoint((caixa.Min + caixa.Max) * 0.5)
    cima = view.UpDirection
    _, topo = _limites_caixa_no_eixo(caixa, cima)
    ponto = centro + cima * (topo - centro.DotProduct(cima) + view.Scale * 2.5 * MM)
    ref = Reference(elemento)
    if tipo is not None:
        tag = IndependentTag.Create(doc, tipo.Id, view.Id, ref, False, TagOrientation.Horizontal, ponto)
    else:
        tag = IndependentTag.Create(doc, view.Id, ref, False, TagMode.TM_ADDBY_CATEGORY, TagOrientation.Horizontal, ponto)
    return tag is not None


def _anotar_ambientes_corte(doc, view, tag_amb, spot_nivel, tipo_tag, tipo_spot):
    tags = 0
    spots = 0
    falhas = 0
    rooms_tagged = {}
    if tag_amb or spot_nivel:
        room_tags = (FilteredElementCollector(doc, view.Id).OfCategory(BuiltInCategory.OST_RoomTags)
                     .WhereElementIsNotElementType().ToElements())
        for tag in room_tags:
            rooms_tagged[_eid_int(tag.TaggedLocalRoomId)] = tag

    salas = (FilteredElementCollector(doc, view.Id).OfCategory(BuiltInCategory.OST_Rooms)
             .WhereElementIsNotElementType().ToElements())
    pontos = []
    calculador = SpatialElementGeometryCalculator(doc) if len(salas) else None
    for room in salas:
        if not isinstance(room, Room) or room.Area <= 0:
            continue
        loc = getattr(room.Location, "Point", None)
        if loc is not None:
            base = _ancora_ambiente_corte(room, view, loc, calculador)
            if base is not None:
                pontos.append((room, base))

    faces = _faces_piso_corte(doc, view) if pontos or spot_nivel else []
    cotas = []
    if spot_nivel:
        for cota in FilteredElementCollector(doc, view.Id).OfClass(SpotDimension).ToElements():
            if _eid_int(cota.Category.Id) == int(BuiltInCategory.OST_SpotElevations):
                cotas.append(cota.Origin)
    candidatos = []
    pisos_no_ambiente = set()
    for room, base in pontos:
        tag_existente = rooms_tagged.get(_eid_int(room.Id))
        if spot_nivel and tag_existente is not None:
            direita = view.RightDirection
            x_tag = (tag_existente.TagHeadPosition - base).DotProduct(direita)
            abaixo_tag = base + direita * x_tag
            if room.IsPointInRoom(abaixo_tag + XYZ.BasisZ * (0.10 * FT)):
                base = abaixo_tag
        piso, ref = _nivel_no_piso(faces, base, pisos_no_ambiente)
        if tag_amb and tag_existente is None:
            tag = None
            try:
                tag = doc.Create.NewRoomTag(LinkElementId(room.Id), UV(base.X, base.Y), view.Id)
                if _definir_tipo_anotacao(doc, tag, tipo_tag):
                    folga = max(0.35 * FT, view.Scale * 7.0 * MM)
                    if ref is None or not spot_nivel:
                        folga = max(0.25 * FT, view.Scale * 4.0 * MM)
                    try:
                        tag.TagHeadPosition = piso + view.UpDirection * min(folga, 0.80 * FT)
                    except Exception:
                        # Conserve a tag válida quando o ambiente não comporta o deslocamento.
                        pass
                    tags += 1
                else:
                    falhas += 1
            except Exception:
                if tag is not None and tag.IsValidObject:
                    doc.Delete(tag.Id)
                falhas += 1
        if spot_nivel:
            if ref is not None:
                candidatos.append((piso, ref))
            else:
                falhas += 1

    # Preserve a cotagem dos pisos visíveis sem ambiente associado.
    for face, ref in (faces if spot_nivel else []):
        piso_id = _eid_int(ref.ElementId)
        if piso_id not in pisos_no_ambiente:
            ponto = _ponto_piso_sem_ambiente(face, ref, view)
            if ponto is not None:
                candidatos.append((ponto, ref))
                pisos_no_ambiente.add(piso_id)

    for piso, ref in candidatos:
        if any(piso.DistanceTo(origem) < 5.0 * MM for origem in cotas):
            continue
        try:
            dobra = piso + view.UpDirection * (view.Scale * 2.5 * MM)
            ponta = dobra + view.RightDirection * (view.Scale * 4.0 * MM)
            cota = doc.Create.NewSpotElevation(view, ref, piso, dobra, ponta, piso, True)
            if _definir_tipo_anotacao(doc, cota, tipo_spot):
                spots += 1
                cotas.append(piso)
            else:
                falhas += 1
        except Exception:
            falhas += 1
    return tags, spots, falhas


if HAS_REVIT:
    class CorteProntoWindow(forms.WPFWindow):
        def __init__(self, nomes_tpl, nomes_dim, nomes_spot, prefs, nomes_tags):
            forms.WPFWindow.__init__(self, XAML_CORTE_PRONTO, literal_string=True)
            from Snippets._ui_theme import padronizar_janela
            padronizar_janela(self, (
                ("cb_template", u"Escolha o template", u"Selecione o template opcional para o corte ou a elevação ativa."),
                ("ck_cp_cotas_ext", u"Configure as cotas", u"Marque as cotas desejadas e selecione os tipos lineares e de nível."),
                ("ck_cp_tag_amb", u"Configure as tags", u"Escolha os tipos de ambiente, porta e janela nas buscas independentes."),
                ("ck_cp_bolhas", u"Revise as bolhas", u"Escolha se o comando deve afastar as bolhas de nível na vista."),
            ))
            self.confirmado = False
            self.resultado = {}

            self._cb_tpl = self.FindName("cb_template")
            self._ck_ext = self.FindName("ck_cp_cotas_ext")
            self._ck_pd = self.FindName("ck_cp_pe_direito")
            self._ck_esq = self.FindName("ck_cp_esquadrias")
            self._cb_dt = self.FindName("cb_cp_dim_type")
            self._ck_sp = self.FindName("ck_cp_spot_nivel")
            self._cb_st = self.FindName("cb_cp_spot_type")
            self._ck_ta = self.FindName("ck_cp_tag_amb")
            self._ck_te = self.FindName("ck_cp_tag_esq")
            self._ck_bl = self.FindName("ck_cp_bolhas")

            self._sc_tpl = uis.SearchableCombo.attach_auto(
                self._cb_tpl, nomes_tpl, placeholder=u"Pesquisar template de vista...", initial_index=0
            )
            self._sc_dt = uis.SearchableCombo.attach_auto(
                self._cb_dt, nomes_dim, placeholder=u"Pesquisar estilo de cota...", initial_index=0
            )
            self._sc_st = uis.SearchableCombo.attach_auto(
                self._cb_st, nomes_spot, placeholder=u"Pesquisar cota de nível...", initial_index=0
            )
            self._tags = {}
            for chave, titulo, check in (
                ("amb", u"ambiente", self._ck_ta),
                ("porta", u"porta", self._ck_te),
                ("janela", u"janela", self._ck_te),
            ):
                combo = self.FindName("cb_cp_tag_" + chave)
                seletor = uis.SearchableCombo.attach_auto(
                    combo, nomes_tags[chave], placeholder=u"Pesquisar tag de {}...".format(titulo),
                    initial_index=0,
                )
                self._tags[chave] = (seletor, titulo, check)

            self._ck_ext.IsChecked = bool(prefs.get("cp_ext", True))
            self._ck_pd.IsChecked = bool(prefs.get("cp_pd", True))
            self._ck_esq.IsChecked = bool(prefs.get("cp_esq", True))
            self._ck_sp.IsChecked = bool(prefs.get("cp_sp", True))
            self._ck_ta.IsChecked = bool(prefs.get("cp_ta", True))
            self._ck_te.IsChecked = bool(prefs.get("cp_te", True))
            self._ck_bl.IsChecked = bool(prefs.get("cp_bl", True))

            uit.conectar_preview_ao_vivo(
                self,
                self._render,
                controles_combo=(self._cb_tpl,),
                controles_check=(self._ck_ext, self._ck_pd, self._ck_esq, self._ck_sp, self._ck_ta, self._ck_te, self._ck_bl),
            )

            self.FindName("btn_ok").Click += self.on_ok
            self.FindName("btn_cancel").Click += self.on_cancel

        def _render(self):
            return uit.renderizar_corte_pronto_png({
                "usar_template": (self._sc_tpl.selected_index() > 0),
                "cotas_ext": bool(self._ck_ext.IsChecked),
                "pe_direito": bool(self._ck_pd.IsChecked),
                "esquadrias": bool(self._ck_esq.IsChecked),
                "spot_nivel": bool(self._ck_sp.IsChecked),
                "tag_amb": bool(self._ck_ta.IsChecked),
                "tag_esq": bool(self._ck_te.IsChecked),
                "bolhas": bool(self._ck_bl.IsChecked),
            })

        def on_cancel(self, sender, args):
            self.confirmado = False
            self.Close()

        def on_ok(self, sender, args):
            if self._sc_tpl.sem_selecao():
                forms.alert(u"Selecione um template ou a opção de manter o atual.")
                return
            if (self._ck_ext.IsChecked or self._ck_pd.IsChecked or self._ck_esq.IsChecked) and self._sc_dt.sem_selecao():
                forms.alert(u"Selecione um estilo de cota. Ajuste ou limpe a pesquisa.")
                return
            if self._ck_sp.IsChecked and self._sc_st.sem_selecao():
                forms.alert(u"Selecione um estilo de cota de nível. Ajuste ou limpe a pesquisa.")
                return
            indices_tags = {}
            for chave, (seletor, titulo, check) in self._tags.items():
                if check.IsChecked and seletor.sem_selecao():
                    forms.alert(u"Selecione uma tag de {}. Ajuste ou limpe a pesquisa.".format(titulo))
                    return
                indices_tags[chave] = seletor.selected_index()
            self.resultado = {
                "tpl_idx": max(0, self._sc_tpl.selected_index()),
                "cotas_ext": bool(self._ck_ext.IsChecked),
                "pe_direito": bool(self._ck_pd.IsChecked),
                "esquadrias": bool(self._ck_esq.IsChecked),
                "dt_idx": max(0, self._sc_dt.selected_index()),
                "spot_nivel": bool(self._ck_sp.IsChecked),
                "st_idx": max(0, self._sc_st.selected_index()),
                "tag_amb": bool(self._ck_ta.IsChecked),
                "tag_esq": bool(self._ck_te.IsChecked),
                "indices_tags": indices_tags,
                "bolhas": bool(self._ck_bl.IsChecked),
            }
            self.confirmado = True
            self.Close()


def run_corte_pronto():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView
    if not isinstance(view, ViewSection):
        forms.alert(u"Abra um Corte ou Elevação para executar o Modo Corte Pronto.", title=u"Vista Inválida", exitscript=True)

    templates = [v for v in FilteredElementCollector(doc).OfClass(View).ToElements() if getattr(v, "IsTemplate", False)]
    templates.sort(key=lambda v: unicode(v.Name).lower())
    nomes_tpl = [u"(Manter template atual)"] + [unicode(v.Name) for v in templates]

    import Snippets._section_dims as sd
    dim_types = sd._listar_tipos_cota_linear(doc)
    nomes_dim = [_elem_name(dt) for dt in dim_types] or [u"(Padrão do projeto)"]

    spot_types = _listar_tipos_spot_elevation(doc)
    nomes_spot = [_elem_name(st) for st in spot_types] or [u"(Padrão do projeto)"]
    tipos_tags = _tipos_tags_corte(doc)
    nomes_tags = {
        chave: [u"(Padrão do projeto)"] + [nome for nome, tipo in tipos]
        for chave, tipos in tipos_tags.items()
    }

    prefs = _carregar_prefs()
    win = CorteProntoWindow(nomes_tpl, nomes_dim, nomes_spot, prefs, nomes_tags)
    win.ShowDialog()
    if not win.confirmado:
        script.exit()
    op = win.resultado
    tags_escolhidas = {}
    for chave, indice in op.get("indices_tags", {}).items():
        if 0 < indice <= len(tipos_tags[chave]):
            tags_escolhidas[chave] = tipos_tags[chave][indice - 1][1]
    _salvar_prefs({
        "cp_ext": op["cotas_ext"],
        "cp_pd": op["pe_direito"],
        "cp_esq": op["esquadrias"],
        "cp_sp": op["spot_nivel"],
        "cp_ta": op["tag_amb"],
        "cp_te": op["tag_esq"],
        "cp_bl": op["bolhas"],
    })

    resumo_linhas = []

    # 1. View Template
    if op["tpl_idx"] > 0 and (op["tpl_idx"] - 1) < len(templates):
        tpl = templates[op["tpl_idx"] - 1]
        with Transaction(doc, u"AutoBIM - Corte Pronto (Template)") as t:
            t.Start()
            try:
                view.ViewTemplateId = tpl.Id
                resumo_linhas.append(u"✔ Template aplicado: {}".format(unicode(tpl.Name)))
            except Exception as ex:
                resumo_linhas.append(u"✘ Template: {}".format(unicode(ex)))
            t.Commit()

    # 2. Cotas em Corte (reaproveita _section_dims sem abrir dialogo)
    if op["cotas_ext"] or op["pe_direito"] or op["esquadrias"]:
        try:
            sd_prefs = sd._carregar_prefs()
            backup = dict(sd_prefs)
            sd._salvar_prefs({
                "ca_vert": op["cotas_ext"],
                "ca_pd": op["pe_direito"],
                "ca_esq": op["esquadrias"],
                "ca_tipo": op["dt_idx"],
            })
            try:
                sd.run_cotar_corte_auto(abrir_config=False)
                resumo_linhas.append(u"✔ Cotas em corte executadas")
            finally:
                sd._salvar_prefs(backup)
        except Exception as ex:
            resumo_linhas.append(u"✘ Cotas em corte: {}".format(unicode(ex)))

    # 3. Tags + Spot Elevation + Afastador de Bolhas
    with Transaction(doc, u"AutoBIM - Corte Pronto (Tags e Bolhas)") as t:
        t.Start()
        if op["tag_amb"] or op["spot_nivel"]:
            st = spot_types[op["st_idx"]] if spot_types and op["st_idx"] < len(spot_types) else None
            tags, spots, falhas = _anotar_ambientes_corte(
                doc, view, op["tag_amb"], op["spot_nivel"], tags_escolhidas.get("amb"), st,
            )
            if op["tag_amb"]:
                resumo_linhas.append(u"✔ Tags de ambiente criadas: {}".format(tags))
            if op["spot_nivel"]:
                resumo_linhas.append(u"✔ Cotas de nível criadas: {}".format(spots))
            if falhas:
                resumo_linhas.append(u"• Tags ou cotas de nível não inseridas: {}".format(falhas))

        if op["tag_esq"]:
            tags_esq_cnt = 0
            falhas = 0
            tagged = set()
            for tg in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag).ToElements():
                try:
                    ids = (tg.GetTaggedLocalElementIds() if hasattr(tg, "GetTaggedLocalElementIds")
                           else (tg.TaggedLocalElementId,))
                    tagged.update(_eid_int(eid) for eid in ids)
                except Exception:
                    pass
            for chave, bic in (("porta", BuiltInCategory.OST_Doors), ("janela", BuiltInCategory.OST_Windows)):
                for el in FilteredElementCollector(doc, view.Id).OfCategory(bic).WhereElementIsNotElementType():
                    if _eid_int(el.Id) in tagged:
                        continue
                    try:
                        if _inserir_tag_esquadria_corte(doc, view, el, tags_escolhidas.get(chave)):
                            tags_esq_cnt += 1
                            continue
                    except Exception:
                        pass
                    falhas += 1
            resumo_linhas.append(u"✔ Tags de esquadrias criadas: {}".format(tags_esq_cnt))
            if falhas:
                resumo_linhas.append(u"• Tags de esquadrias não inseridas: {}".format(falhas))

        if op["bolhas"]:
            bolhas_cnt = aplicar_afastador_bolhas_na_vista(doc, view, dist_min_mm=7.5, recuo_mm=10.0, lado_bolha=0, modo_reset=False)
            resumo_linhas.append(u"✔ Bolhas de nível afastadas: {}".format(bolhas_cnt))
        t.Commit()

    forms.alert(
        u"Modo Corte Pronto concluído!\n\n" + u"\n".join(resumo_linhas),
        title=u"Modo Corte Pronto",
        warn_icon=False,
    )

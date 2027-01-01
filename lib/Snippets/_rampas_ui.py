# -*- coding: utf-8 -*-
"""Interface WPF (2 colunas AutoBIM) e modelagem de rampas via Pisos inclinados."""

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
except Exception:
    pass

try:
    from System.Collections.Generic import List
    from Autodesk.Revit.DB import (
        BuiltInParameter,
        Curve,
        CurveLoop,
        FilteredElementCollector,
        Floor,
        FloorType,
        Level,
        Line,
        Transaction,
        TransactionStatus,
        XYZ,
    )
    from Autodesk.Revit.UI.Selection import ObjectSnapTypes
    HAS_REVIT = True
except Exception:
    List = None
    BuiltInParameter = None
    Curve = None
    CurveLoop = None
    FilteredElementCollector = None
    Floor = None
    FloorType = None
    Level = None
    Line = None
    Transaction = None
    TransactionStatus = None
    XYZ = None
    ObjectSnapTypes = None
    HAS_REVIT = False

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._rampas as rp
import Snippets._rampas_preview as rpv
import Snippets._ui_search as uis
import Snippets._ui_theme as uit

try:
    reload(rp)
    reload(rpv)
    reload(uis)
    reload(uit)
except Exception:
    pass

CM_TO_FT = 0.01 / 0.3048
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_rampas_settings.json")


def carregar_preferencias():
    try:
        if os.path.isfile(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def salvar_preferencias(dados):
    try:
        atual = carregar_preferencias()
        if isinstance(dados, dict):
            atual.update(dados)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(atual, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


XAML_RAMPAS = uit.montar_janela_duas_colunas_xaml(
    titulo_janela=u"Gerador de Rampas (NBR 9050:2020)",
    titulo_header=u"Gerador de Rampas",
    subtitulo_header=u"Calculadora NBR 9050:2020 com prévia em planta/corte e modelagem opcional por pisos inclinados.",
    conteudo_esq_xaml=u"""        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
            <StackPanel>
                <TextBlock Text="OPERAÇÃO E NORMA" Style="{StaticResource SecTitle}"/>
                <TextBlock Text="Operação" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_operacao" Height="26" Margin="0,0,0,8"/>
                <TextBlock Text="Regra NBR 9050:2020" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_regra" Height="26"/>
                <CheckBox x:Name="ck_excepcional" Margin="0,8,0,0" Visibility="Collapsed">
                    <TextBlock Text="As soluções da Tabela 4 foram esgotadas nesta reforma" TextWrapping="Wrap"/>
                </CheckBox>
            </StackPanel>
        </Border>

        <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
            <StackPanel>
                <TextBlock Text="DIMENSIONAMENTO (CM / %)" Style="{StaticResource SecTitle}"/>
                <Grid Margin="0,0,0,8">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="8"/>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="8"/>
                        <ColumnDefinition Width="Auto"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0">
                        <TextBlock Text="Desnível (cm)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_desnivel" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="80"/>
                    </StackPanel>
                    <StackPanel Grid.Column="2">
                        <TextBlock Text="Inclinação (%)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_inclinacao" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="8,33"/>
                    </StackPanel>
                    <Button Grid.Column="4" x:Name="btn_sugerir" Content="Sugerir NBR" Height="26" Padding="10,0"
                            VerticalAlignment="Bottom" Background="#E0F2FE" BorderBrush="#0284C7"
                            Foreground="#0C4A6E" FontWeight="SemiBold" Cursor="Hand"/>
                </Grid>

                <Grid Margin="0,0,0,8">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="8"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0">
                        <TextBlock Text="Largura (cm)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_largura" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="120"/>
                    </StackPanel>
                    <StackPanel Grid.Column="2">
                        <TextBlock Text="Patamar (cm)" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_patamar" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="120"/>
                    </StackPanel>
                </Grid>

                <Grid>
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="8"/>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="8"/>
                        <ColumnDefinition Width="85"/>
                    </Grid.ColumnDefinitions>
                    <StackPanel Grid.Column="0">
                        <TextBlock Text="Traçado" Style="{StaticResource FieldLabel}"/>
                        <ComboBox x:Name="cb_tracado" Height="26"/>
                    </StackPanel>
                    <StackPanel Grid.Column="2">
                        <TextBlock Text="Giro" Style="{StaticResource FieldLabel}"/>
                        <ComboBox x:Name="cb_giro" Height="26"/>
                    </StackPanel>
                    <StackPanel Grid.Column="4">
                        <TextBlock Text="Vão em U" Style="{StaticResource FieldLabel}"/>
                        <TextBox x:Name="tb_vao_u" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="20"/>
                    </StackPanel>
                </Grid>
            </StackPanel>
        </Border>

        <Border x:Name="bd_modelar" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10">
            <StackPanel>
                <TextBlock Text="MODELAGEM NO REVIT (OPCIONAL)" Style="{StaticResource SecTitle}"/>
                <TextBlock Text="Nível base" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_nivel_base" Height="26" Margin="0,0,0,8"/>
                <TextBlock Text="Tipo de piso (rampa e patamares)" Style="{StaticResource FieldLabel}"/>
                <ComboBox x:Name="cb_floor_type" Height="26"/>
                <TextBlock x:Name="tx_avisos_nbr" Style="{StaticResource HintLabel}" Margin="0,8,0,0"/>
            </StackPanel>
        </Border>""",
    texto_ok=u"Aplicar",
    nome_btn_cancel=u"btn_cancel",
    badge_header=u"Circulação",
    largura=920,
    altura=620,
    titulo_preview=u"PRÉVIA DA RAMPA (PLANTA / CORTE)",
)


def _nome_tipo(el):
    try:
        p = el.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_NAME)
        if p and p.AsString():
            return unicode(p.AsString())
    except Exception:
        pass
    return unicode(getattr(el, "Name", u"") or u"")


def modelar_rampa_pisos(doc, dados_rampa, floor_type_id, nivel_base_id, origem_pt, dir_xy):
    """Cria pisos inclinados e patamares a partir de dados_rampa['pecas']."""
    if not HAS_REVIT or not hasattr(Floor, "Create"):
        raise RuntimeError(u"A criação automática de pisos inclinados requer Revit 2022 ou superior.")

    ux, uy = float(dir_xy[0]), float(dir_xy[1])
    ulen = math.sqrt(ux * ux + uy * uy)
    if ulen < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = ux / ulen, uy / ulen
    vx, vy = -uy, ux

    def _to_world(lx_cm, ly_cm, lz_cm):
        lx = float(lx_cm) * CM_TO_FT
        ly = float(ly_cm) * CM_TO_FT
        lz = float(lz_cm) * CM_TO_FT
        return XYZ(
            origem_pt.X + ux * lx + vx * ly,
            origem_pt.Y + uy * lx + vy * ly,
            origem_pt.Z + lz,
        )

    criados = 0
    with Transaction(doc, u"AutoBIM - Modelar Rampa NBR 9050") as t:
        if t.Start() != TransactionStatus.Started:
            raise RuntimeError(u"Não foi possível iniciar a modelagem da rampa.")
        try:
            for pc in dados_rampa["pecas"]:
                pts_2d = pc["pts"]
                z0 = float(pc["z0"])
                z1 = float(pc["z1"])
                pts_w = [_to_world(p[0], p[1], 0.0) for p in pts_2d]

                lst_c = List[Curve]()
                for i in range(4):
                    lst_c.Add(Line.CreateBound(pts_w[i], pts_w[(i + 1) % 4]))
                lst_lp = List[CurveLoop]()
                lst_lp.Add(CurveLoop.Create(lst_c))

                if pc["tipo"] == "rampa" and abs(z1 - z0) > 1e-4:
                    mid_ini = (pts_w[0] + pts_w[3]) * 0.5
                    mid_fim = (pts_w[1] + pts_w[2]) * 0.5
                    run_ft = mid_ini.DistanceTo(mid_fim)
                    slope = ((z1 - z0) * CM_TO_FT) / run_ft
                    slope_arrow = Line.CreateBound(mid_ini, mid_fim)
                    fl = Floor.Create(doc, lst_lp, floor_type_id, nivel_base_id, False, slope_arrow, slope)
                else:
                    fl = Floor.Create(doc, lst_lp, floor_type_id, nivel_base_id)

                if fl is None:
                    raise RuntimeError(u"O Revit não criou todos os pisos da rampa.")

                p_off = fl.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
                if not p_off or p_off.IsReadOnly or not p_off.Set(z0 * CM_TO_FT):
                    raise RuntimeError(u"Não foi possível ajustar a altura de um piso da rampa.")
                criados += 1
            if t.Commit() != TransactionStatus.Committed:
                raise RuntimeError(u"A modelagem da rampa não foi confirmada pelo Revit.")
        except Exception:
            if t.GetStatus() == TransactionStatus.Started:
                t.RollBack()
            raise

    return criados


def executar():
    """Ponto de entrada do comando Gerador de Rampas."""
    if not HAS_REVIT:
        return
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document

    floor_types = [
        ft for ft in FilteredElementCollector(doc).OfClass(FloorType).ToElements()
        if not getattr(ft, "IsFoundationSlab", False)
    ]
    floor_types.sort(key=lambda f: _nome_tipo(f).lower())
    nomes_pisos = [_nome_tipo(f) for f in floor_types]

    niveis = sorted(
        FilteredElementCollector(doc).OfClass(Level).ToElements(),
        key=lambda lvl: lvl.Elevation,
    )
    nomes_niveis = [u"{0} ({1:.2f} m)".format(lvl.Name, lvl.Elevation * 0.3048).replace(u".", u",") for lvl in niveis]

    prefs = carregar_preferencias()
    win = forms.WPFWindow(XAML_RAMPAS, literal_string=True)
    from Snippets._ui_theme import padronizar_janela
    padronizar_janela(win, (
        ("cb_operacao", u"Escolha a operação", u"Defina se quer calcular ou modelar a rampa."),
        ("tb_desnivel", u"Informe o desnível", u"Ajuste o desnível e a inclinação e confira o dimensionamento."),
        ("cb_tracado", u"Escolha o traçado", u"Defina a geometria, o giro e o vão entre lances quando aplicável."),
        ("cb_nivel_base", u"Revise a modelagem", u"Confira o nível base e o tipo de piso."),
    ))

    cb_op = win.FindName("cb_operacao")
    cb_regra = win.FindName("cb_regra")
    ck_excepcional = win.FindName("ck_excepcional")
    tb_desn = win.FindName("tb_desnivel")
    tb_inc = win.FindName("tb_inclinacao")
    tb_larg = win.FindName("tb_largura")
    tb_pat = win.FindName("tb_patamar")
    tb_vao_u = win.FindName("tb_vao_u")
    cb_trac = win.FindName("cb_tracado")
    cb_giro = win.FindName("cb_giro")
    cb_niv = win.FindName("cb_nivel_base")
    cb_fl = win.FindName("cb_floor_type")
    bd_mod = win.FindName("bd_modelar")
    tx_av = win.FindName("tx_avisos_nbr")
    btn_sug = win.FindName("btn_sugerir")
    btn_ok = win.FindName("btn_ok")

    cb_op.Items.Add(u"Calcular e visualizar (NBR 9050)")
    cb_op.Items.Add(u"Modelar rampa (Pisos inclinados + Patamares)")
    cb_op.SelectedIndex = int(prefs.get("op_idx", 0))

    cb_regra.Items.Add(u"Dimensionamento ordinário (Tabela 4)")
    cb_regra.Items.Add(u"Reforma / existente (Tabelas 4 e 5)")
    cb_regra.SelectedIndex = int(prefs.get("regra_idx", 0))

    for t_nm in (u"Reta", u"Em L", u"Em U"):
        cb_trac.Items.Add(t_nm)
    for g_nm in (u"Esquerda", u"Direita"):
        cb_giro.Items.Add(g_nm)
    cb_trac.SelectedIndex = int(prefs.get("trac_idx", 0))
    cb_giro.SelectedIndex = int(prefs.get("giro_idx", 0))

    for nm in nomes_niveis:
        cb_niv.Items.Add(nm)
    cb_niv.SelectedIndex = 0 if nomes_niveis else -1

    sc_fl = uis.SearchableCombo.attach_auto(
        cb_fl, nomes_pisos, placeholder=u"Pesquisar tipo de piso...", initial_index=0
    )

    tb_desn.Text = unicode(prefs.get("desnivel", u"80"))
    tb_inc.Text = unicode(prefs.get("inclinacao", u"8,33"))
    tb_larg.Text = unicode(prefs.get("largura", u"120"))
    tb_pat.Text = unicode(prefs.get("patamar", u"120"))
    tb_vao_u.Text = unicode(prefs.get("vao_u", u"20"))

    estado = {"confirmado": False, "dados": None, "op_idx": 0, "floor_idx": 0, "nivel_idx": 0}

    def _ler_dados():
        regra = rp.REGRA_REFORMA if cb_regra.SelectedIndex == 1 else rp.REGRA_OBRA_NOVA
        tracado = rp.TRACADOS[cb_trac.SelectedIndex] if 0 <= cb_trac.SelectedIndex < 3 else rp.TRACADO_RETA
        giro = rp.GIROS[cb_giro.SelectedIndex] if 0 <= cb_giro.SelectedIndex < 2 else rp.GIRO_ESQ
        return rp.calcular_rampa(
            tb_desn.Text,
            tb_inc.Text,
            tb_larg.Text,
            tb_pat.Text,
            tracado=tracado,
            giro=giro,
            vao_u_cm=tb_vao_u.Text,
            regra=regra,
            reforma_excepcional=cb_regra.SelectedIndex == 1 and bool(ck_excepcional.IsChecked),
        )

    def _render():
        try:
            d = _ler_dados()
            estado["dados"] = d
            tx_av.Text = u"\n".join([u"• " + a for a in d["avisos"]])
            if cb_op.SelectedIndex == 1:
                return rpv.renderizar_corte_rampa_png(d)
            return rpv.renderizar_planta_rampa_png(d)
        except Exception as ex:
            tx_av.Text = unicode(ex)
            return (rpv._png_minimo_fallback(380, 260), unicode(ex))

    def _toggle_modo(s=None, e=None):
        is_mod = (cb_op.SelectedIndex == 1)
        cb_niv.IsEnabled = is_mod
        cb_fl.IsEnabled = is_mod
        btn_ok.Content = u"Modelar no Revit" if is_mod else u"Fechar"
        bd_mod.Opacity = 1.0 if is_mod else 0.85

    def _toggle_regra(s=None, e=None):
        from System.Windows import Visibility
        reforma = cb_regra.SelectedIndex == 1
        ck_excepcional.Visibility = Visibility.Visible if reforma else Visibility.Collapsed
        if not reforma:
            ck_excepcional.IsChecked = False

    def _sugerir(s, e):
        try:
            regra = rp.REGRA_REFORMA if cb_regra.SelectedIndex == 1 else rp.REGRA_OBRA_NOVA
            inc = rp.sugerir_inclinacao_nbr9050(tb_desn.Text, regra=regra)
            tb_inc.Text = u"{0:.2f}".format(inc).replace(u".", u",")
        except Exception as ex:
            forms.alert(unicode(ex), title=u"Gerador de Rampas")

    cb_op.SelectionChanged += _toggle_modo
    cb_regra.SelectionChanged += _toggle_regra
    btn_sug.Click += _sugerir
    _toggle_modo()
    _toggle_regra()

    uit.conectar_preview_ao_vivo(
        win,
        _render,
        controles_texto=(tb_desn, tb_inc, tb_larg, tb_pat, tb_vao_u),
        controles_combo=(cb_op, cb_regra, cb_trac, cb_giro),
        controles_check=(ck_excepcional,),
    )

    def _on_ok(s, e):
        if cb_op.SelectedIndex == 0:
            win.Close()
            return
        if not hasattr(Floor, "Create"):
            forms.alert(
                u"A modelagem automática de rampas por pisos inclinados requer Revit 2022 ou superior.",
                title=u"Gerador de Rampas",
            )
            return
        f_idx = sc_fl.selected_index()
        if f_idx < 0 or not floor_types:
            forms.alert(u"Selecione um tipo de piso válido.", title=u"Gerador de Rampas")
            return
        if cb_niv.SelectedIndex < 0 or not niveis:
            forms.alert(u"Selecione um nível base válido.", title=u"Gerador de Rampas")
            return
        try:
            d = _ler_dados()
        except Exception as ex:
            forms.alert(unicode(ex), title=u"Gerador de Rampas")
            return
        if not d["conforme_nbr9050"] and not forms.alert(
            u"{0}\n\nModelar para estudo com essas dimensões?".format(u"\n".join(d["avisos"])),
            title=u"Revisar dimensões da rampa", yes=True, no=True, ok=False,
        ):
            return
        estado["dados"] = d
        estado["op_idx"] = 1
        estado["floor_idx"] = f_idx
        estado["nivel_idx"] = cb_niv.SelectedIndex
        estado["confirmado"] = True
        win.Close()

    btn_ok.Click += _on_ok
    win.FindName("btn_cancel").Click += lambda s, e: win.Close()
    win.ShowDialog()

    salvar_preferencias({
        "op_idx": cb_op.SelectedIndex,
        "regra_idx": cb_regra.SelectedIndex,
        "trac_idx": cb_trac.SelectedIndex,
        "giro_idx": cb_giro.SelectedIndex,
        "desnivel": tb_desn.Text,
        "inclinacao": tb_inc.Text,
        "largura": tb_larg.Text,
        "patamar": tb_pat.Text,
        "vao_u": tb_vao_u.Text,
    })

    if not estado["confirmado"]:
        return

    snaps = ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections | ObjectSnapTypes.Midpoints
    try:
        with forms.WarningBar(title=u"1º ponto: clique na origem da rampa"):
            p0 = uidoc.Selection.PickPoint(snaps, u"Clique na origem da rampa")
        with forms.WarningBar(title=u"2º ponto: clique na direção de subida da rampa"):
            p1 = uidoc.Selection.PickPoint(snaps, u"Clique na direção de subida")
    except Exception:
        return

    dx = p1.X - p0.X
    dy = p1.Y - p0.Y
    if math.sqrt(dx * dx + dy * dy) < 0.05:
        forms.alert(u"Os dois pontos estão muito próximos.", title=u"Gerador de Rampas")
        return

    try:
        criados = modelar_rampa_pisos(
            doc,
            estado["dados"],
            floor_types[estado["floor_idx"]].Id,
            niveis[estado["nivel_idx"]].Id,
            p0,
            (dx, dy),
        )
    except Exception as ex:
        forms.alert(unicode(ex), title=u"Gerador de Rampas", warn_icon=True)
        return
    forms.alert(
        u"Rampa modelada com sucesso!\n\n✔ Pisos/patamares criados: {0}".format(criados),
        title=u"Gerador de Rampas",
        warn_icon=False,
    )

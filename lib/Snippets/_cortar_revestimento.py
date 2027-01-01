# -*- coding: utf-8 -*-
"""Cortar Revestimento e Gesso em portas, janelas e nichos/vazios.

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
Detecta camadas finas de revestimento/gesso sobrepostas a paredes hospedeiras,
une ou corrige a ordem de corte (JoinGeometry) para que portas/janelas atravessem
o revestimento, e aplica cortes por vazio (InstanceVoidCutUtils) de nichos/famílias.
"""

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
except Exception:
    pass

try:
    from System.Windows import Thickness, Visibility
    from System.Windows.Controls import Border, Grid, StackPanel, TextBlock
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import ColorConverter, SolidColorBrush
    HAS_WPF = True
except Exception:
    Thickness = None
    Visibility = None
    Border = None
    Grid = None
    StackPanel = None
    TextBlock = None
    XamlReader = None
    ColorConverter = None
    SolidColorBrush = None
    HAS_WPF = False

try:
    from Autodesk.Revit.DB import (
        BuiltInCategory,
        BuiltInParameter,
        Element,
        ElementId,
        FailureProcessingResult,
        FailureSeverity,
        FamilyInstance,
        FilteredElementCollector,
        IFailuresPreprocessor,
        InstanceVoidCutUtils,
        JoinGeometryUtils,
        Line,
        LocationCurve,
        Options,
        Solid,
        SubTransaction,
        Transaction,
        TransactionStatus,
        Wall,
        WallKind,
    )
    HAS_REVIT = True
except Exception:
    BuiltInCategory = None
    BuiltInParameter = None
    Element = None
    ElementId = None
    FailureProcessingResult = None
    FailureSeverity = None
    FamilyInstance = None
    FilteredElementCollector = None
    InstanceVoidCutUtils = None
    JoinGeometryUtils = None
    Line = None
    LocationCurve = None
    Options = None
    Solid = None
    SubTransaction = None
    Transaction = None
    TransactionStatus = None
    Wall = None
    WallKind = None
    HAS_REVIT = False

    class IFailuresPreprocessor(object):
        pass

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._ui_theme as uit

try:
    reload(uit)
except Exception:
    pass

FT = 1.0 / 0.3048
FT_TO_M = 0.3048
CM_TO_FT = 0.01 * FT

ACAO_UNIR = "unir"
ACAO_INVERTER = "corrigir_ordem"
ACAO_CORTAR_VAZIO = "cortar_vazio"
ACAO_OK = "ja_ok"

SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "_cortar_revestimento_settings.json")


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


def _eid_int(eid):
    if eid is None:
        return -1
    if isinstance(eid, int):
        return eid
    try:
        return int(eid.Value)
    except Exception:
        try:
            return int(eid.IntegerValue)
        except Exception:
            return -1


def _ename(el):
    if el is None:
        return u""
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
    return u""


# =============================================================================
# FUNÇÕES PURAS (SEM REVIT / WPF)
# =============================================================================

def eh_parede_acabamento(width_m, room_bounding, max_esp_m=0.06):
    """True para camadas finas de revestimento/gesso ou paredes sem Room Bounding."""
    if not room_bounding:
        return True
    return float(width_m) <= float(max_esp_m) + 1e-4


def avaliar_par_paredes_sobrepostas(w_host, w_fin, tol_dist_ft=0.10, min_overlap_ft=0.30):
    """Verifica se duas paredes retas são paralelas, encostadas e sobrepostas em Z."""
    z_ov = min(float(w_host["z_max"]), float(w_fin["z_max"])) - max(float(w_host["z_min"]), float(w_fin["z_min"]))
    if z_ov <= 0.10:
        return None

    hx0, hy0 = float(w_host["p0"][0]), float(w_host["p0"][1])
    hx1, hy1 = float(w_host["p1"][0]), float(w_host["p1"][1])
    fx0, fy0 = float(w_fin["p0"][0]), float(w_fin["p0"][1])
    fx1, fy1 = float(w_fin["p1"][0]), float(w_fin["p1"][1])

    hdx = hx1 - hx0
    hdy = hy1 - hy0
    hlen = math.sqrt(hdx * hdx + hdy * hdy)
    if hlen < 1e-6:
        return None
    htx = hdx / hlen
    hty = hdy / hlen

    fdx = fx1 - fx0
    fdy = fy1 - fy0
    flen = math.sqrt(fdx * fdx + fdy * fdy)
    if flen < 1e-6:
        return None
    ftx = fdx / flen
    fty = fdy / flen

    if abs(htx * ftx + hty * fty) < 0.98:
        return None

    # Normal unitária da parede hospedeira
    hnx = -hty
    hny = htx
    fmx = 0.5 * (fx0 + fx1)
    fmy = 0.5 * (fy0 + fy1)
    perp_dist = abs((fmx - hx0) * hnx + (fmy - hy0) * hny)
    limite_dist = (float(w_host["width_ft"]) + float(w_fin["width_ft"])) * 0.5 + float(tol_dist_ft)
    if perp_dist > limite_dist:
        return None

    t0 = (fx0 - hx0) * htx + (fy0 - hy0) * hty
    t1 = (fx1 - hx0) * htx + (fy1 - hy0) * hty
    ov_ini = max(0.0, min(t0, t1))
    ov_fim = min(hlen, max(t0, t1))
    overlap = ov_fim - ov_ini
    if overlap < float(min_overlap_ft):
        return None

    return {
        "overlap_ft": round(overlap, 4),
        "perp_dist_ft": round(perp_dist, 4),
        "z_overlap_ft": round(z_ov, 4),
    }


def planejar_cortes_revestimento(pares_inspecionados, opcoes=None):
    """Classifica as ações de corte/união/ordem para cada par hospedeira × acabamento."""
    ops = opcoes if isinstance(opcoes, dict) else {}
    unir_novos = bool(ops.get("unir_novos", True))
    corrigir_ordem = bool(ops.get("corrigir_ordem", True))
    cortar_vazios = bool(ops.get("cortar_vazios", True))
    somente_com_aberturas = bool(ops.get("somente_com_aberturas", True))

    itens = []
    resumo = {
        ACAO_UNIR: 0,
        ACAO_INVERTER: 0,
        ACAO_CORTAR_VAZIO: 0,
        ACAO_OK: 0,
    }

    for par in (pares_inspecionados or []):
        qtd_ab = int(par.get("qtd_aberturas", 0))
        vazios = list(par.get("vazios_pendentes") or [])
        if somente_com_aberturas and qtd_ab == 0 and len(vazios) == 0:
            continue

        acoes = []
        ja_unido = bool(par.get("ja_unido", False))
        ordem_inv = bool(par.get("ordem_invertida", False))

        if not ja_unido:
            if unir_novos:
                acoes.append(ACAO_UNIR)
                resumo[ACAO_UNIR] += 1
        elif ordem_inv and corrigir_ordem:
            acoes.append(ACAO_INVERTER)
            resumo[ACAO_INVERTER] += 1

        if cortar_vazios and vazios:
            for _ in vazios:
                acoes.append(ACAO_CORTAR_VAZIO)
                resumo[ACAO_CORTAR_VAZIO] += 1

        if not acoes:
            acoes.append(ACAO_OK)
            resumo[ACAO_OK] += 1

        itens.append({
            "host_id": par.get("host_id"),
            "host_nome": unicode(par.get("host_nome") or u""),
            "finish_id": par.get("finish_id"),
            "finish_nome": unicode(par.get("finish_nome") or u""),
            "qtd_aberturas": qtd_ab,
            "vazios_pendentes": vazios,
            "acoes": acoes,
        })

    return {
        "itens": itens,
        "resumo": resumo,
    }


# =============================================================================
# MOTOR REVIT
# =============================================================================

class _SilentFailures(IFailuresPreprocessor):
    def PreprocessFailures(self, failuresAccessor):
        try:
            for f in failuresAccessor.GetFailureMessages():
                sev = f.GetSeverity()
                if sev == FailureSeverity.Warning:
                    failuresAccessor.DeleteWarning(f)
                elif sev == FailureSeverity.Error:
                    return FailureProcessingResult.ProceedWithRollBack
        except Exception:
            pass
        return FailureProcessingResult.Continue


def _coletar_info_parede(doc, wall):
    try:
        wt = wall.WallType
        if wt is None or wt.Kind != WallKind.Basic:
            return None
        loc = wall.Location
        if not isinstance(loc, LocationCurve):
            return None
        crv = loc.Curve
        if not isinstance(crv, Line):
            return None
        bb = wall.get_BoundingBox(None)
        if bb is None:
            return None
        p0 = crv.GetEndPoint(0)
        p1 = crv.GetEndPoint(1)
        rb = True
        try:
            p_rb = wall.get_Parameter(BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
            if p_rb and p_rb.HasValue:
                rb = int(p_rb.AsInteger()) == 1
        except Exception:
            rb = True
        ins_ids = []
        try:
            ins_ids = list(wall.FindInserts(True, True, False, False))
        except Exception:
            ins_ids = []
        return {
            "id": _eid_int(wall.Id),
            "el": wall,
            "nome": _ename(wt) or _ename(wall),
            "p0": (float(p0.X), float(p0.Y)),
            "p1": (float(p1.X), float(p1.Y)),
            "width_ft": float(wall.Width),
            "width_m": float(wall.Width) * FT_TO_M,
            "z_min": float(bb.Min.Z),
            "z_max": float(bb.Max.Z),
            "room_bounding": rb,
            "inserts": ins_ids,
        }
    except Exception:
        return None


def _pontos_dos_cortes(parede, vazios):
    """Coleta os vértices das faces que cada vazio gerou na hospedeira."""
    pontos_por_id = dict((_eid_int(iid), []) for iid in vazios)
    if not pontos_por_id:
        return pontos_por_id
    for objeto in parede.get_Geometry(Options()) or ():
        if not isinstance(objeto, Solid):
            continue
        for face in objeto.Faces:
            try:
                geradores = parede.GetGeneratingElementIds(face)
            except Exception:
                continue
            ids_do_corte = set(_eid_int(iid) for iid in geradores).intersection(pontos_por_id)
            if ids_do_corte:
                pontos = [(p.X, p.Y, p.Z) for p in face.Triangulate().Vertices]
                for vid in ids_do_corte:
                    pontos_por_id[vid].extend(pontos)
    return pontos_por_id


def _abertura_no_trecho(abertura, acabamento, pontos_corte=None):
    """Descarta aberturas com extensão longitudinal ou vertical fora do revestimento."""
    if pontos_corte is None:
        caixa = abertura.get_BoundingBox(None)
        if caixa is None:
            return True
        pontos_corte = [(x, y, z) for x in (caixa.Min.X, caixa.Max.X)
                        for y in (caixa.Min.Y, caixa.Max.Y) for z in (caixa.Min.Z, caixa.Max.Z)]
    if not pontos_corte:
        return False
    tol = 1e-4
    alturas = [z for _, _, z in pontos_corte]
    if min(max(alturas), acabamento["z_max"]) - max(min(alturas), acabamento["z_min"]) <= tol:
        return False
    x0, y0 = acabamento["p0"]
    x1, y1 = acabamento["p1"]
    dx, dy = x1 - x0, y1 - y0
    comp = math.hypot(dx, dy)
    projecoes = [((x - x0) * dx + (y - y0) * dy) / comp for x, y, _ in pontos_corte]
    return min(comp, max(projecoes)) - max(0.0, min(projecoes)) > tol


def inspecionar_pares_revit(doc, walls, max_esp_cm=6.0, tol_dist_cm=3.0):
    """Detecta pares (parede hospedeira × revestimento/gesso) e vazios pendentes."""
    max_esp_m = max(0.01, float(max_esp_cm) * 0.01)
    tol_dist_ft = max(0.005, float(tol_dist_cm) * CM_TO_FT)

    infos = []
    elems_por_id = {}
    for w in (walls or []):
        inf = _coletar_info_parede(doc, w)
        if inf is not None:
            infos.append(inf)
            elems_por_id[inf["id"]] = inf["el"]

    pares = []
    vistos = set()
    aberturas_por_host = {}
    for i in range(len(infos)):
        a = infos[i]
        for j in range(i + 1, len(infos)):
            b = infos[j]
            a_fin = eh_parede_acabamento(a["width_m"], a["room_bounding"], max_esp_m=max_esp_m)
            b_fin = eh_parede_acabamento(b["width_m"], b["room_bounding"], max_esp_m=max_esp_m)
            if not (a_fin or b_fin):
                continue

            if avaliar_par_paredes_sobrepostas(a, b, tol_dist_ft=tol_dist_ft) is None:
                continue

            # Definir quem é hospedeira (mais espessa ou com mais aberturas)
            if a_fin and not b_fin:
                host, fin = b, a
            elif b_fin and not a_fin:
                host, fin = a, b
            elif len(a["inserts"]) > len(b["inserts"]):
                host, fin = a, b
            elif len(b["inserts"]) > len(a["inserts"]):
                host, fin = b, a
            elif a["width_ft"] >= b["width_ft"]:
                host, fin = a, b
            else:
                host, fin = b, a

            chave = (host["id"], fin["id"])
            if chave in vistos:
                continue
            vistos.add(chave)

            ja_unido = False
            ordem_inv = False
            try:
                ja_unido = bool(JoinGeometryUtils.AreElementsJoined(doc, host["el"], fin["el"]))
                if ja_unido:
                    # Queremos a hospedeira cortando o acabamento (para que portas/janelas abram o acabamento)
                    ordem_inv = bool(JoinGeometryUtils.IsCuttingElementInJoin(doc, fin["el"], host["el"]))
            except Exception:
                pass

            if host["id"] not in aberturas_por_host:
                parede = host["el"]
                vazios = (list(InstanceVoidCutUtils.GetCuttingVoidInstances(parede))
                          if InstanceVoidCutUtils.CanBeCutWithVoid(parede) else [])
                aberturas = dict((_eid_int(iid), iid) for iid in host["inserts"] + vazios)
                aberturas_por_host[host["id"]] = (aberturas, _pontos_dos_cortes(parede, vazios))
            aberturas, pontos_por_id = aberturas_por_host[host["id"]]

            vazios_pend = []
            qtd_aberturas = 0
            aceita_vazios = InstanceVoidCutUtils.CanBeCutWithVoid(fin["el"])
            for vid, iid in sorted(aberturas.items()):
                ins = doc.GetElement(iid)
                if ins is None or not _abertura_no_trecho(ins, fin, pontos_por_id.get(vid)):
                    continue
                qtd_aberturas += 1
                if (aceita_vazios and isinstance(ins, FamilyInstance)
                        and InstanceVoidCutUtils.IsVoidInstanceCuttingElement(ins)
                        and not InstanceVoidCutUtils.InstanceVoidCutExists(fin["el"], ins)):
                    elems_por_id[vid] = ins
                    vazios_pend.append(vid)

            pares.append({
                "host_id": host["id"],
                "host_nome": host["nome"],
                "finish_id": fin["id"],
                "finish_nome": fin["nome"],
                "qtd_aberturas": qtd_aberturas,
                "ja_unido": ja_unido,
                "ordem_invertida": ordem_inv,
                "vazios_pendentes": vazios_pend,
            })

    return (pares, elems_por_id)


def aplicar_plano_cortes(doc, plano, elems_por_id, executores=None):
    """Aplica o plano em uma Transaction com SubTransaction isolada por par."""
    execs = executores if isinstance(executores, dict) else {}
    res = {
        "unidos": 0,
        "invertidos": 0,
        "vazios_cortados": 0,
        "erros": [],
    }

    itens = [it for it in (plano.get("itens") or []) if ACAO_OK not in it.get("acoes", [])]
    if not itens:
        return res

    t = Transaction(doc, u"AutoBIM - Cortar Revestimento e Gesso")
    if t.Start() != TransactionStatus.Started:
        raise RuntimeError(u"Não foi possível iniciar os cortes.")
    try:
        fho = t.GetFailureHandlingOptions()
        fho.SetFailuresPreprocessor(_SilentFailures())
        fho.SetClearAfterRollback(True)
        t.SetFailureHandlingOptions(fho)
    except Exception:
        pass
    try:
        for item in itens:
            hid = item["host_id"]
            fid = item["finish_id"]
            host = elems_por_id.get(hid)
            fin = elems_por_id.get(fid)
            if host is None or fin is None:
                res["erros"].append(u"Par ({0}, {1}) não encontrado.".format(hid, fid))
                continue

            sub = SubTransaction(doc)
            try:
                if sub.Start() != TransactionStatus.Started:
                    raise RuntimeError(u"Não foi possível iniciar o corte do par.")
                u_ok = 0
                i_ok = 0
                v_ok = 0
                acoes = item.get("acoes") or []

                if ACAO_UNIR in acoes:
                    if "unir" in execs:
                        execs["unir"](doc, host, fin)
                    else:
                        if not JoinGeometryUtils.AreElementsJoined(doc, host, fin):
                            JoinGeometryUtils.JoinGeometry(doc, host, fin)
                        try:
                            if JoinGeometryUtils.IsCuttingElementInJoin(doc, fin, host):
                                JoinGeometryUtils.SwitchJoinOrder(doc, host, fin)
                        except Exception:
                            pass
                    u_ok += 1

                if ACAO_INVERTER in acoes:
                    if "inverter" in execs:
                        execs["inverter"](doc, host, fin)
                    else:
                        JoinGeometryUtils.SwitchJoinOrder(doc, host, fin)
                    i_ok += 1

                if ACAO_CORTAR_VAZIO in acoes:
                    for vid in (item.get("vazios_pendentes") or []):
                        inst = elems_por_id.get(vid)
                        if inst is None:
                            raise RuntimeError(u"A família de corte {0} não foi encontrada.".format(vid))
                        if "cortar_vazio" in execs:
                            execs["cortar_vazio"](doc, fin, inst)
                        else:
                            if InstanceVoidCutUtils.InstanceVoidCutExists(fin, inst):
                                continue
                            InstanceVoidCutUtils.AddInstanceVoidCut(doc, fin, inst)
                        v_ok += 1

                if sub.Commit() != TransactionStatus.Committed:
                    raise RuntimeError(u"O corte deste par foi revertido pelo Revit.")
                res["unidos"] += u_ok
                res["invertidos"] += i_ok
                res["vazios_cortados"] += v_ok
            except Exception as ex_item:
                try:
                    if sub.GetStatus() == TransactionStatus.Started:
                        sub.RollBack()
                except Exception:
                    pass
                res["erros"].append(
                    u"{0} × {1}: {2}".format(item.get("host_nome", hid), item.get("finish_nome", fid), unicode(ex_item))
                )

        if t.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit reverteu a transação de cortes.")
    except Exception:
        try:
            if t.GetStatus() == TransactionStatus.Started:
                t.RollBack()
        except Exception:
            pass
        raise

    return res


# =============================================================================
# INTERFACE WPF (2 COLUNAS — IDENTIDADE AUTOBIM)
# =============================================================================

_ESTILOS_XAML = u"""
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,6"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="Margin" Value="0,0,0,4"/>
        </Style>
        <Style x:Key="HintLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
"""

XAML_CORTAR_REVESTIMENTO = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM — Cortar Revestimento e Gesso"
        Width="920" Height="600" MinWidth="800" MinHeight="520"
        WindowStartupLocation="CenterScreen"
        Background="#F8FAFC"
        FontFamily="Segoe UI">
    <Window.Resources>""" + _ESTILOS_XAML + u"""
    </Window.Resources>
    <Grid>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" Background="#0F172A" Padding="20,14">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0">
                    <TextBlock Text="Cortar Revestimento e Gesso" FontSize="17" FontWeight="Bold" Foreground="#FFFFFF"/>
                    <TextBlock Text="Une e corrige a ordem de corte em portas/janelas e aplica vazios de nichos sobre camadas finas."
                               FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0"/>
                </StackPanel>
                <Border Grid.Column="1" Background="#0284C7" CornerRadius="10" Padding="10,4" VerticalAlignment="Center">
                    <TextBlock Text="Modelagem" FontSize="11" FontWeight="SemiBold" Foreground="#FFFFFF"/>
                </Border>
            </Grid>
        </Border>

        <Grid Grid.Row="1" Margin="14,12,14,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="380"/>
                <ColumnDefinition Width="12"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <ScrollViewer Grid.Column="0" VerticalScrollBarVisibility="Auto">
                <StackPanel>
                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10" Margin="0,0,0,10">
                        <StackPanel>
                            <TextBlock Text="ESCOPO E CRITÉRIOS DE DETECÇÃO" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Escopo das paredes" Style="{StaticResource FieldLabel}"/>
                            <ComboBox x:Name="cb_escopo" Height="26" Margin="0,0,0,10"/>

                            <Grid Margin="0,0,0,10">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Espessura máx. (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_esp_max" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="6,0"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Tolerância (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="tb_tol" Height="26" VerticalContentAlignment="Center" Padding="6,0" Text="3,0"/>
                                </StackPanel>
                            </Grid>
                            <Button x:Name="btn_reanalisar" Content="Reanalisar paredes" Height="28"
                                    Background="#E0F2FE" BorderBrush="#0284C7" Foreground="#0C4A6E"
                                    FontWeight="SemiBold" Cursor="Hand"/>
                        </StackPanel>
                    </Border>

                    <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10">
                        <StackPanel>
                            <TextBlock Text="OPERAÇÕES A APLICAR" Style="{StaticResource SecTitle}"/>
                            <CheckBox x:Name="ck_unir" IsChecked="True" Margin="0,0,0,6"
                                      Content="Unir camadas não unidas (JoinGeometry)"/>
                            <CheckBox x:Name="ck_inverter" IsChecked="True" Margin="0,0,0,6"
                                      Content="Corrigir ordem quando o revestimento corta a parede"/>
                            <CheckBox x:Name="ck_vazios" IsChecked="True" Margin="0,0,0,6"
                                      Content="Aplicar cortes por vazio de nichos/famílias"/>
                            <CheckBox x:Name="ck_sem_aberturas" IsChecked="True"
                                      Content="Listar somente pares com portas, janelas ou nichos"/>
                            <TextBlock Text="Paredes sem Room Bounding também são reconhecidas como acabamento."
                                       Style="{StaticResource HintLabel}" Margin="0,8,0,0"/>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>

            <Border Grid.Column="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="PRÉVIA DOS RECORTES DETECTADOS" Style="{StaticResource SecTitle}"/>

                    <Grid Grid.Row="1" Margin="0,0,0,10">
                        <Grid.ColumnDefinitions>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                            <ColumnDefinition Width="8"/>
                            <ColumnDefinition Width="*"/>
                        </Grid.ColumnDefinitions>
                        <Border Grid.Column="0" Background="#DCFCE7" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_unir" Text="0" FontSize="18" FontWeight="Bold" Foreground="#166534"/>
                                <TextBlock Text="Unir" FontSize="10.5" Foreground="#166534"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="2" Background="#FEF3C7" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_inv" Text="0" FontSize="18" FontWeight="Bold" Foreground="#92400E"/>
                                <TextBlock Text="Corrigir Ordem" FontSize="10.5" Foreground="#92400E"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="4" Background="#E0F2FE" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_vazio" Text="0" FontSize="18" FontWeight="Bold" Foreground="#0C4A6E"/>
                                <TextBlock Text="Cortar Vazio" FontSize="10.5" Foreground="#0C4A6E"/>
                            </StackPanel>
                        </Border>
                        <Border Grid.Column="6" Background="#F1F5F9" CornerRadius="8" Padding="8,6">
                            <StackPanel>
                                <TextBlock x:Name="tx_cnt_ok" Text="0" FontSize="18" FontWeight="Bold" Foreground="#475569"/>
                                <TextBlock Text="Já OK" FontSize="10.5" Foreground="#475569"/>
                            </StackPanel>
                        </Border>
                    </Grid>

                    <ScrollViewer Grid.Row="2" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="sp_itens"/>
                    </ScrollViewer>
                </Grid>
            </Border>
        </Grid>

        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock Grid.Column="0" x:Name="tx_rodape" Text="Analisando paredes..."
                           FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                <Button Grid.Column="1" x:Name="btn_cancel" Content="Cancelar" Padding="16,7" Margin="0,0,8,0"
                        Background="#FFFFFF" BorderBrush="#CBD5E1" Foreground="#334155" Cursor="Hand"/>
                <Button Grid.Column="2" x:Name="btn_ok" Content="Aplicar Cortes" Padding="18,7"
                        Background="#0284C7" BorderBrush="#0284C7" Foreground="#FFFFFF" FontWeight="SemiBold" Cursor="Hand"/>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


def _brush(hex_cor):
    return SolidColorBrush(ColorConverter.ConvertFromString(hex_cor))


def _rotulo_acao(acao):
    if acao == ACAO_UNIR:
        return ("#DCFCE7", "#166534", u"Unir (Join)")
    if acao == ACAO_INVERTER:
        return ("#FEF3C7", "#92400E", u"Corrigir ordem")
    if acao == ACAO_CORTAR_VAZIO:
        return ("#E0F2FE", "#0C4A6E", u"Cortar vazio")
    return ("#F1F5F9", "#475569", u"Já OK")


class CortarRevestimentoWindow(object):
    def __init__(self, doc, walls_vista, walls_sel, prefs=None):
        self._doc = doc
        self._walls_vista = list(walls_vista or [])
        self._walls_sel = list(walls_sel or [])
        self._prefs = prefs if isinstance(prefs, dict) else {}
        self._pares = []
        self._elems_por_id = {}
        self._plano_atual = {"itens": [], "resumo": {}}
        self.confirmado = False
        self.resultado = None

        xaml = XAML_CORTAR_REVESTIMENTO
        try:
            ff = uit.obter_font_family_xaml()
            if ff:
                xaml = xaml.replace(u'FontFamily="Segoe UI"', u'FontFamily="' + ff + u'"', 1)
        except Exception:
            pass

        self.win = XamlReader.Parse(xaml)
        from Snippets._ui_theme import padronizar_janela
        padronizar_janela(self.win, (
            ("cb_escopo", u"Delimite a análise", u"Escolha as paredes e ajuste as tolerâncias."),
            ("ck_vazios", u"Escolha as operações", u"Defina se o comando deve unir paredes, inverter a ordem ou cortar vazios."),
            ("sp_itens", u"Revise os pares", u"Confira quais paredes receberão cada operação."),
        ))
        self._cb_escopo = self.win.FindName("cb_escopo")
        self._tb_esp = self.win.FindName("tb_esp_max")
        self._tb_tol = self.win.FindName("tb_tol")
        self._ck_unir = self.win.FindName("ck_unir")
        self._ck_inv = self.win.FindName("ck_inverter")
        self._ck_vaz = self.win.FindName("ck_vazios")
        self._ck_som = self.win.FindName("ck_sem_aberturas")
        self._sp_itens = self.win.FindName("sp_itens")
        self._tx_unir = self.win.FindName("tx_cnt_unir")
        self._tx_inv = self.win.FindName("tx_cnt_inv")
        self._tx_vaz = self.win.FindName("tx_cnt_vazio")
        self._tx_ok = self.win.FindName("tx_cnt_ok")
        self._tx_rodape = self.win.FindName("tx_rodape")
        self._btn_ok = self.win.FindName("btn_ok")

        self._cb_escopo.Items.Add(u"Paredes da vista ativa ({0})".format(len(self._walls_vista)))
        self._cb_escopo.Items.Add(u"Seleção atual ({0})".format(len(self._walls_sel)))
        self._cb_escopo.SelectedIndex = 1 if self._walls_sel else 0

        self._tb_esp.Text = unicode(self._prefs.get("esp_max_cm", u"6,0"))
        self._tb_tol.Text = unicode(self._prefs.get("tol_cm", u"3,0"))
        self._ck_unir.IsChecked = bool(self._prefs.get("unir_novos", True))
        self._ck_inv.IsChecked = bool(self._prefs.get("corrigir_ordem", True))
        self._ck_vaz.IsChecked = bool(self._prefs.get("cortar_vazios", True))
        self._ck_som.IsChecked = bool(self._prefs.get("somente_com_aberturas", True))

        self._cb_escopo.SelectionChanged += lambda s, e: self._reanalisar()
        self.win.FindName("btn_reanalisar").Click += lambda s, e: self._reanalisar()
        for ck in (self._ck_unir, self._ck_inv, self._ck_vaz, self._ck_som):
            ck.Click += lambda s, e: self._atualizar_previa()
        self.win.FindName("btn_cancel").Click += lambda s, e: self.win.Close()
        self._btn_ok.Click += self._on_ok

        self._reanalisar()

    def ShowDialog(self):
        return self.win.ShowDialog()

    def _reanalisar(self):
        walls = self._walls_sel if self._cb_escopo.SelectedIndex == 1 else self._walls_vista
        esp_max = uit.parse_float_br(self._tb_esp.Text, 6.0)
        tol = uit.parse_float_br(self._tb_tol.Text, 3.0)
        self._pares, self._elems_por_id = inspecionar_pares_revit(
            self._doc, walls, max_esp_cm=esp_max, tol_dist_cm=tol
        )
        self._atualizar_previa()

    def _atualizar_previa(self):
        plano = planejar_cortes_revestimento(self._pares, {
            "unir_novos": bool(self._ck_unir.IsChecked),
            "corrigir_ordem": bool(self._ck_inv.IsChecked),
            "cortar_vazios": bool(self._ck_vaz.IsChecked),
            "somente_com_aberturas": bool(self._ck_som.IsChecked),
        })
        self._plano_atual = plano
        r = plano["resumo"]
        n_u = int(r[ACAO_UNIR])
        n_i = int(r[ACAO_INVERTER])
        n_v = int(r[ACAO_CORTAR_VAZIO])
        n_o = int(r[ACAO_OK])
        self._tx_unir.Text = unicode(n_u)
        self._tx_inv.Text = unicode(n_i)
        self._tx_vaz.Text = unicode(n_v)
        self._tx_ok.Text = unicode(n_o)

        self._sp_itens.Children.Clear()
        if not plano["itens"]:
            tb = TextBlock()
            tb.Text = u"Nenhum par hospedeira × revestimento/gesso encontrado com os filtros atuais."
            tb.Foreground = _brush("#64748B")
            tb.FontSize = 11.5
            tb.TextWrapping = tb.TextWrapping.__class__.Wrap
            self._sp_itens.Children.Add(tb)
        else:
            for item in plano["itens"]:
                card = Border()
                card.Background = _brush("#F8FAFC")
                card.BorderBrush = _brush("#E2E8F0")
                card.BorderThickness = Thickness(1)
                card.CornerRadius = card.CornerRadius.__class__(8)
                card.Padding = Thickness(10, 7, 10, 7)
                card.Margin = Thickness(0, 0, 0, 6)
                sp = StackPanel()
                tb_t = TextBlock()
                tb_t.Text = u"{0}  ×  {1}  ({2} abertura(s))".format(
                    item["host_nome"], item["finish_nome"], item["qtd_aberturas"]
                )
                tb_t.FontSize = 11.5
                tb_t.Foreground = _brush("#0F172A")
                tb_t.TextWrapping = tb_t.TextWrapping.__class__.Wrap
                tb_t.Margin = Thickness(0, 0, 0, 4)
                sp.Children.Add(tb_t)

                for ac in item["acoes"]:
                    bg_h, fg_h, rot = _rotulo_acao(ac)
                    bd = Border()
                    bd.Background = _brush(bg_h)
                    bd.CornerRadius = bd.CornerRadius.__class__(4)
                    bd.Padding = Thickness(6, 2, 6, 2)
                    bd.Margin = Thickness(0, 1, 0, 1)
                    tb_a = TextBlock()
                    tb_a.Text = rot
                    tb_a.FontSize = 10.5
                    tb_a.Foreground = _brush(fg_h)
                    bd.Child = tb_a
                    sp.Children.Add(bd)
                card.Child = sp
                self._sp_itens.Children.Add(card)

        total = n_u + n_i + n_v
        self._btn_ok.IsEnabled = total > 0
        self._tx_rodape.Text = u"{0} ação(ões) pendente(s) em {1} par(es) listado(s).".format(
            total, len(plano["itens"])
        )

    def _on_ok(self, sender, args):
        self.resultado = {
            "plano": self._plano_atual,
            "elems_por_id": self._elems_por_id,
            "prefs": {
                "esp_max_cm": self._tb_esp.Text,
                "tol_cm": self._tb_tol.Text,
                "unir_novos": bool(self._ck_unir.IsChecked),
                "corrigir_ordem": bool(self._ck_inv.IsChecked),
                "cortar_vazios": bool(self._ck_vaz.IsChecked),
                "somente_com_aberturas": bool(self._ck_som.IsChecked),
            },
        }
        self.confirmado = True
        self.win.Close()


def run(doc, uidoc, view):
    """Ponto de entrada do botão Cortar Revestimento e Gesso."""
    if not HAS_REVIT or not HAS_WPF:
        return

    walls_vista = list(
        FilteredElementCollector(doc, view.Id)
        .OfCategory(BuiltInCategory.OST_Walls)
        .WhereElementIsNotElementType()
    )
    walls_sel = []
    try:
        for eid in uidoc.Selection.GetElementIds():
            el = doc.GetElement(eid)
            if isinstance(el, Wall):
                walls_sel.append(el)
    except Exception:
        pass

    if not walls_vista and not walls_sel:
        forms.alert(u"Nenhuma parede encontrada na vista ativa ou seleção.", title=u"Cortar Revestimento e Gesso")
        return

    win = CortarRevestimentoWindow(doc, walls_vista, walls_sel, prefs=carregar_preferencias())
    win.ShowDialog()
    if not win.confirmado or not win.resultado:
        return

    salvar_preferencias(win.resultado["prefs"])
    res = aplicar_plano_cortes(doc, win.resultado["plano"], win.resultado["elems_por_id"])

    msg = (
        u"Concluído!\n\n"
        u"✔ Pares unidos (JoinGeometry): {0}\n"
        u"✔ Ordens de corte corrigidas: {1}\n"
        u"✔ Cortes por vazio aplicados (nichos): {2}"
    ).format(res["unidos"], res["invertidos"], res["vazios_cortados"])
    if res["erros"]:
        msg += u"\n\n⚠ Erros ({0}):\n".format(len(res["erros"])) + u"\n".join(res["erros"][:8])
    forms.alert(msg, title=u"Cortar Revestimento e Gesso", warn_icon=bool(res["erros"]))

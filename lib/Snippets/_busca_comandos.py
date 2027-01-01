# -*- coding: utf-8 -*-
"""Busca e despacho dos comandos AutoBIM registrados na faixa."""
import io
import json
import os
import re
import tempfile
import unicodedata

from Snippets import _ui_theme as tema

try:
    unicode
except NameError:
    unicode = str

LIMITE_RECENTES = 15


def _normalizar(texto):
    decomposicao = unicodedata.normalize("NFKD", unicode(texto or u"")).lower()
    return u"".join(c for c in decomposicao if not unicodedata.combining(c))


def filtrar(comandos, consulta, modo, preferencias):
    termos = re.findall(r"\w+", _normalizar(consulta), re.UNICODE)
    ordem = preferencias.get(modo, [])
    if modo in ("favoritos", "recentes"):
        por_id = {cmd["id"]: cmd for cmd in comandos}
        comandos = [por_id[chave] for chave in ordem if chave in por_id]
    resultados = []
    for cmd in comandos:
        nome = _normalizar(cmd["nome"])
        contexto = _normalizar(cmd["caminho"])
        descricao = _normalizar(cmd["descricao"])
        if all(termo in u" ".join((nome, contexto, descricao)) for termo in termos):
            prioridade = sum(0 if termo in nome else 1 if termo in contexto else 2
                             for termo in termos)
            resultados.append((prioridade, cmd))
    return [cmd for _, cmd in sorted(resultados, key=lambda item: item[0])]


def _ler(caminho):
    try:
        with io.open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (IOError, ValueError):
        dados = {}
    if not isinstance(dados, dict):
        dados = {}
    resultado = {}
    for campo in ("favoritos", "recentes"):
        valores = dados.get(campo)
        resultado[campo] = []
        if isinstance(valores, list):
            for valor in valores:
                if isinstance(valor, unicode) and valor not in resultado[campo]:
                    resultado[campo].append(valor)
    resultado["recentes"] = resultado["recentes"][:LIMITE_RECENTES]
    return resultado


def _atualizar(caminho, campo, chave, remover=False):
    pasta = os.path.dirname(caminho)
    if not os.path.isdir(pasta):
        try:
            os.makedirs(pasta)
        except OSError:
            if not os.path.isdir(pasta):
                raise
    dados = _ler(caminho)
    lista = [item for item in dados[campo] if item != chave]
    if not remover:
        lista.insert(0, chave)
    dados[campo] = lista[:LIMITE_RECENTES] if campo == "recentes" else lista
    fd, temporario = tempfile.mkstemp(prefix="busca_", dir=pasta)
    try:
        with io.open(fd, "w", encoding="utf-8") as arquivo:
            arquivo.write(unicode(json.dumps(dados, ensure_ascii=True)))
        if hasattr(os, "replace"):
            os.replace(temporario, caminho)
        else:
            from System.IO import File
            if File.Exists(caminho):
                File.Replace(temporario, caminho, None)
            else:
                File.Move(temporario, caminho)
    finally:
        if os.path.isfile(temporario):
            os.remove(temporario)
    return dados


def _chave_comando(partes):
    # O encoder JSON do IronPython pode interpretar strings CLR com acentos
    # como bytes. Guarde o caminho relativo em uma representação ASCII.
    caminho = u"/".join(partes)
    return u"".join(c if ord(c) < 128 and c != u"~" else u"~{0:06x}".format(ord(c))
                    for c in caminho)


def _rotulo(texto):
    return u" ".join(unicode(texto or u"").split())


def _catalogo(uiapp, raiz, script_atual):
    from pyrevit.api import AdWindows, DB, UI
    from pyrevit.loader import sessionmgr

    def visitar(itens):
        for item in itens:
            yield item
            for filho in visitar(getattr(item, "Items", None) or []):
                yield filho

    barra = AdWindows.ComponentManager.Ribbon
    botoes = {}
    for aba in barra.Tabs:
        for painel in aba.Panels:
            for item in visitar(painel.Source.Items):
                controle = getattr(item, "Id", None)
                if controle:
                    botoes[controle] = item
    categorias = DB.CategorySet()
    uidoc = uiapp.ActiveUIDocument
    if uidoc is not None:
        for eid in uidoc.Selection.GetElementIds():
            elemento = uidoc.Document.GetElement(eid)
            if elemento is not None and elemento.Category is not None:
                categorias.Insert(elemento.Category)
    prefixo = os.path.normcase(os.path.abspath(raiz)) + os.sep
    script_atual = os.path.normcase(os.path.abspath(script_atual))
    comandos = {}
    for cmd in sessionmgr.find_all_commands(cache=False):
        caminho = os.path.abspath(cmd.script or os.curdir)
        normal = os.path.normcase(caminho)
        if not normal.startswith(prefixo) or normal == script_atual:
            continue
        partes = os.path.relpath(caminho, raiz).split(os.sep)
        if not partes[-2].lower().endswith(".pushbutton") or partes[-1] != "script.py":
            continue
        botao = botoes.get(cmd.control_id)
        if botao is None:
            continue
        try:
            id_revit = UI.RevitCommandId.LookupCommandId(cmd.control_id)
            disponivel = (id_revit is not None
                          and cmd.is_available(categorias, zerodoc=uiapp.ActiveUIDocument is None)
                          and uiapp.CanPostCommand(id_revit))
        except Exception:
            id_revit, disponivel = None, False
        chave = _chave_comando(partes[:-1])
        nome = _rotulo(getattr(botao, "Text", None)) or _rotulo(cmd.name)
        comandos[chave] = {
            "id": chave, "nome": nome, "descricao": _rotulo(cmd.tooltip),
            "caminho": u" › ".join(p.rsplit(".", 1)[0] for p in partes[:-2]),
            "revit_id": id_revit, "disponivel": disponivel,
        }
    return sorted(comandos.values(), key=lambda cmd: (_normalizar(cmd["nome"]), cmd["id"]))


XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Buscar comandos"
 Width="760" Height="570" MinWidth="520" MinHeight="400" WindowStartupLocation="CenterOwner">
 <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
 <DockPanel Margin="16">
  <Grid DockPanel.Dock="Bottom" Margin="0,12,0,0">
   <Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
   <TextBlock x:Name="estado" TextWrapping="Wrap" VerticalAlignment="Center" Margin="0,0,12,0"/>
   <StackPanel Orientation="Horizontal" Grid.Column="1">
    <Button x:Name="favoritar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="abrir" Content="Abrir comando" Style="{StaticResource PrimaryCta}"/>
   </StackPanel>
  </Grid>
  <StackPanel DockPanel.Dock="Top">
   <TextBlock Text="Busque pelo nome, painel ou finalidade" Margin="0,0,0,5"/>
   <TextBox x:Name="busca" AutomationProperties.Name="Buscar comandos" Padding="8,6"/>
   <StackPanel Orientation="Horizontal" Margin="0,10,0,10">
    <RadioButton x:Name="todos" Content="Todos" GroupName="filtro" IsChecked="True" Margin="0,0,16,0"/>
    <RadioButton x:Name="favoritos" Content="Favoritos" GroupName="filtro" Margin="0,0,16,0"/>
    <RadioButton x:Name="recentes" Content="Recentes" GroupName="filtro"/>
   </StackPanel>
  </StackPanel>
  <TextBlock DockPanel.Dock="Bottom" x:Name="detalhe" TextWrapping="Wrap" MinHeight="42" Margin="0,10,0,0"/>
  <ListBox x:Name="lista" AutomationProperties.Name="Resultados" ScrollViewer.HorizontalScrollBarVisibility="Disabled"/>
 </DockPanel>
</Window>"""


def executar(caminho_script):
    from System.Windows import Thickness
    from System.Windows.Controls import ListBoxItem, StackPanel, TextBlock
    from System.Windows.Input import Key
    from System.Windows.Interop import WindowInteropHelper
    from System.Windows.Markup import XamlReader
    from pyrevit import HOST_APP, forms

    pasta = os.path.dirname(os.path.abspath(caminho_script))
    raiz = os.path.dirname(os.path.dirname(pasta))
    uiapp = HOST_APP.uiapp
    comandos = _catalogo(uiapp, raiz, caminho_script)
    pasta_usuario = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    caminho = os.path.join(pasta_usuario, "AutoBIM", "busca_comandos.json")
    memoria = {"dados": _ler(caminho), "resultados": [], "escolha": None}
    win = XamlReader.Parse(XAML)
    tema.padronizar_janela(win, caminho_icone=os.path.join(pasta, "icon.png"))
    WindowInteropHelper(win).Owner = uiapp.MainWindowHandle
    busca, lista, detalhe, estado, favoritar, abrir = [
        win.FindName(nome) for nome in ("busca", "lista", "detalhe", "estado", "favoritar", "abrir")]
    modos = {nome: win.FindName(nome) for nome in ("todos", "favoritos", "recentes")}

    def selecionado():
        indice = lista.SelectedIndex
        resultados = memoria["resultados"]
        return resultados[indice] if 0 <= indice < len(resultados) else None

    def atualizar_detalhe(sender=None, args=None):
        cmd = selecionado()
        detalhe.Text = cmd["descricao"] if cmd else u""
        abrir.IsEnabled = bool(cmd and cmd["disponivel"])
        favoritar.IsEnabled = cmd is not None
        favorito = cmd and cmd["id"] in memoria["dados"]["favoritos"]
        favoritar.Content = u"Remover favorito" if favorito else u"Favoritar"

    def atualizar(sender=None, args=None):
        anterior = selecionado()
        modo = next((nome for nome, controle in modos.items() if controle.IsChecked), "todos")
        resultados = filtrar(comandos, busca.Text, modo, memoria["dados"])
        lista.Items.Clear()
        memoria["resultados"] = resultados
        for cmd in resultados:
            item = ListBoxItem()
            bloco = StackPanel()
            titulo = TextBlock()
            titulo.Text = (u"★ " if cmd["id"] in memoria["dados"]["favoritos"] else u"") + cmd["nome"]
            meta = TextBlock()
            meta.Text = cmd["caminho"] + (u"" if cmd["disponivel"] else u" · Indisponível")
            meta.Foreground = tema._pincel(u"#475569")
            bloco.Children.Add(titulo)
            bloco.Children.Add(meta)
            item.Content = bloco
            item.Padding = Thickness(8, 5, 8, 5)
            lista.Items.Add(item)
        lista.SelectedIndex = next((i for i, cmd in enumerate(resultados) if cmd == anterior),
                                   0 if resultados else -1)
        if resultados:
            estado.Text = u"{} resultado(s)".format(len(resultados))
        elif not busca.Text.strip() and modo == "favoritos":
            estado.Text = u"Favorite um comando para encontrá-lo aqui."
        elif not busca.Text.strip() and modo == "recentes":
            estado.Text = u"Os comandos abertos pela busca aparecem aqui."
        else:
            estado.Text = u"Nenhum comando encontrado."
        atualizar_detalhe()

    def alternar(sender, args):
        cmd = selecionado()
        if cmd:
            try:
                memoria["dados"] = _atualizar(caminho, "favoritos", cmd["id"],
                                              cmd["id"] in memoria["dados"]["favoritos"])
                atualizar()
            except Exception as erro:
                estado.Text = u"Não foi possível salvar os favoritos. {}".format(erro)

    def escolher(sender=None, args=None):
        cmd = selecionado()
        if cmd and cmd["disponivel"]:
            memoria["escolha"] = cmd
            win.Close()

    def teclado(sender, args):
        if args.Key == Key.Escape:
            args.Handled = True
            win.Close()
        elif args.Key in (Key.Down, Key.Up) and busca.IsKeyboardFocusWithin and lista.Items.Count:
            args.Handled = True
            direcao = 1 if args.Key == Key.Down else -1
            lista.SelectedIndex = max(0, min(lista.Items.Count - 1, lista.SelectedIndex + direcao))
            lista.ScrollIntoView(lista.SelectedItem)
        elif args.Key == Key.Enter and (busca.IsKeyboardFocusWithin or lista.IsKeyboardFocusWithin):
            args.Handled = True
            escolher()

    busca.TextChanged += atualizar
    for controle in modos.values():
        controle.Checked += atualizar
    lista.SelectionChanged += atualizar_detalhe
    def duplo_clique(sender, args):
        from System.Windows.Media import VisualTreeHelper
        origem = args.OriginalSource
        while origem is not None and origem != lista:
            if isinstance(origem, ListBoxItem):
                escolher()
                return
            origem = VisualTreeHelper.GetParent(origem)

    lista.MouseDoubleClick += duplo_clique
    favoritar.Click += alternar
    abrir.Click += escolher
    win.PreviewKeyDown += teclado
    win.Loaded += lambda sender, args: busca.Focus()
    atualizar()
    win.ShowDialog()

    cmd = memoria["escolha"]
    if cmd is None:
        return
    try:
        if not uiapp.CanPostCommand(cmd["revit_id"]):
            forms.alert(u"O comando ficou indisponível no contexto atual.", title=u"Buscar comandos")
            return
        uiapp.PostCommand(cmd["revit_id"])
    except Exception as erro:
        forms.alert(u"Não foi possível abrir o comando. {}".format(erro), title=u"Buscar comandos")
        return
    try:
        _atualizar(caminho, "recentes", cmd["id"])
    except Exception as erro:
        from pyrevit import script
        script.get_logger().warning(u"Não foi possível salvar os comandos recentes: {}".format(erro))

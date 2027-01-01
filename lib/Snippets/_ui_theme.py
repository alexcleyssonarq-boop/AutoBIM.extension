# -*- coding: utf-8 -*-
"""Tema compartilhado AutoBIM (XAML 2 colunas) e motor de previas 2D ao vivo.

Compativel com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
"""

import math
import os
import struct
import zlib

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("System.Drawing")
except Exception:
    pass

try:
    from System import Array, Byte, TimeSpan
    import System.Drawing as SD
    import System.Drawing.Drawing2D as SD2D
    import System.Drawing.Imaging as SDI
    from System.IO import MemoryStream
    HAS_SYSTEM_DRAWING = True
except Exception:
    Array = None
    Byte = None
    TimeSpan = None
    SD = None
    SD2D = None
    SDI = None
    MemoryStream = None
    HAS_SYSTEM_DRAWING = False

try:
    import clr
    clr.AddReference("WindowsBase")
    clr.AddReference("PresentationCore")
    clr.AddReference("PresentationFramework")
    from System.Windows.Media import Color as WpfColor, SolidColorBrush
    from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
    from System.Windows.Threading import DispatcherTimer
    HAS_WPF = True
except Exception:
    WpfColor = None
    SolidColorBrush = None
    BitmapCacheOption = None
    BitmapImage = None
    DispatcherTimer = None
    HAS_WPF = False


# ==============================================================================
# TOKENS VISUAIS AUTOBIM
# ==============================================================================

COR_HEADER = u"#0F172A"
COR_SUBHEADER = u"#94A3B8"
COR_DESTAQUE = u"#0284C7"
COR_DESTAQUE_SUAVE = u"#F0F9FF"
COR_FUNDO = u"#EAF0F6"
COR_CABECALHO_CLARO = u"#F1F5F9"
COR_CARD = u"#FFFFFF"
COR_BORDA = u"#E2E8F0"
COR_BORDA_CTRL = u"#CBD5E1"
COR_TEXTO = u"#0F172A"
COR_TEXTO_SEC = u"#334155"
COR_TEXTO_MUTED = u"#64748B"

FONTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "plus_jakarta_sans"))
FONT_FAMILY_NAME = u"Plus Jakarta Sans"
_SD_FONT_COLLECTION = None
_SD_FONT_FAMILY = None


def obter_font_family_xaml():
    """Retorna URI file:/// para a fonte embutida com fallback para Segoe UI."""
    reg = os.path.join(FONTS_DIR, "PlusJakartaSans-Regular.ttf")
    if not os.path.isfile(reg):
        return u"Segoe UI"
    pasta = FONTS_DIR.rstrip("\\/") + os.sep
    try:
        from System import Uri
        base_uri = unicode(Uri(pasta).AbsoluteUri)
    except Exception:
        base_uri = u"file:///" + FONTS_DIR.replace("\\", "/").rstrip("/") + u"/"
    if not base_uri.endswith(u"/"):
        base_uri = base_uri + u"/"
    return base_uri + u"#" + FONT_FAMILY_NAME + u", Segoe UI"


def _obter_sd_font_family():
    global _SD_FONT_COLLECTION, _SD_FONT_FAMILY
    if _SD_FONT_FAMILY is not None:
        return _SD_FONT_FAMILY
    if not HAS_SYSTEM_DRAWING:
        return None
    try:
        import System.Drawing.Text as SDT
        arquivos = [
            os.path.join(FONTS_DIR, "PlusJakartaSans-Regular.ttf"),
            os.path.join(FONTS_DIR, "PlusJakartaSans-Medium.ttf"),
            os.path.join(FONTS_DIR, "PlusJakartaSans-SemiBold.ttf"),
            os.path.join(FONTS_DIR, "PlusJakartaSans-Bold.ttf"),
        ]
        existentes = [p for p in arquivos if os.path.isfile(p)]
        if not existentes:
            return None
        col = SDT.PrivateFontCollection()
        for p in existentes:
            col.AddFontFile(p)
        if col.Families and col.Families.Length > 0:
            _SD_FONT_COLLECTION = col
            _SD_FONT_FAMILY = col.Families[0]
            return _SD_FONT_FAMILY
    except Exception:
        pass
    return None


def criar_fonte_sd(tamanho, estilo=None):
    """Cria SD.Font com a fonte embutida do AutoBIM (fallback para Segoe UI)."""
    fam = _obter_sd_font_family()
    tam = float(tamanho)
    if fam is not None:
        if estilo is not None:
            return SD.Font(fam, tam, estilo)
        return SD.Font(fam, tam)
    if estilo is not None:
        return SD.Font("Segoe UI", tam, estilo)
    return SD.Font("Segoe UI", tam)


def aplicar_fonte_janela(win):
    """Aplica a FontFamily embutida do AutoBIM em qualquer Window WPF."""
    if win is None or not HAS_WPF:
        return
    try:
        from System.Windows.Media import FontFamily as WpfFontFamily
        win.FontFamily = WpfFontFamily(obter_font_family_xaml())
    except Exception:
        pass


# ==============================================================================
# ESTILOS E CONSTRUTOR DE JANELA 2 COLUNAS
# ==============================================================================

# Recursos opcionais para migrar cada janela sem alterar as demais.
XAML_OPCAO_C = u"""
    <Style x:Key="CabecalhoClaro" TargetType="Border">
        <Setter Property="Background" Value="__FUNDO_CABECALHO__"/>
        <Setter Property="BorderBrush" Value="#E2E8F0"/>
        <Setter Property="BorderThickness" Value="0,0,0,1"/>
        <Setter Property="Padding" Value="20,14"/>
    </Style>
    <Style x:Key="TituloCabecalhoClaro" TargetType="TextBlock">
        <Setter Property="Foreground" Value="#0F172A"/>
        <Setter Property="FontSize" Value="19"/>
        <Setter Property="FontWeight" Value="Bold"/>
    </Style>
    <Style x:Key="DescricaoCabecalhoClaro" TargetType="TextBlock">
        <Setter Property="Foreground" Value="#475569"/>
        <Setter Property="FontSize" Value="12"/>
        <Setter Property="Margin" Value="0,3,0,0"/>
        <Setter Property="TextWrapping" Value="Wrap"/>
    </Style>
    <Style TargetType="TextBox">
        <Setter Property="Foreground" Value="#0F172A"/>
        <Setter Property="Background" Value="White"/>
        <Setter Property="BorderBrush" Value="#CBD5E1"/>
        <Setter Property="Padding" Value="9,4"/>
        <Setter Property="Template">
            <Setter.Value>
                <ControlTemplate TargetType="TextBox">
                    <Border x:Name="frame" CornerRadius="5" BorderThickness="1"
                            BorderBrush="{TemplateBinding BorderBrush}" Background="{TemplateBinding Background}">
                        <ScrollViewer x:Name="PART_ContentHost"/>
                    </Border>
                    <ControlTemplate.Triggers>
                        <Trigger Property="IsMouseOver" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#94A3B8"/>
                        </Trigger>
                        <Trigger Property="IsKeyboardFocusWithin" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                            <Setter TargetName="frame" Property="Background" Value="#F0F9FF"/>
                        </Trigger>
                        <Trigger Property="IsEnabled" Value="False">
                            <Setter TargetName="frame" Property="Opacity" Value="0.55"/>
                        </Trigger>
                    </ControlTemplate.Triggers>
                </ControlTemplate>
            </Setter.Value>
        </Setter>
    </Style>
    <Style TargetType="ComboBox">
        <Setter Property="Foreground" Value="#0F172A"/>
        <Setter Property="MaxDropDownHeight" Value="270"/>
        <Setter Property="Template">
            <Setter.Value>
                <ControlTemplate TargetType="ComboBox">
                    <Grid>
                        <Border x:Name="frame" CornerRadius="5" BorderThickness="1"
                                Background="White" BorderBrush="#CBD5E1"/>
                        <ToggleButton Focusable="False" ClickMode="Press"
                            IsChecked="{Binding IsDropDownOpen, RelativeSource={RelativeSource TemplatedParent}, Mode=TwoWay}">
                            <ToggleButton.Template>
                                <ControlTemplate TargetType="ToggleButton">
                                    <Grid Background="Transparent">
                                        <Path Data="M0,0 L4,4 8,0" Stroke="#475569" StrokeThickness="1.5"
                                            HorizontalAlignment="Right" VerticalAlignment="Center" Margin="0,0,11,0"/>
                                    </Grid>
                                </ControlTemplate>
                            </ToggleButton.Template>
                        </ToggleButton>
                        <ContentPresenter x:Name="selection" IsHitTestVisible="False" Margin="10,0,28,0"
                            VerticalAlignment="Center" Content="{TemplateBinding SelectionBoxItem}"
                            ContentTemplate="{TemplateBinding SelectionBoxItemTemplate}"/>
                        <TextBox x:Name="PART_EditableTextBox" Style="{x:Null}" Visibility="Collapsed"
                            Background="Transparent" BorderThickness="0" Margin="7,2,28,2"
                            IsReadOnly="{TemplateBinding IsReadOnly}" VerticalContentAlignment="Center"/>
                        <Popup x:Name="PART_Popup" Placement="Bottom" AllowsTransparency="True"
                               IsOpen="{TemplateBinding IsDropDownOpen}" Focusable="False">
                            <Border MinWidth="{Binding ActualWidth, RelativeSource={RelativeSource TemplatedParent}}"
                                    MaxHeight="{TemplateBinding MaxDropDownHeight}" Background="White"
                                    CornerRadius="5" Margin="0,3" BorderBrush="#CBD5E1" BorderThickness="1" Padding="4">
                                <ScrollViewer CanContentScroll="True" VerticalScrollBarVisibility="Auto">
                                    <ItemsPresenter KeyboardNavigation.DirectionalNavigation="Contained"/>
                                </ScrollViewer>
                            </Border>
                        </Popup>
                    </Grid>
                    <ControlTemplate.Triggers>
                        <Trigger Property="IsEditable" Value="True">
                            <Setter TargetName="selection" Property="Visibility" Value="Collapsed"/>
                            <Setter TargetName="PART_EditableTextBox" Property="Visibility" Value="Visible"/>
                            <Setter Property="IsTabStop" Value="False"/>
                        </Trigger>
                        <Trigger Property="IsMouseOver" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#94A3B8"/>
                        </Trigger>
                        <Trigger Property="IsKeyboardFocusWithin" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                            <Setter TargetName="frame" Property="Background" Value="#F0F9FF"/>
                        </Trigger>
                        <Trigger Property="IsDropDownOpen" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                        </Trigger>
                        <Trigger Property="IsEnabled" Value="False">
                            <Setter Property="Opacity" Value="0.55"/>
                        </Trigger>
                    </ControlTemplate.Triggers>
                </ControlTemplate>
            </Setter.Value>
        </Setter>
    </Style>
    <Style x:Key="PillBtn" TargetType="Button">
        <Setter Property="Foreground" Value="#334155"/>
        <Setter Property="Background" Value="White"/>
        <Setter Property="BorderBrush" Value="#CBD5E1"/>
        <Setter Property="Padding" Value="12,5"/>
        <Setter Property="Margin" Value="0,0,6,4"/>
        <Setter Property="FontSize" Value="11.5"/>
        <Setter Property="FontWeight" Value="SemiBold"/>
        <Setter Property="Cursor" Value="Hand"/>
        <Setter Property="HorizontalContentAlignment" Value="Center"/>
        <Setter Property="Template">
            <Setter.Value>
                <ControlTemplate TargetType="Button">
                    <Border x:Name="frame" CornerRadius="5" BorderThickness="1"
                            Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}"
                            Padding="{TemplateBinding Padding}">
                        <ContentPresenter HorizontalAlignment="{TemplateBinding HorizontalContentAlignment}" VerticalAlignment="Center"/>
                    </Border>
                    <ControlTemplate.Triggers>
                        <Trigger Property="IsMouseOver" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                            <Setter TargetName="frame" Property="Opacity" Value="0.9"/>
                        </Trigger>
                        <Trigger Property="IsKeyboardFocused" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                        </Trigger>
                        <Trigger Property="IsPressed" Value="True">
                            <Setter TargetName="frame" Property="Opacity" Value="0.72"/>
                        </Trigger>
                        <Trigger Property="IsEnabled" Value="False">
                            <Setter TargetName="frame" Property="Opacity" Value="0.48"/>
                        </Trigger>
                    </ControlTemplate.Triggers>
                </ControlTemplate>
            </Setter.Value>
        </Setter>
    </Style>
    <Style x:Key="FloatPillBtn" TargetType="Button" BasedOn="{StaticResource PillBtn}">
        <Setter Property="Padding" Value="8,4"/>
        <Setter Property="Margin" Value="2,0"/>
        <Setter Property="FontSize" Value="11"/>
    </Style>
    <Style x:Key="SecondaryCta" TargetType="Button" BasedOn="{StaticResource PillBtn}">
        <Setter Property="Margin" Value="0"/>
        <Setter Property="Padding" Value="15,7"/>
        <Setter Property="FontSize" Value="12"/>
    </Style>
    <Style x:Key="PrimaryCta" TargetType="Button" BasedOn="{StaticResource SecondaryCta}">
        <Setter Property="Foreground" Value="White"/>
        <Setter Property="BorderBrush" Value="#0284C7"/>
        <Setter Property="Background" Value="#0284C7"/>
        <Setter Property="Padding" Value="18,8"/>
    </Style>
    <Style x:Key="OpcaoPill" TargetType="CheckBox">
        <Setter Property="Cursor" Value="Hand"/>
        <Setter Property="Foreground" Value="#334155"/>
        <Setter Property="HorizontalAlignment" Value="Left"/>
        <Setter Property="Template">
            <Setter.Value>
                <ControlTemplate TargetType="CheckBox">
                    <Border x:Name="frame" Background="White" BorderBrush="#CBD5E1"
                            BorderThickness="1" CornerRadius="5" Padding="10,5">
                        <DockPanel>
                            <Border x:Name="mark" Width="13" Height="13" CornerRadius="3" Margin="0,0,7,0"
                                    BorderBrush="#94A3B8" BorderThickness="1" VerticalAlignment="Center">
                                <Path x:Name="check" Data="M1,5 L4,8 10,2" Stroke="White" StrokeThickness="1.6" Visibility="Hidden"/>
                            </Border>
                            <TextBlock Text="{TemplateBinding Content}" TextWrapping="Wrap"/>
                        </DockPanel>
                    </Border>
                    <ControlTemplate.Triggers>
                        <Trigger Property="IsChecked" Value="True">
                            <Setter TargetName="frame" Property="Background" Value="#0F172A"/>
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0F172A"/>
                            <Setter TargetName="mark" Property="BorderBrush" Value="#E2E8F0"/>
                            <Setter TargetName="check" Property="Visibility" Value="Visible"/>
                            <Setter Property="Foreground" Value="White"/>
                        </Trigger>
                        <Trigger Property="IsMouseOver" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                        </Trigger>
                        <Trigger Property="IsKeyboardFocused" Value="True">
                            <Setter TargetName="frame" Property="BorderBrush" Value="#0284C7"/>
                        </Trigger>
                        <Trigger Property="IsEnabled" Value="False">
                            <Setter Property="Opacity" Value="0.5"/>
                        </Trigger>
                    </ControlTemplate.Triggers>
                </ControlTemplate>
            </Setter.Value>
        </Setter>
    </Style>
""".replace(u"__FUNDO_CABECALHO__", COR_CABECALHO_CLARO)


def _aplicar_fundo_janela(win):
    from System.Windows.Controls import Border, Panel
    fundo = _pincel(COR_FUNDO)
    win.Background = fundo
    raiz = win.Content
    if isinstance(raiz, (Panel, Border)) and unicode(raiz.Background) in (
            u"#FFFFFFFF", u"#FFF8FAFC", u"#FFF1F5F9"):
        raiz.Background = fundo


def aplicar_cabecalho(win, caminho_icone):
    u"""Aplica a fonte e carrega o ícone sem manter o PNG bloqueado."""
    aplicar_fonte_janela(win)
    _aplicar_fundo_janela(win)
    if not os.path.isfile(caminho_icone):
        return
    win.img_comando.Source = _carregar_icone(caminho_icone)


def _pincel(cor):
    from System.Windows.Media import ColorConverter
    return SolidColorBrush(ColorConverter.ConvertFromString(cor))


def _carregar_icone(caminho_icone):
    from System import Uri
    from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
    imagem = BitmapImage()
    imagem.BeginInit()
    imagem.CacheOption = BitmapCacheOption.OnLoad
    imagem.UriSource = Uri(os.path.abspath(caminho_icone))
    imagem.EndInit()
    imagem.Freeze()
    return imagem


def _controles_visuais(raiz):
    from System.Windows.Media import VisualTreeHelper
    for indice in range(VisualTreeHelper.GetChildrenCount(raiz)):
        filho = VisualTreeHelper.GetChild(raiz, indice)
        yield filho
        for controle in _controles_visuais(filho):
            yield controle


def padronizar_janela(win, passos_guiados=(), caminho_icone=None):
    u"""Aplica o cabeçalho e o guia às janelas WPF do AutoBIM."""
    if not HAS_WPF or win.Content is None:
        return
    from System.Windows import Visibility
    from System.Windows.Controls import Border, Button, ComboBox, Dock, DockPanel, Grid
    from System.Windows.Controls import ItemsControl, ListBox, Panel, TextBlock, TextBox
    from System.Windows.Controls.Primitives import ToggleButton
    from System.Windows.Markup import XamlReader
    from Snippets._ui_guia import GuiaPassos

    conteudo = win.Content
    cab = XamlReader.Parse(XAML_CABECALHO_JANELA)
    cab.Style = cab.Resources["CabecalhoClaro"]
    titulo = cab.FindName("titulo_cabecalho")
    icone = cab.FindName("icone_cabecalho")
    ajuda = cab.FindName("ajuda_cabecalho")
    titulo.Text = win.Title or u"AutoBIM"
    if caminho_icone is None:
        from pyrevit import EXEC_PARAMS
        pasta = getattr(EXEC_PARAMS, "command_path", None)
        if pasta:
            caminho_icone = os.path.join(pasta, "icon.png")
    aplicar_fonte_janela(win)
    _aplicar_fundo_janela(win)
    if caminho_icone and os.path.isfile(caminho_icone):
        icone.Source = _carregar_icone(caminho_icone)
        icone.Visibility = Visibility.Visible

    if isinstance(conteudo, Panel):
        for antigo in list(conteudo.Children):
            if not isinstance(antigo, Border) or unicode(antigo.Background) != u"#FF0F172A":
                continue
            bloco = antigo.Child
            if bloco is None:
                break
            antigo.Child = None
            for item in [bloco] + list(_controles_visuais(bloco)):
                if isinstance(item, TextBlock):
                    cor = unicode(item.Foreground)
                    if cor in (u"#FFFFFFFF", u"#FFF8FAFC", u"#FF94A3B8", u"#FFCBD5E1", u"#FFE2E8F0"):
                        item.Foreground = _pincel(COR_TEXTO_SEC)
                if isinstance(item, Border) and unicode(item.Background) == u"#FF1E293B":
                    item.Background = _pincel(COR_FUNDO)
                    item.BorderBrush = _pincel(COR_BORDA)
            conteudo.Children.Remove(antigo)
            cab.FindName("texto_cabecalho").Children.Remove(titulo)
            cab.FindName("texto_cabecalho").Children.Add(bloco)
            break

    win.Content = None
    painel = DockPanel()
    DockPanel.SetDock(cab, Dock.Top)
    painel.Children.Add(cab)
    painel.Children.Add(conteudo)
    raiz = Grid()
    raiz.Background = win.Background
    raiz.Children.Add(painel)
    win.Content = raiz
    guia = GuiaPassos(win, {nome: cab.Resources[nome]
                            for nome in ("PrimaryCta", "SecondaryCta")})

    def abrir(sender, args):
        alvo_previa = win.FindName("sv_col_dir")
        campos = []
        botoes = []
        area = win.FindName("sv_col_esq") or conteudo
        for item in _controles_visuais(area):
            if not hasattr(item, "IsVisible") or not item.IsVisible:
                continue
            if isinstance(item, (TextBox, ComboBox, ToggleButton, ListBox, ItemsControl)):
                if getattr(item, "Name", None):
                    campos.append(item)
            elif isinstance(item, Button) and getattr(item, "Name", None):
                botoes.append(item)
        passos = []
        for nome, titulo_passo, texto in passos_guiados:
            alvo = win.FindName(nome)
            if alvo is not None and alvo.IsVisible:
                passos.append((alvo, None, titulo_passo, texto))
        if not passos and (campos or botoes):
            passos.append(((campos or botoes)[0], None, u"Configure o comando",
                           u"Revise as opções disponíveis em {}.".format(win.Title)))
        if alvo_previa is not None and alvo_previa.IsVisible:
            passos.append((alvo_previa, None, u"Confira a prévia",
                           u"Observe o resultado dos parâmetros antes de confirmar."))
        acoes = [win.FindName(nome) for nome in ("btn_ok", "confirmar", "btn_aplicar")]
        acoes.extend(item for item in _controles_visuais(conteudo)
                     if isinstance(item, Button) and item.IsDefault)
        for acao in acoes:
            if acao is not None and acao.IsVisible:
                passos.append((acao, None, u"Confirme a operação",
                               u"Confira as opções escolhidas antes de executar o comando."))
                break
        if not passos:
            passos.append((cab, None, u"Use os controles da janela",
                           u"Confira as informações e escolha a ação disponível."))
        guia.abrir(passos)

    ajuda.Click += abrir
    win.PreviewKeyDown += lambda sender, args: guia.tecla(args)
    return guia


XAML_CABECALHO_JANELA = u"""<Border xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">
 <Border.Resources>{recursos}</Border.Resources>
 <DockPanel LastChildFill="True">
  <Button x:Name="ajuda_cabecalho" DockPanel.Dock="Right" Content="Como usar"
          Style="{StaticResource SecondaryCta}" Margin="12,0,0,0" VerticalAlignment="Center"/>
  <Image x:Name="icone_cabecalho" DockPanel.Dock="Left" Width="32" Height="32"
         Visibility="Collapsed" Margin="0,0,12,0" VerticalAlignment="Center"/>
  <StackPanel x:Name="texto_cabecalho" VerticalAlignment="Center">
   <TextBlock x:Name="titulo_cabecalho" Style="{StaticResource TituloCabecalhoClaro}" TextWrapping="Wrap"/>
  </StackPanel>
 </DockPanel>
</Border>""".replace(u"{recursos}", XAML_OPCAO_C)


XAML_RESOURCES_AUTOBIM = u"""
        <Style x:Key="Card" TargetType="Border">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="BorderBrush" Value="#E2E8F0"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="CornerRadius" Value="10"/>
            <Setter Property="Padding" Value="12,10"/>
            <Setter Property="Margin" Value="0,0,0,10"/>
        </Style>
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,6"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="Margin" Value="0,0,0,3"/>
        </Style>
        <Style x:Key="HintLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
        <Style x:Key="PillBtn" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="BorderBrush" Value="#CBD5E1"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="12,5"/>
            <Setter Property="Margin" Value="0,0,6,6"/>
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="{TemplateBinding BorderThickness}"
                                CornerRadius="14" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="PrimaryCta" TargetType="Button">
            <Setter Property="Background" Value="#0284C7"/>
            <Setter Property="Foreground" Value="#FFFFFF"/>
            <Setter Property="BorderThickness" Value="0"/>
            <Setter Property="Padding" Value="18,8"/>
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}" CornerRadius="16" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
        <Style x:Key="SecondaryCta" TargetType="Button">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="Foreground" Value="#0F172A"/>
            <Setter Property="BorderBrush" Value="#CBD5E1"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="Padding" Value="14,7"/>
            <Setter Property="FontSize" Value="12"/>
            <Setter Property="Cursor" Value="Hand"/>
            <Setter Property="Template">
                <Setter.Value>
                    <ControlTemplate TargetType="Button">
                        <Border Background="{TemplateBinding Background}"
                                BorderBrush="{TemplateBinding BorderBrush}"
                                BorderThickness="1" CornerRadius="16" Padding="{TemplateBinding Padding}">
                            <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>
                    </ControlTemplate>
                </Setter.Value>
            </Setter>
        </Style>
"""


def _esc_xml(texto):
    s = unicode(texto or u"")
    s = s.replace(u"&", u"&amp;")
    s = s.replace(u"<", u"&lt;")
    s = s.replace(u">", u"&gt;")
    s = s.replace(u'"', u"&quot;")
    return s


def montar_janela_duas_colunas_xaml(
    titulo_janela,
    titulo_header,
    subtitulo_header,
    conteudo_esq_xaml,
    texto_ok,
    nome_btn_cancel=u"btn_cancelar",
    badge_header=u"AutoBIM",
    largura=880,
    altura=620,
    largura_preview=345,
    titulo_preview=u"PRÉVIA ESQUEMÁTICA AO VIVO",
    legenda_preview=u"Diagrama atualizado em tempo real conforme os parâmetros.",
    com_3d=False,
):
    """Monta XAML WPF no padrao visual AutoBIM de 2 colunas com card de previa ao vivo."""
    if com_3d:
        bloco_tabs_3d = u"""                        <Grid Margin="0,0,0,8">
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <WrapPanel Grid.Column="0">
                                <Button x:Name="btn_prev_2d" Content="2D Esquemático" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_prev_3d" Content="3D Interativo" Style="{StaticResource PillBtn}"/>
                            </WrapPanel>
                            <Button x:Name="btn_reset_3d" Grid.Column="1" Content="Resetar" Style="{StaticResource SecondaryCta}" Padding="9,3" FontSize="10.5" VerticalAlignment="Top" Visibility="Collapsed"/>
                        </Grid>"""
        bloco_area_previa = u"""                        <Border Height="305" Background="#F8FAFC" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="4" ClipToBounds="True">
                            <Grid>
                                <Image x:Name="img_previa" Stretch="Uniform" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                                <Grid x:Name="pnl_viewport_3d" Visibility="Collapsed" Background="#F8FAFC">
                                    <Viewport3D x:Name="vp_3d"/>
                                    <Border Background="#CC0F172A" CornerRadius="6" Padding="8,3" HorizontalAlignment="Center" VerticalAlignment="Bottom" Margin="0,0,0,6" IsHitTestVisible="False">
                                        <TextBlock Text="Arraste: orbitar · Scroll: zoom · Botão direito: mover" FontSize="9.5" Foreground="#F8FAFC"/>
                                    </Border>
                                </Grid>
                            </Grid>
                        </Border>"""
    else:
        bloco_tabs_3d = u""
        bloco_area_previa = u"""                        <Border Height="305" Background="#F8FAFC" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="4" ClipToBounds="True">
                            <Image x:Name="img_previa" Stretch="Uniform" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                        </Border>"""

    return u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="{titulo_janela}"
        Width="{largura}" SizeToContent="Height" MinWidth="780" MinHeight="480"
        WindowStartupLocation="CenterScreen" Background="#F8FAFC"
        FontFamily="{font_family}" FontSize="12">
    <Window.Resources>{resources}
    </Window.Resources>
    <Grid>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" Background="#0F172A" Padding="18,12">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0">
                    <TextBlock Text="{titulo_header}" FontSize="16" FontWeight="Bold" Foreground="#F8FAFC"/>
                    <TextBlock Text="{subtitulo_header}" FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0" TextWrapping="Wrap"/>
                </StackPanel>
                <Border Grid.Column="1" Background="#1E293B" BorderBrush="#334155" BorderThickness="1" CornerRadius="13" Padding="12,5" VerticalAlignment="Center" Margin="12,0,0,0">
                    <TextBlock Text="{badge_header}" FontSize="11" FontWeight="SemiBold" Foreground="#CBD5E1"/>
                </Border>
            </Grid>
        </Border>

        <Grid Grid.Row="1" Margin="16,12,16,8">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="14"/>
                <ColumnDefinition Width="{largura_preview}"/>
            </Grid.ColumnDefinitions>

            <ScrollViewer x:Name="sv_col_esq" Grid.Column="0" VerticalScrollBarVisibility="Auto" MaxHeight="780" Padding="0,0,6,0">
                <StackPanel>
{conteudo_esq}
                </StackPanel>
            </ScrollViewer>

            <ScrollViewer x:Name="sv_col_dir" Grid.Column="2" VerticalScrollBarVisibility="Auto" MaxHeight="780" Padding="0,0,2,0">
                <Border Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12">
                    <StackPanel>
                        <TextBlock Text="{titulo_preview}" Style="{{StaticResource SecTitle}}" Margin="0,0,0,8"/>
{bloco_tabs_3d}
{bloco_area_previa}
                        <Border Background="#F0F9FF" BorderBrush="#BAE6FD" BorderThickness="1" CornerRadius="8" Padding="10,7" Margin="0,10,0,0">
                            <TextBlock x:Name="lbl_previa_resumo" Text="" FontSize="11" Foreground="#0C4A6E" TextWrapping="Wrap"/>
                        </Border>
                        <TextBlock x:Name="lbl_previa_legenda" Text="{legenda_preview}" FontSize="10.5" Foreground="#64748B" TextWrapping="Wrap" Margin="0,8,0,0"/>
                    </StackPanel>
                </Border>
            </ScrollViewer>
        </Grid>

        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
                <Button x:Name="{nome_btn_cancel}" Content="Cancelar" Style="{{StaticResource SecondaryCta}}" Margin="0,0,8,0" MinWidth="96"/>
                <Button x:Name="btn_ok" Content="{texto_ok}" IsDefault="True" Style="{{StaticResource PrimaryCta}}" MinWidth="148"/>
            </StackPanel>
        </Border>
    </Grid>
</Window>""".format(
        titulo_janela=_esc_xml(titulo_janela),
        largura=int(largura),
        resources=XAML_RESOURCES_AUTOBIM,
        titulo_header=_esc_xml(titulo_header),
        subtitulo_header=_esc_xml(subtitulo_header),
        badge_header=_esc_xml(badge_header),
        largura_preview=int(largura_preview),
        conteudo_esq=unicode(conteudo_esq_xaml or u""),
        titulo_preview=_esc_xml(titulo_preview),
        bloco_tabs_3d=bloco_tabs_3d,
        bloco_area_previa=bloco_area_previa,
        legenda_preview=_esc_xml(legenda_preview),
        nome_btn_cancel=_esc_xml(nome_btn_cancel),
        texto_ok=_esc_xml(texto_ok),
        font_family=_esc_xml(obter_font_family_xaml()),
    )


# ==============================================================================
# HELPERS WPF E CONVERSAO
# ==============================================================================

def parse_float_br(texto, default=0.0):
    s = unicode(texto or u"").strip().replace(u",", u".")
    try:
        return float(s)
    except Exception:
        return float(default)


def bytes_png_para_bitmap_wpf(png_bytes):
    if BitmapImage is None or MemoryStream is None or Array is None or Byte is None or not png_bytes:
        return None
    arr = Array[Byte](bytearray(png_bytes))
    ms = MemoryStream(arr)
    bi = BitmapImage()
    bi.BeginInit()
    bi.CacheOption = BitmapCacheOption.OnLoad
    bi.StreamSource = ms
    bi.EndInit()
    bi.Freeze()
    return bi


def aplicar_estilo_pilula(btn, ativo):
    if btn is None or WpfColor is None or SolidColorBrush is None or Byte is None:
        return
    if ativo:
        btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
        btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
        btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
    else:
        btn.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
        btn.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
        btn.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))


def _ajustar_altura_max_scroll(win):
    """Limita MaxHeight dos ScrollViewers a area util do monitor para nao cortar rodape."""
    if win is None or not hasattr(win, "FindName"):
        return
    try:
        from System.Windows import SystemParameters
        max_sv = max(460.0, float(SystemParameters.WorkArea.Height) - 150.0)
        for nm in ("sv_col_esq", "sv_col_dir"):
            sv = win.FindName(nm)
            if sv is not None:
                sv.MaxHeight = max_sv
    except Exception:
        pass


def conectar_preview_ao_vivo(
    win,
    render_fn,
    controles_texto=(),
    controles_combo=(),
    controles_check=(),
    img_name="img_previa",
    lbl_resumo_name="lbl_previa_resumo",
):
    """Conecta atualizacao automatica da previa 2D em controles WPF com debounce."""
    _ajustar_altura_max_scroll(win)
    img_el = win.FindName(img_name) if hasattr(win, "FindName") else None
    lbl_el = win.FindName(lbl_resumo_name) if hasattr(win, "FindName") else None
    timer_box = {"timer": None}

    def _atualizar(s=None, e=None):
        try:
            if timer_box["timer"] is not None:
                timer_box["timer"].Stop()
            res = render_fn()
            if not res:
                return
            png_bytes, resumo = res
            if img_el is not None and png_bytes:
                bmp = bytes_png_para_bitmap_wpf(png_bytes)
                if bmp is not None:
                    img_el.Source = bmp
            if lbl_el is not None:
                lbl_el.Text = unicode(resumo or u"")
        except Exception:
            pass

    def _agendar(s=None, e=None):
        try:
            if timer_box["timer"] is not None:
                timer_box["timer"].Stop()
                timer_box["timer"].Start()
            else:
                _atualizar()
        except Exception:
            _atualizar()

    if DispatcherTimer is not None and TimeSpan is not None:
        try:
            t = DispatcherTimer()
            t.Interval = TimeSpan.FromMilliseconds(90)
            t.Tick += _atualizar
            timer_box["timer"] = t
        except Exception:
            timer_box["timer"] = None

    for ctrl in (controles_texto or ()):
        if ctrl is None:
            continue
        try:
            ctrl.TextChanged += _agendar
        except Exception:
            pass

    for ctrl in (controles_combo or ()):
        if ctrl is None:
            continue
        try:
            ctrl.SelectionChanged += _atualizar
        except Exception:
            pass

    for ctrl in (controles_check or ()):
        if ctrl is None:
            continue
        try:
            ctrl.Checked += _atualizar
            ctrl.Unchecked += _atualizar
        except Exception:
            pass

    _atualizar()
    return _atualizar


def conectar_preview_2d_3d_ao_vivo(
    win,
    render_2d_fn,
    cena_3d_fn,
    controles_texto=(),
    controles_combo=(),
    controles_check=(),
):
    """Conecta alternancia 2D Esquematico / 3D Interativo (Viewport3D) em tempo real."""
    _ajustar_altura_max_scroll(win)
    img_el = win.FindName("img_previa") if hasattr(win, "FindName") else None
    pnl_3d = win.FindName("pnl_viewport_3d") if hasattr(win, "FindName") else None
    vp_3d = win.FindName("vp_3d") if hasattr(win, "FindName") else None
    btn_2d = win.FindName("btn_prev_2d") if hasattr(win, "FindName") else None
    btn_3d = win.FindName("btn_prev_3d") if hasattr(win, "FindName") else None
    btn_reset = win.FindName("btn_reset_3d") if hasattr(win, "FindName") else None
    lbl_el = win.FindName("lbl_previa_resumo") if hasattr(win, "FindName") else None

    estado = {"modo": "2d", "ctrl": None, "timer": None}
    try:
        if vp_3d is not None:
            from Snippets._viewport3d_wpf import ControladorViewport3D
            estado["ctrl"] = ControladorViewport3D(vp_3d, host_element=pnl_3d, suavizar=True)
    except Exception:
        estado["ctrl"] = None

    def _atualizar_estilos():
        eh_3d = (estado["modo"] == "3d")
        aplicar_estilo_pilula(btn_2d, not eh_3d)
        aplicar_estilo_pilula(btn_3d, eh_3d)
        try:
            from System.Windows import Visibility as WpfVis
            if img_el is not None:
                img_el.Visibility = WpfVis.Collapsed if eh_3d else WpfVis.Visible
            if pnl_3d is not None:
                pnl_3d.Visibility = WpfVis.Visible if eh_3d else WpfVis.Collapsed
            if btn_reset is not None:
                btn_reset.Visibility = WpfVis.Visible if eh_3d else WpfVis.Collapsed
        except Exception:
            pass

    def _atualizar(s=None, e=None):
        try:
            if estado["timer"] is not None:
                estado["timer"].Stop()
            res2d = render_2d_fn()
            if res2d:
                png_bytes, resumo = res2d
                if lbl_el is not None:
                    lbl_el.Text = unicode(resumo or u"")
                if estado["modo"] == "2d" and img_el is not None and png_bytes:
                    bmp = bytes_png_para_bitmap_wpf(png_bytes)
                    if bmp is not None:
                        img_el.Source = bmp
            if estado["modo"] == "3d" and estado["ctrl"] is not None and cena_3d_fn is not None:
                cena = cena_3d_fn()
                if cena and cena.get("solidos_3d"):
                    estado["ctrl"].definir_cena(
                        cena["solidos_3d"],
                        centro_alvo=cena.get("centro_3d", (0.0, 0.0, 0.0)),
                        distancia_padrao=cena.get("dist_3d", 8.0),
                    )
        except Exception:
            pass

    def _agendar(s=None, e=None):
        try:
            if estado["timer"] is not None:
                estado["timer"].Stop()
                estado["timer"].Start()
            else:
                _atualizar()
        except Exception:
            _atualizar()

    def _set_modo(novo):
        estado["modo"] = novo
        _atualizar_estilos()
        _atualizar()

    if DispatcherTimer is not None and TimeSpan is not None:
        try:
            t = DispatcherTimer()
            t.Interval = TimeSpan.FromMilliseconds(90)
            t.Tick += _atualizar
            estado["timer"] = t
        except Exception:
            estado["timer"] = None

    if btn_2d is not None:
        try:
            btn_2d.Click += lambda s, e: _set_modo("2d")
        except Exception:
            pass
    if btn_3d is not None:
        try:
            btn_3d.Click += lambda s, e: _set_modo("3d")
        except Exception:
            pass
    if btn_reset is not None:
        try:
            btn_reset.Click += lambda s, e: (estado["ctrl"].resetar_camera() if estado["ctrl"] is not None else None)
        except Exception:
            pass

    for ctrl in (controles_texto or ()):
        if ctrl is not None:
            try:
                ctrl.TextChanged += _agendar
            except Exception:
                pass
    for ctrl in (controles_combo or ()):
        if ctrl is not None:
            try:
                ctrl.SelectionChanged += _atualizar
            except Exception:
                pass
    for ctrl in (controles_check or ()):
        if ctrl is not None:
            try:
                ctrl.Checked += _atualizar
                ctrl.Unchecked += _atualizar
            except Exception:
                pass

    _atualizar_estilos()
    _atualizar()
    return _atualizar


# ==============================================================================
# FALLBACK PNG PYTHON PURO (SEM SYSTEM.DRAWING)
# ==============================================================================

def _png_chunk(tag, dados):
    return (
        struct.pack(">I", len(dados))
        + tag
        + dados
        + struct.pack(">I", zlib.crc32(tag + dados) & 0xFFFFFFFF)
    )


def _codificar_png_rgb(largura, altura, buf_rgb):
    raw_rows = bytearray()
    stride = largura * 3
    for y in range(altura):
        raw_rows.append(0)
        ini = y * stride
        raw_rows.extend(buf_rgb[ini:ini + stride])
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _px_rect(buf, w, h, x0, y0, x1, y1, rgb):
    xa = max(0, min(w - 1, int(round(min(x0, x1)))))
    xb = max(0, min(w - 1, int(round(max(x0, x1)))))
    ya = max(0, min(h - 1, int(round(min(y0, y1)))))
    yb = max(0, min(h - 1, int(round(max(y0, y1)))))
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    for py in range(ya, yb + 1):
        row_off = py * w * 3
        for px in range(xa, xb + 1):
            idx = row_off + px * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b


def _px_line(buf, w, h, x0, y0, x1, y1, rgb):
    ix0, iy0 = int(round(x0)), int(round(y0))
    ix1, iy1 = int(round(x1)), int(round(y1))
    dx = abs(ix1 - ix0)
    dy = abs(iy1 - iy0)
    sx = 1 if ix0 < ix1 else -1
    sy = 1 if iy0 < iy1 else -1
    err = dx - dy
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    while True:
        if 0 <= ix0 < w and 0 <= iy0 < h:
            idx = (iy0 * w + ix0) * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
        if ix0 == ix1 and iy0 == iy1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            ix0 += sx
        if e2 < dx:
            err += dx
            iy0 += sy


def _fallback_buf(w_px, h_px):
    return bytearray([248, 250, 252] * (w_px * h_px))


# ==============================================================================
# HELPERS SYSTEM.DRAWING (UNICO SD.PointF EM _sd_pointf_array)
# ==============================================================================

def _sd_cor(rgb, alpha=255):
    return SD.Color.FromArgb(int(alpha), int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _sd_pointf_array(pts_px):
    pts = [SD.PointF(float(x), float(y)) for (x, y) in pts_px]
    if Array is not None:
        return Array[SD.PointF](pts)
    return pts


def _sd_bitmap_para_png_bytes(bmp):
    ms = MemoryStream()
    try:
        bmp.Save(ms, SDI.ImageFormat.Png)
        return bytes(bytearray(ms.ToArray()))
    finally:
        ms.Dispose()


def _desenhar_cota_sd(g, font, x0, y0, x1, y1, texto, cor_cota=None):
    if cor_cota is None:
        cor_cota = SD.Color.FromArgb(2, 132, 199)
    pen = SD.Pen(cor_cota, 1.1)
    brush = SD.SolidBrush(cor_cota)
    bg = SD.SolidBrush(SD.Color.FromArgb(238, 248, 250, 252))
    try:
        g.DrawLine(pen, float(x0), float(y0), float(x1), float(y1))
        g.DrawLine(pen, float(x0 - 3), float(y0 + 3), float(x0 + 3), float(y0 - 3))
        g.DrawLine(pen, float(x1 - 3), float(y1 + 3), float(x1 + 3), float(y1 - 3))
        sz = g.MeasureString(texto, font)
        mx = 0.5 * (x0 + x1) - sz.Width * 0.5
        my = 0.5 * (y0 + y1) - sz.Height * 0.5
        g.FillRectangle(bg, float(mx - 3), float(my - 1), float(sz.Width + 6), float(sz.Height + 2))
        g.DrawString(texto, font, brush, float(mx), float(my))
    finally:
        pen.Dispose()
        brush.Dispose()
        bg.Dispose()


def _desenhar_parede_hachurada_sd(g, x0, y0, w, h, rgb_fundo=(226, 232, 240)):
    b_par = SD.SolidBrush(_sd_cor(rgb_fundo))
    p_borda = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.3)
    p_h = SD.Pen(SD.Color.FromArgb(203, 213, 225), 0.9)
    try:
        g.FillRectangle(b_par, float(x0), float(y0), float(w), float(h))
        g.SetClip(SD.RectangleF(float(x0), float(y0), float(w), float(h)))
        span = int(w + h)
        for k in range(-int(h), span, 14):
            g.DrawLine(p_h, float(x0 + k), float(y0), float(x0 + k - h), float(y0 + h))
        g.ResetClip()
        g.DrawRectangle(p_borda, float(x0), float(y0), float(w), float(h))
    finally:
        b_par.Dispose()
        p_borda.Dispose()
        p_h.Dispose()


def _fmt_num(val, casas=1):
    fmt = u"{:." + unicode(int(casas)) + u"f}"
    return fmt.format(float(val)).replace(u".", u",")


def _iniciar_canvas_sd(w_px, h_px):
    bmp = SD.Bitmap(w_px, h_px)
    g = SD.Graphics.FromImage(bmp)
    g.SmoothingMode = SD2D.SmoothingMode.AntiAlias
    g.Clear(SD.Color.FromArgb(248, 250, 252))
    return bmp, g


# ==============================================================================
# 1. CORTE ESQUEMATICO: TABICAS (FORRO SOLTO)
# ==============================================================================

def renderizar_corte_tabica_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    gap_cm = max(0.5, float(p.get("gap_cm", 2.1)))
    if "encaixe_cm" in p:
        enc_cm = max(0.2, float(p.get("encaixe_cm", 1.4)))
    else:
        enc_cm = max(0.2, float(p.get("encaixe_mm", 14.0)) / 10.0)
    if "altura_cm" in p:
        alt_cm = max(0.2, float(p.get("altura_cm", 1.4)))
    else:
        alt_cm = max(0.2, float(p.get("altura_mm", 14.0)) / 10.0)
    if "esp_cm" in p:
        esp_cm = max(0.05, float(p.get("esp_cm", 0.1)))
    else:
        esp_cm = max(0.05, float(p.get("esp_mm", 1.0)) / 10.0)
    enc_mm = enc_cm * 10.0
    alt_mm = alt_cm * 10.0
    esp_mm = esp_cm * 10.0
    desloc_z = float(p.get("desloc_z_cm", 0.0))
    inverter = bool(p.get("inverter", False))

    resumo = u"Tabica Z · Folga: {} cm · Encaixe: {} cm · Rebaixo: {} cm · Chapa: {} cm".format(
        _fmt_num(gap_cm, 1), _fmt_num(enc_cm, 1), _fmt_num(alt_cm, 1), _fmt_num(esp_cm, 2)
    )
    if abs(desloc_z) > 0.05:
        resumo += u" · ΔZ: {} cm".format(_fmt_num(desloc_z, 1))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 24, 30, 82, h_px - 26, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 24, 30, w_px - 24, 62, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 128, 126, w_px - 24, 152, (241, 245, 249))
        _px_line(buf, w_px, h_px, 82, 108, 128, 108, (15, 23, 42))
        _px_line(buf, w_px, h_px, 128, 108, 128, 152, (15, 23, 42))
        _px_line(buf, w_px, h_px, 128, 152, 178, 152, (15, 23, 42))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.2)
    try:
        # Parede e laje
        _desenhar_parede_hachurada_sd(g, 20, 26, 62, h_px - 48)
        _desenhar_parede_hachurada_sd(g, 20, 26, w_px - 40, 32, (203, 213, 225))

        wx = 82.0
        gap_px = max(24.0, min(88.0, gap_cm * 17.0))
        reb_px = max(22.0, min(68.0, alt_mm * 2.2))
        enc_px = max(28.0, min(84.0, enc_mm * 3.0))
        z_shift = max(-18.0, min(18.0, -desloc_z * 2.5))
        y_base = 162.0 + z_shift
        y_topo = y_base - reb_px
        fx0 = wx + gap_px

        # Forro de gesso
        b_forro = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
        p_forro = SD.Pen(SD.Color.FromArgb(51, 65, 85), 1.4)
        try:
            g.FillRectangle(b_forro, float(fx0), float(y_base - 24), float(w_px - 22 - fx0), 24.0)
            g.DrawRectangle(p_forro, float(fx0), float(y_base - 24), float(w_px - 22 - fx0), 24.0)
            b_lbl = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
            g.DrawString(u"FORRO", fnt_sm, b_lbl, float(fx0 + 18), float(y_base - 19))
            g.DrawString(u"PAREDE", fnt_sm, b_lbl, 29.0, float(h_px - 46))
            g.DrawString(u"LAJE / TETO", fnt_sm, b_lbl, float(w_px * 0.45), 35.0)
            b_lbl.Dispose()
        finally:
            b_forro.Dispose()
            p_forro.Dispose()

        # Perfil Z da Tabica
        esp_px = max(3.0, min(6.5, esp_mm * 2.2))
        p_tab = SD.Pen(SD.Color.FromArgb(15, 23, 42), float(esp_px))
        p_tab.LineJoin = SD2D.LineJoin.Miter
        try:
            if not inverter:
                pts_z = [(wx + 1.0, y_topo - 18.0), (wx + 1.0, y_topo), (fx0, y_topo), (fx0, y_base + 2.0), (fx0 + enc_px, y_base + 2.0)]
            else:
                pts_z = [(wx + 1.0, y_base + 18.0), (wx + 1.0, y_base), (fx0, y_base), (fx0, y_topo), (fx0 + enc_px, y_topo)]
            g.DrawLines(p_tab, _sd_pointf_array(pts_z))
        finally:
            p_tab.Dispose()

        # Cotas (todas em cm)
        _desenhar_cota_sd(g, fnt, wx, y_topo - 28, fx0, y_topo - 28, u"Vão {} cm".format(_fmt_num(gap_cm, 1)))
        _desenhar_cota_sd(g, fnt, fx0 - 16, y_topo, fx0 - 16, y_base, u"{} cm".format(_fmt_num(alt_cm, 1)))
        _desenhar_cota_sd(g, fnt, fx0, y_base + 26, fx0 + enc_px, y_base + 26, u"Enc. {} cm".format(_fmt_num(enc_cm, 1)))

        # Destaque sombra da fenda
        b_sombra = SD.SolidBrush(SD.Color.FromArgb(55, 2, 132, 199))
        try:
            g.FillRectangle(b_sombra, float(wx + 2), float(y_topo + 2), float(gap_px - 3), float(max(6.0, reb_px - 2)))
        finally:
            b_sombra.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 2. CORTE ESQUEMATICO: CORTINEIROS
# ==============================================================================

def renderizar_corte_cortineiro_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    sis_idx = int(p.get("sistema_idx", 0))
    sobra_cm = max(0.0, float(p.get("sobra_cm", 20.0)))
    prof_cm = max(5.0, float(p.get("prof_cm", 15.0)))
    alt_cm = max(5.0, float(p.get("alt_cm", 18.0)))
    cota_forro = max(1.5, float(p.get("cota_forro_m", 2.60)))
    fechar_topo = bool(p.get("topo", True))

    nomes_sis = [u"Testeira + Recuo", u"Perfil L", u"Perfil U", u"Família Projeto"]
    nm_sis = nomes_sis[sis_idx] if 0 <= sis_idx < len(nomes_sis) else u"Cortineiro"
    resumo = u"{} · Prof: {} cm · Alt: {} cm · Sobra lat.: {} cm · Forro: {} m".format(
        nm_sis, _fmt_num(prof_cm, 0), _fmt_num(alt_cm, 0), _fmt_num(sobra_cm, 0), _fmt_num(cota_forro, 2)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 20, 26, 72, h_px - 24, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 140, 118, w_px - 22, 138, (241, 245, 249))
        _px_rect(buf, w_px, h_px, 132, 72, 146, 138, (15, 23, 42))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    try:
        _desenhar_parede_hachurada_sd(g, 20, 24, 52, h_px - 44)
        _desenhar_parede_hachurada_sd(g, 20, 24, w_px - 40, 28, (203, 213, 225))

        wx = 72.0
        prof_px = max(48.0, min(115.0, prof_cm * 4.5))
        alt_px = max(36.0, min(78.0, alt_cm * 3.0))
        y_teto = 52.0
        y_forro = 136.0
        y_topo_bolsa = y_forro - alt_px
        fx0 = wx + prof_px

        # Forro
        b_forro = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
        p_forro = SD.Pen(SD.Color.FromArgb(51, 65, 85), 1.4)
        try:
            g.FillRectangle(b_forro, float(fx0), float(y_forro), float(w_px - 22 - fx0), 18.0)
            g.DrawRectangle(p_forro, float(fx0), float(y_forro), float(w_px - 22 - fx0), 18.0)
            if fechar_topo or sis_idx == 2:
                g.FillRectangle(b_forro, float(wx), float(max(y_teto, y_topo_bolsa)), float(prof_px + 14), 10.0)
                g.DrawRectangle(p_forro, float(wx), float(max(y_teto, y_topo_bolsa)), float(prof_px + 14), 10.0)
        finally:
            b_forro.Dispose()
            p_forro.Dispose()

        # Testeira / Perfil
        b_tes = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        p_tes = SD.Pen(SD.Color.FromArgb(15, 23, 42), 3.0)
        try:
            yt_i = max(y_teto, y_topo_bolsa)
            if sis_idx == 0:
                g.FillRectangle(b_tes, float(fx0), float(yt_i), 10.0, float(y_forro + 18 - yt_i))
            elif sis_idx == 1:
                g.DrawLines(p_tes, _sd_pointf_array([(wx, y_forro), (fx0, y_forro), (fx0, yt_i)]))
            elif sis_idx == 2:
                g.DrawLines(p_tes, _sd_pointf_array([(wx + 2, y_forro - 6), (wx + 2, yt_i + 4), (fx0, yt_i + 4), (fx0, y_forro + 18)]))
            else:
                g.DrawRectangle(p_tes, float(fx0 - 2), float(yt_i), 12.0, float(y_forro + 18 - yt_i))
        finally:
            b_tes.Dispose()
            p_tes.Dispose()

        # Cortina tracejada descendo da bolsa
        p_cort = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.4)
        p_cort.DashStyle = SD2D.DashStyle.Dash
        try:
            cx = wx + prof_px * 0.45
            g.DrawLine(p_cort, float(cx), float(max(y_teto, y_topo_bolsa) + 12), float(cx), float(h_px - 28))
            cx2 = wx + prof_px * 0.62
            g.DrawLine(p_cort, float(cx2), float(max(y_teto, y_topo_bolsa) + 12), float(cx2), float(h_px - 28))
        finally:
            p_cort.Dispose()

        # Cotas
        _desenhar_cota_sd(g, fnt, wx, y_forro + 34, fx0, y_forro + 34, u"Prof {} cm".format(_fmt_num(prof_cm, 0)))
        _desenhar_cota_sd(g, fnt, fx0 + 28, max(y_teto, y_topo_bolsa), fx0 + 28, y_forro + 18, u"H {} cm".format(_fmt_num(alt_cm, 0)))

        b_lbl = SD.SolidBrush(SD.Color.FromArgb(71, 85, 105))
        g.DrawString(u"Forro {} m · Sobra {} cm".format(_fmt_num(cota_forro, 2), _fmt_num(sobra_cm, 0)), fnt_sm, b_lbl, 86.0, float(h_px - 22))
        b_lbl.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 3. CORTE ESQUEMATICO: SANCAS
# ==============================================================================

def renderizar_corte_sanca_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    t_idx = int(p.get("tipo_idx", 0))
    larg_cm = max(10.0, float(p.get("larg_cm", 35.0)))
    alt_cm = max(5.0, float(p.get("alt_cm", 15.0)))
    cota_m = max(1.5, float(p.get("cota_m", 2.60)))
    aba_cm = max(2.0, float(p.get("aba_cm", 6.0)))
    cort_cm = max(5.0, float(p.get("cort_cm", 15.0)))
    invertida = bool(p.get("invertida", False))

    nomes_t = [
        u"Sanca Fechada",
        u"Aberta p/ Parede + LED",
        u"Aberta Bandeja LED",
        u"Invertida + Cortineiro",
        u"Chanfrada 45°",
        u"Meia-Cana Curva",
        u"Degrau Duplo",
        u"Família Projeto",
    ]
    nm = nomes_t[t_idx] if 0 <= t_idx < len(nomes_t) else u"Sanca"
    if t_idx == 0 and invertida:
        nm = u"Sanca Fechada (Invertida)"
    resumo = u"{} · Larg: {} cm · Alt: {} cm · Forro: {} m".format(
        nm, _fmt_num(larg_cm, 0), _fmt_num(alt_cm, 0), _fmt_num(cota_m, 2)
    )
    if t_idx in (1, 2, 3):
        resumo += u" · LED: {} cm".format(_fmt_num(aba_cm, 0))
    if t_idx == 3:
        resumo += u" · Cort.: {} cm".format(_fmt_num(cort_cm, 0))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 20, 24, 70, h_px - 24, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 70, 108, w_px - 22, 126, (241, 245, 249))
        _px_rect(buf, w_px, h_px, 70, 126, 168, 174, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(6.8)
    try:
        wx = 68.0
        _desenhar_parede_hachurada_sd(g, 20, 24, wx - 20, h_px - 44)
        _desenhar_parede_hachurada_sd(g, 20, 24, w_px - 40, 26, (203, 213, 225))

        eg = 9.0
        larg_px = max(58.0, min(126.0, larg_cm * 2.5))
        alt_px = max(34.0, min(68.0, alt_cm * 2.6))
        aba_px = max(20.0, min(42.0, aba_cm * 3.0))
        cort_px = max(34.0, min(64.0, cort_cm * 2.6))

        b_forro = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
        b_sanca = SD.SolidBrush(SD.Color.FromArgb(219, 234, 254))
        b_led = SD.SolidBrush(SD.Color.FromArgb(245, 158, 11))
        b_halo = SD.SolidBrush(SD.Color.FromArgb(60, 245, 158, 11))
        b_lbl = SD.SolidBrush(SD.Color.FromArgb(71, 85, 105))
        p_esc = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.5)
        p_forro = SD.Pen(SD.Color.FromArgb(51, 65, 85), 1.3)
        p_cort = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.3)
        p_cort.DashStyle = SD2D.DashStyle.Dash
        try:
            def _placa(x, y, w, h, azul=False):
                g.FillRectangle(b_sanca if azul else b_forro, float(x), float(y), float(w), float(h))
                g.DrawRectangle(p_esc if azul else p_forro, float(x), float(y), float(w), float(h))

            if t_idx == 0:
                # Sanca Fechada: caixote oco de gesso (rebaixada ou invertida)
                if not invertida:
                    y_f = 112.0
                    _placa(wx + larg_px, y_f, (w_px - 22) - (wx + larg_px), eg, False)
                    # Fundo horizontal do caixote + testeira vertical
                    _placa(wx, y_f + alt_px, larg_px + eg, eg, True)
                    _placa(wx + larg_px, y_f, eg, alt_px + eg, True)
                    _desenhar_cota_sd(g, fnt, wx, y_f + alt_px + eg + 20, wx + larg_px + eg, y_f + alt_px + eg + 20, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                    _desenhar_cota_sd(g, fnt, wx + larg_px + eg + 20, y_f, wx + larg_px + eg + 20, y_f + alt_px + eg, u"H {} cm".format(_fmt_num(alt_cm, 0)))
                    g.DrawString(u"FORRO", fnt_sm, b_lbl, float(wx + larg_px + 28), float(y_f - 14))
                else:
                    y_f = 152.0
                    y_t = y_f - alt_px
                    _placa(wx + larg_px, y_f, (w_px - 22) - (wx + larg_px), eg, False)
                    _placa(wx, y_t, larg_px + eg, eg, True)
                    _placa(wx + larg_px, y_t, eg, alt_px + eg, True)
                    _desenhar_cota_sd(g, fnt, wx, y_t - 18, wx + larg_px + eg, y_t - 18, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                    _desenhar_cota_sd(g, fnt, wx + larg_px + eg + 20, y_t, wx + larg_px + eg + 20, y_f + eg, u"H {} cm".format(_fmt_num(alt_cm, 0)))
                    g.DrawString(u"FORRO", fnt_sm, b_lbl, float(wx + larg_px + 28), float(y_f + eg + 5))

            elif t_idx == 1:
                # Sanca Aberta Iluminada p/ Parede (rasgo junto a parede + LED banhando a parede)
                y_t = 92.0
                y_f = y_t + alt_px
                x_rasgo = wx + aba_px
                x_back = x_rasgo + larg_px
                # Halo luminoso banhando a parede
                g.FillRectangle(b_halo, float(wx + 1), float(y_t + eg), float(aba_px + 12), float(alt_px + 28))
                # Tampo superior, fechamento traseiro e forro afastado
                _placa(wx, y_t, (x_back + eg) - wx, eg, True)
                _placa(x_back, y_t, eg, alt_px + eg, True)
                _placa(x_rasgo, y_f, (w_px - 22) - x_rasgo, eg, False)
                # Aba curta de LED na borda do rasgo
                aba_h = min(alt_px * 0.42, 18.0)
                _placa(x_rasgo, y_f - aba_h, eg, aba_h + eg, True)
                g.FillEllipse(b_led, float(x_rasgo - 7), float(y_f - aba_h + 2), 8.0, 8.0)
                _desenhar_cota_sd(g, fnt, wx, y_f + eg + 20, x_rasgo, y_f + eg + 20, u"LED {} cm".format(_fmt_num(aba_cm, 0)))
                _desenhar_cota_sd(g, fnt, x_rasgo, y_t - 18, x_back + eg, y_t - 18, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                _desenhar_cota_sd(g, fnt, x_back + eg + 18, y_t, x_back + eg + 18, y_f + eg, u"H {} cm".format(_fmt_num(alt_cm, 0)))

            elif t_idx == 2:
                # Sanca Aberta Iluminada (Bandeja LED p/ cima sob teto continuo)
                y_f = 92.0
                y_b = y_f + eg + alt_px
                x_m = wx + larg_px * 0.34
                x_tip = wx + larg_px
                aba_h = min(alt_px * 0.52, max(15.0, aba_cm * 2.3))
                # Halo luminoso refletindo no teto continuo
                g.FillRectangle(b_halo, float(x_m + eg), float(y_f + eg), float(min(110.0, larg_px * 0.95)), float(alt_px))
                # Teto/forro continuo acima
                _placa(wx, y_f, (w_px - 22) - wx, eg, False)
                # Bandeja inferior + montante recuado + aba frontal curta (rasgo aberto p/ centro)
                _placa(wx, y_b, larg_px + eg, eg, True)
                _placa(x_m, y_f + eg, eg, alt_px, True)
                _placa(x_tip, y_b - aba_h, eg, aba_h + eg, True)
                g.FillEllipse(b_led, float(x_tip - 8), float(y_b - 10), 8.0, 8.0)
                _desenhar_cota_sd(g, fnt, wx, y_b + eg + 20, x_tip + eg, y_b + eg + 20, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                _desenhar_cota_sd(g, fnt, x_tip + eg + 20, y_f + eg, x_tip + eg + 20, y_b + eg, u"H {} cm".format(_fmt_num(alt_cm, 0)))
                g.DrawString(u"TETO CONTÍNUO", fnt_sm, b_lbl, float(wx + 12), float(y_f - 14))

            elif t_idx == 3:
                # Sanca Invertida com Cortineiro (vao cortina + aba LED + nicho aberto + tampo)
                y_t = 88.0
                y_f = y_t + alt_px
                x_c = wx + cort_px
                x_back = x_c + larg_px
                aba_h = min(alt_px * 0.45, max(14.0, aba_cm * 2.2))
                # Halo LED no nicho acima do forro
                g.FillRectangle(b_halo, float(x_c + eg), float(y_t + eg), float(larg_px - eg), float(alt_px - eg))
                # Tampo superior completo (cortineiro + nicho)
                _placa(wx, y_t, (x_back + eg) - wx, eg, True)
                # Fechamento traseiro do nicho
                _placa(x_back, y_t, eg, alt_px + eg, True)
                # Forro principal iniciando apos o cortineiro
                _placa(x_c, y_f, (w_px - 22) - x_c, eg, False)
                # Aba curta de LED na borda do cortineiro
                _placa(x_c, y_f - aba_h, eg, aba_h + eg, True)
                g.FillEllipse(b_led, float(x_c + eg + 2), float(y_f - 10), 8.0, 8.0)
                # Cortina tracejada descendo dentro do cortineiro
                g.DrawLine(p_cort, float(wx + cort_px * 0.36), float(y_t + eg + 2), float(wx + cort_px * 0.36), float(h_px - 30))
                g.DrawLine(p_cort, float(wx + cort_px * 0.62), float(y_t + eg + 2), float(wx + cort_px * 0.62), float(h_px - 30))
                _desenhar_cota_sd(g, fnt, wx, y_f + eg + 20, x_c, y_f + eg + 20, u"Cort {} cm".format(_fmt_num(cort_cm, 0)))
                _desenhar_cota_sd(g, fnt, x_c, y_t - 18, x_back + eg, y_t - 18, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                _desenhar_cota_sd(g, fnt, x_back + eg + 18, y_t, x_back + eg + 18, y_f + eg, u"H {} cm".format(_fmt_num(alt_cm, 0)))

            else:
                # Molduras no encontro parede x forro (t_idx 4, 5, 6, 7)
                y_forro = 112.0
                _placa(wx, y_forro, (w_px - 22) - wx, eg, False)
                y0 = y_forro + eg
                if t_idx == 4:
                    # Chanfrada 45° com pequenos degraus
                    pts = [(wx, y0), (wx + larg_px, y0), (wx + larg_px, y0 + 8), (wx + 8, y0 + alt_px), (wx, y0 + alt_px)]
                    g.FillPolygon(b_sanca, _sd_pointf_array(pts))
                    g.DrawPolygon(p_esc, _sd_pointf_array(pts))
                elif t_idx == 5:
                    # Meia-cana concava real (curva para dentro no canto)
                    pts = [(wx, y0), (wx + larg_px, y0), (wx + larg_px, y0 + 6)]
                    for k in range(13):
                        ang = (float(k) / 12.0) * math.pi * 0.5
                        px_c = wx + 6.0 + (larg_px - 6.0) * (1.0 - math.sin(ang))
                        py_c = y0 + 6.0 + (alt_px - 6.0) * (1.0 - math.cos(ang))
                        pts.append((px_c, py_c))
                    pts.append((wx, y0 + alt_px))
                    g.FillPolygon(b_sanca, _sd_pointf_array(pts))
                    g.DrawPolygon(p_esc, _sd_pointf_array(pts))
                elif t_idx == 6:
                    # Degrau duplo
                    pts = [
                        (wx, y0),
                        (wx + larg_px, y0),
                        (wx + larg_px, y0 + alt_px * 0.36),
                        (wx + larg_px * 0.62, y0 + alt_px * 0.36),
                        (wx + larg_px * 0.62, y0 + alt_px * 0.70),
                        (wx + larg_px * 0.30, y0 + alt_px * 0.70),
                        (wx + larg_px * 0.30, y0 + alt_px),
                        (wx, y0 + alt_px),
                    ]
                    g.FillPolygon(b_sanca, _sd_pointf_array(pts))
                    g.DrawPolygon(p_esc, _sd_pointf_array(pts))
                else:
                    # Familia do projeto (perfil classico)
                    pts = [
                        (wx, y0),
                        (wx + larg_px, y0),
                        (wx + larg_px, y0 + alt_px * 0.28),
                        (wx + larg_px * 0.72, y0 + alt_px * 0.38),
                        (wx + larg_px * 0.52, y0 + alt_px * 0.62),
                        (wx + larg_px * 0.25, y0 + alt_px * 0.78),
                        (wx + larg_px * 0.20, y0 + alt_px),
                        (wx, y0 + alt_px),
                    ]
                    g.FillPolygon(b_sanca, _sd_pointf_array(pts))
                    g.DrawPolygon(p_esc, _sd_pointf_array(pts))

                _desenhar_cota_sd(g, fnt, wx, y0 + alt_px + 22, wx + larg_px, y0 + alt_px + 22, u"L {} cm".format(_fmt_num(larg_cm, 0)))
                _desenhar_cota_sd(g, fnt, wx + larg_px + 20, y0, wx + larg_px + 20, y0 + alt_px, u"H {} cm".format(_fmt_num(alt_cm, 0)))
        finally:
            b_forro.Dispose()
            b_sanca.Dispose()
            b_led.Dispose()
            b_halo.Dispose()
            b_lbl.Dispose()
            p_esc.Dispose()
            p_forro.Dispose()
            p_cort.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 4. CORTE ESQUEMATICO: RODAMEIOS
# ==============================================================================

def renderizar_corte_rodameio_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    sis_idx = int(p.get("sis_idx", 1))
    elev_cm = max(0.0, float(p.get("elev_cm", 110.0)))
    esp_cm = max(0.5, float(p.get("esp_cm", 1.7)))
    h_cm = max(1.0, float(p.get("h_cm", 7.0)))

    nomes_s = [u"Família Projeto", u"VersaLED", u"Ref. 466 Reto", u"Ref. 468 Clássico", u"Parede Fina"]
    nm = nomes_s[sis_idx] if 0 <= sis_idx < len(nomes_s) else u"Rodameio"
    resumo = u"{} · Base: {} cm · Perfil: {} × {} cm".format(
        nm, _fmt_num(elev_cm, 0), _fmt_num(h_cm, 1), _fmt_num(esp_cm, 1)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 34, 24, 90, h_px - 36, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 34, h_px - 36, w_px - 24, h_px - 20, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 90, 128, 126, 174, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        y_piso = h_px - 42.0
        _desenhar_parede_hachurada_sd(g, 32, 24, 62, y_piso - 24)
        _desenhar_parede_hachurada_sd(g, 32, y_piso, w_px - 52, 20, (203, 213, 225))

        wx = 94.0
        y_bot = max(72.0, min(y_piso - 28.0, y_piso - elev_cm * 1.15))
        h_px_p = max(24.0, min(58.0, h_cm * 6.0))
        e_px_p = max(14.0, min(42.0, esp_cm * 11.0))

        b_perf = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        b_led = SD.SolidBrush(SD.Color.FromArgb(245, 158, 11))
        p_esc = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
        try:
            g.FillRectangle(b_perf, float(wx), float(y_bot - h_px_p), float(e_px_p), float(h_px_p))
            g.DrawRectangle(p_esc, float(wx), float(y_bot - h_px_p), float(e_px_p), float(h_px_p))
            if sis_idx == 1:
                g.FillEllipse(b_led, float(wx + e_px_p * 0.3), float(y_bot - h_px_p - 9), 9.0, 9.0)
        finally:
            b_perf.Dispose()
            b_led.Dispose()
            p_esc.Dispose()

        _desenhar_cota_sd(g, fnt, wx + e_px_p + 38, y_bot, wx + e_px_p + 38, y_piso, u"Base {} cm".format(_fmt_num(elev_cm, 0)))
        _desenhar_cota_sd(g, fnt, wx + e_px_p + 20, y_bot - h_px_p, wx + e_px_p + 20, y_bot, u"H {} cm".format(_fmt_num(h_cm, 1)))
        _desenhar_cota_sd(g, fnt, wx, y_bot - h_px_p - 22, wx + e_px_p, y_bot - h_px_p - 22, u"Esp {} cm".format(_fmt_num(esp_cm, 1)))

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 5. CORTE ESQUEMATICO: RODAPES POR FAMILIA
# ==============================================================================

def renderizar_corte_rodape_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    orig_idx = int(p.get("orig_idx", 1))
    desloc_cm = float(p.get("desloc_cm", 0.0))
    esp_cm = max(0.5, float(p.get("esp_cm", 1.6)))
    h_cm = max(2.0, float(p.get("h_cm", 12.0)))

    nomes_o = [u"Família Projeto", u"Clássico 2 Frisos", u"Boleado Moderno", u"Reto Liso", u"Invertido (Perfil L)", u"Embutido"]
    nm = nomes_o[orig_idx] if 0 <= orig_idx < len(nomes_o) else u"Rodapé"
    resumo = u"{} · Altura: {} cm · Esp.: {} cm · Desloc.: {} cm".format(
        nm, _fmt_num(h_cm, 1), _fmt_num(esp_cm, 1), _fmt_num(desloc_cm, 1)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 34, 24, 96, h_px - 42, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 34, h_px - 42, w_px - 22, h_px - 20, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 96, h_px - 150, 128, h_px - 42, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        y_piso = h_px - 44.0
        wx = 104.0
        hp = max(62.0, min(145.0, h_cm * 8.5))
        ep = max(20.0, min(46.0, esp_cm * 16.0))
        y_bot = y_piso - max(-10.0, min(28.0, desloc_cm * 4.0))

        _desenhar_parede_hachurada_sd(g, 34, 24, wx - 34, y_piso - 24)
        _desenhar_parede_hachurada_sd(g, 34, y_piso, w_px - 56, 22, (203, 213, 225))

        b_rod = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        b_rasgo = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        p_esc = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.5)
        try:
            if orig_idx == 4:
                # Invertido (rebaixo + perfil L na parede)
                g.FillRectangle(b_rasgo, float(wx - ep), float(y_bot - hp * 0.45), float(ep), float(hp * 0.45))
                pts = [(wx - ep, y_bot - hp), (wx, y_bot - hp), (wx, y_bot - hp * 0.45), (wx - ep, y_bot - hp * 0.45)]
                g.FillPolygon(b_rod, _sd_pointf_array(pts))
                g.DrawPolygon(p_esc, _sd_pointf_array(pts))
            elif orig_idx == 5:
                # Embutido faceado na parede
                g.FillRectangle(b_rod, float(wx - ep), float(y_bot - hp), float(ep), float(hp))
                g.DrawRectangle(p_esc, float(wx - ep), float(y_bot - hp), float(ep), float(hp))
            elif orig_idx == 2:
                # Boleado no topo
                pts = [(wx, y_bot), (wx + ep, y_bot), (wx + ep, y_bot - hp + 14), (wx + ep * 0.65, y_bot - hp + 4), (wx, y_bot - hp)]
                g.FillPolygon(b_rod, _sd_pointf_array(pts))
                g.DrawPolygon(p_esc, _sd_pointf_array(pts))
            else:
                g.FillRectangle(b_rod, float(wx), float(y_bot - hp), float(ep), float(hp))
                g.DrawRectangle(p_esc, float(wx), float(y_bot - hp), float(ep), float(hp))
                if orig_idx == 1:
                    g.DrawLine(p_esc, float(wx + ep * 0.2), float(y_bot - hp + 18), float(wx + ep), float(y_bot - hp + 18))
                    g.DrawLine(p_esc, float(wx + ep * 0.2), float(y_bot - hp + 30), float(wx + ep), float(y_bot - hp + 30))
        finally:
            b_rod.Dispose()
            b_rasgo.Dispose()
            p_esc.Dispose()

        x_cota = wx + (ep + 34 if orig_idx not in (4, 5) else 34)
        _desenhar_cota_sd(g, fnt, x_cota, y_bot - hp, x_cota, y_bot, u"H {} cm".format(_fmt_num(h_cm, 1)))
        x0_e = (wx - ep) if orig_idx in (4, 5) else wx
        _desenhar_cota_sd(g, fnt, x0_e, y_bot - hp - 22, x0_e + ep, y_bot - hp - 22, u"Esp {} cm".format(_fmt_num(esp_cm, 1)))

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 6. CORTE ESQUEMATICO: REVESTIMENTO DE PAREDE / RODAPE
# ==============================================================================

def renderizar_corte_revestimento_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    alt_m = max(0.05, float(p.get("altura_m", 2.60)))
    if "base_m" in p:
        base_m = float(p.get("base_m", 0.0))
    else:
        base_m = float(p.get("base_cm", 0.0)) / 100.0
    join = bool(p.get("join", True))
    nrb = bool(p.get("no_room_bound", True))

    modo_txt = u"Rodapé fino" if alt_m <= 0.35 else u"Revestimento parede"
    resumo = u"{} · Altura: {} m · Offset base: {} m · Join: {}".format(
        modo_txt, _fmt_num(alt_m, 2), _fmt_num(base_m, 2), u"Sim" if join else u"Não"
    )
    if nrb:
        resumo += u" · Sem reduzir área"

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 44, 24, 102, h_px - 38, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 102, 54, 118, h_px - 38, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.2)
    try:
        y_piso = h_px - 42.0
        y_topo_par = 26.0
        wx = 102.0
        _desenhar_parede_hachurada_sd(g, 40, y_topo_par, wx - 40, y_piso - y_topo_par)
        _desenhar_parede_hachurada_sd(g, 40, y_piso, w_px - 62, 20, (203, 213, 225))

        esc_y = (y_piso - y_topo_par - 12.0) / max(2.8, alt_m + max(0.0, base_m))
        y_r0 = y_piso - base_m * esc_y
        y_r1 = max(y_topo_par + 4.0, y_r0 - alt_m * esc_y)

        b_rev = SD.SolidBrush(SD.Color.FromArgb(200, 2, 132, 199))
        p_rev = SD.Pen(SD.Color.FromArgb(3, 105, 161), 1.5)
        try:
            g.FillRectangle(b_rev, float(wx + 1), float(y_r1), 18.0, float(max(6.0, y_r0 - y_r1)))
            g.DrawRectangle(p_rev, float(wx + 1), float(y_r1), 18.0, float(max(6.0, y_r0 - y_r1)))
            # Icone de vao quando Join estiver ativo
            if join and (y_r0 - y_r1) > 70:
                b_vao = SD.SolidBrush(SD.Color.FromArgb(248, 250, 252))
                p_vao = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.0)
                p_vao.DashStyle = SD2D.DashStyle.Dash
                g.FillRectangle(b_vao, float(wx - 48), float(y_r0 - 82), 68.0, 52.0)
                g.DrawRectangle(p_vao, float(wx - 48), float(y_r0 - 82), 68.0, 52.0)
                b_lbl = SD.SolidBrush(SD.Color.FromArgb(71, 85, 105))
                g.DrawString(u"Vão cortado\n(Join)", fnt_sm, b_lbl, float(wx + 28), float(y_r0 - 70))
                b_vao.Dispose()
                p_vao.Dispose()
                b_lbl.Dispose()
        finally:
            b_rev.Dispose()
            p_rev.Dispose()

        _desenhar_cota_sd(g, fnt, wx + 92, y_r1, wx + 92, y_r0, u"H {} m".format(_fmt_num(alt_m, 2)))
        if abs(base_m) > 0.001:
            _desenhar_cota_sd(g, fnt, wx + 46, y_r0, wx + 46, y_piso, u"Δ {} m".format(_fmt_num(base_m, 2)))

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 7. CORTE ESQUEMATICO: SOLEIRAS E PEITORIS
# ==============================================================================

def renderizar_corte_soleira_peitoril_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    janelas = bool(p.get("janelas", True))
    portas = bool(p.get("portas", False))
    orelha_cm = max(0.0, float(p.get("orelha_cm", 2.0)))
    ext_cm = max(0.0, float(p.get("ext_cm", 2.0)))
    int_cm = max(0.0, float(p.get("int_cm", 0.0)))

    alvos = []
    if janelas:
        alvos.append(u"Peitoris")
    if portas:
        alvos.append(u"Soleiras")
    alvo_txt = u" + ".join(alvos) if alvos else u"Nenhum marcado"
    resumo = u"{} · Orelha: {} cm · Ext.: {} cm · Int.: {} cm".format(
        alvo_txt, _fmt_num(orelha_cm, 1), _fmt_num(ext_cm, 1), _fmt_num(int_cm, 1)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 115, 130, 195, h_px - 30, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 95, 120, 215, 138, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.2)
    try:
        px0, pw = 115.0, 90.0
        px1 = px0 + pw
        y_pedra = 152.0
        ext_px = max(0.0, min(52.0, ext_cm * 8.0))
        int_px = max(0.0, min(52.0, int_cm * 8.0))

        # Alvenaria abaixo (peitoril) e acima (marco da janela/porta)
        _desenhar_parede_hachurada_sd(g, px0, y_pedra + 16, pw, 86)
        b_lbl = SD.SolidBrush(SD.Color.FromArgb(71, 85, 105))
        g.DrawString(u"EXT.", fnt_sm, b_lbl, 30.0, float(y_pedra - 28))
        g.DrawString(u"INT.", fnt_sm, b_lbl, float(w_px - 56), float(y_pedra - 28))

        # Vidro/porta simbolico acima
        b_vid = SD.SolidBrush(SD.Color.FromArgb(185, 176, 220, 240))
        p_esq = SD.Pen(SD.Color.FromArgb(51, 65, 85), 1.3)
        g.FillRectangle(b_vid, float(px0 + pw * 0.42), 56.0, 14.0, float(y_pedra - 56))
        g.DrawRectangle(p_esq, float(px0 + pw * 0.42), 56.0, 14.0, float(y_pedra - 56))
        b_vid.Dispose()
        p_esq.Dispose()

        # Pedra (Peitoril / Soleira)
        b_pedra = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        p_pedra = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.5)
        try:
            g.FillRectangle(b_pedra, float(px0 - ext_px), float(y_pedra), float(pw + ext_px + int_px), 16.0)
            g.DrawRectangle(p_pedra, float(px0 - ext_px), float(y_pedra), float(pw + ext_px + int_px), 16.0)
        finally:
            b_pedra.Dispose()
            p_pedra.Dispose()

        if ext_cm > 0.05:
            _desenhar_cota_sd(g, fnt, px0 - ext_px, y_pedra - 20, px0, y_pedra - 20, u"Ext {}".format(_fmt_num(ext_cm, 0)))
        if int_cm > 0.05:
            _desenhar_cota_sd(g, fnt, px1, y_pedra - 20, px1 + int_px, y_pedra - 20, u"Int {}".format(_fmt_num(int_cm, 0)))

        g.DrawString(u"Orelha lateral: {} cm (cada lado) · {}".format(_fmt_num(orelha_cm, 1), alvo_txt), fnt_sm, b_lbl, 22.0, float(h_px - 24))
        b_lbl.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 8. PLANTA ESQUEMATICA: PISO POR AMBIENTE
# ==============================================================================

def renderizar_planta_piso_png(modo, params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    offset_cm = float(p.get("offset_cm", 0.0))
    boundary_idx = int(p.get("boundary_idx", 0))
    aberturas = bool(p.get("aberturas", True))

    nomes_m = {
        "sem": u"Sem tratamento (para na face)",
        "soleira": u"Soleira separada no vão",
        "continuo": u"Contínuo (peça única)",
    }
    nm_m = nomes_m.get(modo, unicode(modo))
    bnd_txt = u"Face acabamento" if boundary_idx == 0 else u"Eixo parede"
    resumo = u"{} · {} · Offset: {} cm".format(nm_m, bnd_txt, _fmt_num(offset_cm, 1))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 28, 56, w_px - 28, 220, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 42, 70, 142, 206, (186, 230, 253))
        if modo == "continuo":
            _px_rect(buf, w_px, h_px, 142, 114, 178, 162, (186, 230, 253))
        elif modo == "soleira":
            _px_rect(buf, w_px, h_px, 142, 114, 178, 162, (245, 158, 11))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.2)
    try:
        # 2 ambientes separados por parede central — espessura uniforme em todas as paredes
        esp_par = 16.0
        x_l, x_r = 26.0, float(w_px - 26)
        y_t, y_b = 46.0, float(h_px - 52)
        xw0 = float(w_px * 0.5 - esp_par * 0.5)
        xw1 = xw0 + esp_par
        yv0 = float(h_px * 0.36)
        yv1 = float(h_px * 0.58)

        # Piso do ambiente A (selecionado)
        b_piso = SD.SolidBrush(SD.Color.FromArgb(190, 2, 132, 199))
        b_sol = SD.SolidBrush(SD.Color.FromArgb(245, 158, 11))
        b_outro = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
        b_folha = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        b_marco = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        p_piso = SD.Pen(SD.Color.FromArgb(3, 105, 161), 1.6)
        p_folha = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
        p_arc = SD.Pen(SD.Color.FromArgb(30, 64, 175), 1.2)
        p_arc.DashStyle = SD2D.DashStyle.Dash
        try:
            # Fundo ambiente B
            g.FillRectangle(b_outro, float(xw1), float(y_t + esp_par), float(x_r - esp_par - xw1), float(y_b - y_t - 2.0 * esp_par))
            # Piso ambiente A
            xp_end = (xw0 + esp_par * 0.5) if boundary_idx == 1 else xw0
            xp_ini = (x_l + esp_par * 0.5) if boundary_idx == 1 else (x_l + esp_par)
            yp_ini = (y_t + esp_par * 0.5) if boundary_idx == 1 else (y_t + esp_par)
            yp_fim = (y_b - esp_par * 0.5) if boundary_idx == 1 else (y_b - esp_par)
            g.FillRectangle(b_piso, float(xp_ini), float(yp_ini), float(xp_end - xp_ini), float(yp_fim - yp_ini))
            g.DrawRectangle(p_piso, float(xp_ini), float(yp_ini), float(xp_end - xp_ini), float(yp_fim - yp_ini))

            if modo == "continuo":
                g.FillRectangle(b_piso, float(xw0), float(yv0), float(esp_par), float(yv1 - yv0))
                g.DrawRectangle(p_piso, float(xw0), float(yv0), float(esp_par), float(yv1 - yv0))
            elif modo == "soleira":
                g.FillRectangle(b_sol, float(xw0), float(yv0), float(esp_par), float(yv1 - yv0))
                g.DrawRectangle(p_piso, float(xw0), float(yv0), float(esp_par), float(yv1 - yv0))

            # Paredes externas e central com exatamente a mesma espessura
            _desenhar_parede_hachurada_sd(g, x_l, y_t, x_r - x_l, esp_par)
            _desenhar_parede_hachurada_sd(g, x_l, y_b - esp_par, x_r - x_l, esp_par)
            _desenhar_parede_hachurada_sd(g, x_l, y_t, esp_par, y_b - y_t)
            _desenhar_parede_hachurada_sd(g, x_r - esp_par, y_t, esp_par, y_b - y_t)
            _desenhar_parede_hachurada_sd(g, xw0, y_t, esp_par, yv0 - y_t)
            _desenhar_parede_hachurada_sd(g, xw0, yv1, esp_par, y_b - yv1)

            # Porta completa em planta: batentes + folha aberta a 90° + arco tracejado
            r_p = yv1 - yv0
            g.FillRectangle(b_marco, float(xw0 - 1.0), float(yv0 - 1.0), float(esp_par + 2.0), 3.5)
            g.FillRectangle(b_marco, float(xw0 - 1.0), float(yv1 - 2.5), float(esp_par + 2.0), 3.5)
            g.FillRectangle(b_folha, float(xw1), float(yv0), float(r_p), 5.0)
            g.DrawRectangle(p_folha, float(xw1), float(yv0), float(r_p), 5.0)
            pts_a = []
            for k in range(17):
                ang = (math.pi * 0.5) * (float(k) / 16.0)
                pts_a.append((xw1 + r_p * math.cos(ang), yv0 + 2.5 + (r_p - 2.5) * math.sin(ang)))
            g.DrawLines(p_arc, _sd_pointf_array(pts_a))

            b_w = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
            b_d = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
            g.DrawString(u"AMBIENTE", fnt, b_w, float(x_l + 28), float(y_t + 36))
            g.DrawString(u"VIZINHO", fnt_sm, b_d, float(xw1 + 26), float(y_t + 36))
            if modo == "soleira":
                g.DrawString(u"SOLEIRA", fnt_sm, b_d, float(xw0 - 12), float(yv1 + 10))
            leg_ab = u"Com vãos sem porta" if aberturas else u"Apenas portas"
            g.DrawString(u"{} · ΔZ {} cm".format(leg_ab, _fmt_num(offset_cm, 1)), fnt_sm, b_d, 26.0, float(h_px - 24))
            b_w.Dispose()
            b_d.Dispose()
        finally:
            b_piso.Dispose()
            b_sol.Dispose()
            b_outro.Dispose()
            b_folha.Dispose()
            b_marco.Dispose()
            p_piso.Dispose()
            p_folha.Dispose()
            p_arc.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# LOTE 2 — HELPERS 3D PARA BARRAS E COBERTURA
# ==============================================================================

def _barra_3d_xz(x0, z0, x1, z1, y0, y1, esp_h):
    """Cria malha 3D de uma barra no plano XZ de (x0,z0) ate (x1,z1) com espessura esp_h."""
    from Snippets import _viewport3d_wpf as _vp3d
    dx = float(x1) - float(x0)
    dz = float(z1) - float(z0)
    comp = math.hypot(dx, dz)
    if comp <= 1e-5:
        return ([], [])
    nx = -dz / comp * (float(esp_h) * 0.5)
    nz = dx / comp * (float(esp_h) * 0.5)
    pts_xz = [
        (float(x0) - nx, float(z0) - nz),
        (float(x1) - nx, float(z1) - nz),
        (float(x1) + nx, float(z1) + nz),
        (float(x0) + nx, float(z0) + nz),
    ]
    return _vp3d.malha_poligono_xz_3d(pts_xz, float(y0), float(y1))


def _add_caixa_3d(solidos, x0, x1, y0, y1, z0, z1, rgb):
    from Snippets import _viewport3d_wpf as _vp3d
    pos, idx = _vp3d.malha_caixa_3d(x0, x1, y0, y1, z0, z1)
    solidos.append({"posicoes": pos, "indices": idx, "rgb": rgb, "alpha": 255})


def _pts_secao_inclinada_2d(cx, cy, ux, uy, nx, ny, larg_u, n0, n1):
    """Retorna Array[SD.PointF] de secao transversal rotacionada ao longo de (ux,uy) e normal (nx,ny)."""
    hu = float(larg_u) * 0.5
    pts = [
        (cx - ux * hu + nx * n0, cy - uy * hu + ny * n0),
        (cx + ux * hu + nx * n0, cy + uy * hu + ny * n0),
        (cx + ux * hu + nx * n1, cy + uy * hu + ny * n1),
        (cx - ux * hu + nx * n1, cy - uy * hu + ny * n1),
    ]
    return _sd_pointf_array(pts)


def _add_barra_transversal_inclinada_3d(solidos, xc, zc, ux, uz, nx, nz, larg_u, n0, n1, y0, y1, rgb):
    """Cria barra transversal ao plano XZ inclinada (paralela/perpendicular ao caibro ou viga)."""
    from Snippets import _viewport3d_wpf as _vp3d
    hu = float(larg_u) * 0.5
    pts_xz = [
        (float(xc) - ux * hu + nx * float(n0), float(zc) - uz * hu + nz * float(n0)),
        (float(xc) + ux * hu + nx * float(n0), float(zc) + uz * hu + nz * float(n0)),
        (float(xc) + ux * hu + nx * float(n1), float(zc) + uz * hu + nz * float(n1)),
        (float(xc) - ux * hu + nx * float(n1), float(zc) - uz * hu + nz * float(n1)),
    ]
    pos, idx = _vp3d.malha_poligono_xz_3d(pts_xz, float(y0), float(y1))
    if pos and idx:
        solidos.append({"posicoes": pos, "indices": idx, "rgb": rgb, "alpha": 255})


def _add_barra_3d(solidos, x0, z0, x1, z1, y0, y1, esp_h, rgb):
    pos, idx = _barra_3d_xz(x0, z0, x1, z1, y0, y1, esp_h)
    if pos and idx:
        solidos.append({"posicoes": pos, "indices": idx, "rgb": rgb, "alpha": 255})


# ==============================================================================
# 9. ESTRUTURA DE COBERTURA: TRAMA (RIPAS, CAIBROS E TERCAS)
# ==============================================================================

def renderizar_corte_trama_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    ripas = bool(p.get("ripas", True))
    caibros = bool(p.get("caibros", True))
    tercas = bool(p.get("tercas", True))
    ripa_h = max(1.0, float(p.get("ripa_h", 2.0)))
    ripa_esp = max(10.0, float(p.get("ripa_esp", 35.0)))
    caibro_h = max(2.0, float(p.get("caibro_h", 6.0)))
    caibro_esp = max(15.0, float(p.get("caibro_esp", 50.0)))
    terca_h = max(4.0, float(p.get("terca_h", 12.0)))
    terca_esp = max(40.0, float(p.get("terca_esp", 150.0)))

    camadas = []
    h_tot = 0.0
    if ripas:
        camadas.append(u"Ripa")
        h_tot += ripa_h
    if caibros:
        camadas.append(u"Caibro")
        h_tot += caibro_h
    if tercas:
        camadas.append(u"Terça")
        h_tot += terca_h
    resumo = u"{} · Altura total: {} cm".format(u" + ".join(camadas) if camadas else u"Nenhuma camada", _fmt_num(h_tot, 1))
    if ripas:
        resumo += u" · Ripa c/{} cm".format(_fmt_num(ripa_esp, 0))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_line(buf, w_px, h_px, 28, 195, w_px - 28, 72, (146, 64, 14))
        _px_line(buf, w_px, h_px, 28, 210, w_px - 28, 87, (120, 53, 15))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    try:
        x0, y0 = 28.0, 195.0
        x1, y1 = float(w_px - 28), 72.0
        dx, dy = x1 - x0, y1 - y0
        comp = math.hypot(dx, dy)
        ux, uy = dx / comp, dy / comp
        nx, ny = -uy, ux  # aponta para baixo

        # Telha simbolica no topo (inclinada sobre as ripas)
        p_telha = SD.Pen(SD.Color.FromArgb(180, 83, 9), 3.0)
        try:
            g.DrawLine(p_telha, float(x0 - nx * 4), float(y0 - ny * 4), float(x1 - nx * 4), float(y1 - ny * 4))
        finally:
            p_telha.Dispose()

        off = 0.0
        if ripas:
            ripa_px = max(6.0, min(11.0, ripa_h * 2.4))
            b_r = SD.SolidBrush(SD.Color.FromArgb(217, 119, 6))
            p_r = SD.Pen(SD.Color.FromArgb(120, 53, 15), 0.9)
            try:
                for k in range(7):
                    t = 0.06 + k * 0.14
                    px = x0 + dx * t
                    py = y0 + dy * t
                    poly_r = _pts_secao_inclinada_2d(px, py, ux, uy, nx, ny, 10.0, off, off + ripa_px)
                    g.FillPolygon(b_r, poly_r)
                    g.DrawPolygon(p_r, poly_r)
            finally:
                b_r.Dispose()
                p_r.Dispose()
            off += ripa_px

        if caibros:
            cai_px = max(9.0, min(16.0, caibro_h * 2.0))
            b_c = SD.SolidBrush(SD.Color.FromArgb(146, 64, 14))
            p_c = SD.Pen(SD.Color.FromArgb(92, 38, 9), 1.0)
            try:
                mid_x, mid_y = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
                poly_c = _pts_secao_inclinada_2d(mid_x, mid_y, ux, uy, nx, ny, comp, off, off + cai_px)
                g.FillPolygon(b_c, poly_c)
                g.DrawPolygon(p_c, poly_c)
            finally:
                b_c.Dispose()
                p_c.Dispose()
            off += cai_px

        if tercas:
            ter_px = max(18.0, min(28.0, terca_h * 2.0))
            b_t = SD.SolidBrush(SD.Color.FromArgb(120, 53, 15))
            p_t = SD.Pen(SD.Color.FromArgb(69, 26, 3), 1.0)
            try:
                for t in (0.14, 0.50, 0.86):
                    px = x0 + dx * t
                    py = y0 + dy * t
                    poly_t = _pts_secao_inclinada_2d(px, py, ux, uy, nx, ny, 13.0, off, off + ter_px)
                    g.FillPolygon(b_t, poly_t)
                    g.DrawPolygon(p_t, poly_t)
            finally:
                b_t.Dispose()
                p_t.Dispose()

        _desenhar_cota_sd(g, fnt, 32, 244, w_px - 32, 244, u"Trama H = {} cm".format(_fmt_num(h_tot, 1)))
        b_lbl = SD.SolidBrush(SD.Color.FromArgb(71, 85, 105))
        g.DrawString(u"Caibro c/{} cm · Terça c/{} cm".format(_fmt_num(caibro_esp, 0), _fmt_num(terca_esp, 0)), fnt_sm, b_lbl, 28.0, float(h_px - 22))
        b_lbl.Dispose()
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


def cena_3d_trama(params):
    p = params or {}
    ripas = bool(p.get("ripas", True))
    caibros = bool(p.get("caibros", True))
    tercas = bool(p.get("tercas", True))
    solidos = []
    larg_y = 4.0
    x0, x1 = -2.6, 2.6
    z0, z1 = 0.0, 1.45
    cor_r = (217, 119, 6)
    cor_c = (146, 64, 14)
    cor_t = (110, 52, 20)

    if tercas or ripas:
        dx_t = x1 - x0
        dz_t = z1 - z0
        comp_t = math.hypot(dx_t, dz_t)
        ux_t, uz_t = dx_t / comp_t, dz_t / comp_t
        nx_t, nz_t = -uz_t, ux_t  # normal superior perpendicular ao caibro
    if tercas:
        for t in (0.12, 0.50, 0.88):
            xm = x0 + (x1 - x0) * t
            zm = z0 + (z1 - z0) * t
            _add_barra_transversal_inclinada_3d(
                solidos, xm, zm, ux_t, uz_t, nx_t, nz_t, 0.11, -0.205, -0.045, -larg_y * 0.5, larg_y * 0.5, cor_t
            )
    if caibros:
        for y in (-1.6, -0.8, 0.0, 0.8, 1.6):
            _add_barra_3d(solidos, x0, z0, x1, z1, y - 0.04, y + 0.04, 0.09, cor_c)
    if ripas:
        for k in range(7):
            t = 0.04 + k * 0.15
            xm = x0 + (x1 - x0) * t
            zm = z0 + (z1 - z0) * t
            _add_barra_transversal_inclinada_3d(
                solidos, xm, zm, ux_t, uz_t, nx_t, nz_t, 0.07, 0.045, 0.088, -larg_y * 0.5, larg_y * 0.5, cor_r
            )
    if not solidos:
        _add_caixa_3d(solidos, -0.2, 0.2, -0.2, 0.2, 0.0, 0.2, (148, 163, 184))
    return {"solidos_3d": solidos, "centro_3d": (0.0, 0.0, 0.65), "dist_3d": 7.6}


# ==============================================================================
# 10. ESTRUTURA DE COBERTURA: TESOURAS DE MADEIRA
# ==============================================================================

def _segmentos_tesoura(tipo_idx, vao=5.2, alt=1.45):
    hw = vao * 0.5
    segs = [(-hw, 0.0, hw, 0.0), (-hw, 0.0, 0.0, alt), (hw, 0.0, 0.0, alt), (0.0, 0.0, 0.0, alt)]
    if tipo_idx == 0:  # Estribada rainha
        segs.extend([(0.0, 0.0, -hw * 0.5, alt * 0.5), (0.0, 0.0, hw * 0.5, alt * 0.5)])
    elif tipo_idx == 2:  # Howe dupla
        for s in (-1.0, 1.0):
            x_m = s * hw * 0.5
            segs.extend([(x_m, 0.0, x_m, alt * 0.5), (0.0, 0.0, x_m, alt * 0.5)])
    elif tipo_idx == 3:  # Fink
        for s in (-1.0, 1.0):
            segs.extend([
                (s * hw * 0.5, alt * 0.5, s * hw * 0.33, 0.0),
                (s * hw * 0.5, alt * 0.5, 0.0, 0.0),
                (s * hw * 0.33, 0.0, s * hw * 0.25, alt * 0.75),
                (s * hw * 0.33, 0.0, 0.0, alt),
            ])
    return segs


def renderizar_tesoura_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    tipo_idx = max(0, min(3, int(p.get("tipo_idx", 0))))
    esp_cm = max(30.0, float(p.get("esp_linhas_cm", 250.0)))
    peca_b = max(2.0, float(p.get("peca_b", 6.0)))
    peca_h = max(4.0, float(p.get("peca_h", 12.0)))
    recuo_cm = max(0.0, float(p.get("recuo_cm", 60.0)))
    frechais = bool(p.get("frechais", True))

    nomes = [u"Estribada Rainha", u"Estribada Simples", u"Howe Dupla", u"Fink (W)"]
    resumo = u"{} · Bitola: {}×{} cm · Esp.: {} cm · Recuo: {} cm".format(
        nomes[tipo_idx], _fmt_num(peca_b, 0), _fmt_num(peca_h, 0), _fmt_num(esp_cm, 0), _fmt_num(recuo_cm, 0)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_line(buf, w_px, h_px, 28, 192, w_px - 28, 192, (120, 53, 15))
        _px_line(buf, w_px, h_px, 28, 192, w_px * 0.5, 76, (146, 64, 14))
        _px_line(buf, w_px, h_px, w_px - 28, 192, w_px * 0.5, 76, (146, 64, 14))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        cx = w_px * 0.5
        yb = 198.0
        sc = (w_px - 60.0) / 5.2
        p_mad = SD.Pen(SD.Color.FromArgb(146, 64, 14), 5.0)
        b_fre = SD.SolidBrush(SD.Color.FromArgb(100, 116, 139))
        try:
            for x0, z0, x1, z1 in _segmentos_tesoura(tipo_idx):
                g.DrawLine(p_mad, float(cx + x0 * sc), float(yb - z0 * sc), float(cx + x1 * sc), float(yb - z1 * sc))
            if frechais:
                rec_px = max(14.0, min(52.0, recuo_cm * 0.6))
                g.FillRectangle(b_fre, float(30 + rec_px - 8), float(yb + 3), 16.0, 12.0)
                g.FillRectangle(b_fre, float(w_px - 30 - rec_px - 8), float(yb + 3), 16.0, 12.0)
        finally:
            p_mad.Dispose()
            b_fre.Dispose()
        _desenhar_cota_sd(g, fnt, 30, yb + 34, w_px - 30, yb + 34, u"Bitola {}×{} cm · c/{} cm".format(_fmt_num(peca_b, 0), _fmt_num(peca_h, 0), _fmt_num(esp_cm, 0)))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


def cena_3d_tesoura(params):
    p = params or {}
    tipo_idx = max(0, min(3, int(p.get("tipo_idx", 0))))
    frechais = bool(p.get("frechais", True))
    solidos = []
    segs = _segmentos_tesoura(tipo_idx)
    cor_m = (146, 64, 14)
    cor_f = (100, 116, 139)
    for y_off in (-1.2, 1.2):
        for x0, z0, x1, z1 in segs:
            _add_barra_3d(solidos, x0, z0, x1, z1, y_off - 0.05, y_off + 0.05, 0.10, cor_m)
    if frechais:
        _add_caixa_3d(solidos, -2.06, -1.94, -1.5, 1.5, -0.18, -0.05, cor_f)
        _add_caixa_3d(solidos, 1.94, 2.06, -1.5, 1.5, -0.18, -0.05, cor_f)
    return {"solidos_3d": solidos, "centro_3d": (0.0, 0.0, 0.65), "dist_3d": 7.8}


# ==============================================================================
# 11. ESTRUTURA DE COBERTURA: PONTALETES
# ==============================================================================

def renderizar_pontaletes_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    is_met = bool(p.get("metal", False))
    h_min = max(2.0, float(p.get("h_min_cm", 15.0)))
    esp_lin = max(30.0, float(p.get("esp_linhas_cm", 150.0)))
    tercas = bool(p.get("tercas", True))
    berco = bool(p.get("berco", True))

    mat_txt = u"Metálico" if is_met else u"Madeira"
    resumo = u"Pontaletes ({}) · H mín.: {} cm · Linhas c/{} cm".format(mat_txt, _fmt_num(h_min, 0), _fmt_num(esp_lin, 0))
    cor_p = (71, 85, 105) if is_met else (146, 64, 14)

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 24, 206, w_px - 24, 224, (203, 213, 225))
        for k, px in enumerate((65, 125, 185, 245)):
            _px_rect(buf, w_px, h_px, px - 5, 178 - k * 28, px + 5, 206, cor_p)
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        y_laje = 212.0
        _desenhar_parede_hachurada_sd(g, 22, y_laje, w_px - 44, 22, (203, 213, 225))
        y_top_l, y_top_r = y_laje - max(22.0, min(55.0, h_min * 1.4)), 68.0
        b_p = SD.SolidBrush(_sd_cor(cor_p))
        b_b = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
        p_tel = SD.Pen(SD.Color.FromArgb(2, 132, 199), 2.5)
        try:
            g.DrawLine(p_tel, 24.0, float(y_top_l - 8), float(w_px - 24), float(y_top_r - 8))
            for t in (0.14, 0.38, 0.62, 0.86):
                px = 24.0 + (w_px - 48.0) * t
                py = y_top_l + (y_top_r - y_top_l) * t
                g.FillRectangle(b_p, float(px - 6), float(py), 12.0, float(y_laje - py))
                if berco:
                    g.FillRectangle(b_b, float(px - 10), float(y_laje - 6), 20.0, 6.0)
                if tercas:
                    g.FillRectangle(b_b, float(px - 8), float(py - 10), 16.0, 10.0)
        finally:
            b_p.Dispose()
            b_b.Dispose()
            p_tel.Dispose()
        _desenhar_cota_sd(g, fnt, 24, y_laje + 40, w_px - 24, y_laje + 40, u"{} · H mín {} cm · c/{} cm".format(mat_txt, _fmt_num(h_min, 0), _fmt_num(esp_lin, 0)))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


def cena_3d_pontaletes(params):
    p = params or {}
    is_met = bool(p.get("metal", False))
    tercas = bool(p.get("tercas", True))
    berco = bool(p.get("berco", True))
    cor_p = (71, 85, 105) if is_met else (146, 64, 14)
    cor_b = (15, 23, 42)
    solidos = []
    _add_caixa_3d(solidos, -2.5, 2.5, -1.6, 1.6, -0.10, 0.0, (203, 213, 225))
    for t in (0.14, 0.42, 0.70, 0.92):
        xp = -2.2 + 4.4 * t
        zp = 0.35 + 1.35 * t
        for y in (-1.0, 1.0):
            _add_caixa_3d(solidos, xp - 0.05, xp + 0.05, y - 0.05, y + 0.05, 0.0, zp, cor_p)
            if berco:
                _add_caixa_3d(solidos, xp - 0.12, xp + 0.12, y - 0.12, y + 0.12, 0.0, 0.06, cor_b)
        if tercas:
            _add_caixa_3d(solidos, xp - 0.06, xp + 0.06, -1.4, 1.4, zp, zp + 0.12, cor_b)
    return {"solidos_3d": solidos, "centro_3d": (0.0, 0.0, 0.75), "dist_3d": 7.6}


# ==============================================================================
# 12. ESTRUTURA METALICA (VIGAS I + TERCAS C)
# ==============================================================================

def renderizar_estrutura_metalica_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    tercas = bool(p.get("tercas", True))
    vigas = bool(p.get("vigas", True))
    t_esp = max(30.0, float(p.get("t_esp_cm", 140.0)))
    v_esp = max(50.0, float(p.get("v_esp_cm", 250.0)))

    partes = []
    if vigas:
        partes.append(u"Vigas c/{} cm".format(_fmt_num(v_esp, 0)))
    if tercas:
        partes.append(u"Terças c/{} cm".format(_fmt_num(t_esp, 0)))
    resumo = u"Estrutura Metálica · " + (u" · ".join(partes) if partes else u"Nenhuma camada")

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_line(buf, w_px, h_px, 28, 198, w_px - 28, 76, (51, 65, 85))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        x0, y0, x1, y1 = 26.0, 198.0, float(w_px - 26), 76.0
        dx, dy = x1 - x0, y1 - y0
        comp = math.hypot(dx, dy)
        ux, uy = dx / comp, dy / comp
        nx, ny = -uy, ux  # aponta para baixo; -nx/-ny aponta para cima da viga
        if vigas:
            mid_x, mid_y = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            b_v = SD.SolidBrush(SD.Color.FromArgb(30, 41, 59))
            b_a = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
            try:
                g.FillPolygon(b_v, _pts_secao_inclinada_2d(mid_x, mid_y, ux, uy, nx, ny, comp, -7.0, 7.0))
                g.FillPolygon(b_a, _pts_secao_inclinada_2d(mid_x, mid_y, ux, uy, nx, ny, comp, -2.5, 2.5))
            finally:
                b_v.Dispose()
                b_a.Dispose()
        if tercas:
            b_t = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
            p_t = SD.Pen(SD.Color.FromArgb(3, 105, 161), 1.1)
            try:
                for t in (0.12, 0.37, 0.62, 0.87):
                    px = x0 + dx * t
                    py = y0 + dy * t
                    poly_t = _pts_secao_inclinada_2d(px, py, ux, uy, -nx, -ny, 11.0, 7.0, 21.0)
                    g.FillPolygon(b_t, poly_t)
                    g.DrawPolygon(p_t, poly_t)
            finally:
                b_t.Dispose()
                p_t.Dispose()
        _desenhar_cota_sd(g, fnt, 26, 240, w_px - 26, 240, u" · ".join(partes) if partes else u"Sem camadas")
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


def cena_3d_estrutura_metalica(params):
    p = params or {}
    tercas = bool(p.get("tercas", True))
    vigas = bool(p.get("vigas", True))
    solidos = []
    x0, x1, z0, z1 = -2.5, 2.5, 0.0, 1.35
    if vigas:
        for y in (-1.5, 0.0, 1.5):
            _add_barra_3d(solidos, x0, z0, x1, z1, y - 0.06, y + 0.06, 0.16, (51, 65, 85))
    if tercas:
        dx_m = x1 - x0
        dz_m = z1 - z0
        comp_m = math.hypot(dx_m, dz_m)
        ux_m, uz_m = dx_m / comp_m, dz_m / comp_m
        nx_m, nz_m = -uz_m, ux_m  # normal superior perpendicular a viga
        for t in (0.12, 0.37, 0.62, 0.87):
            xm = x0 + (x1 - x0) * t
            zm = z0 + (z1 - z0) * t
            _add_barra_transversal_inclinada_3d(
                solidos, xm, zm, ux_m, uz_m, nx_m, nz_m, 0.085, 0.08, 0.19, -1.8, 1.8, (2, 132, 199)
            )
    if not solidos:
        _add_caixa_3d(solidos, -0.2, 0.2, -0.2, 0.2, 0.0, 0.2, (148, 163, 184))
    return {"solidos_3d": solidos, "centro_3d": (0.0, 0.0, 0.72), "dist_3d": 7.6}


# ==============================================================================
# 13. TRELICAS METALICAS (3 FORMAS x 5 MALHAS)
# ==============================================================================

def _segmentos_trelica(forma_idx, malha_idx, vao=5.2, alt=1.35, h_util=0.55):
    hw = vao * 0.5
    n_p = 6
    xs = [-hw + vao * float(i) / float(n_p) for i in range(n_p + 1)]

    def _zb(x):
        if forma_idx == 1:  # Paralela no caimento
            return 0.75 * ((x + hw) / vao)
        return 0.0

    def _zt(x):
        if forma_idx == 0:  # Triangular
            return alt * (1.0 - abs(x) / hw)
        if forma_idx == 1:  # Paralela
            return _zb(x) + h_util
        return h_util  # Reta

    segs = []
    for i in range(n_p):
        xa, xb = xs[i], xs[i + 1]
        segs.append((xa, _zb(xa), xb, _zb(xb)))
        segs.append((xa, _zt(xa), xb, _zt(xb)))
        if malha_idx == 0:  # Warren
            if i % 2 == 0:
                segs.append((xa, _zb(xa), xb, _zt(xb)))
            else:
                segs.append((xa, _zt(xa), xb, _zb(xb)))
        elif malha_idx == 1:  # Warren + montantes
            segs.append((xa, _zb(xa), xa, _zt(xa)))
            if i % 2 == 0:
                segs.append((xa, _zb(xa), xb, _zt(xb)))
            else:
                segs.append((xa, _zt(xa), xb, _zb(xb)))
        elif malha_idx == 2:  # Pratt
            segs.append((xa, _zb(xa), xa, _zt(xa)))
            if xa < 0.0:
                segs.append((xa, _zt(xa), xb, _zb(xb)))
            else:
                segs.append((xa, _zb(xa), xb, _zt(xb)))
        elif malha_idx == 3:  # Howe
            segs.append((xa, _zb(xa), xa, _zt(xa)))
            if xa < 0.0:
                segs.append((xa, _zb(xa), xb, _zt(xb)))
            else:
                segs.append((xa, _zt(xa), xb, _zb(xb)))
        else:  # Fink
            xm = 0.5 * (xa + xb)
            segs.append((xa, _zb(xa), xa, _zt(xa)))
            segs.append((xa, _zb(xa), xm, _zt(xm)))
            segs.append((xm, _zt(xm), xb, _zb(xb)))
    segs.append((xs[-1], _zb(xs[-1]), xs[-1], _zt(xs[-1])))
    return segs


def renderizar_trelica_metalica_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    forma_idx = max(0, min(2, int(p.get("forma_idx", 0))))
    malha_idx = max(0, min(4, int(p.get("malha_idx", 0))))
    h_tr = max(10.0, float(p.get("h_tr_cm", 35.0)))
    esp_painel = max(20.0, float(p.get("esp_painel_cm", 75.0)))
    chapas = bool(p.get("chapas", True))

    formas = [u"Triangular", u"Paralela", u"Reta"]
    malhas = [u"Warren", u"Warren+Mont.", u"Pratt", u"Howe", u"Fink"]
    resumo = u"{} · Malha {} · Painel: {} cm".format(formas[forma_idx], malhas[malha_idx], _fmt_num(esp_painel, 0))
    if forma_idx in (1, 2):
        resumo += u" · H: {} cm".format(_fmt_num(h_tr, 0))

    segs = _segmentos_trelica(forma_idx, malha_idx)
    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        cx, yb, sc = w_px * 0.5, 198.0, (w_px - 56.0) / 5.2
        for x0, z0, x1, z1 in segs:
            _px_line(buf, w_px, h_px, cx + x0 * sc, yb - z0 * sc, cx + x1 * sc, yb - z1 * sc, (51, 65, 85))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    try:
        cx, yb, sc = w_px * 0.5, 196.0, (w_px - 56.0) / 5.2
        p_bar = SD.Pen(SD.Color.FromArgb(51, 65, 85), 2.4)
        b_ch = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        try:
            for x0, z0, x1, z1 in segs:
                g.DrawLine(p_bar, float(cx + x0 * sc), float(yb - z0 * sc), float(cx + x1 * sc), float(yb - z1 * sc))
            if chapas:
                g.FillRectangle(b_ch, float(cx - 2.6 * sc - 5), float(yb - 6), 12.0, 12.0)
                g.FillRectangle(b_ch, float(cx + 2.6 * sc - 7), float(yb - (0.75 if forma_idx == 1 else 0.0) * sc - 6), 12.0, 12.0)
        finally:
            p_bar.Dispose()
            b_ch.Dispose()
        _desenhar_cota_sd(g, fnt, 28, 238, w_px - 28, 238, u"{} / {} · Painel {} cm".format(formas[forma_idx], malhas[malha_idx], _fmt_num(esp_painel, 0)))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        g.Dispose()
        bmp.Dispose()


def cena_3d_trelica_metalica(params):
    p = params or {}
    forma_idx = max(0, min(2, int(p.get("forma_idx", 0))))
    malha_idx = max(0, min(4, int(p.get("malha_idx", 0))))
    segs = _segmentos_trelica(forma_idx, malha_idx)
    solidos = []
    for y_off in (-1.0, 1.0):
        for x0, z0, x1, z1 in segs:
            _add_barra_3d(solidos, x0, z0, x1, z1, y_off - 0.03, y_off + 0.03, 0.06, (71, 85, 105))
    return {"solidos_3d": solidos, "centro_3d": (0.0, 0.0, 0.6), "dist_3d": 7.4}


# ==============================================================================
# 14. DOCUMENTACAO: MINIATURA DE PRANCHAS (DUPLICAR / AUTO-MONTAGEM)
# ==============================================================================

def renderizar_miniatura_prancha_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    aba = int(p.get("aba_idx", 0))
    if aba == 0:
        qtd = max(1, min(12, int(p.get("qtd_copias", 1))))
        cp_s = bool(p.get("cp_sched", True))
        cp_l = bool(p.get("cp_leg", True))
        cp_a = bool(p.get("cp_anot", True))
        resumo = u"Duplicar prancha · {} cópia(s)".format(qtd)
    else:
        qtd_v = max(1, int(p.get("qtd_vistas", 4)))
        car_cm = max(0.0, float(p.get("carimbo_cm", 18.0)))
        gap_cm = max(0.5, float(p.get("gap_cm", 2.0)))
        resumo = u"Auto-Montagem · {} vista(s) · Carimbo: {} cm · Folga: {} cm".format(qtd_v, _fmt_num(car_cm, 0), _fmt_num(gap_cm, 1))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 24, 48, w_px - 24, 224, (255, 255, 255))
        _px_rect(buf, w_px, h_px, w_px - 74, 48, w_px - 24, 224, (226, 232, 240))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    try:
        b_fl = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        b_car = SD.SolidBrush(SD.Color.FromArgb(226, 232, 240))
        b_vp = SD.SolidBrush(SD.Color.FromArgb(219, 234, 254))
        p_b = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
        p_vp = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.2)
        try:
            if aba == 0:
                n_show = min(4, qtd)
                for k in range(n_show - 1, -1, -1):
                    ox = 30.0 + k * 14.0
                    oy = 56.0 + k * 12.0
                    fw, fh = float(w_px - 98), 156.0
                    g.FillRectangle(b_fl, ox, oy, fw, fh)
                    g.DrawRectangle(p_b, ox, oy, fw, fh)
                    g.FillRectangle(b_car, float(ox + fw - 38), oy, 38.0, fh)
                    g.DrawRectangle(p_b, float(ox + fw - 38), oy, 38.0, fh)
                g.FillRectangle(b_vp, 44.0, 72.0, 118.0, 72.0)
                g.DrawRectangle(p_vp, 44.0, 72.0, 118.0, 72.0)
                if cp_s:
                    g.FillRectangle(b_vp, 44.0, 152.0, 56.0, 44.0)
                    g.DrawRectangle(p_vp, 44.0, 152.0, 56.0, 44.0)
                if cp_l:
                    g.FillRectangle(b_vp, 106.0, 152.0, 56.0, 44.0)
                    g.DrawRectangle(p_vp, 106.0, 152.0, 56.0, 44.0)
                b_txt = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
                g.DrawString(u"{} cópia(s) · {}".format(qtd, u"Com anotações" if cp_a else u"Sem anotações"), fnt_sm, b_txt, 26.0, float(h_px - 24))
                b_txt.Dispose()
            else:
                fx, fy, fw, fh = 22.0, 46.0, float(w_px - 44), 182.0
                g.FillRectangle(b_fl, fx, fy, fw, fh)
                g.DrawRectangle(p_b, fx, fy, fw, fh)
                cw = max(24.0, min(fw * 0.34, car_cm * 2.8))
                g.FillRectangle(b_car, float(fx + fw - cw), fy, cw, fh)
                g.DrawRectangle(p_b, float(fx + fw - cw), fy, cw, fh)
                uw = fw - cw - 12.0
                uh = fh - 12.0
                cols = max(1, int(math.ceil(math.sqrt(float(min(qtd_v, 12))))))
                rows = max(1, int(math.ceil(float(min(qtd_v, 12)) / float(cols))))
                gp = max(3.0, min(14.0, gap_cm * 2.2))
                vw = max(12.0, (uw - gp * (cols - 1)) / float(cols))
                vh = max(12.0, (uh - gp * (rows - 1)) / float(rows))
                drawn = 0
                for r in range(rows):
                    for c in range(cols):
                        if drawn >= min(qtd_v, 12):
                            break
                        vx = fx + 6.0 + c * (vw + gp)
                        vy = fy + 6.0 + r * (vh + gp)
                        g.FillRectangle(b_vp, vx, vy, vw, vh)
                        g.DrawRectangle(p_vp, vx, vy, vw, vh)
                        drawn += 1
                b_txt = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
                g.DrawString(u"CARIMBO", fnt_sm, b_txt, float(fx + fw - cw + 6), float(fy + fh - 18))
                g.DrawString(u"Grade {}×{} · {} vista(s)".format(cols, rows, qtd_v), fnt, b_txt, 22.0, float(h_px - 26))
                b_txt.Dispose()
        finally:
            b_fl.Dispose()
            b_car.Dispose()
            b_vp.Dispose()
            p_b.Dispose()
            p_vp.Dispose()
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 15. DOCUMENTACAO: MINIATURA ALINHAR VIEWPORTS
# ==============================================================================

def renderizar_miniatura_alinhar_vp_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    modo = max(0, min(2, int(p.get("modo_idx", 0))))
    pad_titulo = bool(p.get("ck_titulo", True))
    len_fixo = bool(p.get("ck_len_fixo", False))
    len_mm = max(10.0, float(p.get("len_mm", 80.0)))

    nomes_m = [u"Origem do Modelo", u"Centro do Viewport", u"Canto Sup. Esquerdo"]
    resumo = u"Critério: {} · Título: {}".format(nomes_m[modo], u"Padronizado" if pad_titulo else u"Original")
    if len_fixo:
        resumo += u" · Linha {} mm".format(_fmt_num(len_mm, 0))

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 24, 48, w_px - 24, 224, (255, 255, 255))
        _px_rect(buf, w_px, h_px, 58, 76, 208, 178, (186, 230, 253))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    try:
        fx, fy, fw, fh = 22.0, 46.0, float(w_px - 44), 182.0
        b_fl = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
        b_car = SD.SolidBrush(SD.Color.FromArgb(226, 232, 240))
        b_ref = SD.SolidBrush(SD.Color.FromArgb(140, 2, 132, 199))
        p_b = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
        p_ref = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.6)
        p_dst = SD.Pen(SD.Color.FromArgb(245, 158, 11), 1.6)
        p_dst.DashStyle = SD2D.DashStyle.Dash
        try:
            g.FillRectangle(b_fl, fx, fy, fw, fh)
            g.DrawRectangle(p_b, fx, fy, fw, fh)
            g.FillRectangle(b_car, float(fx + fw - 44), fy, 44.0, fh)
            g.DrawRectangle(p_b, float(fx + fw - 44), fy, 44.0, fh)

            rx, ry, rw, rh = 56.0, 78.0, 146.0, 96.0
            g.FillRectangle(b_ref, rx, ry, rw, rh)
            g.DrawRectangle(p_ref, rx, ry, rw, rh)
            g.DrawRectangle(p_dst, float(rx + 12), float(ry + 10), float(rw - 24), float(rh - 20))

            if modo == 0:
                ax, ay = rx + rw * 0.48, ry + rh * 0.52
            elif modo == 1:
                ax, ay = rx + rw * 0.50, ry + rh * 0.50
            else:
                ax, ay = rx, ry
            g.FillEllipse(SD.SolidBrush(SD.Color.FromArgb(220, 38, 38)), float(ax - 4), float(ay - 4), 8.0, 8.0)

            if pad_titulo:
                ln_w = max(36.0, min(rw, len_mm * 1.1)) if len_fixo else rw * 0.72
                g.DrawLine(p_ref, float(rx), float(ry + rh + 12), float(rx + ln_w), float(ry + rh + 12))

            b_txt = SD.SolidBrush(SD.Color.FromArgb(51, 65, 85))
            g.DrawString(u"Azul: Ref. · Tracejado: Destino alinhado", fnt_sm, b_txt, 22.0, float(h_px - 24))
            b_txt.Dispose()
        finally:
            b_fl.Dispose()
            b_car.Dispose()
            b_ref.Dispose()
            p_b.Dispose()
            p_ref.Dispose()
            p_dst.Dispose()
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# 16. DOCUMENTACAO: MINIATURA VISTAS POR AMBIENTE
# ==============================================================================

def renderizar_miniatura_vistas_amb_png(params, largura_px=320, altura_px=290):
    p = params or {}
    w_px, h_px = max(160, int(largura_px)), max(140, int(altura_px))
    escala_txt = unicode(p.get("escala_txt") or u"1:50")
    margem_cm = max(0.0, float(p.get("margem_cm", 35.0)))
    pref = unicode(p.get("prefixo") or u"DET-")
    pl = bool(p.get("planta", True))
    v3d = bool(p.get("v3d", True))
    el = bool(p.get("elev", True))
    cropv = bool(p.get("crop_vis", False))

    tipos = []
    if pl:
        tipos.append(u"Planta")
    if v3d:
        tipos.append(u"3D")
    if el:
        tipos.append(u"4 Elevações")
    resumo = u"{} · Escala {} · Margem: {} cm · Prefixo: {}".format(
        u" + ".join(tipos) if tipos else u"Nenhuma vista", escala_txt, _fmt_num(margem_cm, 0), pref
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 95, 86, w_px - 95, 194, (219, 234, 254))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    try:
        cx, cy = w_px * 0.5, 140.0
        rw, rh = 112.0, 82.0
        mg = max(6.0, min(26.0, margem_cm * 0.4))
        b_rm = SD.SolidBrush(SD.Color.FromArgb(219, 234, 254))
        b_el = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
        p_rm = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.5)
        p_crop = SD.Pen(SD.Color.FromArgb(245, 158, 11), 1.3)
        if not cropv:
            p_crop.DashStyle = SD2D.DashStyle.Dash
        try:
            if pl:
                g.DrawRectangle(p_crop, float(cx - rw * 0.5 - mg), float(cy - rh * 0.5 - mg), float(rw + mg * 2), float(rh + mg * 2))
            g.FillRectangle(b_rm, float(cx - rw * 0.5), float(cy - rh * 0.5), rw, rh)
            g.DrawRectangle(p_rm, float(cx - rw * 0.5), float(cy - rh * 0.5), rw, rh)
            b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
            g.DrawString(u"AMBIENTE", fnt, b_txt, float(cx - 28), float(cy - 8))
            if el:
                for ex, ey, lbl in (
                    (cx, cy - rh * 0.5 - mg - 12, u"N"),
                    (cx, cy + rh * 0.5 + mg + 12, u"S"),
                    (cx - rw * 0.5 - mg - 14, cy, u"O"),
                    (cx + rw * 0.5 + mg + 14, cy, u"L"),
                ):
                    g.FillEllipse(b_el, float(ex - 9), float(ey - 9), 18.0, 18.0)
                    b_w = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
                    g.DrawString(lbl, fnt_sm, b_w, float(ex - 4), float(ey - 6))
                    b_w.Dispose()
            if v3d:
                g.FillRectangle(b_el, float(w_px - 76), 18.0, 56.0, 22.0)
                b_w = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
                g.DrawString(u"3D BOX", fnt_sm, b_w, float(w_px - 67), 23.0)
                b_w.Dispose()
            g.DrawString(u"Escala {} · CropBox {}".format(escala_txt, u"visível" if cropv else u"oculto"), fnt_sm, b_txt, 22.0, float(h_px - 24))
            b_txt.Dispose()
        finally:
            b_rm.Dispose()
            b_el.Dispose()
            p_rm.Dispose()
            p_crop.Dispose()
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# RENDERIZADORES 2D ESQUEMATICOS — LOTE 3 (COLORIR, COTAS EM CORTE)
# ==============================================================================

def renderizar_colorir_elementos_png(params, w_px=330, h_px=280):
    """Previa ao vivo de Colorir Elementos: paleta, transparencia e esquema colorido."""
    p = params or {}
    paleta_nome = unicode(p.get("paleta_nome") or u"AutoBIM (Alto Contraste)")
    cores = list(p.get("cores") or [
        (31, 119, 180),
        (255, 127, 14),
        (44, 160, 44),
        (214, 39, 40),
        (148, 103, 189),
        (23, 190, 207),
    ])
    try:
        transp = max(0, min(95, int(p.get("transparencia", 0) or 0)))
    except Exception:
        transp = 0
    qtd_grupos = int(p.get("qtd_grupos", 0) or 0)
    qtd_elems = int(p.get("qtd_elems", 0) or 0)

    resumo = u"Paleta: {} · Transparência: {}% · {} grupos ({} elem.)".format(
        paleta_nome, transp, qtd_grupos, qtd_elems
    )
    alpha = max(12, min(255, int(255.0 * (100.0 - transp) / 100.0)))

    def _cor(idx):
        return cores[idx % len(cores)]

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 40, 45, 290, 62, _cor(0))
        _px_rect(buf, w_px, h_px, 40, 62, 62, 188, _cor(1))
        _px_rect(buf, w_px, h_px, 152, 62, 174, 188, _cor(2))
        _px_rect(buf, w_px, h_px, 268, 62, 290, 188, _cor(1))
        _px_rect(buf, w_px, h_px, 84, 100, 134, 188, _cor(3))
        _px_rect(buf, w_px, h_px, 196, 98, 246, 146, _cor(4))
        _px_rect(buf, w_px, h_px, 34, 188, 296, 206, _cor(5))
        n_sw = min(8, len(cores))
        sw_w = int((w_px - 44) / max(1, n_sw))
        for i in range(n_sw):
            sx = 22 + i * sw_w
            _px_rect(buf, w_px, h_px, sx, 224, sx + sw_w - 4, 248, _cor(i))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    p_out = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
    p_grid = SD.Pen(SD.Color.FromArgb(203, 213, 225), 1.0)
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_sub = SD.SolidBrush(SD.Color.FromArgb(100, 116, 139))
    try:
        # Grade de fundo para evidenciar transparencia
        for gx in range(44, 292, 20):
            g.DrawLine(p_grid, float(gx), 46.0, float(gx), 206.0)
        for gy in range(46, 208, 20):
            g.DrawLine(p_grid, 44.0, float(gy), 290.0, float(gy))

        blocos = [
            (44.0, 46.0, 244.0, 18.0, 0),    # Laje superior
            (44.0, 64.0, 24.0, 124.0, 1),    # Pilar esquerdo
            (154.0, 64.0, 20.0, 124.0, 2),   # Parede interna
            (264.0, 64.0, 24.0, 124.0, 1),   # Pilar direito
            (86.0, 102.0, 48.0, 86.0, 3),    # Porta
            (196.0, 96.0, 52.0, 48.0, 4),    # Janela
            (36.0, 188.0, 260.0, 18.0, 5),   # Piso / Laje inferior
        ]
        for bx, by, bw, bh, ci in blocos:
            r, gr, bl = _cor(ci)
            b_fill = SD.SolidBrush(SD.Color.FromArgb(alpha, r, gr, bl))
            try:
                g.FillRectangle(b_fill, float(bx), float(by), float(bw), float(bh))
                g.DrawRectangle(p_out, float(bx), float(by), float(bw), float(bh))
            finally:
                b_fill.Dispose()

        g.DrawString(paleta_nome, fnt, b_txt, 22.0, 18.0)
        g.DrawString(u"Amostras da paleta ({}% transp.)".format(transp), fnt_sm, b_sub, 22.0, 214.0)

        n_sw = min(8, len(cores))
        sw_w = (w_px - 44.0) / float(max(1, n_sw))
        for i in range(n_sw):
            r, gr, bl = _cor(i)
            sx = 22.0 + i * sw_w
            b_sw = SD.SolidBrush(SD.Color.FromArgb(255, r, gr, bl))
            try:
                g.FillRectangle(b_sw, float(sx), 232.0, float(sw_w - 5.0), 22.0)
                g.DrawRectangle(p_out, float(sx), 232.0, float(sw_w - 5.0), 22.0)
            finally:
                b_sw.Dispose()

        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        p_out.Dispose()
        p_grid.Dispose()
        b_txt.Dispose()
        b_sub.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_corte_pe_direito_png(params, w_px=330, h_px=280):
    """Corte esquematico de ambiente com cotas de Pe-Direito ativas."""
    p = params or {}
    pd_pf = bool(p.get("pd_pf", True))
    pd_fl = bool(p.get("pd_fl", True))
    pd_tot = bool(p.get("pd_tot", False))
    pd_pos = max(0, min(3, int(p.get("pd_pos", 0) or 0)))
    pd_acab = bool(p.get("pd_acab", True))
    pd_lvl = bool(p.get("pd_lvl", True))

    partes = []
    if pd_pf:
        partes.append(u"Piso→Forro")
    if pd_fl:
        partes.append(u"Forro→Laje")
    if pd_tot:
        partes.append(u"Total")
    pos_nomes = [u"Deslocada", u"Centro", u"Esquerda", u"Direita"]
    resumo = u"Trechos: {} · Posição: {} · Base: {}".format(
        u" + ".join(partes) if partes else u"Nenhum",
        pos_nomes[pd_pos],
        u"Piso acabado" if pd_acab else u"Laje",
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 44, 42, 286, 62, (148, 163, 184))
        _px_rect(buf, w_px, h_px, 44, 62, 62, 212, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 268, 62, 286, 212, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 62, 92, 268, 100, (186, 230, 253))
        _px_rect(buf, w_px, h_px, 44, 212, 286, 232, (148, 163, 184))
        x_map = [194, 165, 96, 234]
        xc = x_map[pd_pos]
        if pd_pf:
            _px_rect(buf, w_px, h_px, xc - 1, 100, xc + 1, 206, (2, 132, 199))
        if pd_fl:
            _px_rect(buf, w_px, h_px, xc - 1, 62, xc + 1, 92, (2, 132, 199))
        if pd_tot:
            _px_rect(buf, w_px, h_px, xc + 24, 62, xc + 26, 206, (14, 165, 233))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_par = SD.SolidBrush(SD.Color.FromArgb(203, 213, 225))
    b_forro = SD.SolidBrush(SD.Color.FromArgb(226, 232, 240))
    b_acab = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 2.0)
    p_tot = SD.Pen(SD.Color.FromArgb(14, 165, 233), 1.8)
    p_lvl = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.0)
    p_lvl.DashStyle = SD2D.DashStyle.Dash
    try:
        # Estrutura do corte
        g.FillRectangle(b_laje, 44.0, 40.0, 242.0, 22.0)
        g.DrawRectangle(p_est, 44.0, 40.0, 242.0, 22.0)
        g.FillRectangle(b_par, 44.0, 62.0, 18.0, 150.0)
        g.DrawRectangle(p_est, 44.0, 62.0, 18.0, 150.0)
        g.FillRectangle(b_par, 268.0, 62.0, 18.0, 150.0)
        g.DrawRectangle(p_est, 268.0, 62.0, 18.0, 150.0)
        g.FillRectangle(b_laje, 44.0, 212.0, 242.0, 22.0)
        g.DrawRectangle(p_est, 44.0, 212.0, 242.0, 22.0)

        # Piso acabado fino
        y_base = 205.0 if pd_acab else 212.0
        if pd_acab:
            g.FillRectangle(b_acab, 62.0, 205.0, 206.0, 7.0)
            g.DrawRectangle(p_est, 62.0, 205.0, 206.0, 7.0)

        # Forro
        g.FillRectangle(b_forro, 62.0, 96.0, 206.0, 8.0)
        g.DrawRectangle(p_est, 62.0, 96.0, 206.0, 8.0)

        # Linha de nivel
        if pd_lvl:
            g.DrawLine(p_lvl, 22.0, float(y_base), 308.0, float(y_base))
            g.DrawString(u"Nív.", fnt_sm, b_txt, 14.0, float(y_base - 14.0))

        # Posicao horizontal da cota
        x_map = [190.0, 165.0, 92.0, 238.0]
        xc = x_map[pd_pos]

        def _tick(pen, x, y):
            g.DrawLine(pen, float(x - 6.0), float(y), float(x + 6.0), float(y))
            g.DrawLine(pen, float(x - 4.0), float(y + 4.0), float(x + 4.0), float(y - 4.0))

        if pd_pf:
            g.DrawLine(p_cota, float(xc), 104.0, float(xc), float(y_base))
            _tick(p_cota, xc, 104.0)
            _tick(p_cota, xc, y_base)
            g.DrawString(u"2,60", fnt, b_cota, float(xc - 34.0), 148.0)

        if pd_fl:
            g.DrawLine(p_cota, float(xc), 62.0, float(xc), 96.0)
            _tick(p_cota, xc, 62.0)
            _tick(p_cota, xc, 96.0)
            g.DrawString(u"0,40", fnt_sm, b_cota, float(xc - 30.0), 72.0)

        if pd_tot:
            xt = xc + 32.0 if pd_pos != 3 else xc - 34.0
            g.DrawLine(p_tot, float(xt), 62.0, float(xt), float(y_base))
            _tick(p_tot, xt, 62.0)
            _tick(p_tot, xt, y_base)
            g.DrawString(u"3,00", fnt, b_cota, float(xt + 6.0 if xt > xc else xt - 32.0), 128.0)

        g.DrawString(u"Laje superior", fnt_sm, b_txt, 130.0, 45.0)
        g.DrawString(u"Forro", fnt_sm, b_txt, 152.0, 106.0)
        g.DrawString(u"Piso {}".format(u"acabado" if pd_acab else u"estrutural"), fnt_sm, b_txt, 122.0, 238.0)
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        b_laje.Dispose()
        b_par.Dispose()
        b_forro.Dispose()
        b_acab.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_cota.Dispose()
        p_tot.Dispose()
        p_lvl.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_corte_esquadrias_png(params, w_px=330, h_px=280):
    """Corte / elevacao esquematica de Porta e Janela com cotas ativas."""
    p = params or {}
    eq_jan = bool(p.get("eq_jan", True))
    eq_por = bool(p.get("eq_por", True))
    eq_pei = bool(p.get("eq_pei", True))
    eq_alt = bool(p.get("eq_alt", True))
    eq_sup = bool(p.get("eq_sup", True))
    eq_lar = bool(p.get("eq_lar", False))
    eq_lado = max(0, min(2, int(p.get("eq_lado", 0) or 0)))

    cats = []
    if eq_por:
        cats.append(u"Portas")
    if eq_jan:
        cats.append(u"Janelas")
    trechos = []
    if eq_pei:
        trechos.append(u"Peitoril")
    if eq_alt:
        trechos.append(u"Altura")
    if eq_sup:
        trechos.append(u"Boneca")
    if eq_lar:
        trechos.append(u"Largura")
    lado_nomes = [u"Auto", u"Direita", u"Esquerda"]
    resumo = u"{} · Cotas: {} · Lado: {}".format(
        u" + ".join(cats) if cats else u"Nenhuma",
        u", ".join(trechos) if trechos else u"Nenhuma",
        lado_nomes[eq_lado],
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 34, 48, 296, 66, (148, 163, 184))
        _px_rect(buf, w_px, h_px, 34, 212, 296, 232, (148, 163, 184))
        _px_rect(buf, w_px, h_px, 76, 100, 128, 212, (203, 213, 225) if eq_por else (226, 232, 240))
        _px_rect(buf, w_px, h_px, 184, 100, 246, 158, (186, 230, 253) if eq_jan else (226, 232, 240))
        if eq_alt:
            _px_rect(buf, w_px, h_px, 260, 100, 262, 158, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(7.5, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_par = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
    b_por = SD.SolidBrush(SD.Color.FromArgb(254, 243, 199) if eq_por else SD.Color.FromArgb(226, 232, 240))
    b_jan = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253) if eq_jan else SD.Color.FromArgb(226, 232, 240))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.3)
    p_off = SD.Pen(SD.Color.FromArgb(148, 163, 184), 1.0)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.9)
    try:
        # Parede, laje/forro e piso
        g.FillRectangle(b_par, 34.0, 66.0, 262.0, 146.0)
        g.DrawRectangle(p_est, 34.0, 66.0, 262.0, 146.0)
        g.FillRectangle(b_laje, 34.0, 46.0, 262.0, 20.0)
        g.DrawRectangle(p_est, 34.0, 46.0, 262.0, 20.0)
        g.FillRectangle(b_laje, 34.0, 212.0, 262.0, 20.0)
        g.DrawRectangle(p_est, 34.0, 212.0, 262.0, 20.0)

        # Porta
        g.FillRectangle(b_por, 80.0, 100.0, 46.0, 112.0)
        g.DrawRectangle(p_est if eq_por else p_off, 80.0, 100.0, 46.0, 112.0)
        g.DrawString(u"Porta", fnt_sm, b_txt, 88.0, 152.0)

        # Janela
        g.FillRectangle(b_jan, 188.0, 100.0, 56.0, 58.0)
        g.DrawRectangle(p_est if eq_jan else p_off, 188.0, 100.0, 56.0, 58.0)
        g.DrawLine(p_est if eq_jan else p_off, 216.0, 100.0, 216.0, 158.0)
        g.DrawString(u"Janela", fnt_sm, b_txt, 198.0, 124.0)

        def _tick(x, y):
            g.DrawLine(p_cota, float(x - 5.0), float(y), float(x + 5.0), float(y))
            g.DrawLine(p_cota, float(x - 3.5), float(y + 3.5), float(x + 3.5), float(y - 3.5))

        def _dim_v(x, y0, y1, lbl, align_left=False):
            g.DrawLine(p_cota, float(x), float(y0), float(x), float(y1))
            _tick(x, y0)
            _tick(x, y1)
            tx = float(x - 28.0) if align_left else float(x + 5.0)
            g.DrawString(lbl, fnt_sm, b_cota, tx, float((y0 + y1) * 0.5 - 6.0))

        # Cotas Porta
        if eq_por:
            xp = 64.0 if eq_lado != 1 else 140.0
            al = (eq_lado != 1)
            if eq_alt:
                _dim_v(xp, 100.0, 212.0, u"2,10", align_left=al)
            if eq_sup:
                _dim_v(xp, 66.0, 100.0, u"0,60", align_left=al)
            if eq_lar:
                g.DrawLine(p_cota, 80.0, 86.0, 126.0, 86.0)
                g.DrawLine(p_cota, 80.0, 82.0, 80.0, 90.0)
                g.DrawLine(p_cota, 126.0, 82.0, 126.0, 90.0)
                g.DrawString(u"0,80", fnt_sm, b_cota, 92.0, 72.0)

        # Cotas Janela
        if eq_jan:
            xj = 172.0 if eq_lado == 2 else 258.0
            al = (eq_lado == 2)
            if eq_pei:
                _dim_v(xj, 158.0, 212.0, u"1,00", align_left=al)
            if eq_alt:
                _dim_v(xj, 100.0, 158.0, u"1,10", align_left=al)
            if eq_sup:
                _dim_v(xj, 66.0, 100.0, u"0,60", align_left=al)
            if eq_lar:
                g.DrawLine(p_cota, 188.0, 86.0, 244.0, 86.0)
                g.DrawLine(p_cota, 188.0, 82.0, 188.0, 90.0)
                g.DrawLine(p_cota, 244.0, 82.0, 244.0, 90.0)
                g.DrawString(u"1,20", fnt_sm, b_cota, 204.0, 72.0)

        g.DrawString(u"Forro / Laje", fnt_sm, b_txt, 134.0, 50.0)
        g.DrawString(u"Piso / Nível", fnt_sm, b_txt, 134.0, 216.0)
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        b_laje.Dispose()
        b_par.Dispose()
        b_por.Dispose()
        b_jan.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_off.Dispose()
        p_cota.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_inclinacao_telhado_png(params, w_px=330, h_px=280):
    """Diagrama esquematico de inclinacao de telhado no corte."""
    p = params or {}
    it_est = max(0, min(2, int(p.get("it_est", 0) or 0)))
    it_fmt = max(0, min(3, int(p.get("it_fmt", 0) or 0)))
    it_dir = max(0, min(1, int(p.get("it_dir", 0) or 0)))
    it_off = parse_float_br(p.get("it_off", 3.5), 3.5)
    it_len = parse_float_br(p.get("it_len", 14.0), 14.0)

    fmts = [u"i = 30%", u"30%", u"i = 30% (16,7°)", u"16,7°"]
    ests = [u"Seta + texto", u"Triângulo + texto", u"Só texto"]
    dirs = [u"Caimento", u"Aclive"]
    txt_nota = fmts[it_fmt]
    resumo = u"{} · {} · {} · Dist. {} mm · Seta {} mm".format(
        ests[it_est], txt_nota, dirs[it_dir], _fmt_num(it_off, 1), _fmt_num(it_len, 1)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 44, 152, 286, 224, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 32, 146, 298, 156, (148, 163, 184))
        _px_rect(buf, w_px, h_px, 160, 82, 170, 146, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(8.0, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(7.0)
    b_telha = SD.SolidBrush(SD.Color.FromArgb(203, 213, 225))
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_par = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.4)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 2.1)
    try:
        # Paredes e laje
        g.FillRectangle(b_par, 54.0, 162.0, 222.0, 68.0)
        g.DrawRectangle(p_est, 54.0, 162.0, 222.0, 68.0)
        g.FillRectangle(b_laje, 46.0, 150.0, 238.0, 14.0)
        g.DrawRectangle(p_est, 46.0, 150.0, 238.0, 14.0)

        # Telhado 2 aguas (usando _sd_pointf_array)
        pts_roof = _sd_pointf_array([(30.0, 150.0), (165.0, 88.0), (300.0, 150.0), (288.0, 158.0), (165.0, 102.0), (42.0, 158.0)])
        g.FillPolygon(b_telha, pts_roof)
        g.DrawPolygon(p_est, pts_roof)

        # Indicacao na agua direita (e esquerda simplificada)
        off_px = max(6.0, min(26.0, it_off * 2.4))
        # Direcao da agua direita: de (190, 99.5) ate (265, 134)
        if it_est == 0:
            x0, y0 = 192.0, 99.0 - off_px
            x1, y1 = 262.0, 131.0 - off_px
            g.DrawLine(p_cota, float(x0), float(y0), float(x1), float(y1))
            if it_dir == 0:
                pts_ar = _sd_pointf_array([(x1, y1), (x1 - 10.0, y1 - 8.0), (x1 - 13.0, y1 + 1.0)])
            else:
                pts_ar = _sd_pointf_array([(x0, y0), (x0 + 13.0, y0 - 1.0), (x0 + 9.0, y0 + 8.0)])
            g.FillPolygon(b_cota, pts_ar)
            g.DrawString(txt_nota, fnt, b_cota, float(x0 + 4.0), float(y0 - 18.0))
        elif it_est == 1:
            pts_tri = _sd_pointf_array([(195.0, 102.0 - off_px * 0.6), (255.0, 102.0 - off_px * 0.6), (255.0, 129.0 - off_px * 0.6)])
            g.DrawPolygon(p_cota, pts_tri)
            g.DrawString(txt_nota, fnt, b_cota, 198.0, float(80.0 - off_px * 0.6))
        else:
            g.DrawString(txt_nota, fnt, b_cota, 194.0, float(92.0 - off_px))

        # Seta espelhada na agua esquerda se estilo 0
        if it_est == 0:
            lx0, ly0 = 138.0, 99.0 - off_px
            lx1, ly1 = 68.0, 131.0 - off_px
            g.DrawLine(p_cota, float(lx0), float(ly0), float(lx1), float(ly1))
            if it_dir == 0:
                pts_al = _sd_pointf_array([(lx1, ly1), (lx1 + 13.0, ly1 + 1.0), (lx1 + 10.0, ly1 - 8.0)])
            else:
                pts_al = _sd_pointf_array([(lx0, ly0), (lx0 - 9.0, ly0 + 8.0), (lx0 - 13.0, ly0 - 1.0)])
            g.FillPolygon(b_cota, pts_al)
            g.DrawString(txt_nota, fnt, b_cota, float(lx1 - 2.0), float(ly0 - 18.0))

        g.DrawString(u"Estilo: {} · Sentido: {}".format(ests[it_est], dirs[it_dir]), fnt_sm, b_txt, 22.0, float(h_px - 26.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        b_telha.Dispose()
        b_laje.Dispose()
        b_par.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_cota.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_corte_auto_png(params, w_px=330, h_px=280):
    """Diagrama de corte arquitetonico completo para Cotar Corte Auto e Cotar Selecao."""
    p = params or {}
    modo = unicode(p.get("modo") or u"auto")
    ca_vert = bool(p.get("ca_vert", True))
    ca_pd = bool(p.get("ca_pd", True))
    ca_esq = bool(p.get("ca_esq", True))
    ca_lado = max(0, min(2, int(p.get("ca_lado", 0) or 0)))

    sc_tot = bool(p.get("sc_tot", True))
    sc_mp = bool(p.get("sc_mesclar_piso", True))
    sc_esq = bool(p.get("sc_esq", False))
    sc_lado = max(0, min(2, int(p.get("sc_lado_v", 0) or 0)))

    lados = [u"Automático", u"Direita", u"Esquerda"]
    if modo == u"selecao":
        itens = [u"Cadeia vertical"]
        if sc_tot:
            itens.append(u"Altura total")
        if sc_mp:
            itens.append(u"Piso+laje mesclados")
        if sc_esq:
            itens.append(u"+Esquadrias")
        resumo = u"{} · Lado: {}".format(u" · ".join(itens), lados[sc_lado])
    else:
        itens = []
        if ca_vert:
            itens.append(u"Externas+Total")
        if ca_pd:
            itens.append(u"Pé-direito")
        if ca_esq:
            itens.append(u"Esquadrias")
        resumo = u"{} · Lado: {}".format(u" + ".join(itens) if itens else u"Nenhuma cota", lados[ca_lado])

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 60, 96, 270, 214, (226, 232, 240))
        _px_rect(buf, w_px, h_px, 50, 214, 280, 230, (148, 163, 184))
        if modo == u"selecao" or ca_vert:
            _px_rect(buf, w_px, h_px, 294, 56, 296, 230, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(7.5, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(6.8)
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_telha = SD.SolidBrush(SD.Color.FromArgb(203, 213, 225))
    b_par = SD.SolidBrush(SD.Color.FromArgb(226, 232, 240))
    b_sel = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253))
    b_jan = SD.SolidBrush(SD.Color.FromArgb(219, 234, 254))
    b_por = SD.SolidBrush(SD.Color.FromArgb(254, 243, 199))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.2)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.8)
    p_tot = SD.Pen(SD.Color.FromArgb(14, 165, 233), 1.6)
    try:
        eh_sel = (modo == u"selecao")
        # Telhado 2 aguas
        pts_roof = _sd_pointf_array([(48.0, 108.0), (165.0, 56.0), (282.0, 108.0), (272.0, 114.0), (165.0, 68.0), (58.0, 114.0)])
        g.FillPolygon(b_sel if eh_sel else b_telha, pts_roof)
        g.DrawPolygon(p_est, pts_roof)

        # Laje superior e piso
        g.FillRectangle(b_sel if eh_sel else b_laje, 58.0, 108.0, 214.0, 12.0)
        g.DrawRectangle(p_est, 58.0, 108.0, 214.0, 12.0)
        g.FillRectangle(b_sel if eh_sel else b_laje, 58.0, 210.0, 214.0, 18.0)
        g.DrawRectangle(p_est, 58.0, 210.0, 214.0, 18.0)
        if not (eh_sel and sc_mp):
            g.DrawLine(p_est, 58.0, 216.0, 272.0, 216.0)

        # Paredes
        for wx, ww in ((58.0, 12.0), (158.0, 10.0), (260.0, 12.0)):
            g.FillRectangle(b_par, float(wx), 120.0, float(ww), 90.0)
            g.DrawRectangle(p_est, float(wx), 120.0, float(ww), 90.0)

        # Forro
        g.FillRectangle(b_sel if eh_sel else b_par, 70.0, 134.0, 88.0, 6.0)
        g.DrawRectangle(p_est, 70.0, 134.0, 88.0, 6.0)
        g.FillRectangle(b_sel if eh_sel else b_par, 168.0, 134.0, 92.0, 6.0)
        g.DrawRectangle(p_est, 168.0, 134.0, 92.0, 6.0)

        # Porta e janela
        g.FillRectangle(b_sel if (eh_sel and sc_esq) else b_por, 90.0, 152.0, 26.0, 58.0)
        g.DrawRectangle(p_est, 90.0, 152.0, 26.0, 58.0)
        g.FillRectangle(b_sel if (eh_sel and sc_esq) else b_jan, 200.0, 150.0, 38.0, 34.0)
        g.DrawRectangle(p_est, 200.0, 150.0, 38.0, 34.0)

        def _tick(pen, x, y):
            g.DrawLine(pen, float(x - 4.0), float(y), float(x + 4.0), float(y))
            g.DrawLine(pen, float(x - 3.0), float(y + 3.0), float(x + 3.0), float(y - 3.0))

        # Cadeia vertical externa
        lado_atual = sc_lado if eh_sel else ca_lado
        mostrar_ext = True if eh_sel else ca_vert
        if mostrar_ext:
            x_ext = 34.0 if lado_atual == 2 else 292.0
            x_tot = 18.0 if lado_atual == 2 else 308.0
            pts_y = [56.0, 108.0, 134.0, 210.0, 228.0]
            if eh_sel and sc_esq:
                pts_y.extend([150.0, 184.0])
                pts_y = sorted(set(pts_y))
            g.DrawLine(p_cota, float(x_ext), float(pts_y[0]), float(x_ext), float(pts_y[-1]))
            for py in pts_y:
                _tick(p_cota, x_ext, py)
            if (not eh_sel) or sc_tot:
                g.DrawLine(p_tot, float(x_tot), 56.0, float(x_tot), 228.0)
                _tick(p_tot, x_tot, 56.0)
                _tick(p_tot, x_tot, 228.0)

        # Cotas internas no modo auto
        if not eh_sel and ca_pd:
            g.DrawLine(p_cota, 138.0, 140.0, 138.0, 210.0)
            _tick(p_cota, 138.0, 140.0)
            _tick(p_cota, 138.0, 210.0)
            g.DrawString(u"PD", fnt_sm, b_cota, 122.0, 170.0)
        if not eh_sel and ca_esq:
            g.DrawLine(p_cota, 246.0, 150.0, 246.0, 184.0)
            _tick(p_cota, 246.0, 150.0)
            _tick(p_cota, 246.0, 184.0)
            g.DrawLine(p_cota, 246.0, 184.0, 246.0, 210.0)
            _tick(p_cota, 246.0, 210.0)

        titulo_rodape = u"Seleção destacada em azul" if eh_sel else u"Cotas automáticas do corte"
        g.DrawString(titulo_rodape, fnt_sm, b_txt, 22.0, float(h_px - 24.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        b_laje.Dispose()
        b_telha.Dispose()
        b_par.Dispose()
        b_sel.Dispose()
        b_jan.Dispose()
        b_por.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_cota.Dispose()
        p_tot.Dispose()
        g.Dispose()
        bmp.Dispose()


# ==============================================================================
# RENDERIZADORES 2D ESQUEMATICOS — AUTOMACOES DE PRODUTIVIDADE v1.1.0
# ==============================================================================

def renderizar_forro_ambiente_png(params, w_px=330, h_px=280):
    """Corte esquematico de Forro por Ambiente + View Range da Planta de Forro (RCP)."""
    p = params or {}
    altura_m = max(1.8, min(6.0, parse_float_br(p.get("altura_m", 2.60), 2.60)))
    tabica_cm = max(0.0, min(50.0, parse_float_br(p.get("tabica_cm", 0.0), 0.0)))
    gerar_rcp = bool(p.get("gerar_rcp", True))
    abrir_rcp = bool(p.get("abrir_rcp", False))
    prefixo_rcp = unicode(p.get("prefixo_rcp") or u"Forro - ").strip() or u"Forro - "

    rcp_txt = u"Sim (abrir)" if (gerar_rcp and abrir_rcp) else (u"Sim" if gerar_rcp else u"Não")
    resumo = u"Pé-direito: {} m · Tabica: {} cm · RCP: {}".format(
        _fmt_num(altura_m, 2), _fmt_num(tabica_cm, 1), rcp_txt
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 42, 40, 288, 56, (148, 163, 184))
        _px_rect(buf, w_px, h_px, 42, 56, 58, 224, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 272, 56, 288, 224, (203, 213, 225))
        _px_rect(buf, w_px, h_px, 42, 224, 288, 240, (148, 163, 184))
        gap = max(0, min(18, int(tabica_cm * 0.45)))
        _px_rect(buf, w_px, h_px, 58 + gap, 92, 272 - gap, 100, (186, 230, 253))
        if gerar_rcp:
            _px_rect(buf, w_px, h_px, 58, 134, 272, 136, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt = criar_fonte_sd(7.8, SD.FontStyle.Bold)
    fnt_sm = criar_fonte_sd(6.9)
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_par = SD.SolidBrush(SD.Color.FromArgb(203, 213, 225))
    b_forro = SD.SolidBrush(SD.Color.FromArgb(226, 232, 240))
    b_rcp = SD.SolidBrush(SD.Color.FromArgb(35, 2, 132, 199))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.3)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.8)
    p_dash = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.6)
    p_dash.DashStyle = SD2D.DashStyle.Dash
    try:
        # Estrutura do corte
        g.FillRectangle(b_laje, 42.0, 38.0, 246.0, 18.0)
        g.DrawRectangle(p_est, 42.0, 38.0, 246.0, 18.0)
        g.FillRectangle(b_par, 42.0, 56.0, 16.0, 166.0)
        g.DrawRectangle(p_est, 42.0, 56.0, 16.0, 166.0)
        g.FillRectangle(b_par, 272.0, 56.0, 16.0, 166.0)
        g.DrawRectangle(p_est, 272.0, 56.0, 16.0, 166.0)
        g.FillRectangle(b_laje, 42.0, 222.0, 246.0, 18.0)
        g.DrawRectangle(p_est, 42.0, 222.0, 246.0, 18.0)

        # Altura proporcional do forro
        frac = max(0.50, min(0.86, altura_m / 3.20))
        y_forro = 222.0 - frac * 150.0
        gap_px = max(0.0, min(20.0, tabica_cm * 0.65))

        # Faixa de View Range RCP
        if gerar_rcp:
            y_cut = min(192.0, max(y_forro + 26.0, y_forro + 40.0))
            y_top = max(58.0, y_forro - 18.0)
            g.FillRectangle(b_rcp, 58.0, float(y_top), 214.0, float(y_cut - y_top))
            g.DrawLine(p_dash, 34.0, float(y_cut), 296.0, float(y_cut))
            g.DrawLine(p_dash, 34.0, float(y_top), 296.0, float(y_top))
            # Setas apontando para cima (planta refletida)
            for ax in (100.0, 230.0):
                g.DrawLine(p_cota, float(ax), float(y_cut), float(ax), float(y_cut - 16.0))
                pts_up = _sd_pointf_array([
                    (ax, y_cut - 20.0),
                    (ax - 5.0, y_cut - 12.0),
                    (ax + 5.0, y_cut - 12.0),
                ])
                g.FillPolygon(b_cota, pts_up)
            g.DrawString(u"Corte RCP (olhando p/ cima)", fnt_sm, b_cota, 108.0, float(y_cut + 3.0))
            g.DrawString(u"Topo VR", fnt_sm, b_cota, 232.0, float(y_top - 13.0))

        # Placa de forro
        g.FillRectangle(b_forro, float(58.0 + gap_px), float(y_forro), float(214.0 - 2.0 * gap_px), 8.0)
        g.DrawRectangle(p_est, float(58.0 + gap_px), float(y_forro), float(214.0 - 2.0 * gap_px), 8.0)

        # Cota de pe-direito
        xc = 165.0
        g.DrawLine(p_cota, float(xc), float(y_forro + 8.0), float(xc), 222.0)
        g.DrawLine(p_cota, float(xc - 5.0), float(y_forro + 8.0), float(xc + 5.0), float(y_forro + 8.0))
        g.DrawLine(p_cota, float(xc - 5.0), 222.0, float(xc + 5.0), 222.0)
        g.DrawString(u"{} m".format(_fmt_num(altura_m, 2)), fnt, b_cota, float(xc + 7.0), float((y_forro + 222.0) * 0.5 - 6.0))

        if tabica_cm > 0.0:
            g.DrawString(u"Tabica {} cm".format(_fmt_num(tabica_cm, 1)), fnt_sm, b_txt, 62.0, float(y_forro - 14.0))
        if gerar_rcp:
            g.DrawString(u"Vista: {}[Nível]".format(prefixo_rcp), fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        else:
            g.DrawString(u"Forro criado sem gerar vista RCP", fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt.Dispose()
        fnt_sm.Dispose()
        b_laje.Dispose()
        b_par.Dispose()
        b_forro.Dispose()
        b_rcp.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_cota.Dispose()
        p_dash.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_luminarias_ambiente_png(params, w_px=330, h_px=280):
    """Planta esquematica da grade de Luminarias por Ambiente."""
    p = params or {}
    modo_grade = int(p.get("modo_grade", 0) or 0)
    nx = max(1, min(8, int(parse_float_br(p.get("nx", 2), 2))))
    ny = max(1, min(8, int(parse_float_br(p.get("ny", 2), 2))))
    espac_x = max(0.4, parse_float_br(p.get("espac_x_m", 1.8), 1.8))
    espac_y = max(0.4, parse_float_br(p.get("espac_y_m", 1.8), 1.8))
    margem_cm = max(0.0, min(150.0, parse_float_br(p.get("margem_cm", 30.0), 30.0)))
    rot_graus = parse_float_br(p.get("rot_graus", 0.0), 0.0)
    usar_forro = bool(p.get("usar_forro", True))
    cotar_auto = bool(p.get("cotar_auto", False))
    tag_auto = bool(p.get("tag_auto", False))

    if modo_grade == 1:
        nx = max(1, min(6, int(round(4.8 / espac_x))))
        ny = max(1, min(6, int(round(3.6 / espac_y))))

    total = nx * ny
    hosp = u"Forro" if usar_forro else u"Nível/Face"
    resumo = u"Grade {}×{} ({} lum.) · Margem: {} cm · Hospedagem: {}".format(
        nx, ny, total, _fmt_num(margem_cm, 0), hosp
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 46, 48, 284, 224, (241, 245, 249))
        for i in range(nx):
            for j in range(ny):
                lx = int(66 + (i + 0.5) * (198.0 / nx))
                ly = int(68 + (j + 0.5) * (136.0 / ny))
                _px_rect(buf, w_px, h_px, lx - 6, ly - 6, lx + 6, ly + 6, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt_sm = criar_fonte_sd(6.8, SD.FontStyle.Bold)
    fnt_xs = criar_fonte_sd(6.5)
    b_bg = SD.SolidBrush(SD.Color.FromArgb(248, 250, 252))
    b_halo = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253))
    b_lum = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    b_tag = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    p_wall = SD.Pen(SD.Color.FromArgb(15, 23, 42), 3.0)
    p_marg = SD.Pen(SD.Color.FromArgb(148, 163, 184), 1.0)
    p_marg.DashStyle = SD2D.DashStyle.Dash
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.4)
    p_tag = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.0)
    try:
        rx, ry, rw, rh = 48.0, 50.0, 234.0, 174.0
        g.FillRectangle(b_bg, rx, ry, rw, rh)
        g.DrawRectangle(p_wall, rx, ry, rw, rh)

        mg_px = max(4.0, min(32.0, margem_cm * 0.28))
        ix, iy, iw, ih = rx + mg_px, ry + mg_px, rw - 2.0 * mg_px, rh - 2.0 * mg_px
        g.DrawRectangle(p_marg, float(ix), float(iy), float(iw), float(ih))

        rad = math.radians(rot_graus)
        ca, sa = math.cos(rad), math.sin(rad)
        cx, cy = ix + iw * 0.5, iy + ih * 0.5

        xs_main = []
        ys_main = []
        idx_lum = 1
        for j in range(ny):
            v = -ih * 0.5 + (j + 0.5) * (ih / float(ny))
            for i in range(nx):
                u = -iw * 0.5 + (i + 0.5) * (iw / float(nx))
                px = cx + u * ca - v * sa
                py = cy + u * sa + v * ca
                if rx + 8.0 <= px <= rx + rw - 8.0 and ry + 8.0 <= py <= ry + rh - 8.0:
                    g.FillEllipse(b_halo, float(px - 11.0), float(py - 11.0), 22.0, 22.0)
                    g.FillEllipse(b_lum, float(px - 5.5), float(py - 5.5), 11.0, 11.0)
                    if j == 0:
                        xs_main.append(px)
                    if i == 0:
                        ys_main.append(py)
                    if tag_auto and total <= 16:
                        g.FillRectangle(b_tag, float(px + 6.0), float(py - 12.0), 18.0, 11.0)
                        g.DrawRectangle(p_tag, float(px + 6.0), float(py - 12.0), 18.0, 11.0)
                        g.DrawString(u"L{}".format(idx_lum), fnt_xs, b_txt, float(px + 7.5), float(py - 12.5))
                idx_lum += 1

        if cotar_auto:
            if xs_main:
                yc = ry - 14.0
                pts_x = [rx] + sorted(xs_main) + [rx + rw]
                g.DrawLine(p_cota, float(pts_x[0]), float(yc), float(pts_x[-1]), float(yc))
                for xp in pts_x:
                    g.DrawLine(p_cota, float(xp), float(yc - 4.0), float(xp), float(yc + 4.0))
            if ys_main:
                xc = rx - 14.0
                pts_y = [ry] + sorted(ys_main) + [ry + rh]
                g.DrawLine(p_cota, float(xc), float(pts_y[0]), float(xc), float(pts_y[-1]))
                for yp in pts_y:
                    g.DrawLine(p_cota, float(xc - 4.0), float(yp), float(xc + 4.0), float(yp))

        g.DrawString(u"Planta esquemática (sala ref. 4,8 × 3,6 m · rot. {}°)".format(_fmt_num(rot_graus, 0)), fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt_sm.Dispose()
        fnt_xs.Dispose()
        b_bg.Dispose()
        b_halo.Dispose()
        b_lum.Dispose()
        b_tag.Dispose()
        b_txt.Dispose()
        p_wall.Dispose()
        p_marg.Dispose()
        p_cota.Dispose()
        p_tag.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_cotar_luminarias_png(params, w_px=330, h_px=280):
    """Planta esquematica de Cotar Luminarias nos eixos X e Y."""
    p = params or {}
    eixo_x = bool(p.get("eixo_x", True))
    eixo_y = bool(p.get("eixo_y", True))
    todas = bool(p.get("todas_fileiras", False))
    offset_cm = max(5.0, min(150.0, parse_float_br(p.get("offset_cm", 35.0), 35.0)))
    inserir_tags = bool(p.get("inserir_tags", False))

    eixos = []
    if eixo_x:
        eixos.append(u"X")
    if eixo_y:
        eixos.append(u"Y")
    resumo = u"Eixos: {} · {} · Offset: {} cm{}".format(
        u" + ".join(eixos) if eixos else u"Nenhum",
        u"Todas fileiras" if todas else u"Fileira principal",
        _fmt_num(offset_cm, 0),
        u" · +Tags" if inserir_tags else u"",
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 46, 48, 284, 224, (241, 245, 249))
        if eixo_x:
            _px_rect(buf, w_px, h_px, 46, 102, 284, 104, (2, 132, 199))
        if eixo_y:
            _px_rect(buf, w_px, h_px, 106, 48, 108, 224, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt_sm = criar_fonte_sd(7.0, SD.FontStyle.Bold)
    fnt_xs = criar_fonte_sd(6.5)
    b_bg = SD.SolidBrush(SD.Color.FromArgb(248, 250, 252))
    b_halo = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253))
    b_lum = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    b_tag = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    p_wall = SD.Pen(SD.Color.FromArgb(15, 23, 42), 3.0)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.8)
    p_tag = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.0)
    try:
        rx, ry, rw, rh = 48.0, 48.0, 234.0, 178.0
        g.FillRectangle(b_bg, rx, ry, rw, rh)
        g.DrawRectangle(p_wall, rx, ry, rw, rh)

        xs = [rx + rw * 0.20, rx + rw * 0.50, rx + rw * 0.80]
        ys = [ry + rh * 0.30, ry + rh * 0.72]
        off_px = max(10.0, min(32.0, offset_cm * 0.45))

        def _tick_v(x, y):
            g.DrawLine(p_cota, float(x), float(y - 5.0), float(x), float(y + 5.0))
            g.DrawLine(p_cota, float(x - 3.0), float(y + 3.0), float(x + 3.0), float(y - 3.0))

        def _tick_h(x, y):
            g.DrawLine(p_cota, float(x - 5.0), float(y), float(x + 5.0), float(y))
            g.DrawLine(p_cota, float(x - 3.0), float(y + 3.0), float(x + 3.0), float(y - 3.0))

        if eixo_x:
            rows_y = ys if todas else [ys[0]]
            for y_row in rows_y:
                yc = y_row + off_px if y_row == ys[0] else y_row - off_px
                pts_x = [rx] + xs + [rx + rw]
                g.DrawLine(p_cota, float(pts_x[0]), float(yc), float(pts_x[-1]), float(yc))
                for xp in pts_x:
                    _tick_v(xp, yc)

        if eixo_y:
            cols_x = xs if todas else [xs[0]]
            for x_col in cols_x:
                xc = x_col - off_px * 0.75 if x_col == xs[0] else x_col + off_px * 0.75
                pts_y = [ry] + ys + [ry + rh]
                g.DrawLine(p_cota, float(xc), float(pts_y[0]), float(xc), float(pts_y[-1]))
                for yp in pts_y:
                    _tick_h(xc, yp)

        idx = 1
        for yp in ys:
            for xp in xs:
                g.FillEllipse(b_halo, float(xp - 10.0), float(yp - 10.0), 20.0, 20.0)
                g.FillEllipse(b_lum, float(xp - 5.0), float(yp - 5.0), 10.0, 10.0)
                if inserir_tags:
                    g.FillRectangle(b_tag, float(xp + 6.0), float(yp - 12.0), 18.0, 11.0)
                    g.DrawRectangle(p_tag, float(xp + 6.0), float(yp - 12.0), 18.0, 11.0)
                    g.DrawString(u"L{}".format(idx), fnt_xs, b_txt, float(xp + 7.5), float(yp - 12.5))
                idx += 1

        g.DrawString(u"Cotas referenciadas às faces internas das paredes", fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt_sm.Dispose()
        fnt_xs.Dispose()
        b_bg.Dispose()
        b_halo.Dispose()
        b_lum.Dispose()
        b_tag.Dispose()
        b_txt.Dispose()
        p_wall.Dispose()
        p_cota.Dispose()
        p_tag.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_afastador_bolhas_png(params, w_px=330, h_px=280):
    """Diagrama esquematico do Afastador de Bolhas de Nivel em Cortes/Elevacoes."""
    p = params or {}
    lado_bolha = max(0, min(3, int(p.get("lado_bolha", 0) or 0)))
    dist_min_mm = max(2.0, parse_float_br(p.get("dist_min_mm", 7.5), 7.5))
    recuo_mm = max(3.0, parse_float_br(p.get("recuo_mm", 10.0), 10.0))
    modo_reset = bool(p.get("modo_reset", False))

    lados = [u"Automático", u"Direita", u"Esquerda", u"Ambos"]
    acao_txt = u"Restaurar alinhamento" if modo_reset else u"Afastar ({})".format(lados[lado_bolha])
    resumo = u"{} · Dist. mín.: {} mm · Cotovelo: {} mm".format(
        acao_txt, _fmt_num(dist_min_mm, 1), _fmt_num(recuo_mm, 1)
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 95, 70, 235, 220, (226, 232, 240))
        for ly in (82, 146, 154, 210):
            _px_rect(buf, w_px, h_px, 46, ly, 284, ly + 1, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt_sm = criar_fonte_sd(6.8, SD.FontStyle.Bold)
    b_ed = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
    b_bub = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.3)
    p_lvl = SD.Pen(SD.Color.FromArgb(100, 116, 139), 1.1)
    p_lvl.DashStyle = SD2D.DashStyle.DashDot
    p_elb = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.8)
    try:
        # Edificacao central
        g.FillRectangle(b_ed, 98.0, 68.0, 134.0, 148.0)
        g.DrawRectangle(p_est, 98.0, 68.0, 134.0, 148.0)

        # Niveis: topo, 2 muito proximos no meio, terreo
        niveis_y = [
            (74.0, 74.0, u"+6,00"),
            (138.0, 121.0 if not modo_reset else 138.0, u"+3,10"),
            (146.0, 159.0 if not modo_reset else 146.0, u"+2,95"),
            (214.0, 214.0, u"±0,00"),
        ]
        tem_dir = lado_bolha in (0, 1, 3)
        tem_esq = lado_bolha in (2, 3)
        elbow_off = max(14.0, min(28.0, recuo_mm * 1.4))

        for y_orig, y_bub, rot in niveis_y:
            g.DrawLine(p_lvl, 66.0, float(y_orig), 264.0, float(y_orig))
            precisa = (not modo_reset) and (abs(y_bub - y_orig) > 1.0)
            if tem_dir:
                bx = 294.0
                if precisa:
                    g.DrawLine(p_elb, 250.0, float(y_orig), float(250.0 + elbow_off * 0.6), float(y_bub))
                    g.DrawLine(p_elb, float(250.0 + elbow_off * 0.6), float(y_bub), float(bx - 10.0), float(y_bub))
                else:
                    g.DrawLine(p_lvl, 250.0, float(y_orig), float(bx - 10.0), float(y_orig))
                yy = y_bub if precisa else y_orig
                g.FillEllipse(b_bub, float(bx - 10.0), float(yy - 10.0), 20.0, 20.0)
                g.DrawEllipse(p_elb if precisa else p_est, float(bx - 10.0), float(yy - 10.0), 20.0, 20.0)
                g.DrawString(rot, fnt_sm, b_cota if precisa else b_txt, float(bx - 14.0), float(yy - 22.0))
            if tem_esq:
                bx = 36.0
                if precisa:
                    g.DrawLine(p_elb, 80.0, float(y_orig), float(80.0 - elbow_off * 0.6), float(y_bub))
                    g.DrawLine(p_elb, float(80.0 - elbow_off * 0.6), float(y_bub), float(bx + 10.0), float(y_bub))
                else:
                    g.DrawLine(p_lvl, 80.0, float(y_orig), float(bx + 10.0), float(y_orig))
                yy = y_bub if precisa else y_orig
                g.FillEllipse(b_bub, float(bx - 10.0), float(yy - 10.0), 20.0, 20.0)
                g.DrawEllipse(p_elb if precisa else p_est, float(bx - 10.0), float(yy - 10.0), 20.0, 20.0)

        msg = u"Bolhas restauradas na cota real" if modo_reset else u"Cotovelos aplicados automaticamente em níveis próximos"
        g.DrawString(msg, fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt_sm.Dispose()
        b_ed.Dispose()
        b_bub.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_lvl.Dispose()
        p_elb.Dispose()
        g.Dispose()
        bmp.Dispose()


def renderizar_corte_pronto_png(params, w_px=330, h_px=280):
    """Diagrama do pipeline integrado Modo Corte Pronto."""
    p = params or {}
    usar_tpl = bool(p.get("usar_template", False))
    cotas_ext = bool(p.get("cotas_ext", True))
    pe_direito = bool(p.get("pe_direito", True))
    esquadrias = bool(p.get("esquadrias", True))
    spot_nivel = bool(p.get("spot_nivel", True))
    tag_amb = bool(p.get("tag_amb", True))
    tag_esq = bool(p.get("tag_esq", True))
    bolhas = bool(p.get("bolhas", True))

    etapas = []
    if usar_tpl:
        etapas.append(u"Template")
    if cotas_ext:
        etapas.append(u"Cotas ext.")
    if pe_direito:
        etapas.append(u"Pé-direito")
    if esquadrias:
        etapas.append(u"Esquadrias")
    if spot_nivel:
        etapas.append(u"Níveis")
    if tag_amb or tag_esq:
        etapas.append(u"Tags")
    if bolhas:
        etapas.append(u"Bolhas")
    resumo = u"{} etapa(s) ativa(s): {}".format(
        len(etapas), u" · ".join(etapas) if etapas else u"Nenhuma"
    )

    if not HAS_SYSTEM_DRAWING:
        buf = _fallback_buf(w_px, h_px)
        _px_rect(buf, w_px, h_px, 60, 96, 260, 214, (226, 232, 240))
        if cotas_ext:
            _px_rect(buf, w_px, h_px, 34, 56, 36, 224, (2, 132, 199))
        if bolhas:
            _px_rect(buf, w_px, h_px, 286, 120, 304, 138, (2, 132, 199))
        return (_codificar_png_rgb(w_px, h_px, buf), resumo)

    bmp, g = _iniciar_canvas_sd(w_px, h_px)
    fnt_sm = criar_fonte_sd(6.8, SD.FontStyle.Bold)
    fnt_xs = criar_fonte_sd(6.3)
    b_laje = SD.SolidBrush(SD.Color.FromArgb(148, 163, 184))
    b_telha = SD.SolidBrush(SD.Color.FromArgb(203, 213, 225))
    b_par = SD.SolidBrush(SD.Color.FromArgb(241, 245, 249))
    b_jan = SD.SolidBrush(SD.Color.FromArgb(186, 230, 253))
    b_tag = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    b_w = SD.SolidBrush(SD.Color.FromArgb(255, 255, 255))
    b_txt = SD.SolidBrush(SD.Color.FromArgb(15, 23, 42))
    b_cota = SD.SolidBrush(SD.Color.FromArgb(2, 132, 199))
    p_est = SD.Pen(SD.Color.FromArgb(15, 23, 42), 1.2)
    p_cota = SD.Pen(SD.Color.FromArgb(2, 132, 199), 1.8)
    try:
        # Corte base
        pts_roof = _sd_pointf_array([(50.0, 102.0), (160.0, 52.0), (270.0, 102.0), (260.0, 108.0), (160.0, 64.0), (60.0, 108.0)])
        g.FillPolygon(b_telha, pts_roof)
        g.DrawPolygon(p_est, pts_roof)
        g.FillRectangle(b_par, 60.0, 114.0, 200.0, 96.0)
        g.DrawRectangle(p_est, 60.0, 114.0, 200.0, 96.0)
        g.FillRectangle(b_laje, 60.0, 102.0, 200.0, 12.0)
        g.DrawRectangle(p_est, 60.0, 102.0, 200.0, 12.0)
        g.FillRectangle(b_laje, 60.0, 210.0, 200.0, 16.0)
        g.DrawRectangle(p_est, 60.0, 210.0, 200.0, 16.0)
        # Forro
        g.FillRectangle(b_telha, 68.0, 130.0, 184.0, 5.0)
        g.DrawRectangle(p_est, 68.0, 130.0, 184.0, 5.0)
        # Janela
        g.FillRectangle(b_jan, 186.0, 148.0, 42.0, 34.0)
        g.DrawRectangle(p_est, 186.0, 148.0, 42.0, 34.0)

        if cotas_ext:
            g.DrawLine(p_cota, 36.0, 52.0, 36.0, 226.0)
            for py in (52.0, 102.0, 130.0, 210.0, 226.0):
                g.DrawLine(p_cota, 31.0, float(py), 41.0, float(py))
        if pe_direito:
            g.DrawLine(p_cota, 96.0, 135.0, 96.0, 210.0)
            g.DrawLine(p_cota, 91.0, 135.0, 101.0, 135.0)
            g.DrawLine(p_cota, 91.0, 210.0, 101.0, 210.0)
            g.DrawString(u"PD", fnt_xs, b_cota, 80.0, 168.0)
        if esquadrias:
            g.DrawLine(p_cota, 236.0, 148.0, 236.0, 210.0)
            for py in (148.0, 182.0, 210.0):
                g.DrawLine(p_cota, 232.0, float(py), 240.0, float(py))
        if spot_nivel:
            pts_sp = _sd_pointf_array([(160.0, 210.0), (154.0, 202.0), (166.0, 202.0)])
            g.FillPolygon(b_cota, pts_sp)
            g.DrawString(u"±0,00", fnt_xs, b_cota, 149.0, 190.0)
        if tag_amb:
            g.FillRectangle(b_tag, 138.0, 170.0, 44.0, 16.0)
            g.DrawString(u"SALA", fnt_xs, b_w, 148.0, 173.0)
        if tag_esq:
            g.FillRectangle(b_tag, 194.0, 132.0, 26.0, 13.0)
            g.DrawString(u"J1", fnt_xs, b_w, 202.0, 133.5)
        if bolhas:
            for y0, yb in ((102.0, 96.0), (114.0, 122.0), (210.0, 210.0)):
                g.DrawLine(p_cota, 260.0, float(y0), 282.0, float(yb))
                g.FillEllipse(b_w, 282.0, float(yb - 9.0), 18.0, 18.0)
                g.DrawEllipse(p_cota, 282.0, float(yb - 9.0), 18.0, 18.0)
        if usar_tpl:
            g.FillRectangle(b_tag, 22.0, 18.0, 82.0, 16.0)
            g.DrawString(u"VIEW TEMPLATE", fnt_xs, b_w, 28.0, 21.0)

        g.DrawString(u"Pipeline integrado: 1 clique no corte", fnt_sm, b_txt, 22.0, float(h_px - 22.0))
        return (_sd_bitmap_para_png_bytes(bmp), resumo)
    finally:
        fnt_sm.Dispose()
        fnt_xs.Dispose()
        b_laje.Dispose()
        b_telha.Dispose()
        b_par.Dispose()
        b_jan.Dispose()
        b_tag.Dispose()
        b_w.Dispose()
        b_txt.Dispose()
        b_cota.Dispose()
        p_est.Dispose()
        p_cota.Dispose()
        g.Dispose()
        bmp.Dispose()

# -*- coding: utf-8 -*-
u"""Guia sobre um Grid WPF. Cada passo informa alvo inicial, final, título e texto."""

try:
    unicode
except NameError:
    unicode = str



def posicao_cartao(area, alvo, tamanho):
    u"""Prefere a lateral livre e mantém a explicação dentro da janela."""
    largura, altura = area
    x, y, direita, base = alvo
    w, h = tamanho
    margem = 14
    if direita + w + 2 * margem <= largura:
        px, py = direita + margem, (y + base - h) / 2.0
    elif x >= w + 2 * margem:
        px, py = x - margem - w, (y + base - h) / 2.0
    else:
        px = (x + direita - w) / 2.0
        py = base + margem if altura - base > y else y - margem - h
    return (max(margem, min(px, largura - w - margem)),
            max(margem, min(py, altura - h - margem)))


XAML_GUIA = u"""<Canvas xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Background="Transparent"
 KeyboardNavigation.TabNavigation="Cycle" KeyboardNavigation.ControlTabNavigation="Cycle">
    <Path x:Name="sombra" Fill="#990F172A" IsHitTestVisible="False"/>
    <Border x:Name="realce" BorderBrush="#0284C7" BorderThickness="2" CornerRadius="7"
            IsHitTestVisible="False"/>
    <Border x:Name="cartao" Width="338" CornerRadius="8" Background="White"
            BorderBrush="#E2E8F0" BorderThickness="1" Padding="18,14,18,17">
        <Border.Effect>
            <DropShadowEffect BlurRadius="20" ShadowDepth="4" Color="#0F172A" Opacity="0.28"/>
        </Border.Effect>
        <StackPanel>
            <DockPanel>
                <Button x:Name="fechar" DockPanel.Dock="Right" Content="×" ToolTip="Fechar guia (Esc)"
                        AutomationProperties.Name="Fechar guia" FontSize="17" Width="26" Height="26"
                        Padding="0" Foreground="#475569" Background="White" BorderThickness="0" Cursor="Hand"/>
                <TextBlock x:Name="numero" Foreground="#0369A1" FontWeight="Bold" FontSize="11"
                           VerticalAlignment="Center"/>
            </DockPanel>
            <TextBlock x:Name="titulo" TextWrapping="Wrap" FontSize="16" FontWeight="Bold"
                       Foreground="#0F172A" Margin="0,6,0,7"/>
            <TextBlock x:Name="texto" TextWrapping="Wrap" FontSize="12.5" LineHeight="20"
                       Foreground="#475569" Margin="0,0,0,18"/>
            <DockPanel LastChildFill="False">
                <Button x:Name="pular" Content="Pular" Background="White" Foreground="#0369A1"
                        BorderThickness="0" Padding="2,6" Cursor="Hand" FontWeight="SemiBold"/>
                <Button x:Name="proximo" DockPanel.Dock="Right" Style="{DynamicResource PrimaryCta}"
                        Padding="14,7" Foreground="White"/>
                <Button x:Name="anterior" DockPanel.Dock="Right" Style="{DynamicResource SecondaryCta}"
                        Padding="12,7" Margin="0,0,8,0" Content="Anterior"/>
            </DockPanel>
        </StackPanel>
    </Border>
</Canvas>"""


def _rolagem(controle):
    from System.Windows.Controls import ScrollViewer
    from System.Windows.Media import VisualTreeHelper
    pai = VisualTreeHelper.GetParent(controle)
    while pai is not None:
        if isinstance(pai, ScrollViewer):
            return pai
        pai = VisualTreeHelper.GetParent(pai)


class GuiaPassos(object):
    def __init__(self, janela, estilos=None):
        self.janela = janela
        self.raiz = janela.Content
        self.estilos = estilos or {}
        self.camada = None
        self._posicionando = False

    def abrir(self, passos):
        from System.Windows.Controls import Grid, Panel
        from System.Windows.Markup import XamlReader
        from System.Windows.Input import Keyboard
        if self.camada is not None or not passos:
            return
        self.passos = passos
        self._offsets = {}
        self._foco = Keyboard.FocusedElement
        self.camada = XamlReader.Parse(XAML_GUIA)
        for nome, estilo in self.estilos.items():
            self.camada.Resources.Add(nome, estilo)
        for nome in ("sombra", "realce", "cartao", "numero", "titulo", "texto",
                     "pular", "fechar", "anterior", "proximo"):
            setattr(self, nome, self.camada.FindName(nome))
        Grid.SetRowSpan(self.camada, max(1, self.raiz.RowDefinitions.Count))
        Grid.SetColumnSpan(self.camada, max(1, self.raiz.ColumnDefinitions.Count))
        Panel.SetZIndex(self.camada, 10000)
        self.proximo.Click += self.avancar
        self.anterior.Click += self.voltar
        self.pular.Click += self.encerrar
        self.fechar.Click += self.encerrar
        self.raiz.Children.Add(self.camada)
        self.raiz.SizeChanged += self.posicionar
        self.janela.PreviewDrop += self._bloquear
        self.janela.PreviewDragOver += self._bloquear
        try:
            self._mostrar(0)
        except Exception:
            self.encerrar()
            raise

    def _bloquear(self, sender, e):
        from System.Windows import DragDropEffects
        e.Effects = getattr(DragDropEffects, "None")
        e.Handled = True

    def tecla(self, args):
        from System.Windows.Input import Key
        if self.camada is None:
            return False
        if args.Key == Key.Escape:
            self.encerrar()
        elif args.Key == Key.Right:
            self.avancar()
        elif args.Key == Key.Left:
            self.voltar()
        else:
            return False
        args.Handled = True
        return True

    def avancar(self, sender=None, e=None):
        if self.indice + 1 == len(self.passos):
            self.encerrar()
        else:
            self._mostrar(self.indice + 1)

    def voltar(self, sender=None, e=None):
        if self.indice:
            self._mostrar(self.indice - 1)

    def _mostrar(self, indice):
        from System.Windows import Visibility
        self.indice = indice
        primeiro, ultimo, titulo, texto = self.passos[indice]
        self.inicio = getattr(self.janela, primeiro) if isinstance(primeiro, (str, unicode)) else primeiro
        self.fim = getattr(self.janela, ultimo) if isinstance(ultimo, (str, unicode)) else (ultimo or self.inicio)
        total = len(self.passos)
        self.numero.Text = u"PASSO {} DE {}".format(indice + 1, total)
        self.titulo.Text = titulo
        self.texto.Text = texto
        self.anterior.Visibility = Visibility.Visible if indice else Visibility.Collapsed
        self.proximo.Content = u"Concluir" if indice + 1 == total else u"Próximo"
        self.pular.Visibility = Visibility.Collapsed if indice + 1 == total else Visibility.Visible
        self.posicionar()
        self.proximo.Focus()

    def _limites(self):
        from System.Windows import Point
        a = self.inicio.TranslatePoint(Point(0, 0), self.raiz)
        b = self.fim.TranslatePoint(Point(0, 0), self.raiz)
        return (min(a.X, b.X), min(a.Y, b.Y),
                max(a.X + self.inicio.ActualWidth, b.X + self.fim.ActualWidth),
                max(a.Y + self.inicio.ActualHeight, b.Y + self.fim.ActualHeight))

    def posicionar(self, sender=None, e=None):
        if self.camada is None or self._posicionando:
            return
        self._posicionando = True
        try:
            self._desenhar()
        finally:
            self._posicionando = False

    def _desenhar(self):
        from System.Windows import Point, Rect, Size
        from System.Windows.Controls import Canvas
        from System.Windows.Media import CombinedGeometry, GeometryCombineMode, RectangleGeometry
        self.raiz.UpdateLayout()
        w, h = self.raiz.ActualWidth, self.raiz.ActualHeight
        x, y, r, b = self._limites()
        topo, fundo = 0, h
        scroll = _rolagem(self.inicio)
        if scroll is not None:
            self._offsets.setdefault(scroll, scroll.VerticalOffset)
            topo = scroll.TranslatePoint(Point(0, 0), self.raiz).Y
            fundo = topo + scroll.ViewportHeight
            if y < topo + 5 or b > fundo - 5:
                deslocamento = (y + b - topo - fundo) / 2.0
                # Listas longas devem começar pelo título e pelas primeiras linhas.
                if b - y + 12 > fundo - topo:
                    deslocamento = y - topo - 6
                scroll.ScrollToVerticalOffset(scroll.VerticalOffset + deslocamento)
                self.raiz.UpdateLayout()
                x, y, r, b = self._limites()
        x, y = max(2, x - 6), max(topo, y - 6)
        r, b = min(w - 2, r + 6), min(fundo, b + 6)
        alvo = Rect(x, y, max(1, r - x), max(1, b - y))
        self.sombra.Data = CombinedGeometry(
            GeometryCombineMode.Exclude, RectangleGeometry(Rect(0, 0, w, h)),
            RectangleGeometry(alvo, 7, 7))
        Canvas.SetLeft(self.realce, x)
        Canvas.SetTop(self.realce, y)
        self.realce.Width, self.realce.Height = alvo.Width, alvo.Height
        self.cartao.Measure(Size(w, h))
        size = self.cartao.DesiredSize
        px, py = posicao_cartao((w, h), (x, y, r, b), (size.Width, size.Height))
        Canvas.SetLeft(self.cartao, round(px))
        Canvas.SetTop(self.cartao, round(py))

    def encerrar(self, sender=None, e=None):
        if self.camada is None:
            return
        self.raiz.SizeChanged -= self.posicionar
        self.janela.PreviewDrop -= self._bloquear
        self.janela.PreviewDragOver -= self._bloquear
        self.proximo.Click -= self.avancar
        self.anterior.Click -= self.voltar
        self.pular.Click -= self.encerrar
        self.fechar.Click -= self.encerrar
        self.raiz.Children.Remove(self.camada)
        self.camada = None
        for scroll, offset in self._offsets.items():
            scroll.ScrollToVerticalOffset(offset)
        if self._foco is not None:
            self._foco.Focus()


def conectar_guia(janela, obter_passos, ao_esc=None):
    u"""Conecta o botão de ajuda. A janela deve usar handle_esc=False."""
    from System.Windows.Input import Key

    guia = GuiaPassos(janela)

    def tratar_tecla(sender, args):
        if not guia.tecla(args) and args.Key == Key.Escape:
            if ao_esc is not None:
                ao_esc(sender, args)
            if not args.Handled:
                args.Handled = True
                janela.Close()

    janela.btn_como_usar.Click += lambda sender, args: guia.abrir(obter_passos())
    janela.PreviewKeyDown += tratar_tecla
    return guia

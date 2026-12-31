# -*- coding: utf-8 -*-
u"""Guia visual transitória para o segundo PickPoint em planta e corte."""
import math


def medir(retangulo, limites, inicio, cursor, corte):
    u"""Posição local em pixels e distância no plano da vista em metros."""
    lft, top, right, bottom = retangulo
    u0, v0, u1, v1 = limites
    sx = float(right - lft) / abs(u1 - u0)
    sy = float(bottom - top) / abs(v1 - v0)
    x = (inicio[0] - min(u0, u1)) * sx
    y = (max(v0, v1) - inicio[1]) * sy
    du = abs(cursor[0] - lft - x) / sx
    dv = abs(cursor[1] - top - y) / sy
    if corte:
        nome = u"Vertical" if dv >= du else u"Horizontal"
        valor = max(du, dv)
    else:
        nome = u"Varredura"
        valor = math.hypot(du, dv)
    return x, y, (u"%s · %.2f m" % (nome, valor * 0.3048)).replace(u".", u",")


_GUIA = u"""<Canvas xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 IsHitTestVisible="False" ClipToBounds="True">
 <Line Stroke="White" StrokeThickness="4" Opacity="0.8"/>
 <Line Stroke="#0284C7" StrokeThickness="2" StrokeDashArray="4,2"/>
 <Border Background="#0F172A" CornerRadius="8" Padding="10,5">
  <TextBlock Foreground="White" FontSize="13" FontWeight="SemiBold"/>
 </Border>
</Canvas>"""


class CamadaWpf(object):
    janela = None
    timer = None
    retangulo = None

    def abrir(self, uidoc, vista, ponto, corte):
        import clr
        for nome in ("WindowsBase", "PresentationCore", "PresentationFramework",
                     "System.Windows.Forms"):
            clr.AddReference(nome)
        from System.Windows.Forms import Timer, Cursor
        from System.Windows.Markup import XamlReader

        self.vista = next(v for v in uidoc.GetOpenUIViews() if v.ViewId == vista.Id)
        self.direita, self.cima = vista.RightDirection, vista.UpDirection
        self.inicio = self._uv(ponto)
        self.corte = corte
        self.cursor = Cursor
        self.canvas = XamlReader.Parse(_GUIA)
        self.etiqueta = self.canvas.Children[2]
        from System.Windows.Media import FontFamily
        from Snippets._ui_theme import obter_font_family_xaml
        self.etiqueta.Child.FontFamily = FontFamily(obter_font_family_xaml())
        self.dono = uidoc.Application.MainWindowHandle
        self.atualizar()
        # O loop modal de seleção bombeia mensagens Win32 na thread da UI.
        self.timer = Timer()
        self.timer.Interval = 33
        self.timer.Tick += self._tick
        self.timer.Start()

    def _uv(self, pt):
        return pt.DotProduct(self.direita), pt.DotProduct(self.cima)

    def _hit_test(self, hwnd, msg, wparam, lparam, handled):
        from System import IntPtr
        if msg == 0x84:  # WM_NCHITTEST: encaminhar à vista na mesma thread.
            handled.Value = True
            return IntPtr(-1)  # HTTRANSPARENT
        return IntPtr.Zero

    def _posicionar(self, rect):
        from System.Windows import Window, WindowStyle, ResizeMode
        from System.Windows.Interop import WindowInteropHelper, HwndSource, HwndSourceHook
        from System.Windows.Media import Brushes
        if self.janela is None:
            win = Window()
            win.Title = u"AutoBIM - Guia de cota"
            win.WindowStyle = getattr(WindowStyle, "None")
            win.ResizeMode = ResizeMode.NoResize
            win.AllowsTransparency = True
            win.Background = Brushes.Transparent
            win.ShowActivated = False
            win.ShowInTaskbar = False
            win.Focusable = False
            win.IsHitTestVisible = False
            win.Content = self.canvas
            self.win = win
            helper = WindowInteropHelper(win)
            helper.Owner = self.dono
            self.janela = HwndSource.FromHwnd(helper.EnsureHandle())
            self.hook = HwndSourceHook(self._hit_test)
            self.janela.AddHook(self.hook)
        lft, top, right, bottom = rect
        m = self.janela.CompositionTarget.TransformFromDevice
        self.win.Left, self.win.Top = lft * m.M11, top * m.M22
        self.win.Width = (right - lft) * m.M11
        self.win.Height = (bottom - top) * m.M22
        if not self.win.IsVisible:
            self.win.Show()
        self.retangulo = rect

    def atualizar(self, cursor=None):
        from System.Windows import Size, Visibility
        from System.Windows.Controls import Canvas
        r = self.vista.GetWindowRectangle()
        rect = r.Left, r.Top, r.Right, r.Bottom
        if cursor is None:
            pos = self.cursor.Position
            cursor = pos.X, pos.Y
        cx, cy = cursor
        if not (r.Left <= cx < r.Right and r.Top <= cy < r.Bottom):
            self.canvas.Visibility = Visibility.Hidden
            return
        if rect != self.retangulo:
            self._posicionar(rect)
        a, b = self.vista.GetZoomCorners()
        x, y, texto = medir(rect, self._uv(a) + self._uv(b), self.inicio, cursor, self.corte)
        # Revit e Cursor usam pixels físicos. O WPF usa unidades independentes do DPI.
        m = self.janela.CompositionTarget.TransformFromDevice
        dx, dy = m.M11, m.M22
        w, h = (r.Right - r.Left) * dx, (r.Bottom - r.Top) * dy
        px, py = (cx - r.Left) * dx, (cy - r.Top) * dy
        for i in (0, 1):
            linha = self.canvas.Children[i]
            linha.X1, linha.Y1 = x * dx, y * dy
            linha.X2, linha.Y2 = px, py
        tag = self.etiqueta
        tag.Child.Text = texto
        tag.Measure(Size(w, h))
        tw, th = tag.DesiredSize.Width, tag.DesiredSize.Height
        Canvas.SetLeft(tag, max(0.0, px + 14 if px + tw + 14 < w else px - tw - 14))
        Canvas.SetTop(tag, max(0.0, py - th - 14 if py > th + 14 else min(h - th, py + 14)))
        self.canvas.Visibility = Visibility.Visible

    def _tick(self, sender, args):
        try:
            self.atualizar()
        except Exception:
            self.fechar()

    def fechar(self):
        try:
            if self.timer is not None:
                self.timer.Stop()
                self.timer.Tick -= self._tick
                self.timer.Dispose()
                self.timer = None
        finally:
            if self.janela is not None:
                self.win.Close()
                self.janela = None
            self.retangulo = None


def segundo_ponto(uidoc, vista, ponto, snap, mensagem, corte=False, camada=None):
    u"""A prévia é opcional. A seleção e o cancelamento continuam nativos."""
    guia = camada if camada is not None else CamadaWpf()
    try:
        try:
            guia.abrir(uidoc, vista, ponto, corte)
        except Exception:
            guia.fechar()
        return uidoc.Selection.PickPoint(snap, mensagem)
    finally:
        guia.fechar()

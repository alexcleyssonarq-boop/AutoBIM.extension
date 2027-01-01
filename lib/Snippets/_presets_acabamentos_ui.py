# -*- coding: utf-8 -*-
"""Diálogos para salvar e escolher receitas. A clonagem controla a prévia e a aplicação."""

from Snippets import _presets_acabamentos as presets
from Snippets import _receita_ambiente as receitas
from Snippets import _ui_theme as tema
from Snippets._ui_search import SearchableCombo


XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Presets de acabamentos"
        WindowStartupLocation="CenterOwner" Width="460" MinWidth="380"
        Height="445" MinHeight="350" Background="#F8FAFC">
    <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
    <DockPanel>
        <Border DockPanel.Dock="Top" Background="#0F172A" Padding="18,14">
            <TextBlock x:Name="titulo" FontSize="16" Foreground="#FFFFFF" FontWeight="Bold"/>
        </Border>
        <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="16">
            <Button Content="Cancelar" IsCancel="True" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
            <Button x:Name="confirmar" Style="{StaticResource PrimaryCta}" IsDefault="True"/>
        </StackPanel>
        <StackPanel DockPanel.Dock="Top" Margin="16,14,16,0">
            <TextBlock Text="Nome do preset" Style="{StaticResource FieldLabel}"/>
            <TextBox x:Name="nome" MaxLength="120" Padding="6" Visibility="Collapsed"/>
            <ComboBox x:Name="lista" Height="28" Visibility="Collapsed"/>
        </StackPanel>
        <Border Style="{StaticResource Card}" Margin="16,14,16,0">
            <ScrollViewer VerticalScrollBarVisibility="Auto">
                <TextBlock x:Name="resumo" TextWrapping="Wrap" Foreground="#0F172A"/>
            </ScrollViewer>
        </Border>
    </DockPanel>
</Window>"""


def _resumo(receita):
    linhas = []
    for cat in receitas.CATEGORIAS:
        if receita[cat]["ativo"]:
            linhas.append(u"{}\n{}".format(receitas.ROTULOS_CATEGORIA[cat],
                                         receitas.resumir_receita_categoria(receita, cat)))
    return u"\n\n".join(linhas)


def _janela(owner, titulo, acao):
    from pyrevit import forms
    win = forms.WPFWindow(XAML, literal_string=True)
    from Snippets._ui_theme import padronizar_janela
    padronizar_janela(win)
    if owner is not None:
        win.Owner = owner
    tema.aplicar_fonte_janela(win)
    win.FindName("titulo").Text = titulo
    win.FindName("confirmar").Content = acao
    return win


def solicitar_salvar(receita, categorias_ativas=None, owner=None, pasta=None):
    """Retorna o nome salvo ou None ao cancelar. Usa o modo de portas da receita."""
    from pyrevit import forms
    from System.Windows import Visibility
    rec = receitas.normalizar_receita(receita)
    if categorias_ativas is not None:
        for cat in receitas.CATEGORIAS:
            if cat not in categorias_ativas:
                rec[cat]["ativo"] = False
    resumo = _resumo(rec)
    if not resumo:
        forms.alert(u"Selecione pelo menos um acabamento antes de salvar.")
        return None
    win = _janela(owner, u"Salvar preset de acabamentos", u"Salvar")
    campo = win.FindName("nome")
    campo.Visibility = Visibility.Visible
    campo.Text = rec["meta"]["nome"]
    win.FindName("resumo").Text = resumo
    resultado = {}

    def salvar(sender, args):
        try:
            try:
                nome = presets.salvar_preset(campo.Text, rec, pasta=pasta)
            except presets.PresetExistente:
                if not forms.alert(u"Substituir o preset “{}”?".format(campo.Text.strip()),
                                   yes=True, no=True, ok=False):
                    return
                nome = presets.salvar_preset(campo.Text, rec, substituir=True, pasta=pasta)
        except (ValueError, IOError, OSError) as erro:
            forms.alert(u"Não foi possível salvar o preset. {}".format(erro))
            return
        resultado["nome"] = nome
        win.Close()

    win.FindName("confirmar").Click += salvar
    win.ShowDialog()
    return resultado.get("nome")


def solicitar_carregar(owner=None, pasta=None):
    """Retorna a receita escolhida ou None. O chamador atualiza os destinos e a prévia."""
    from pyrevit import forms
    from System.Windows import Visibility
    avisos = []
    try:
        nomes = presets.listar_presets(pasta, avisos)
    except (IOError, OSError) as erro:
        forms.alert(u"Não foi possível abrir a pasta de presets. {}".format(erro))
        return None
    if avisos:
        forms.alert(u"Alguns presets não puderam ser lidos.\n\n" + u"\n".join(avisos))
    if not nomes:
        if not avisos:
            forms.alert(u"Salve um preset de acabamentos para reutilizá-lo aqui.")
        return None
    win = _janela(owner, u"Carregar preset de acabamentos", u"Carregar")
    combo = win.FindName("lista")
    combo.Visibility = Visibility.Visible
    seletor = SearchableCombo.attach_auto(combo, nomes, placeholder=u"Pesquisar preset...")
    resumo = win.FindName("resumo")
    confirmar = win.FindName("confirmar")
    selecao = {}

    def atualizar(sender=None, args=None):
        selecao.clear()
        confirmar.IsEnabled = False
        indice = seletor.selected_index()
        if indice < 0:
            resumo.Text = u"Nenhum preset encontrado."
            return
        try:
            rec = presets.carregar_preset(nomes[indice], pasta)
        except (ValueError, IOError, OSError) as erro:
            resumo.Text = u"Não foi possível abrir o preset. {}".format(erro)
            return
        resumo.Text = _resumo(rec)
        selecao["receita"] = rec
        confirmar.IsEnabled = True

    def carregar(sender, args):
        if confirmar.IsEnabled and not seletor.sem_selecao():
            win.DialogResult = True

    combo.SelectionChanged += atualizar
    confirmar.Click += carregar
    atualizar()
    if win.ShowDialog():
        return selecao.get("receita")
    return None

# -*- coding: utf-8 -*-
"""Comandos para empacotar e religar imagens de materiais."""

import os
import ntpath

from pyrevit import forms
from Snippets import _texturas_portateis as texturas
from Snippets import _ui_theme as tema

try:
    unicode
except NameError:
    unicode = str

_XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
    xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
    Title="Religar Texturas" Width="720" Height="510" MinWidth="480" MinHeight="320"
    WindowStartupLocation="CenterScreen" Background="#F8FAFC">
    <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
    <DockPanel>
        <Border DockPanel.Dock="Top" Background="#0F172A" Padding="18,14">
            <StackPanel>
                <TextBlock Text="Religar Texturas" FontSize="17" FontWeight="Bold" Foreground="#FFFFFF"/>
                <TextBlock x:Name="resumo" Foreground="#CBD5E1" TextWrapping="Wrap" Margin="0,4,0,0"/>
            </StackPanel>
        </Border>
        <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="14">
            <Button Content="Cancelar" IsCancel="True" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
            <Button x:Name="aplicar" Content="Aplicar religação" Style="{StaticResource PrimaryCta}"/>
        </StackPanel>
        <TextBox x:Name="itens" IsReadOnly="True" TextWrapping="Wrap" Padding="12" Margin="14,14,14,0"
                 VerticalScrollBarVisibility="Auto" Background="#FFFFFF" BorderBrush="#E2E8F0"/>
    </DockPanel>
</Window>"""


def _normal(caminho):
    return ntpath.normcase(ntpath.normpath(caminho))


def confirmar_previa(linhas):
    win = forms.WPFWindow(_XAML, literal_string=True)
    from Snippets._ui_theme import padronizar_janela
    padronizar_janela(win)
    tema.aplicar_fonte_janela(win)
    conteudo = []
    alteracoes = ausentes = 0
    for linha in sorted(linhas, key=lambda item: (item["materiais"], item["origem"])):
        origem, destino = linha["origem"], linha["destino"]
        if not destino:
            estado = u"Sem cópia válida no pacote"
            ausentes += 1
        elif _normal(origem) == _normal(destino):
            estado = u"Já vinculada"
        else:
            estado = u"Pronta para religar"
            alteracoes += 1
        conteudo.append(u"{} · {}\n{}{}".format(
            estado, u", ".join(linha["materiais"]), origem,
            u"\n→ " + destino if destino and estado == u"Pronta para religar" else u"",
        ))
    win.FindName("resumo").Text = u"{} referências para religar · {} sem cópia válida".format(alteracoes, ausentes)
    win.FindName("itens").Text = u"\n\n".join(conteudo)
    aplicar = win.FindName("aplicar")
    aplicar.IsEnabled = alteracoes > 0

    def aceitar(sender, args):
        if aplicar.IsEnabled:
            win.DialogResult = True

    aplicar.Click += aceitar
    return bool(win.ShowDialog())


def exportar(doc):
    titulo = u"Exportar Texturas"
    try:
        registros = texturas.coletar_materiais(doc)
        caminhos = set(c for reg in registros for c in reg["caminhos"])
        if not caminhos:
            forms.alert(u"Nenhuma textura de imagem encontrada nos materiais deste documento.", title=titulo)
            return
        destino = forms.pick_folder(title=u"Escolha onde criar o pacote de texturas")
        if not destino:
            return
        pasta, faltantes = texturas.exportar(caminhos, destino)
        mensagem = u"{} referências exportadas.\n\n{}\n\nLeve a pasta inteira junto com o projeto.".format(
            len(caminhos) - len(faltantes), pasta,
        )
        if faltantes:
            mensagem += u"\n\n{} caminhos indisponíveis na origem.\n{}".format(
                len(faltantes), u"\n".join(faltantes[:8]),
            )
        forms.alert(mensagem, title=titulo, warn_icon=bool(faltantes))
    except Exception as erro:
        forms.alert(u"Não foi possível exportar as texturas.\n\n{}".format(unicode(erro)), title=titulo)


def religar(doc):
    titulo = u"Religar Texturas"
    try:
        pasta = forms.pick_folder(title=u"Selecione a pasta do pacote de texturas")
        if not pasta:
            return
        if not os.path.isfile(os.path.join(pasta, texturas.MANIFESTO)):
            forms.alert(u"Selecione a pasta que contém o arquivo texturas.json.", title=titulo)
            return
        previa = texturas.preparar_religacao(texturas.coletar_materiais(doc), pasta)
        if not previa:
            forms.alert(u"Nenhuma textura de imagem encontrada nos materiais deste documento.", title=titulo)
            return
        if confirmar_previa(previa):
            total = texturas.aplicar_religacao(doc, previa)
            forms.alert(u"{} vínculos de imagem atualizados. Mantenha a pasta do pacote neste local.".format(total),
                        title=titulo, warn_icon=False)
    except Exception as erro:
        forms.alert(u"Não foi possível religar as texturas.\n\n{}".format(unicode(erro)), title=titulo)

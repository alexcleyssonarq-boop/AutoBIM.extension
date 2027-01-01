# -*- coding: utf-8 -*-
"""Interface local do Perfil do Escritório."""
import os

from Snippets import _perfil_escritorio as perfil
from Snippets import _ui_theme as tema


XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
 Title="Perfil do Escritório" Width="680" MinWidth="540" SizeToContent="Height"
 WindowStartupLocation="CenterScreen" Background="#F8FAFC">
 <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
 <DockPanel Margin="16">
  <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,14,0,0">
   <Button Content="Fechar" IsCancel="True" Style="{StaticResource SecondaryCta}"/>
   <Button x:Name="btn_ok" Content="Importar perfil" IsEnabled="False" Margin="8,0,0,0"
           Style="{StaticResource PrimaryCta}"/>
  </StackPanel>
  <StackPanel>
   <TextBlock Text="Compartilhe presets de acabamentos e preferências dos comandos em um arquivo JSON."
              TextWrapping="Wrap" Margin="0,0,0,12"/>
   <WrapPanel>
    <Button x:Name="btn_exportar" Content="Exportar perfil" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="btn_abrir" Content="Abrir perfil…" Style="{StaticResource SecondaryCta}"/>
   </WrapPanel>
   <TextBlock x:Name="resumo" Text="Abra um perfil para conferir seu conteúdo." TextWrapping="Wrap" Margin="0,14,0,6"/>
   <ListBox x:Name="itens" MinHeight="84" MaxHeight="235" AutomationProperties.Name="Itens do perfil"/>
   <CheckBox x:Name="substituir" Content="Substituir preferências e presets em conflito"
             Margin="0,12,0,0" IsEnabled="False"/>
  </StackPanel>
 </DockPanel>
</Window>"""


def criar_janela(pasta_config=perfil.PASTA_CONFIG, pasta_presets=None):
    from pyrevit import forms

    win = forms.WPFWindow(XAML, literal_string=True)
    tema.padronizar_janela(win, (
        ("btn_exportar", u"Exporte o perfil local", u"Salve os presets e preferências disponíveis em um arquivo JSON."),
        ("btn_abrir", u"Abra um perfil", u"Selecione o JSON exportado para ver as preferências e presets incluídos."),
        ("itens", u"Revise a prévia", u"Confira os itens novos, idênticos e os conflitos antes de importar."),
        ("substituir", u"Escolha como tratar conflitos", u"Deixe desmarcado para preservar os valores e presets existentes."),
    ))
    estado = {"plano": None}
    resumo = win.FindName("resumo")
    itens = win.FindName("itens")
    substituir = win.FindName("substituir")
    confirmar = win.FindName("btn_ok")

    def exportar(sender, args):
        try:
            pacote, avisos = perfil.exportar(pasta_config, pasta_presets)
            if not pacote["preferencias"] and not pacote["presets"]:
                forms.alert(u"Nenhuma preferência ou preset disponível." + _avisos(avisos))
                return
            caminho = forms.save_file(file_ext="json", default_name="AutoBIM-perfil.json")
            if caminho:
                perfil.salvar_json(caminho, pacote)
                forms.alert(u"Perfil exportado com {} grupos de preferências e {} presets.".format(
                    len(pacote["preferencias"]), len(pacote["presets"])) + _avisos(avisos))
        except (IOError, OSError, ValueError) as erro:
            forms.alert(u"Falha na exportação. {}".format(erro))

    def abrir(sender, args):
        caminho = forms.pick_file(file_ext="json")
        if not caminho:
            return
        estado["plano"] = None
        confirmar.IsEnabled = substituir.IsEnabled = substituir.IsChecked = False
        itens.Items.Clear()
        resumo.Text = u"Abra um perfil para conferir seu conteúdo."
        try:
            plano = perfil.prever(perfil.ler_json(caminho), pasta_config, pasta_presets)
        except (IOError, OSError, ValueError) as erro:
            forms.alert(u"Não foi possível abrir o perfil. {}".format(erro))
            return
        estado["plano"] = plano
        for item in plano:
            prefixo = u"Preset" if item["tipo"] == "preset" else u"Preferências"
            status = u"{} novos, {} conflitos".format(item["novos"], item["conflitos"])
            if not (item["novos"] or item["conflitos"]):
                status = u"sem alterações"
            itens.Items.Add(u"{} · {} — {}".format(prefixo, item["nome"], status))
        resumo.Text = u"{} · {} grupos de preferências e presets".format(os.path.basename(caminho), len(plano))
        substituir.IsEnabled = any(item["conflitos"] for item in plano)
        atualizar_confirmacao(None, None)

    def atualizar_confirmacao(sender, args):
        confirmar.IsEnabled = any(item["novos"] or substituir.IsChecked and item["conflitos"]
                                  for item in (estado["plano"] or []))

    def aplicar(sender, args):
        sobrescrever = bool(substituir.IsChecked)
        if sobrescrever and not forms.alert(
                u"Substituir os valores e presets existentes nos itens em conflito?", yes=True, no=True):
            return
        total, falhas = perfil.importar(estado["plano"], substituir=sobrescrever)
        forms.alert(u"{} grupos ou presets importados.".format(total) + _avisos(falhas))
        win.Close()

    win.FindName("btn_exportar").Click += exportar
    win.FindName("btn_abrir").Click += abrir
    confirmar.Click += aplicar
    substituir.Checked += atualizar_confirmacao
    substituir.Unchecked += atualizar_confirmacao
    return win


def _avisos(avisos):
    return u"\n\n" + u"\n".join(avisos) if avisos else u""


def executar():
    criar_janela().ShowDialog()

# -*- coding: utf-8 -*-
"""Fluxo guiado para os comandos de documentação do AutoBIM."""
from Snippets import _ui_theme as tema

ETAPAS = (
    (u"Cotas", u"Confira a vista ativa e gere as cotas de nível.", "_doc_extra", "run_cotas_nivel"),
    (u"Tags", u"Escolha as categorias e revise as tags geradas na vista.", "_doc_tools", "run_tag_automatica"),
    (u"Cortes", u"Escolha um corte ou uma elevação para iniciar o Corte Pronto.", "_produtividade_v110", "run_corte_pronto"),
    (u"Quadros", u"Revise os ambientes e gere o quadro e a legenda de acabamentos.", "_doc_tools", "run_quadro_acabamentos"),
    (u"Vistas", u"Escolha os ambientes e gere as vistas que entrarão na documentação.", "_doc_extra", "run_vistas_ambiente"),
    (u"Pranchas", u"Escolha as vistas e confira a montagem das pranchas.", "_doc_extra", "run_pranchas_auto"),
)

XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Modo Projeto Executivo"
 Width="760" Height="640" MinWidth="620" MinHeight="450" WindowStartupLocation="CenterScreen">
 <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
 <DockPanel Margin="16">
  <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,12,0,0">
   <Button x:Name="voltar" Content="Voltar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="sair" Content="Fechar" IsCancel="True" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="secundario" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="principal" Style="{StaticResource PrimaryCta}"/>
  </StackPanel>
  <ScrollViewer VerticalScrollBarVisibility="Auto">
   <StackPanel>
    <TextBlock x:Name="titulo" FontSize="20" FontWeight="SemiBold" Foreground="#0F172A"/>
    <TextBlock x:Name="descricao" Foreground="#475569" TextWrapping="Wrap" Margin="0,6,0,12"/>
    <StackPanel x:Name="corpo" TextElement.Foreground="#0F172A"/>
   </StackPanel>
  </ScrollViewer>
 </DockPanel>
</Window>"""


def _janela(titulo, descricao, principal, secundario=None, voltar=False):
    from System.Windows import Visibility
    from System.Windows.Markup import XamlReader

    win = XamlReader.Parse(XAML)
    tema.padronizar_janela(win, (
        ("corpo", u"Revise esta etapa", u"Confira as opções e o resultado antes de avançar."),
        ("principal", u"Confirme a ação", u"Use o botão principal para continuar o fluxo."),
    ))
    campos = {nome: win.FindName(nome) for nome in (
        "titulo", "descricao", "corpo", "principal", "secundario", "voltar")}
    campos["titulo"].Text = titulo
    campos["descricao"].Text = descricao
    campos["voltar"].Visibility = Visibility.Visible if voltar else Visibility.Collapsed
    campos["principal"].Content = principal
    campos["secundario"].Visibility = Visibility.Visible if secundario else Visibility.Collapsed
    if secundario:
        campos["secundario"].Content = secundario
    acao = []
    for nome in ("principal", "secundario", "voltar"):
        def vincular(chave):
            def clicar(sender, args):
                acao.append(chave)
                win.Close()
            campos[chave].Click += clicar
        vincular(nome)
    return win, campos, acao


def _mostrar(win, acao):
    win.ShowDialog()
    return acao[0] if acao else None


def _rodar(modulo, comando):
    try:
        motor = __import__("Snippets." + modulo, fromlist=[comando])
        getattr(motor, comando)()
        return True
    except SystemExit:
        return False
    except Exception as erro:
        from pyrevit import forms
        forms.alert(u"Não foi possível concluir o comando. {}".format(erro), title=u"Modo Projeto Executivo")
        return False


def executar():
    from System.Windows import Thickness
    from System.Windows.Controls import Border, Button, CheckBox, StackPanel, TextBlock
    from System.Windows import CornerRadius, FontWeights, TextWrapping
    from pyrevit import forms, revit

    if revit.uidoc is None or revit.doc.IsFamilyDocument:
        forms.alert(u"Abra um projeto do Revit para iniciar o fluxo.")
        return

    win, campos, acao = _janela(
        u"Escolha as etapas", u"Marque as etapas que deseja preparar. Abra uma ferramenta por vez, revise o resultado e confira o andamento antes de abrir o exportador.", u"Iniciar fluxo")
    escolhas = []
    for etapa in ETAPAS:
        ck = CheckBox()
        ck.Content = etapa[0]
        ck.FontWeight = FontWeights.SemiBold
        ck.IsChecked = True
        detalhe = TextBlock()
        detalhe.Text = etapa[1]
        detalhe.TextWrapping = TextWrapping.Wrap
        detalhe.Margin = Thickness(20, 3, 0, 0)
        detalhe.Foreground = tema._pincel(u"#475569")
        bloco = StackPanel()
        bloco.Children.Add(ck)
        bloco.Children.Add(detalhe)
        cartao = Border()
        cartao.Background = tema._pincel(u"#FFFFFF")
        cartao.BorderBrush = tema._pincel(u"#E2E8F0")
        cartao.BorderThickness = Thickness(1)
        cartao.CornerRadius = CornerRadius(6)
        cartao.Padding = Thickness(12, 7, 12, 7)
        cartao.Margin = Thickness(0, 0, 0, 6)
        cartao.Child = bloco
        campos["corpo"].Children.Add(cartao)
        escolhas.append((etapa, ck))

    def atualizar(sender=None, args=None):
        campos["principal"].IsEnabled = any(bool(ck.IsChecked) for _, ck in escolhas)

    for _, ck in escolhas:
        ck.Checked += atualizar
        ck.Unchecked += atualizar
    if _mostrar(win, acao) != "principal":
        return
    roteiro = [etapa for etapa, ck in escolhas if ck.IsChecked]
    estado = {}
    indice = 0
    while True:
        if indice == len(roteiro):
            win, campos, acao = _janela(
                u"Revisão antes da exportação",
                u"Confira o andamento das etapas. O exportador permite escolher as pranchas e o formato.",
                u"Abrir exportação", voltar=True)
            for titulo, _, _, _ in roteiro:
                linha = TextBlock()
                linha.Text = u"{} · {}".format(titulo, estado.get(titulo, u"Pendente"))
                linha.Margin = Thickness(0, 0, 0, 6)
                campos["corpo"].Children.Add(linha)
            ck = CheckBox()
            ck.Content = u"Revisei a documentação e quero abrir a exportação"
            ck.Margin = Thickness(0, 12, 0, 0)
            campos["corpo"].Children.Add(ck)
            campos["principal"].IsEnabled = False
            ck.Checked += lambda sender, args: setattr(campos["principal"], "IsEnabled", True)
            ck.Unchecked += lambda sender, args: setattr(campos["principal"], "IsEnabled", False)
            escolha = _mostrar(win, acao)
            if escolha == "voltar":
                indice -= 1
                continue
            if escolha == "principal" and ck.IsChecked:
                _rodar("_doc_sheets", "run_exportar_pranchas")
            return

        titulo, descricao, modulo, comando = roteiro[indice]
        situacao = estado.get(titulo, u"Pendente")
        win, campos, acao = _janela(
            u"{} · {} de {}".format(titulo, indice + 1, len(roteiro)),
            descricao, u"Abrir comando", u"Pular etapa", voltar=indice > 0)
        revisar = CheckBox()
        revisar.Content = u"Revisei esta etapa e quero avançar"
        revisar.IsChecked = situacao == u"Revisada"
        campos["corpo"].Children.Add(revisar)
        revisar.Checked += lambda sender, args: setattr(campos["principal"], "Content", u"Avançar")
        revisar.Unchecked += lambda sender, args: setattr(campos["principal"], "Content", u"Abrir comando")
        if revisar.IsChecked:
            campos["principal"].Content = u"Avançar"
        nota = TextBlock()
        nota.Text = situacao
        nota.Margin = Thickness(0, 10, 0, 0)
        campos["corpo"].Children.Add(nota)
        if titulo in (u"Cotas", u"Tags", u"Cortes"):
            vista = Button()
            vista.Content = u"Escolher vista ativa"
            vista.Margin = Thickness(0, 10, 0, 0)
            vista.HorizontalAlignment = campos["principal"].HorizontalAlignment
            def solicitar_vista(sender, args):
                acao.append("vista")
                win.Close()
            vista.Click += solicitar_vista
            campos["corpo"].Children.Add(vista)
        escolha = _mostrar(win, acao)
        if escolha == "vista":
            try:
                tipos = {
                    u"Cotas": ("FloorPlan", "CeilingPlan", "EngineeringPlan", "Section", "Elevation"),
                    u"Cortes": ("Section", "Elevation"),
                }
                permitidas = tipos.get(titulo)
                vista_escolhida = forms.select_views(
                    title=u"Escolher vista · " + titulo, multiple=False, doc=revit.doc,
                    filterfunc=lambda v: not v.IsTemplate and (not permitidas or str(v.ViewType) in permitidas))
                if vista_escolhida is not None:
                    revit.uidoc.ActiveView = vista_escolhida
            except Exception as erro:
                forms.alert(u"Não foi possível ativar a vista. {}".format(erro))
            continue
        if escolha == "voltar":
            indice -= 1
        elif escolha == "secundario":
            estado[titulo] = u"Pulada"
            indice += 1
        elif escolha == "principal":
            if revisar.IsChecked:
                estado[titulo] = u"Revisada"
                indice += 1
            else:
                aberto = _rodar(modulo, comando)
                estado[titulo] = u"Aguardando sua revisão" if aberto else u"Comando interrompido"
        else:
            return

# -*- coding: utf-8 -*-
"""Janela de configuração e resultados da auditoria."""
from Snippets import _autobim_check as check
from Snippets import _diagnostico_modelo as diagnostico
from Snippets import _ui_theme as tema

try:
    unicode
except NameError:
    unicode = str


XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="AutoBIM Check"
 Width="960" Height="700" MinWidth="760" MinHeight="550" WindowStartupLocation="CenterOwner">
 <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
 <DockPanel Margin="16">
  <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,12,0,0">
   <Button Content="Fechar" IsCancel="True" Style="{StaticResource SecondaryCta}"/>
   <Button x:Name="selecionar" Content="Selecionar no Revit" IsEnabled="False"
           Style="{StaticResource SecondaryCta}" Margin="8,0,0,0"/>
   <Button x:Name="auditar" Content="Executar auditoria" Style="{StaticResource PrimaryCta}" Margin="8,0,0,0"/>
  </StackPanel>
  <Grid>
   <Grid.ColumnDefinitions><ColumnDefinition Width="350"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
   <ScrollViewer VerticalScrollBarVisibility="Auto" Margin="0,0,12,0">
    <StackPanel>
     <TextBlock Text="Parâmetros obrigatórios no projeto" Style="{StaticResource SecTitle}"/>
     <TextBlock Text="Separe os nomes por ponto e vírgula. Use @marca para o parâmetro Marca do Revit."
                TextWrapping="Wrap" Margin="0,4,0,8"/>
     <TextBlock Text="Portas"/><TextBox x:Name="portas" Margin="0,2,0,6"/>
     <TextBlock Text="Janelas"/><TextBox x:Name="janelas" Margin="0,2,0,6"/>
     <TextBlock Text="Ambientes"/><TextBox x:Name="ambientes" Margin="0,2,0,6"/>
     <CheckBox x:Name="tags" Content="Verificar tags de portas, janelas e ambientes" Margin="0,10,0,4"/>
     <CheckBox x:Name="pranchas" Content="Incluir vistas colocadas em pranchas" Margin="0,0,0,8"/>
     <TextBlock Text="Vistas para verificar tags" Style="{StaticResource SecTitle}"/>
     <ListBox x:Name="vistas" SelectionMode="Multiple" Height="130" Margin="0,4,0,4"
              AutomationProperties.Name="Vistas para verificar tags"/>
     <TextBlock Text="Clique nas vistas para marcar ou desmarcar." Margin="0,0,0,8"/>
     <Button x:Name="memorial" Content="Conferir memorial descritivo" Margin="0,0,0,6"
             Style="{StaticResource SecondaryCta}"/>
     <Button x:Name="salvar" Content="Salvar critérios no projeto" Style="{StaticResource SecondaryCta}"/>
    </StackPanel>
   </ScrollViewer>
   <DockPanel Grid.Column="1">
    <TextBlock DockPanel.Dock="Top" x:Name="resumo" Text="Execute a auditoria para ver os resultados."
               TextWrapping="Wrap" Margin="0,0,0,8"/>
    <ListBox x:Name="achados" SelectionMode="Extended" ScrollViewer.HorizontalScrollBarVisibility="Disabled"
             AutomationProperties.Name="Resultados da auditoria"/>
   </DockPanel>
  </Grid>
 </DockPanel>
</Window>"""


def abrir(doc, uidoc, owner):
    from System.Windows import TextWrapping
    from System.Windows.Controls import TextBlock
    from System.Windows.Markup import XamlReader
    from pyrevit import forms

    criterios = check.carregar(doc)
    vistas, em_pranchas = check.vistas_disponiveis(doc)
    win = XamlReader.Parse(XAML)
    win.Owner = owner
    tema.padronizar_janela(win, (
        ("portas", u"Defina os critérios", u"Informe os parâmetros obrigatórios por categoria."),
        ("vistas", u"Escolha as vistas", u"Marque vistas individuais ou inclua as vistas colocadas em pranchas."),
        ("achados", u"Revise os resultados", u"Selecione ocorrências na lista para localizar os elementos no Revit."),
    ))
    campos = {chave: win.FindName(chave) for chave, _, _, _ in check.CATEGORIAS}
    tags = win.FindName("tags")
    pranchas = win.FindName("pranchas")
    lista_vistas = win.FindName("vistas")
    achados = win.FindName("achados")
    resumo = win.FindName("resumo")
    selecionar = win.FindName("selecionar")
    for chave, campo in campos.items():
        campo.Text = u"; ".join(criterios.get(chave, []))
    tags.IsChecked = bool(criterios.get("tags"))
    for vista in vistas:
        lista_vistas.Items.Add(u"{} [{}]".format(vista.Name, vista.ViewType))
    resultados = []
    revisao = {"selecionou": False}

    def ler_criterios():
        dados = {chave: check.nomes_parametros(campo.Text) for chave, campo in campos.items()}
        dados["tags"] = bool(tags.IsChecked)
        return dados

    def salvar(sender, args):
        try:
            check.salvar(doc, ler_criterios())
            resumo.Text = u"Critérios salvos no projeto."
        except Exception as erro:
            forms.alert(u"Falha ao salvar critérios. {}".format(erro))

    def auditar(sender, args):
        achados.Items.Clear()
        resultados[:] = []
        indices = [lista_vistas.Items.IndexOf(item) for item in lista_vistas.SelectedItems]
        ids = [diagnostico._eid_int(vistas[i].Id) for i in indices if i >= 0]
        escopo = check.escopo_vistas(vistas, ids, em_pranchas, bool(pranchas.IsChecked))
        dados = ler_criterios()
        try:
            resultados.extend(check.auditar(doc, dados, escopo))
        except Exception as erro:
            resumo.Text = u"A auditoria não foi concluída. {}".format(erro)
            return
        for eid, categoria, detalhe in resultados:
            texto = TextBlock()
            texto.TextWrapping = TextWrapping.Wrap
            texto.Text = u"{} · ID {} · {}".format(categoria, eid, detalhe)
            achados.Items.Add(texto)
        nomes = u"\n".join(unicode(v.Name) for v in escopo)
        if not dados["tags"]:
            estado_tags = u"desativada"
        elif not nomes:
            estado_tags = u"nenhuma vista escolhida"
        else:
            estado_tags = u"{} vista(s) · passe o mouse para conferir a lista".format(len(escopo))
        resumo.ToolTip = nomes if dados["tags"] and nomes else None
        resumo.Text = u"{} ocorrência(s)\nVerificação de tags — {}".format(len(resultados), estado_tags)

    def conferir_memorial(sender, args):
        from Snippets._memorial_extrator import MemorialExtratorWindow
        memorial = MemorialExtratorWindow(doc)
        memorial.win.Owner = win
        memorial.ShowDialog()
        if memorial.ids_conferencia:
            diagnostico.selecionar_achados_no_revit(uidoc, memorial.ids_conferencia)
            revisao["selecionou"] = True
            win.Close()

    def selecionar_elementos(sender, args):
        indices = [achados.Items.IndexOf(item) for item in achados.SelectedItems]
        ids = sorted({resultados[i][0] for i in indices if i >= 0})
        if ids:
            diagnostico.selecionar_achados_no_revit(uidoc, ids)
            revisao["selecionou"] = True
            win.Close()

    achados.SelectionChanged += lambda sender, args: setattr(selecionar, "IsEnabled", achados.SelectedItems.Count > 0)
    selecionar.Click += selecionar_elementos
    win.FindName("memorial").Click += conferir_memorial
    win.FindName("salvar").Click += salvar
    win.FindName("auditar").Click += auditar
    win.ShowDialog()
    if revisao["selecionou"]:
        owner.Close()

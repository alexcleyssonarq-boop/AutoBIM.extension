# -*- coding: utf-8 -*-
"""Interface WPF (Opção C) do Gerador de Nichos Paramétricos.

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes XAML sem Revit).
"""

import os
import traceback

try:
    unicode
except NameError:
    unicode = str

try:
    from pyrevit import forms
except Exception:
    forms = None

try:
    import clr
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
    clr.AddReference("WindowsBase")
    from System.Windows import Thickness, Visibility
    from System.Windows.Input import Key
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import ColorConverter, SolidColorBrush
    HAS_WPF = True
except Exception:
    Thickness = None
    Visibility = None
    Key = None
    XamlReader = None
    ColorConverter = None
    SolidColorBrush = None
    HAS_WPF = False

import Snippets._nichos_gen as ng
import Snippets._nichos_preview as npv
import Snippets._ui_guia as uig
import Snippets._ui_search as uis
import Snippets._ui_theme as uit
import Snippets._viewport3d_wpf as vp3d

XAML_NICHOS = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Gerador de Nichos Paramétricos — AutoBIM"
        Width="980" Height="740" MinWidth="820" MinHeight="560"
        WindowStartupLocation="CenterScreen" Background="#EAF0F6">
    <Window.Resources>
        __XAML_OPCAO_C__
        <Style x:Key="CardC" TargetType="Border">
            <Setter Property="Background" Value="#FFFFFF"/>
            <Setter Property="BorderBrush" Value="#E2E8F0"/>
            <Setter Property="BorderThickness" Value="1"/>
            <Setter Property="CornerRadius" Value="8"/>
            <Setter Property="Padding" Value="14,12"/>
            <Setter Property="Margin" Value="0,0,0,10"/>
        </Style>
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,8"/>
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
    </Window.Resources>
    <Grid x:Name="raiz_janela">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <!-- Cabeçalho Claro (Opção C) -->
        <Border Grid.Row="0" Style="{StaticResource CabecalhoClaro}">
            <DockPanel LastChildFill="True">
                <Button x:Name="btn_guia" DockPanel.Dock="Right" Content="? Como usar"
                        Style="{StaticResource SecondaryCta}" VerticalAlignment="Center" Margin="12,0,0,0"/>
                <Image x:Name="img_comando" DockPanel.Dock="Left" Width="38" Height="38"
                       Margin="0,0,14,0" VerticalAlignment="Center"
                       RenderOptions.BitmapScalingMode="HighQuality"/>
                <StackPanel VerticalAlignment="Center">
                    <TextBlock Text="Gerador de Nichos Paramétricos" Style="{StaticResource TituloCabecalhoClaro}"/>
                    <TextBlock Text="Cria famílias .rfa com base na parede, dimensões de instância, caixa, moldura, prateleiras e prévia 2D/3D."
                               Style="{StaticResource DescricaoCabecalhoClaro}"/>
                </StackPanel>
            </DockPanel>
        </Border>

        <!-- Corpo 2 Colunas -->
        <Grid Grid.Row="1" Margin="16,12,16,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="1.12*"/>
                <ColumnDefinition Width="14"/>
                <ColumnDefinition Width="0.98*"/>
            </Grid.ColumnDefinitions>

            <!-- Coluna Esquerda: Configurações -->
            <ScrollViewer x:Name="sv_esq" Grid.Column="0" VerticalScrollBarVisibility="Auto" Padding="0,0,6,0">
                <StackPanel>
                    <!-- Presets -->
                    <Border x:Name="card_presets" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="PRESETS RÁPIDOS" Style="{StaticResource SecTitle}"/>
                            <WrapPanel>
                                <Button x:Name="btn_preset_box" Content="Box / Banheiro" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_preset_vert" Content="Banheiro Vertical" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_preset_sala" Content="Sala Decorativo" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_preset_coz" Content="Cozinha / Apoio" Style="{StaticResource PillBtn}"/>
                            </WrapPanel>
                        </StackPanel>
                    </Border>

                    <!-- Dimensões -->
                    <Border x:Name="card_dims" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="DIMENSÕES DO NICHO (INSTÂNCIA, CM)" Style="{StaticResource SecTitle}"/>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Largura (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_largura" Text="60"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Altura (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_altura" Text="35"/>
                                </StackPanel>
                                <StackPanel Grid.Column="4">
                                    <TextBlock Text="Profundidade (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_prof" Text="10"/>
                                </StackPanel>
                            </Grid>
                            <Grid Margin="0,8,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Peitoril de ref. (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_peitoril" Text="110"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Parede de ref. (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_parede_ref" Text="15"/>
                                </StackPanel>
                            </Grid>
                            <TextBlock Text="Largura, Altura e Profundidade são criadas como parâmetros de Instância na família .rfa."
                                       Style="{StaticResource HintLabel}" Margin="0,6,0,0"/>
                        </StackPanel>
                    </Border>

                    <!-- Caixa, Moldura e Prateleiras -->
                    <Border x:Name="card_constr" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="CAIXA, MOLDURA E PRATELEIRAS" Style="{StaticResource SecTitle}"/>
                            <WrapPanel Margin="0,0,0,6">
                                <CheckBox x:Name="chk_caixa" Content="Caixa interna" IsChecked="True" Style="{StaticResource OpcaoPill}" Margin="0,0,8,6"/>
                                <CheckBox x:Name="chk_moldura" Content="Moldura frontal" IsChecked="True" Style="{StaticResource OpcaoPill}" Margin="0,0,8,6"/>
                                <CheckBox x:Name="chk_led" Content="Fita de LED" IsChecked="False" Style="{StaticResource OpcaoPill}" Margin="0,0,0,6"/>
                            </WrapPanel>
                            <Grid>
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Esp. da caixa (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_esp_caixa" Text="1,5"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Esp. do fundo (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_esp_fundo" Text="1,5"/>
                                </StackPanel>
                            </Grid>
                            <Grid Margin="0,8,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Larg. moldura (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_larg_mold" Text="2,5"/>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Projeção (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_proj_mold" Text="1,5"/>
                                </StackPanel>
                                <StackPanel Grid.Column="4">
                                    <TextBlock Text="Borda" Style="{StaticResource FieldLabel}"/>
                                    <ComboBox x:Name="cb_borda" Height="28">
                                        <ComboBoxItem Content="Reta" Tag="reta" IsSelected="True"/>
                                        <ComboBoxItem Content="Rebaixada" Tag="rebaixada"/>
                                    </ComboBox>
                                </StackPanel>
                            </Grid>
                            <Grid Margin="0,8,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="10"/>
                                    <ColumnDefinition Width="*"/>
                                </Grid.ColumnDefinitions>
                                <StackPanel Grid.Column="0">
                                    <TextBlock Text="Prateleiras (0–5)" Style="{StaticResource FieldLabel}"/>
                                    <ComboBox x:Name="cb_qtd_prat" Height="28">
                                        <ComboBoxItem Content="0" Tag="0" IsSelected="True"/>
                                        <ComboBoxItem Content="1" Tag="1"/>
                                        <ComboBoxItem Content="2" Tag="2"/>
                                        <ComboBoxItem Content="3" Tag="3"/>
                                        <ComboBoxItem Content="4" Tag="4"/>
                                        <ComboBoxItem Content="5" Tag="5"/>
                                    </ComboBox>
                                </StackPanel>
                                <StackPanel Grid.Column="2">
                                    <TextBlock Text="Esp. prat. (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_esp_prat" Text="1,5"/>
                                </StackPanel>
                                <StackPanel Grid.Column="4">
                                    <TextBlock Text="Recuo frontal (cm)" Style="{StaticResource FieldLabel}"/>
                                    <TextBox x:Name="txt_recuo_prat" Text="1,0"/>
                                </StackPanel>
                            </Grid>
                        </StackPanel>
                    </Border>

                    <!-- Materiais -->
                    <Border x:Name="card_mats" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="MATERIAIS DO PROJETO (INSTÂNCIA)" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Material da Caixa" Style="{StaticResource FieldLabel}"/>
                            <TextBox x:Name="busca_mat_caixa" Margin="0,0,0,4" ToolTip="Pesquisar material da caixa"/>
                            <ComboBox x:Name="cb_mat_caixa" Height="28" Margin="0,0,0,8"/>

                            <CheckBox x:Name="chk_mesmo_fundo" Content="Fundo com o mesmo material da caixa"
                                      IsChecked="True" Style="{StaticResource OpcaoPill}" Margin="0,0,0,8"/>

                            <StackPanel x:Name="pnl_mat_fundo" Visibility="Collapsed" Margin="0,0,0,8">
                                <TextBlock Text="Material do Fundo" Style="{StaticResource FieldLabel}"/>
                                <TextBox x:Name="busca_mat_fundo" Margin="0,0,0,4"/>
                                <ComboBox x:Name="cb_mat_fundo" Height="28"/>
                            </StackPanel>

                            <TextBlock Text="Material da Moldura" Style="{StaticResource FieldLabel}"/>
                            <TextBox x:Name="busca_mat_mold" Margin="0,0,0,4"/>
                            <ComboBox x:Name="cb_mat_mold" Height="28" Margin="0,0,0,8"/>

                            <TextBlock Text="Material das Prateleiras" Style="{StaticResource FieldLabel}"/>
                            <TextBox x:Name="busca_mat_prat" Margin="0,0,0,4"/>
                            <ComboBox x:Name="cb_mat_prat" Height="28"/>
                        </StackPanel>
                    </Border>

                    <!-- Família -->
                    <Border x:Name="card_fam" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="FAMÍLIA E BIBLIOTECA" Style="{StaticResource SecTitle}"/>
                            <TextBlock Text="Nome da família (.rfa)" Style="{StaticResource FieldLabel}"/>
                            <TextBox x:Name="txt_nome_fam" Margin="0,0,0,8"/>
                            <CheckBox x:Name="chk_bib" Content="Salvar na Biblioteca AutoBIM"
                                      IsChecked="True" Style="{StaticResource OpcaoPill}"/>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>

            <!-- Coluna Direita: Prévia ao vivo + Resumo -->
            <ScrollViewer x:Name="sv_dir" Grid.Column="2" VerticalScrollBarVisibility="Auto">
                <StackPanel>
                    <Border x:Name="card_previa" Style="{StaticResource CardC}">
                        <StackPanel>
                            <DockPanel Margin="0,0,0,8">
                                <Button x:Name="btn_reset_3d" DockPanel.Dock="Right" Content="Resetar"
                                        Style="{StaticResource FloatPillBtn}" Visibility="Collapsed"/>
                                <TextBlock Text="PRÉVIA AO VIVO" Style="{StaticResource SecTitle}" Margin="0" VerticalAlignment="Center"/>
                            </DockPanel>
                            <WrapPanel Margin="0,0,0,8">
                                <Button x:Name="btn_tab_elev" Content="Elevação" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_tab_corte" Content="Corte" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_tab_planta" Content="Planta" Style="{StaticResource PillBtn}"/>
                                <Button x:Name="btn_tab_3d" Content="3D Interativo" Style="{StaticResource PillBtn}"/>
                            </WrapPanel>
                            <Border Height="320" Background="#F8FAFC" BorderBrush="#E2E8F0"
                                    BorderThickness="1" CornerRadius="8" Padding="4" ClipToBounds="True">
                                <Grid>
                                    <Image x:Name="img_previa" Stretch="Uniform" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                                    <Grid x:Name="pnl_3d" Visibility="Collapsed" Background="#F8FAFC">
                                        <Viewport3D x:Name="vp_3d"/>
                                        <Border Background="#CC0F172A" CornerRadius="6" Padding="8,3"
                                                HorizontalAlignment="Center" VerticalAlignment="Bottom"
                                                Margin="0,0,0,6" IsHitTestVisible="False">
                                            <TextBlock Text="Arraste: orbitar · Scroll: zoom · Botão direito: mover"
                                                       FontSize="9.5" Foreground="#F8FAFC"/>
                                        </Border>
                                    </Grid>
                                </Grid>
                            </Border>
                        </StackPanel>
                    </Border>

                    <Border x:Name="card_resumo" Style="{StaticResource CardC}">
                        <StackPanel>
                            <TextBlock Text="VAI SER CRIADO" Style="{StaticResource SecTitle}"/>
                            <TextBlock x:Name="lbl_resumo_nome" Text="" FontSize="12.5" FontWeight="Bold"
                                       Foreground="#0F172A" TextWrapping="Wrap"/>
                            <TextBlock x:Name="lbl_resumo_dims" Text="" FontSize="11.5"
                                       Foreground="#334155" Margin="0,4,0,0" TextWrapping="Wrap"/>
                            <Border x:Name="brd_alerta" Background="#FEF2F2" BorderBrush="#FECACA"
                                    BorderThickness="1" CornerRadius="6" Padding="9,6" Margin="0,8,0,0" Visibility="Collapsed">
                                <TextBlock x:Name="lbl_alerta" Text="" FontSize="11" Foreground="#991B1B" TextWrapping="Wrap"/>
                            </Border>
                            <TextBlock Text="Dica: após inserir na parede, clique em Recortar Nichos ou rode Revestimento e Rodapé → Cortar Revest. e Gesso para abrir o vão nas camadas."
                                       Style="{StaticResource HintLabel}" Margin="0,8,0,0"/>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>
        </Grid>

        <!-- Rodapé -->
        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <DockPanel LastChildFill="False">
                <Button x:Name="btn_recortar" DockPanel.Dock="Left" Content="Recortar Nichos na Vista"
                        Style="{StaticResource SecondaryCta}" MinWidth="168"/>
                <Button x:Name="btn_inserir" DockPanel.Dock="Right" Content="Gerar e Inserir"
                        IsDefault="True" Style="{StaticResource PrimaryCta}" MinWidth="136"/>
                <Button x:Name="btn_carregar" DockPanel.Dock="Right" Content="Gerar e Carregar"
                        Style="{StaticResource SecondaryCta}" Margin="0,0,8,0" MinWidth="136"/>
                <Button x:Name="btn_cancelar" DockPanel.Dock="Right" Content="Cancelar"
                        Style="{StaticResource SecondaryCta}" Margin="0,0,8,0" MinWidth="96"/>
            </DockPanel>
        </Border>
    </Grid>
</Window>""".replace(u"__XAML_OPCAO_C__", uit.XAML_OPCAO_C)


PASSOS_GUIA_NICHOS = [
    ("card_presets", None, u"Presets rápidos",
     u"Escolha um modelo pronto (Box, Vertical, Sala ou Cozinha) para preencher as medidas iniciais."),
    ("card_dims", None, u"Dimensões de instância",
     u"Defina Largura, Altura e Profundidade em cm. Esses parâmetros ficam editáveis por instância no Revit."),
    ("card_constr", None, u"Caixa, moldura e prateleiras",
     u"Ative caixa interna, moldura frontal (reta ou rebaixada), fita de LED e até 5 prateleiras equidistantes."),
    ("card_mats", None, u"Materiais do projeto",
     u"Pesquise e selecione os materiais carregados no projeto para cada parte do nicho."),
    ("card_previa", None, u"Prévia 2D e 3D ao vivo",
     u"Alterne entre Elevação, Corte lateral, Planta baixa e 3D interativo antes de gerar o arquivo .rfa."),
    ("btn_inserir", None, u"Gerar e inserir",
     u"Clique em Gerar e Carregar para apenas carregar ou Gerar e Inserir para já posicionar em uma parede."),
]


def _set_pill_ativo(btn, ativo):
    if btn is None or not HAS_WPF:
        return
    if ativo:
        btn.Background = SolidColorBrush(ColorConverter.ConvertFromString(u"#0284C7"))
        btn.Foreground = SolidColorBrush(ColorConverter.ConvertFromString(u"#FFFFFF"))
        btn.BorderBrush = SolidColorBrush(ColorConverter.ConvertFromString(u"#0284C7"))
    else:
        btn.Background = SolidColorBrush(ColorConverter.ConvertFromString(u"#FFFFFF"))
        btn.Foreground = SolidColorBrush(ColorConverter.ConvertFromString(u"#334155"))
        btn.BorderBrush = SolidColorBrush(ColorConverter.ConvertFromString(u"#CBD5E1"))


class GeradorNichosWindow(object):
    def __init__(self, doc, uidoc, caminho_icone=None):
        self.doc = doc
        self.uidoc = uidoc
        self.modo_previa = u"elevacao"
        self.resultado = None
        self._atualizando = False
        self._nome_editado = False

        self.win = XamlReader.Parse(XAML_NICHOS)
        if caminho_icone is None:
            caminho_icone = os.path.join(
                ng.EXT_ROOT,
                "AutoBIM.tab", "Modelagem.panel", "RevestimentoRodape.pulldown",
                "GeradorNichos.pushbutton", "icon.png",
            )
        uit.aplicar_fonte_janela(self.win)
        uit._aplicar_fundo_janela(self.win)
        self._img_comando = self.win.FindName("img_comando")
        if self._img_comando is not None and caminho_icone and os.path.isfile(caminho_icone):
            self._img_comando.Source = uit._carregar_icone(caminho_icone)

        self._bind_controles()
        self._carregar_materiais()
        self._aplicar_cfg(ng.carregar_preferencias() or ng.obter_preset_nicho("box_padrao"))

        self.ctrl_3d = vp3d.ControladorViewport3D(self.vp_3d, ajustar_bloco=True)
        self.guia = uig.GuiaPassos(self.win, estilos={})

        self._bind_eventos()
        self._atualizar_tudo()

    def _bind_controles(self):
        fn = self.win.FindName
        self.btn_guia = fn("btn_guia")
        self.btn_preset_box = fn("btn_preset_box")
        self.btn_preset_vert = fn("btn_preset_vert")
        self.btn_preset_sala = fn("btn_preset_sala")
        self.btn_preset_coz = fn("btn_preset_coz")

        self.txt_largura = fn("txt_largura")
        self.txt_altura = fn("txt_altura")
        self.txt_prof = fn("txt_prof")
        self.txt_peitoril = fn("txt_peitoril")
        self.txt_parede_ref = fn("txt_parede_ref")

        self.chk_caixa = fn("chk_caixa")
        self.chk_moldura = fn("chk_moldura")
        self.chk_led = fn("chk_led")
        self.txt_esp_caixa = fn("txt_esp_caixa")
        self.txt_esp_fundo = fn("txt_esp_fundo")
        self.txt_larg_mold = fn("txt_larg_mold")
        self.txt_proj_mold = fn("txt_proj_mold")
        self.cb_borda = fn("cb_borda")
        self.cb_qtd_prat = fn("cb_qtd_prat")
        self.txt_esp_prat = fn("txt_esp_prat")
        self.txt_recuo_prat = fn("txt_recuo_prat")

        self.chk_mesmo_fundo = fn("chk_mesmo_fundo")
        self.pnl_mat_fundo = fn("pnl_mat_fundo")

        self.busca_mat_caixa = fn("busca_mat_caixa")
        self.cb_mat_caixa = fn("cb_mat_caixa")
        self.busca_mat_fundo = fn("busca_mat_fundo")
        self.cb_mat_fundo = fn("cb_mat_fundo")
        self.busca_mat_mold = fn("busca_mat_mold")
        self.cb_mat_mold = fn("cb_mat_mold")
        self.busca_mat_prat = fn("busca_mat_prat")
        self.cb_mat_prat = fn("cb_mat_prat")

        self.txt_nome_fam = fn("txt_nome_fam")
        self.chk_bib = fn("chk_bib")

        self.btn_tab_elev = fn("btn_tab_elev")
        self.btn_tab_corte = fn("btn_tab_corte")
        self.btn_tab_planta = fn("btn_tab_planta")
        self.btn_tab_3d = fn("btn_tab_3d")
        self.btn_reset_3d = fn("btn_reset_3d")
        self.img_previa = fn("img_previa")
        self.pnl_3d = fn("pnl_3d")
        self.vp_3d = fn("vp_3d")

        self.lbl_resumo_nome = fn("lbl_resumo_nome")
        self.lbl_resumo_dims = fn("lbl_resumo_dims")
        self.brd_alerta = fn("brd_alerta")
        self.lbl_alerta = fn("lbl_alerta")

        self.btn_cancelar = fn("btn_cancelar")
        self.btn_recortar = fn("btn_recortar")
        self.btn_carregar = fn("btn_carregar")
        self.btn_inserir = fn("btn_inserir")

    def _carregar_materiais(self):
        itens = [u"(Padrão AutoBIM)"] + ng.listar_materiais_projeto(self.doc)
        self._mats = itens
        self.sc_mat_caixa = uis.SearchableCombo(self.cb_mat_caixa, self.busca_mat_caixa, itens)
        self.sc_mat_fundo = uis.SearchableCombo(self.cb_mat_fundo, self.busca_mat_fundo, itens)
        self.sc_mat_mold = uis.SearchableCombo(self.cb_mat_mold, self.busca_mat_mold, itens)
        self.sc_mat_prat = uis.SearchableCombo(self.cb_mat_prat, self.busca_mat_prat, itens)

    def _selecionar_mat(self, sc, nome):
        alvo = unicode(nome or u"").strip().lower()
        if not alvo:
            sc.set_index(0)
            return
        for i, it in enumerate(self._mats):
            if it.lower() == alvo:
                sc.set_index(i)
                return
        sc.set_index(0)

    def _mat_escolhido(self, sc):
        idx = sc.selected_index()
        if idx <= 0:
            return u""
        return sc.selected_text()

    def _aplicar_cfg(self, cfg):
        rec = ng.normalizar_receita_nicho(cfg)
        self._atualizando = True
        try:
            self.txt_largura.Text = ng._fmt_num_nome(rec["largura_cm"])
            self.txt_altura.Text = ng._fmt_num_nome(rec["altura_cm"])
            self.txt_prof.Text = ng._fmt_num_nome(rec["profundidade_cm"])
            self.txt_peitoril.Text = ng._fmt_num_nome(rec["peitoril_cm"])
            self.txt_parede_ref.Text = ng._fmt_num_nome(rec["parede_ref_cm"])

            self.chk_caixa.IsChecked = bool(rec["com_caixa"])
            self.chk_moldura.IsChecked = bool(rec["com_moldura"])
            self.chk_led.IsChecked = bool(rec["com_led"])
            self.txt_esp_caixa.Text = ng._fmt_num_nome(rec["esp_caixa_cm"])
            self.txt_esp_fundo.Text = ng._fmt_num_nome(rec["esp_fundo_cm"])
            self.txt_larg_mold.Text = ng._fmt_num_nome(rec["larg_moldura_cm"])
            self.txt_proj_mold.Text = ng._fmt_num_nome(rec["proj_moldura_cm"])
            self.cb_borda.SelectedIndex = 1 if rec["borda_moldura"] == u"rebaixada" else 0
            self.cb_qtd_prat.SelectedIndex = max(0, min(5, int(rec["qtd_prateleiras"])))
            self.txt_esp_prat.Text = ng._fmt_num_nome(rec["esp_prateleira_cm"])
            self.txt_recuo_prat.Text = ng._fmt_num_nome(rec["recuo_prateleira_cm"])

            self.chk_mesmo_fundo.IsChecked = bool(rec["mesmo_mat_fundo"])
            self.pnl_mat_fundo.Visibility = Visibility.Collapsed if rec["mesmo_mat_fundo"] else Visibility.Visible
            self._selecionar_mat(self.sc_mat_caixa, rec["mat_caixa"])
            self._selecionar_mat(self.sc_mat_fundo, rec["mat_fundo"])
            self._selecionar_mat(self.sc_mat_mold, rec["mat_moldura"])
            self._selecionar_mat(self.sc_mat_prat, rec["mat_prateleira"])
            self.chk_bib.IsChecked = bool(rec["salvar_biblioteca"])
            self.txt_nome_fam.Text = ng.gerar_nome_familia_nicho(rec)
            self._nome_editado = False
        finally:
            self._atualizando = False

    def _ler_cfg(self):
        borda_item = self.cb_borda.SelectedItem
        borda = unicode(borda_item.Tag) if borda_item is not None else u"reta"
        qtd_item = self.cb_qtd_prat.SelectedItem
        qtd_p = int(unicode(qtd_item.Tag)) if qtd_item is not None else 0
        raw = {
            "largura_cm": self.txt_largura.Text,
            "altura_cm": self.txt_altura.Text,
            "profundidade_cm": self.txt_prof.Text,
            "peitoril_cm": self.txt_peitoril.Text,
            "parede_ref_cm": self.txt_parede_ref.Text,
            "com_caixa": bool(self.chk_caixa.IsChecked),
            "esp_caixa_cm": self.txt_esp_caixa.Text,
            "esp_fundo_cm": self.txt_esp_fundo.Text,
            "com_moldura": bool(self.chk_moldura.IsChecked),
            "larg_moldura_cm": self.txt_larg_mold.Text,
            "proj_moldura_cm": self.txt_proj_mold.Text,
            "borda_moldura": borda,
            "qtd_prateleiras": qtd_p,
            "esp_prateleira_cm": self.txt_esp_prat.Text,
            "recuo_prateleira_cm": self.txt_recuo_prat.Text,
            "com_led": bool(self.chk_led.IsChecked),
            "mesmo_mat_fundo": bool(self.chk_mesmo_fundo.IsChecked),
            "mat_caixa": self._mat_escolhido(self.sc_mat_caixa),
            "mat_fundo": self._mat_escolhido(self.sc_mat_fundo),
            "mat_moldura": self._mat_escolhido(self.sc_mat_mold),
            "mat_prateleira": self._mat_escolhido(self.sc_mat_prat),
            "salvar_biblioteca": bool(self.chk_bib.IsChecked),
            "nome_familia": self.txt_nome_fam.Text if self._nome_editado else u"",
        }
        return ng.normalizar_receita_nicho(raw)

    def _bind_eventos(self):
        self.btn_guia.Click += lambda s, e: self.guia.abrir(PASSOS_GUIA_NICHOS)
        self.win.PreviewKeyDown += self._on_keydown

        self.btn_preset_box.Click += lambda s, e: self._usar_preset("box_padrao")
        self.btn_preset_vert.Click += lambda s, e: self._usar_preset("box_vertical")
        self.btn_preset_sala.Click += lambda s, e: self._usar_preset("sala_decorativo")
        self.btn_preset_coz.Click += lambda s, e: self._usar_preset("cozinha_apoio")

        for tb in (
            self.txt_largura, self.txt_altura, self.txt_prof, self.txt_peitoril, self.txt_parede_ref,
            self.txt_esp_caixa, self.txt_esp_fundo, self.txt_larg_mold, self.txt_proj_mold,
            self.txt_esp_prat, self.txt_recuo_prat,
        ):
            tb.TextChanged += self._on_alterado

        self.txt_nome_fam.TextChanged += self._on_nome_editado
        for chk in (self.chk_caixa, self.chk_moldura, self.chk_led, self.chk_bib):
            chk.Checked += self._on_alterado
            chk.Unchecked += self._on_alterado

        self.chk_mesmo_fundo.Checked += self._on_toggle_fundo
        self.chk_mesmo_fundo.Unchecked += self._on_toggle_fundo
        self.cb_borda.SelectionChanged += self._on_alterado
        self.cb_qtd_prat.SelectionChanged += self._on_alterado

        self.btn_tab_elev.Click += lambda s, e: self._mudar_aba(u"elevacao")
        self.btn_tab_corte.Click += lambda s, e: self._mudar_aba(u"corte")
        self.btn_tab_planta.Click += lambda s, e: self._mudar_aba(u"planta")
        self.btn_tab_3d.Click += lambda s, e: self._mudar_aba(u"3d")
        self.btn_reset_3d.Click += lambda s, e: self.ctrl_3d.resetar_camera()

        self.btn_cancelar.Click += lambda s, e: self.win.Close()
        self.btn_recortar.Click += self._on_recortar_vista
        self.btn_carregar.Click += lambda s, e: self._confirmar(inserir=False)
        self.btn_inserir.Click += lambda s, e: self._confirmar(inserir=True)

    def _on_keydown(self, sender, args):
        if self.guia is not None and self.guia.camada is not None:
            try:
                self.guia.tratar_tecla(args)
                return
            except Exception:
                pass
        if args.Key == Key.Escape:
            self.win.Close()
            args.Handled = True

    def _usar_preset(self, preset_id):
        self._aplicar_cfg(ng.obter_preset_nicho(preset_id))
        self._atualizar_tudo()

    def _on_toggle_fundo(self, sender, args):
        self.pnl_mat_fundo.Visibility = Visibility.Collapsed if self.chk_mesmo_fundo.IsChecked else Visibility.Visible
        self._on_alterado(sender, args)

    def _on_nome_editado(self, sender, args):
        if not self._atualizando:
            self._nome_editado = True

    def _on_alterado(self, sender, args):
        if self._atualizando:
            return
        self._atualizar_tudo()

    def _mudar_aba(self, modo):
        self.modo_previa = modo
        self._atualizar_tudo()

    def _atualizar_tudo(self):
        rec = self._ler_cfg()
        geom = ng.calcular_geometria_nicho(rec)

        if not self._nome_editado:
            self._atualizando = True
            try:
                self.txt_nome_fam.Text = ng.gerar_nome_familia_nicho(rec)
            finally:
                self._atualizando = False

        _set_pill_ativo(self.btn_tab_elev, self.modo_previa == u"elevacao")
        _set_pill_ativo(self.btn_tab_corte, self.modo_previa == u"corte")
        _set_pill_ativo(self.btn_tab_planta, self.modo_previa == u"planta")
        _set_pill_ativo(self.btn_tab_3d, self.modo_previa == u"3d")

        if self.modo_previa == u"3d":
            self.img_previa.Visibility = Visibility.Collapsed
            self.pnl_3d.Visibility = Visibility.Visible
            self.btn_reset_3d.Visibility = Visibility.Visible
            solidos_raw = ng.gerar_solidos_3d_nicho(rec, incluir_parede_ref=True)
            cena = [
                {
                    "posicoes": pos,
                    "indices": idx,
                    "rgb": cor,
                    "alpha": int(max(0, min(255, round(float(op) * 255.0)))),
                }
                for (pos, idx, cor, op) in solidos_raw
            ]
            self.ctrl_3d.definir_cena(cena)
        else:
            self.pnl_3d.Visibility = Visibility.Collapsed
            self.btn_reset_3d.Visibility = Visibility.Collapsed
            self.img_previa.Visibility = Visibility.Visible
            self.img_previa.Source = npv.renderizar_previa_nicho(rec, modo=self.modo_previa)

        self.lbl_resumo_nome.Text = rec["nome_familia"]
        v_int = geom["vao_int"]
        self.lbl_resumo_dims.Text = (
            u"Vão interno livre: %s × %s × %s cm  |  Prateleiras: %d\n"
            u"Parâmetros editáveis por Instância no Revit."
        ) % (
            ng._fmt_num_nome(v_int["larg_int_cm"]),
            ng._fmt_num_nome(v_int["alt_int_cm"]),
            ng._fmt_num_nome(v_int["prof_int_cm"]),
            rec["qtd_prateleiras"],
        )

        if geom["alertas"]:
            self.lbl_alerta.Text = u"\n".join(geom["alertas"])
            self.brd_alerta.Visibility = Visibility.Visible
        else:
            self.brd_alerta.Visibility = Visibility.Collapsed

        self.btn_carregar.IsEnabled = bool(geom["valido"])
        self.btn_inserir.IsEnabled = bool(geom["valido"])

    def _on_recortar_vista(self, sender, args):
        if self.doc is None or getattr(self.doc, "ActiveView", None) is None:
            return
        res = ng.aplicar_corte_nichos_na_vista(self.doc, self.doc.ActiveView)
        if forms is not None:
            forms.alert(
                u"Recorte concluído na vista ativa.\nNovos cortes aplicados: %d\nJá recortados: %d"
                % (res.get("cortados", 0), res.get("ja_ok", 0)),
                title=u"Gerador de Nichos",
            )

    def _confirmar(self, inserir=True):
        rec = self._ler_cfg()
        ng.salvar_preferencias(rec)
        self.resultado = {"cfg": rec, "inserir": bool(inserir)}
        self.win.DialogResult = True
        self.win.Close()

    def show_dialog(self):
        self.win.ShowDialog()
        return self.resultado


def run(doc, uidoc, view=None):
    if not HAS_WPF:
        if forms is not None:
            forms.alert(u"Interface WPF indisponível neste ambiente.", title=u"Gerador de Nichos")
        return None

    try:
        janela = GeradorNichosWindow(doc, uidoc)
        resp = janela.show_dialog()
        if not resp:
            return None

        res = ng.construir_familia_nicho_revit(doc, resp["cfg"])
        if not res.get("ok"):
            if forms is not None:
                forms.alert(res.get("error") or u"Falha ao gerar o nicho.", title=u"Gerador de Nichos")
            return res

        if resp.get("inserir") and res.get("symbol") is not None and uidoc is not None:
            try:
                uidoc.PostRequestForElementTypePlacement(res["symbol"])
            except Exception:
                if forms is not None:
                    forms.alert(
                        u"Família '%s' carregada com sucesso!\nUse Componentes para inseri-la na parede."
                        % res["nome_familia"],
                        title=u"Gerador de Nichos",
                    )
        elif forms is not None:
            forms.alert(
                u"Família '%s' criada e carregada com sucesso!" % res["nome_familia"],
                title=u"Gerador de Nichos",
            )
        return res
    except Exception:
        if forms is not None:
            forms.alert(traceback.format_exc(), title=u"Erro no Gerador de Nichos")
        return None

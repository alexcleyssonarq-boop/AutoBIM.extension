# -*- coding: utf-8 -*-
"""Prévia de quantitativos e exportação de orçamento em CSV."""
from Snippets import _orcamento as orc
from Snippets import _sinapi as sinapi
from Snippets import _ui_theme as tema

XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Quantitativos e Orçamento"
 Width="1050" Height="720" MinWidth="790" MinHeight="580" WindowStartupLocation="CenterScreen">
 <Window.Resources>""" + tema.XAML_RESOURCES_AUTOBIM + u"""</Window.Resources>
 <DockPanel Margin="16">
  <StackPanel DockPanel.Dock="Top">
   <TextBlock Text="Acabamentos detectados em ambientes delimitados. A prévia indica medidas sem atribuição ou sem preço."
              TextWrapping="Wrap" Margin="0,0,0,10"/>
   <WrapPanel>
    <TextBlock Text="Fase" VerticalAlignment="Center"/>
    <ComboBox x:Name="fase" Width="180" Margin="6,0,12,0"/>
    <TextBlock Text="Agrupar por" VerticalAlignment="Center"/>
    <ComboBox x:Name="grupo" Width="130" Margin="6,0,12,0"/>
    <TextBlock Text="Perda (%)" VerticalAlignment="Center"/>
    <TextBox x:Name="perda" Width="55" Margin="6,0,12,0" Text="0"/>
    <Button x:Name="calcular" Content="Calcular" Style="{StaticResource PrimaryCta}"/>
   </WrapPanel>
   <WrapPanel Margin="0,10,0,0">
    <Button x:Name="precos" Content="Importar preços CSV" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="modelo" Content="Salvar modelo de preços" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="avisos" Content="Ver avisos" IsEnabled="False" Style="{StaticResource SecondaryCta}"/>
   </WrapPanel>
   <WrapPanel Margin="0,8,0,0">
    <Button x:Name="importar_sinapi" Content="Importar ZIP SINAPI" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="escolher_base" Content="Bases salvas" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <Button x:Name="buscar_caixa" Content="Consultar CAIXA" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
    <CheckBox x:Name="mensal" Content="Consultar mensalmente ao abrir" VerticalAlignment="Center"/>
   </WrapPanel>
   <TextBlock x:Name="referencia" Text="Nenhuma base SINAPI ativa." TextWrapping="Wrap" Margin="0,6,0,0"/>
   <TextBlock x:Name="resumo" Text="Calcule para revisar os quantitativos." TextWrapping="Wrap" Margin="0,10,0,8"/>
  </StackPanel>
  <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,12,0,0">
   <Button x:Name="fechar" Content="Fechar" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="desvincular" Content="Remover vínculo" IsEnabled="False"
           Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="vincular" Content="Vincular composição" IsEnabled="False"
           Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
   <Button x:Name="exportar" Content="Exportar planilha CSV" Style="{StaticResource PrimaryCta}" IsEnabled="False"/>
  </StackPanel>
  <ListBox x:Name="resultados" ScrollViewer.HorizontalScrollBarVisibility="Disabled"
           AutomationProperties.Name="Quantitativos e orçamento calculados"/>
 </DockPanel>
</Window>"""


def criar_janela(doc):
    import datetime
    import io
    import os
    import threading
    from System import Action
    from Autodesk.Revit.DB import BuiltInParameter
    from System.Windows import TextWrapping
    from System.Windows.Controls import TextBlock
    from System.Windows.Markup import XamlReader
    from pyrevit import forms

    win = XamlReader.Parse(XAML)
    tema.padronizar_janela(win, (
        ("fase", u"Escolha o escopo", u"Defina a fase, o agrupamento e o percentual de perdas."),
        ("precos", u"Importe preços", u"Use o modelo CSV para ligar cada tipo e unidade a uma composição ou preço próprio."),
        ("resultados", u"Revise o orçamento", u"Confira as medidas, os itens sem preço e os avisos antes de exportar."),
    ))
    fase, grupo, perda, resumo, resultados, exportar, avisos = (
        win.FindName(nome) for nome in ("fase", "grupo", "perda", "resumo", "resultados", "exportar", "avisos"))
    fases = list(doc.Phases)
    atual = doc.ActiveView.get_Parameter(BuiltInParameter.VIEW_PHASE) if doc.ActiveView else None
    for item in fases:
        fase.Items.Add(item.Name)
    fase.SelectedIndex = next((i for i, p in enumerate(fases) if atual and p.Id == atual.AsElementId()), len(fases) - 1)
    grupo.Items.Add(u"Ambiente")
    grupo.Items.Add(u"Pavimento")
    grupo.SelectedIndex = 0
    estado = {"precos": {}, "linhas": [], "avisos": [], "base": None, "consultando": False}
    try:
        prefs = sinapi.preferencias()
    except (IOError, OSError, ValueError):
        prefs = {}
    referencia = win.FindName("referencia")
    mensal = win.FindName("mensal")
    mensal.IsChecked = bool(prefs.get("mensal"))
    btn_buscar = win.FindName("buscar_caixa")
    btn_vincular = win.FindName("vincular")
    btn_remover = win.FindName("desvincular")
    fechado = []
    win.Closed += lambda sender, args: fechado.append(True)

    def guardar_config():
        try:
            sinapi.salvar_preferencias(prefs)
        except (IOError, OSError, ValueError) as erro:
            forms.alert(u"Não foi possível salvar as preferências SINAPI. {}".format(erro))

    def ativar_base(base, caminho):
        estado["base"] = base
        prefs["base"] = os.path.basename(caminho)
        referencia.Text = u"SINAPI {} · {} · {} · {} composições".format(
            base["mes"], base["uf"], sinapi.REGIMES[base["regime"]], len(base["itens"]))
        guardar_config()
        invalidar()

    def importar_sinapi(sender, args):
        caminho = forms.pick_file(file_ext="zip", title=u"Selecione o ZIP mensal XLSX da CAIXA")
        if not caminho:
            return
        try:
            opcoes = sinapi.opcoes(caminho)
            meses = sorted({meta["mes"] for meta in opcoes.values()})
            mes = forms.SelectFromList.show(meses, title=u"Mês de referência do ZIP")
            if not mes:
                return
            regimes = {sinapi.REGIMES[k]: k for k, meta in opcoes.items() if meta["mes"] == mes}
            rotulo = forms.SelectFromList.show(sorted(regimes), title=u"Regime de encargos")
            if not rotulo:
                return
            regime = regimes[rotulo]
            uf = forms.SelectFromList.show(sorted(opcoes[regime]["ufs"]), title=u"Unidade da Federação")
            if uf:
                base = sinapi.carregar_base(caminho, uf, regime, mes)
                ativar_base(base, sinapi.guardar_base(base))
        except Exception as erro:
            forms.alert(u"Falha ao importar o ZIP SINAPI. {}".format(erro))

    def escolher_base(sender, args):
        bases = {os.path.basename(c): c for c in sinapi.bases_locais()}
        escolhido = forms.SelectFromList.show(sorted(bases, reverse=True), title=u"Bases SINAPI salvas") if bases else None
        if escolhido:
            try:
                ativar_base(sinapi.ler_base(bases[escolhido]), bases[escolhido])
            except (IOError, OSError, ValueError) as erro:
                forms.alert(u"Não foi possível abrir a base. {}".format(erro))
        elif not bases:
            forms.alert(u"Importe um ZIP oficial para adicionar a primeira base.")

    def consultar(sender=None, args=None):
        base = estado["base"]
        if estado["consultando"]:
            return
        if not base:
            if sender is not None:
                forms.alert(u"Importe uma base inicial para definir a UF e o regime.")
            return
        estado["consultando"] = True
        btn_buscar.IsEnabled = False
        prefs["ultima_consulta"] = datetime.date.today().isoformat()
        guardar_config()
        anterior = referencia.Text
        referencia.Text = anterior + u" · Consultando a CAIXA…"

        def worker():
            nova, caminho, erro = None, None, None
            try:
                nova = sinapi.consultar_caixa(base["uf"], base["regime"], base["mes"])
                if nova:
                    caminho = sinapi.guardar_base(nova)
            except Exception as exc:
                erro = exc

            def atualizar():
                if fechado:
                    return
                estado["consultando"] = False
                btn_buscar.IsEnabled = True
                if estado["base"] is not base:
                    return
                if erro is not None:
                    referencia.Text = anterior + u" · Consulta indisponível. Você pode importar o ZIP."
                    referencia.ToolTip = str(erro)
                elif nova:
                    ativar_base(nova, caminho)
                else:
                    referencia.Text = anterior + u" · Base já atualizada."
            win.Dispatcher.BeginInvoke(Action(atualizar))

        thread = threading.Thread(target=worker)
        thread.daemon = True
        thread.start()

    def consulta_pendente():
        base = estado["base"]
        hoje = datetime.date.today()
        anterior = hoje.replace(day=1) - datetime.timedelta(days=1)
        if not base or prefs.get("ultima_consulta") == hoje.isoformat():
            return False
        mes, ano = base["mes"].split("/")
        return (int(ano), int(mes)) < (anterior.year, anterior.month)

    def alternar_mensal(sender, args):
        prefs["mensal"] = bool(mensal.IsChecked)
        guardar_config()
        if mensal.IsChecked and consulta_pendente():
            consultar(sender, args)

    def invalidar(sender=None, args=None):
        estado["linhas"] = []
        estado["avisos"] = []
        resultados.Items.Clear()
        exportar.IsEnabled = False
        avisos.IsEnabled = False
        resumo.Text = u"Calcule com as opções atuais. {} composição(ões) carregada(s).".format(len(estado["precos"]))

    def calcular(sender, args):
        invalidar()
        if fase.SelectedIndex < 0:
            return
        try:
            percentual = orc.numero(perda.Text)
            registros, ocorrencias = orc.coletar(doc, fases[fase.SelectedIndex].Id)
            precos_sinapi = {}
            base = estado["base"]
            if base:
                for chave in {(r["categoria"], r["tipo_uid"], r["unidade"]) for r in registros if r["tipo_uid"]}:
                    cat, uid, unidade = chave
                    tipo = doc.GetElement(uid)
                    codigo = sinapi.codigos(tipo).get(cat) if tipo is not None else None
                    if codigo:
                        preco = sinapi.preco_vinculado(base, codigo, unidade)
                        precos_sinapi[chave] = preco or dict(codigo=codigo, situacao=u"Código ausente ou unidade incompatível")
                        if preco is not None and preco["preco_unitario"] is None:
                            preco["situacao"] = u"Composição sem custo publicado"
            linhas = orc.consolidar(registros, grupo.SelectedIndex == 1, percentual, estado["precos"], precos_sinapi)
        except Exception as erro:
            forms.alert(u"Não foi possível calcular. {}".format(erro))
            return
        estado["linhas"], estado["avisos"] = linhas, ocorrencias
        for item in linhas:
            texto = TextBlock()
            texto.TextWrapping = TextWrapping.Wrap
            previsto = orc.decimal_br(item["quantidade_com_perda"])
            subtotal = orc.decimal_br(item["subtotal"], 2)
            texto.Text = u"{} · {} · {}\n{} {} · {}{}".format(
                item["grupo"], orc.ROTULOS[item["categoria"]], item["tipo"],
                previsto or u"—", item["unidade"], item["situacao"],
                u" · R$ " + subtotal if subtotal else u"")
            ids = u", ".join(str(eid) for eid in item["ids_elementos"])
            texto.ToolTip = u"IDs no modelo: {}\nComposição: {}\nFonte: {}".format(
                ids, item["codigo"] or u"—", item["fonte"] or u"—")
            resultados.Items.Add(texto)
        total = sum(item["subtotal"] for item in linhas if item["subtotal"] is not None)
        contagem = sum(1 for item in linhas if item["subtotal"] is None)
        resumo.Text = u"{} linha(s) · Total dos itens orçados R$ {} · {} sem subtotal · {} aviso(s)".format(
            len(linhas), orc.decimal_br(total, 2), contagem, len(ocorrencias))
        exportar.IsEnabled = bool(linhas)
        avisos.IsEnabled = bool(ocorrencias)

    def importar(sender, args):
        caminho = forms.pick_file(file_ext="csv", title=u"Selecione uma tabela de preços")
        if caminho:
            try:
                estado["precos"] = orc.ler_precos(caminho)
                invalidar()
            except (IOError, OSError, ValueError) as erro:
                forms.alert(u"Não foi possível importar a tabela. {}".format(erro))

    def modelo(sender, args):
        caminho = forms.save_file(file_ext="csv", default_name="AutoBIM-Modelo-Precos.csv")
        if caminho:
            try:
                with io.open(caminho, "w", encoding="utf-8-sig") as arquivo:
                    arquivo.write(u";".join(orc.CAMPOS_PRECO) + u"\n")
                forms.alert(u"Use m2 para piso, forro e revestimento, e m para rodapé. Copie o nome do tipo do relatório.")
            except (IOError, OSError) as erro:
                forms.alert(u"Não foi possível salvar o modelo. {}".format(erro))

    def salvar(sender, args):
        caminho = forms.save_file(file_ext="csv", default_name="AutoBIM-Orcamento.csv")
        if caminho:
            try:
                orc.exportar_csv(caminho, estado["linhas"], doc.Title, fases[fase.SelectedIndex].Name)
                forms.alert(u"Planilha exportada.")
            except (IOError, OSError) as erro:
                forms.alert(u"Não foi possível exportar. {}".format(erro))

    def selecionado():
        i = resultados.SelectedIndex
        if 0 <= i < len(estado["linhas"]):
            item = estado["linhas"][i]
            if item["tipo_uid"]:
                return item
        return None

    def atualizar_vinculo(sender, args):
        item = selecionado()
        btn_vincular.IsEnabled = bool(item and estado["base"])
        btn_remover.IsEnabled = bool(item)

    def gravar_vinculo(item, codigo):
        tipo = doc.GetElement(item["tipo_uid"])
        if tipo is None:
            forms.alert(u"O tipo não está mais disponível. Recalcule os quantitativos.")
            return
        anterior = sinapi.codigos(tipo).get(item["categoria"]) or u"sem vínculo"
        novo = codigo or u"sem vínculo"
        msg = u"Tipo: {}\nCategoria: {}\nCódigo atual: {}\nNovo código: {}\nGravar no tipo do projeto?".format(
            item["tipo"], orc.ROTULOS[item["categoria"]], anterior, novo)
        if forms.alert(msg, title=u"Confirmar vínculo SINAPI", yes=True, no=True, ok=False):
            try:
                sinapi.vincular(doc, tipo, item["categoria"], codigo)
                calcular(None, None)
            except Exception as erro:
                forms.alert(u"Não foi possível salvar o vínculo. {}".format(erro))

    def vincular(sender, args):
        item = selecionado()
        base = estado["base"]
        if item is None or not base:
            return
        termo = forms.ask_for_string(prompt=u"Informe o código ou termos da descrição.", title=u"Buscar composição SINAPI")
        if not termo or not termo.strip():
            return
        palavras = termo.upper().split()
        opcoes = {}
        for codigo, entrada in sorted(base["itens"].items()):
            if entrada["unidade"] != item["unidade"]:
                continue
            if not all(p in u"{} {}".format(codigo, entrada["descricao"]).upper() for p in palavras):
                continue
            rotulo = u"{} · {} · {}".format(codigo, entrada["descricao"],
                                          u"R$ " + entrada["custo"] if entrada["custo"] else u"Sem custo")
            opcoes[rotulo] = codigo
            if len(opcoes) > 200:
                forms.alert(u"Mais de 200 composições encontradas. Refine a busca.")
                return
        if not opcoes:
            forms.alert(u"Nenhuma composição encontrada com a unidade do tipo.")
            return
        escolha = forms.SelectFromList.show(sorted(opcoes), title=u"Vincular composição SINAPI")
        if escolha:
            gravar_vinculo(item, opcoes[escolha])

    def remover(sender, args):
        item = selecionado()
        if item:
            gravar_vinculo(item, None)

    def carregar_preferida(sender, args):
        win.Loaded -= carregar_preferida
        nome = prefs.get("base", "")
        caminhos = {os.path.basename(c): c for c in sinapi.bases_locais()}
        if nome in caminhos:
            try:
                ativar_base(sinapi.ler_base(caminhos[nome]), caminhos[nome])
            except (IOError, OSError, ValueError):
                referencia.Text = u"Base SINAPI anterior indisponível."
        if mensal.IsChecked and consulta_pendente():
            consultar()

    win.Loaded += carregar_preferida
    win.FindName("importar_sinapi").Click += importar_sinapi
    win.FindName("escolher_base").Click += escolher_base
    btn_buscar.Click += consultar
    mensal.Checked += alternar_mensal
    mensal.Unchecked += alternar_mensal
    resultados.SelectionChanged += atualizar_vinculo
    btn_vincular.Click += vincular
    btn_remover.Click += remover
    fase.SelectionChanged += invalidar
    grupo.SelectionChanged += invalidar
    perda.TextChanged += invalidar
    win.FindName("calcular").Click += calcular
    win.FindName("precos").Click += importar
    win.FindName("modelo").Click += modelo
    win.FindName("fechar").Click += lambda sender, args: win.Close()
    avisos.Click += lambda sender, args: forms.SelectFromList.show(estado["avisos"], title=u"Avisos da medição")
    exportar.Click += salvar
    return win


def executar():
    from pyrevit import forms, revit
    if revit.doc is None or revit.doc.IsFamilyDocument:
        forms.alert(u"Abra um projeto para calcular os acabamentos.")
        return
    criar_janela(revit.doc).ShowDialog()

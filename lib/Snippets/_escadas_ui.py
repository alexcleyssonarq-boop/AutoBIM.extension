# -*- coding: utf-8 -*-
"""Dois comandos de tipos, com uma única janela de configuração e prévia."""
from Snippets import _escadas as motor
from Snippets import _escadas_api as api
from Snippets import _escadas_preview as preview
from Snippets import _escadas_modelar as modelar
from Snippets import _escadas_presets as presets
from Snippets import _escadas_selecao as selecao_guarda
from Snippets import _ui_search as uis
from Snippets import _ui_theme as tema


ESCADA = (
    ("desnivel", u"Desnível", "300"), ("largura", u"Largura mín.", "120"),
    ("n", u"Espelhos (qtd.)", ""), ("piso", u"Piso útil", ""),
    ("esp_piso", u"Esp. piso", "3"), ("esp_espelho", u"Esp. espelho", "2"),
    ("nariz", u"Nariz (0=sem)", "1,5"), ("patamar", u"Patamar", "15"))
GUARDA = (
    ("topo", u"Alt. topo", "110"), ("travessas", u"Travessas", "0"),
    ("alto", u"Corrimão sup.", "92"), ("baixo", u"Corrimão inf.", "70"),
    ("inicio", u"Ext. inicial", "30"), ("fim", u"Ext. final", "30"),
    ("diametro", u"Diâm. / larg.", "4"), ("altura_secao", u"Alt. seção", "4"),
    ("folga", u"Folga livre", "4"))
MATERIAIS = {"escada": (("piso", u"Piso e nariz"), ("espelho", u"Espelho"), ("patamar", u"Patamar")),
             "guarda": (("barra", u"Topo, corrimãos e travessas"),)}


def _card(titulo, corpo, ultimo=False):
    margem = u"0,0,0,0" if ultimo else u"0,0,0,6"
    return (u'<Border Style="{StaticResource Card}" Padding="10,7" Margin="' + margem + u'"><StackPanel>'
            u'<TextBlock Style="{StaticResource SecTitle}" Margin="0,0,0,4" Text="' + titulo + u'"/>' +
            corpo + u'</StackPanel></Border>')


def _campo(chave, rotulo, valor=None, margem=u"0,0,6,4"):
    if valor is None:
        ctrl_xml = u'<ComboBox x:Name="ab_' + chave + u'" Height="24" Padding="5,1" VerticalContentAlignment="Center"/>'
    else:
        ctrl_xml = (u'<TextBox Text="' + valor + u'" x:Name="ab_' + chave +
                    u'" Height="24" Padding="5,0" VerticalContentAlignment="Center"/>')
    return (u'<StackPanel Margin="' + margem + u'"><TextBlock Style="{StaticResource FieldLabel}" FontSize="11" '
            u'Margin="0,0,0,2" Text="' + rotulo + u'"/>' + ctrl_xml + u'</StackPanel>')


def _grade(campos, colunas=2):
    return (u'<UniformGrid Columns="{}" Margin="0,0,-6,0">'.format(colunas) +
            u"".join(_campo(*c) for c in campos) + u'</UniformGrid>')


def _dica(texto):
    return u'<TextBlock Style="{StaticResource HintLabel}" FontSize="10" Margin="0,1,0,0" Text="' + texto + u'"/>'


def janela(modo):
    esc = modo == "escada"
    titulo = u"Tipos de escada" if esc else u"Guarda-corpos e corrimãos"
    geral = (_grade([("base", u"Tipo de origem"), ("acao", u"Operação")], 2) +
             _campo("nome", u"Nome do novo tipo",
                    u"AutoBIM - Escada" if esc else u"AutoBIM - Guarda-corpo", margem=u"0,0,0,2"))
    if esc:
        medidas = (_grade([("layout", u"Traçado em planta"), ("giro", u"Giro 2º lance"),
                           ("fonte", u"Origem do desnível")], 3) +
                   _grade([("de", u"Nível inferior"), ("ate", u"Nível superior"), ESCADA[0]], 3) +
                   _grade(ESCADA[1:4], 3) +
                   _dica(u"Deixe espelhos e piso em branco para calcular automaticamente."))
        opcoes = (_grade(ESCADA[4:], 4) +
                  _dica(u"Espessura e material do patamar valem para bases monolíticas."))
        mat_corpo = (_grade([("mat_piso", u"Piso e nariz"), ("mat_espelho", u"Espelho")], 2) +
                     _campo("mat_patamar", u"Patamar", margem=u"0,0,0,2"))
        legenda = (u"Amostra de até 5 pisos e patamar • cm. NBR 9077:2025 e 9050:2020. "
                   u"Confira a rota, a largura de saída e os patamares no projeto.")
    else:
        medidas = (_grade([("preset", u"Preenchimento"), GUARDA[0], GUARDA[1]], 3) +
                   _grade(GUARDA[2:6], 4) +
                   _dica(u"Corrimãos dos dois lados. Extensões com retorno ao poste."))
        opcoes = (_grade([("secao", u"Seção das barras")] + list(GUARDA[6:]), 4) +
                  _dica(u"A seção vale para todas as barras. Travessas substituem a base; montantes seguem o tipo."))
        mat_corpo = _campo("mat_barra", u"Topo, corrimãos e travessas", margem=u"0,0,0,2")
        legenda = (u"Cotas em cm. NBR 9050:2020. Verifique continuidade, "
                   u"retornos, ancoragem e proteção contra quedas no projeto.")
    selecao_xaml = u"" if esc else (
        u'<StackPanel x:Name="ab_alvos" Visibility="Collapsed">' +
        _card(u"GUARDA-CORPOS AFETADOS",
              u'<TextBlock x:Name="ab_contagem" Style="{StaticResource HintLabel}" TextWrapping="Wrap"/>'
              u'<ListBox x:Name="ab_lista_alvos" MaxHeight="106" Margin="0,4,0,0"'
              u' AutomationProperties.Name="Guarda-corpos e tipos atuais"/>') + u'</StackPanel>')
    conteudo = (_card(u"TIPO DO PROJETO", geral) + selecao_xaml +
                _card(u"DIMENSIONAMENTO  ·  cm", medidas) +
                _card(u"PERFIS  ·  cm", opcoes) +
                _card(u"MATERIAIS", mat_corpo, ultimo=True))
    return tema.montar_janela_duas_colunas_xaml(
        titulo, titulo, u"Configure um tipo para usar nas ferramentas nativas do Revit.",
        conteudo, u"Criar tipo", largura=900, altura=600, largura_preview=360,
        legenda_preview=legenda, com_3d=True)


def executar(modo):
    from pyrevit import DB, forms, revit
    from System.Windows import Visibility
    from Autodesk.Revit.DB.Architecture import StairsType, RailingType
    doc = revit.doc
    if doc is None or doc.IsFamilyDocument:
        return forms.alert(u"Abra um projeto do Revit.")
    esc = modo == "escada"
    classe = StairsType if esc else RailingType

    def nome(item):
        return DB.Element.Name.GetValue(item)

    bases = sorted(DB.FilteredElementCollector(doc).OfClass(classe), key=nome)
    if not bases:
        return forms.alert(u"Carregue pelo menos um tipo compatível no projeto.")
    materiais = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Material), key=nome)
    niveis = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level),
                    key=lambda nivel: nivel.ProjectElevation) if esc else []
    alvos, ignorados = ([], 0) if esc else selecao_guarda.inspecionar(
        DB, doc, revit.uidoc.Selection.GetElementIds())
    campos = ESCADA if esc else GUARDA
    win = forms.WPFWindow(janela(modo), literal_string=True)
    from Snippets._ui_theme import padronizar_janela
    padronizar_janela(win, (
        ("ab_acao", u"Escolha a operação", u"Defina a operação disponível para o tipo do projeto."),
        ("ab_layout", u"Defina o traçado", u"Escolha a forma da escada e a origem do desnível."),
        ("ab_preset", u"Configure o preenchimento", u"Escolha o preenchimento e revise alturas e extensões."),
        ("ab_lista_alvos", u"Revise a seleção", u"Confira os guarda-corpos e os tipos atuais antes de aplicar."),
    ))

    def ctrl(chave):
        return win.FindName("ab_" + chave)

    def preencher(chave, itens, indice=0):
        caixa = ctrl(chave)
        for item in itens:
            caixa.Items.Add(item)
        if caixa.Items.Count:
            caixa.SelectedIndex = min(indice, caixa.Items.Count - 1)

    busca_base = uis.SearchableCombo.attach_auto(
        ctrl("base"),
        [nome(b) for b in bases],
        placeholder=u"Pesquisar tipo base...",
        initial_index=0,
    )
    preencher("acao", [u"Duplicar tipo", u"Editar selecionado"] +
              ([u"Modelar entre níveis"] if esc else [u"Aplicar à seleção"]))
    itens_mat = [u"Manter material da base"] + [nome(m) for m in materiais]
    buscas_mat = {}
    for k, _ in MATERIAIS[modo]:
        buscas_mat[k] = uis.SearchableCombo.attach_auto(
            ctrl("mat_" + k),
            itens_mat,
            placeholder=u"Pesquisar material...",
            initial_index=0,
        )
    if esc:
        preencher("layout", [u"Reta", u"L", u"U"])
        preencher("giro", [u"Esquerda", u"Direita"])
        preencher("fonte", [u"Manual"] + ([u"Entre níveis"] if len(niveis) > 1 else []))
        preencher("de", [nome(n) for n in niveis])
        preencher("ate", [nome(n) for n in niveis], 1)
    else:
        preencher("preset", [u"Base e travessas horizontais", u"Montantes metálicos", u"Vidro modular"])
        preencher("secao", [u"Circular", u"Retangular"])
        for ident, atual in alvos:
            ctrl("lista_alvos").Items.Add(u"ID {}  ·  {}".format(ident, atual))
        if alvos:
            ctrl("contagem").Text = u"{} guarda-corpo(s) receberão o novo tipo.".format(len(alvos))
            if ignorados:
                ctrl("contagem").Text += u" {} outro(s) elemento(s) fora da operação.".format(ignorados)
        else:
            ctrl("contagem").Text = u"Feche a janela e selecione guarda-corpos no projeto para usar esta operação."
    ok = win.FindName("btn_ok")

    def base():
        idx = busca_base.selected_index()
        return bases[idx] if 0 <= idx < len(bases) else None

    rascunho = {}

    def ler_tipo(sender, evento):
        if ctrl("acao").SelectedIndex != 1:
            if rascunho:
                for chave, texto in rascunho["campos"].items():
                    ctrl(chave).Text = texto
                for chave, indice in rascunho["listas"].items():
                    if chave.startswith("mat_"):
                        buscas_mat[chave[4:]].set_index(indice)
                    else:
                        ctrl(chave).SelectedIndex = indice
                rascunho.clear()
            return
        if base() is None:
            return
        if not rascunho:
            listas = ["mat_" + k for k, _ in MATERIAIS[modo]]
            listas += ["fonte", "de", "ate"] if esc else ["secao"]
            rascunho["listas"] = {
                k: (buscas_mat[k[4:]].selected_index() if k.startswith("mat_") else ctrl(k).SelectedIndex)
                for k in listas
            }
            rascunho["campos"] = {k: ctrl(k).Text for k, _, _ in campos}
        valores = api.dimensoes(doc, base(), modo)
        if not esc:
            ctrl("secao").SelectedIndex = int(valores.get("retangular", False))
        for chave, _, padrao in campos:
            if chave not in ("desnivel", "n"):
                valor = valores.get(chave, padrao)
                ctrl(chave).Text = (u"{:.8g}".format(valor) if isinstance(valor, float)
                                    else unicode(valor)).replace(".", ",")
        for chave, _ in MATERIAIS[modo]:
            buscas_mat[chave].set_index(0)

    def aplicar_selecao():
        return not esc and ctrl("acao").SelectedIndex == 2

    def habilitar(sender=None, evento=None):
        editar = ctrl("acao").SelectedIndex == 1
        inserir = esc and ctrl("acao").SelectedIndex == 2
        ctrl("nome").IsEnabled = not (editar or inserir)
        ok.Content = u"Aplicar edição" if editar else u"Criar tipo"
        if esc:
            ctrl("layout").IsEnabled = inserir
            ctrl("giro").IsEnabled = inserir and ctrl("layout").SelectedIndex > 0
            ctrl("fonte").IsEnabled = not inserir
            if inserir:
                ok.Content = u"Indicar dois pontos"
                if len(niveis) > 1:
                    ctrl("fonte").SelectedIndex = 1
            win.FindName("lbl_previa_legenda").Text = (
                u"Cotas do traçado em cm. Ao modelar, clique no início do eixo e depois na direção de subida." if inserir else legenda_inicial)
            por_nivel = inserir or ctrl("fonte").SelectedIndex == 1
            ctrl("de").IsEnabled = ctrl("ate").IsEnabled = por_nivel and len(niveis) > 1
            ctrl("desnivel").IsEnabled = not por_nivel
            tipo_base = base()
            pat = doc.GetElement(tipo_base.LandingType) if tipo_base is not None else None
            mono = bool(pat and pat.IsMonolithic)
            for k in ("esp_piso", "esp_espelho", "nariz", "mat_piso", "mat_espelho"):
                ctrl(k).IsEnabled = not inserir
            ctrl("patamar").IsEnabled = ctrl("mat_patamar").IsEnabled = mono and not inserir
        else:
            aplicando = aplicar_selecao()
            ctrl("alvos").Visibility = Visibility.Visible if aplicando else Visibility.Collapsed
            if aplicando:
                ok.Content = u"Aplicar à seleção"
            if editar:
                ctrl("preset").SelectedIndex = 0
            ctrl("preset").IsEnabled = not editar
            horizontal = ctrl("preset").SelectedIndex == 0
            ctrl("travessas").IsEnabled = ctrl("base").IsEnabled = horizontal
            ctrl("altura_secao").IsEnabled = ctrl("secao").SelectedIndex == 1

    legenda_inicial = win.FindName("lbl_previa_legenda").Text

    def ler():
        if (esc or ctrl("preset").SelectedIndex <= 0) and base() is None:
            raise ValueError(u"Selecione um tipo de origem. Ajuste ou limpe a pesquisa.")
        for chave, _ in MATERIAIS[modo]:
            if ctrl("mat_" + chave).IsEnabled and buscas_mat[chave].sem_selecao():
                raise ValueError(u"Selecione um material ou a opção de manter o material da base.")
        dados = {k: ctrl(k).Text for k, _, _ in campos}
        if esc:
            inserir = ctrl("acao").SelectedIndex == 2
            if inserir and len(niveis) < 2:
                raise ValueError(u"Crie dois níveis no projeto para modelar.")
            if inserir or ctrl("fonte").SelectedIndex == 1:
                a, b = [niveis[ctrl(k).SelectedIndex].ProjectElevation for k in ("de", "ate")]
                if b <= a:
                    raise ValueError(u"Escolha um nível superior acima do inferior.")
                dados["desnivel"] = (b - a) / api.CM
            for k in ("n", "piso"):
                dados[k] = dados[k].strip() or None
            if inserir:
                for k in ("esp_piso", "esp_espelho", "nariz", "patamar"):
                    dados.pop(k)
                plano = modelar.dimensionar(dados, base())
                return modelar.planejar(plano, unicode(ctrl("layout").SelectedItem),
                                       1 if ctrl("giro").SelectedIndex == 0 else -1)
            if not ctrl("patamar").IsEnabled:
                dados.pop("patamar")
            return motor.escada(**dados)
        dados["retangular"] = ctrl("secao").SelectedIndex == 1
        if ctrl("preset").SelectedIndex > 0:
            dados["travessas"] = 0
            return presets.configurar(motor.guarda(**dados), ("metal", "vidro")[ctrl("preset").SelectedIndex - 1])
        return motor.guarda(**dados)

    estado_previa = {"plano": None}

    def atualizar():
        try:
            plano = ler()
            resultado = preview.imagem(plano)
            if not esc:
                win.FindName("lbl_previa_legenda").Text = (
                    u"Trecho de {:g} cm • ".format(plano.get("comprimento", 180)) + legenda_inicial)
        except ValueError as erro:
            estado_previa["plano"] = None
            ok.IsEnabled = False
            win.FindName("img_previa").Source = None
            win.FindName("vp_3d").Opacity = 0
            return None, unicode(erro)
        estado_previa["plano"] = plano
        ok.IsEnabled = not aplicar_selecao() or bool(alvos)
        win.FindName("vp_3d").Opacity = 1
        return resultado

    def cena_previa():
        plano = estado_previa["plano"]
        return preview.cena(plano) if plano is not None else None

    implantar = []

    def confirmar(sender, evento):
        try:
            plano = ler()
            if "lances" in plano:
                if not isinstance(doc.ActiveView, DB.ViewPlan):
                    raise ValueError(u"Abra uma planta para indicar o eixo da escada.")
                if plano["avisos"] and not forms.alert(u"\n".join(plano["avisos"]) + u"\nContinuar?",
                                                       yes=True, no=True, ok=False):
                    return
                implantar.extend([base(), niveis[ctrl("de").SelectedIndex], niveis[ctrl("ate").SelectedIndex], plano])
                win.Close()
                return
            editar = ctrl("acao").SelectedIndex == 1
            destino = nome(base()) if editar else ctrl("nome").Text.strip()
            if not destino or (not editar and any(nome(t).lower() == destino.lower() for t in bases)):
                raise ValueError(u"Informe um nome de tipo novo e exclusivo.")
            aviso = u"\n".join(plano["avisos"])
            if editar:
                aviso += u"\nEditar “{}” afeta todas as instâncias deste tipo.".format(destino)
                if esc:
                    aviso += u"\nOs perfis e limites serão substituídos pelos valores da prévia."
                else:
                    aviso += u"\nA seção, os dois corrimãos e a distribuição das travessas serão substituídos."
            aplicando = aplicar_selecao()
            if aplicando:
                if not alvos:
                    raise ValueError(u"Selecione guarda-corpos no projeto.")
                aviso = u"Criar “{}” e aplicar aos {} guarda-corpo(s) da prévia?".format(destino, len(alvos))
                if plano["avisos"]:
                    aviso += u"\n\n" + u"\n".join(plano["avisos"])
                if not forms.alert(aviso, title=u"Aplicar à seleção", yes=True, no=True, ok=False):
                    return
            elif aviso and not forms.alert(aviso.strip() + u"\n\nContinuar?", yes=True, no=True, ok=False):
                return
            ids = {}
            for chave, _ in MATERIAIS[modo]:
                campo = ctrl("mat_" + chave)
                idx = buscas_mat[chave].selected_index()
                if campo.IsEnabled and idx > 0:
                    ids[chave] = materiais[idx - 1].Id
            if aplicando:
                quantidade = selecao_guarda.aplicar(DB, doc, base(), destino, plano, ids,
                                                   [ident for ident, _ in alvos])
            elif "preset" in plano:
                presets.aplicar_preset(DB, doc, destino, plano, ids, api.aplicar)
            else:
                api.aplicar(DB, doc, base(), destino, plano, ids, editar)
        except Exception as erro:
            forms.alert(unicode(erro), title=u"Confira os dados do tipo")
            return
        win.Close()
        mensagem = (u"Tipo “{}” aplicado a {} guarda-corpo(s).".format(destino, quantidade)
                    if aplicando else u"Tipo disponível no projeto: " + destino)
        forms.alert(mensagem, title=u"AutoBIM")

    combos = [ctrl(k) for k in (("acao", "base", "fonte", "de", "ate", "layout", "giro") if esc
                                else ("acao", "base", "secao", "preset"))]
    for caixa in (ctrl("base"), ctrl("acao")):
        caixa.SelectionChanged += ler_tipo
    for combo in combos:
        combo.SelectionChanged += habilitar
    habilitar()
    tema.conectar_preview_2d_3d_ao_vivo(win, atualizar, cena_previa,
                                       controles_texto=[ctrl(k) for k, _, _ in campos], controles_combo=combos)
    ok.Click += confirmar
    win.FindName("btn_cancelar").Click += lambda s, e: win.Close()
    win.ShowDialog()
    if implantar:
        from Autodesk.Revit.Exceptions import OperationCanceledException
        try:
            selecao = revit.uidoc.Selection
            a = selecao.PickPoint(u"Início do eixo da escada")
            b = selecao.PickPoint(u"Direção de subida")
            modelar.criar(DB, doc, *(implantar + [(a.X, a.Y), (b.X, b.Y)]))
        except OperationCanceledException:
            return
        except Exception as erro:
            forms.alert(unicode(erro), title=u"Escada entre níveis")

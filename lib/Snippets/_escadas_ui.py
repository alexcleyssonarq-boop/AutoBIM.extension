# -*- coding: utf-8 -*-
"""Dois comandos de tipos, com uma única janela de configuração e prévia."""
from Snippets import _escadas as motor
from Snippets import _escadas_api as api
from Snippets import _escadas_preview as preview
from Snippets import _escadas_modelar as modelar
from Snippets import _escadas_presets as presets
from Snippets import _ui_theme as tema


ESCADA = (
    ("desnivel", u"Desnível", "300"), ("largura", u"Largura mínima", "120"),
    ("n", u"Espelhos • quantidade", ""), ("piso", u"Piso útil", ""),
    ("esp_piso", u"Espessura do piso", "3"), ("esp_espelho", u"Espessura do espelho", "2"),
    ("nariz", u"Nariz • 0 para remover", "1,5"), ("patamar", u"Patamar • espessura", "15"))
GUARDA = (
    ("topo", u"Altura do topo", "110"), ("travessas", u"Travessas • quantidade", "0"),
    ("alto", u"Corrimão superior", "92"), ("baixo", u"Corrimão inferior", "70"),
    ("inicio", u"Extensão inicial", "30"), ("fim", u"Extensão final", "30"),
    ("diametro", u"Diâmetro ou largura", "4"), ("altura_secao", u"Altura da seção", "4"),
    ("folga", u"Folga livre", "4"))
MATERIAIS = {"escada": (("piso", u"Piso e nariz"), ("espelho", u"Espelho"), ("patamar", u"Patamar")),
             "guarda": (("barra", u"Topo, corrimãos e travessas"),)}


def _card(titulo, corpo):
    return (u'<Border Style="{StaticResource Card}"><StackPanel>'
            u'<TextBlock Style="{StaticResource SecTitle}" Text="' + titulo + u'"/>' +
            corpo + u'</StackPanel></Border>')


def _campo(chave, rotulo, valor=None):
    tag = u'ComboBox' if valor is None else u'TextBox Text="{}"'.format(valor)
    return (u'<StackPanel Margin="0,2,8,6"><TextBlock Style="{StaticResource FieldLabel}" Text="' +
            rotulo + u'"/><' + tag + u' x:Name="ab_' + chave +
            u'" Padding="6,4" MinHeight="28" VerticalContentAlignment="Center"/></StackPanel>')


def _grade(campos):
    return u'<UniformGrid Columns="2">' + u"".join(_campo(*c) for c in campos) + u'</UniformGrid>'


def _dica(texto):
    return u'<TextBlock Style="{StaticResource HintLabel}" Text="' + texto + u'"/>'


def janela(modo):
    esc = modo == "escada"
    titulo = u"Tipos de escada" if esc else u"Guarda-corpos e corrimãos"
    geral = _campo("base", u"Tipo de origem") + _grade([
        ("acao", u"Operação"), ("nome", u"Nome do novo tipo", u"AutoBIM - Escada" if esc else u"AutoBIM - Guarda-corpo")])
    if esc:
        medidas = (_grade([("layout", u"Traçado em planta"), ("giro", u"Giro do segundo lance")]) +
                   _campo("fonte", u"Origem do desnível") +
                   _grade([("de", u"Nível inferior"), ("ate", u"Nível superior")]) +
                   _grade(ESCADA[:4]) +
                   _dica(u"Deixe quantidade e piso em branco para calcular automaticamente. O desnível orienta a prévia."))
        opcoes = _grade(ESCADA[4:]) + _dica(u"A espessura e o material do patamar valem para bases monolíticas.")
        legenda = (u"Amostra de até 5 pisos e patamar • cm. NBR 9077:2025 e 9050:2020. "
                   u"Confira a rota, a largura de saída e os patamares no projeto.")
    else:
        medidas = _campo("preset", u"Preenchimento") + _grade(GUARDA[:6]) + _dica(
            u"Corrimãos dos dois lados. Extensões com retorno ao poste.")
        opcoes = _campo("secao", u"Seção das barras") + _grade(GUARDA[6:]) + _dica(
            u"A seção escolhida vale para todas as barras. As travessas substituem a distribuição da base. "
            u"Montantes seguem o tipo de origem.")
        legenda = (u"Trecho de 180 cm • cotas em cm. NBR 9050:2020. Verifique continuidade, "
                   u"retornos, ancoragem e proteção contra quedas no projeto.")
    conteudo = (_card(u"TIPO DO PROJETO", geral) +
                _card(u"DIMENSIONAMENTO  ·  cm", medidas) +
                _card(u"PERFIS  ·  cm", opcoes) +
                _card(u"MATERIAIS", u"".join(_campo("mat_" + k, rotulo) for k, rotulo in MATERIAIS[modo])))
    return tema.montar_janela_duas_colunas_xaml(
        titulo, titulo, u"Configure um tipo para usar nas ferramentas nativas do Revit.",
        conteudo, u"Criar tipo", largura=1000, altura=760, largura_preview=417,
        legenda_preview=legenda, com_3d=True)


def executar(modo):
    from pyrevit import DB, forms, revit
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
    campos = ESCADA if esc else GUARDA
    win = forms.WPFWindow(janela(modo), literal_string=True)

    def ctrl(chave):
        return win.FindName("ab_" + chave)

    def preencher(chave, itens, indice=0):
        caixa = ctrl(chave)
        for item in itens:
            caixa.Items.Add(item)
        if caixa.Items.Count:
            caixa.SelectedIndex = min(indice, caixa.Items.Count - 1)

    preencher("base", [nome(b) for b in bases])
    preencher("acao", [u"Duplicar tipo", u"Editar selecionado"] +
              ([u"Modelar entre níveis"] if esc else []))
    for k, _ in MATERIAIS[modo]:
        preencher("mat_" + k, [u"Manter material da base"] + [nome(m) for m in materiais])
    if esc:
        preencher("layout", [u"Reta", u"L", u"U"])
        preencher("giro", [u"Esquerda", u"Direita"])
        preencher("fonte", [u"Manual"] + ([u"Entre níveis"] if len(niveis) > 1 else []))
        preencher("de", [nome(n) for n in niveis])
        preencher("ate", [nome(n) for n in niveis], 1)
    else:
        preencher("preset", [u"Base e travessas horizontais", u"Montantes metálicos", u"Vidro modular"])
        preencher("secao", [u"Circular", u"Retangular"])
    ok = win.FindName("btn_ok")

    def base():
        return bases[ctrl("base").SelectedIndex]

    rascunho = {}

    def ler_tipo(sender, evento):
        if ctrl("base").SelectedIndex < 0:
            return
        if ctrl("acao").SelectedIndex != 1:
            if rascunho:
                for chave, texto in rascunho["campos"].items():
                    ctrl(chave).Text = texto
                for chave, indice in rascunho["listas"].items():
                    ctrl(chave).SelectedIndex = indice
                rascunho.clear()
            return
        if not rascunho:
            listas = ["mat_" + k for k, _ in MATERIAIS[modo]]
            listas += ["fonte", "de", "ate"] if esc else ["secao"]
            rascunho["listas"] = {k: ctrl(k).SelectedIndex for k in listas}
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
            ctrl("mat_" + chave).SelectedIndex = 0

    def habilitar(sender=None, evento=None):
        editar = ctrl("acao").SelectedIndex == 1
        inserir = ctrl("acao").SelectedIndex == 2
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
                u"Planta esquemática. Clique no início do eixo e depois na direção de subida. "
                u"Em U, o vão entre lances é de 10 cm." if inserir else legenda_inicial)
            por_nivel = inserir or ctrl("fonte").SelectedIndex == 1
            ctrl("de").IsEnabled = ctrl("ate").IsEnabled = por_nivel and len(niveis) > 1
            ctrl("desnivel").IsEnabled = not por_nivel
            pat = doc.GetElement(base().LandingType)
            mono = bool(pat and pat.IsMonolithic)
            for k in ("esp_piso", "esp_espelho", "nariz", "mat_piso", "mat_espelho"):
                ctrl(k).IsEnabled = not inserir
            ctrl("patamar").IsEnabled = ctrl("mat_patamar").IsEnabled = mono and not inserir
        else:
            if editar:
                ctrl("preset").SelectedIndex = 0
            ctrl("preset").IsEnabled = not editar
            horizontal = ctrl("preset").SelectedIndex == 0
            ctrl("travessas").IsEnabled = ctrl("base").IsEnabled = horizontal
            ctrl("altura_secao").IsEnabled = ctrl("secao").SelectedIndex == 1

    legenda_inicial = win.FindName("lbl_previa_legenda").Text

    def ler():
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

    def atualizar():
        try:
            plano = ler()
            resultado = preview.imagem(plano)
        except ValueError as erro:
            ok.IsEnabled = False
            win.FindName("img_previa").Source = None
            win.FindName("vp_3d").Opacity = 0
            return None, unicode(erro)
        ok.IsEnabled = True
        win.FindName("vp_3d").Opacity = 1
        return resultado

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
            if aviso and not forms.alert(aviso.strip() + u"\n\nContinuar?", yes=True, no=True, ok=False):
                return
            ids = {}
            for chave, _ in MATERIAIS[modo]:
                campo = ctrl("mat_" + chave)
                if campo.IsEnabled and campo.SelectedIndex > 0:
                    ids[chave] = materiais[campo.SelectedIndex - 1].Id
            if "preset" in plano:
                origem = presets.abrir(doc)
                grupo = DB.TransactionGroup(doc, u"AutoBIM - Guarda-corpo")
                try:
                    grupo.Start()
                    tx = DB.Transaction(doc, u"AutoBIM - Importar preenchimento")
                    tx.Start()
                    try:
                        novo = presets.importar(DB, doc, origem, plano["preset"], destino)
                        tx.Commit()
                    except Exception:
                        if tx.HasStarted():
                            tx.RollBack()
                        raise
                    api.aplicar(DB, doc, novo, destino, plano, ids, True)
                    grupo.Assimilate()
                except Exception:
                    if grupo.HasStarted():
                        grupo.RollBack()
                    raise
                finally:
                    origem.Close(False)
            else:
                api.aplicar(DB, doc, base(), destino, plano, ids, editar)
        except Exception as erro:
            forms.alert(unicode(erro), title=u"Confira os dados do tipo")
            return
        win.Close()
        forms.alert(u"Tipo disponível no projeto: " + destino, title=u"AutoBIM")

    combos = [ctrl(k) for k in (("acao", "base", "fonte", "de", "ate", "layout", "giro") if esc
                                else ("acao", "base", "secao", "preset"))]
    for caixa in (ctrl("base"), ctrl("acao")):
        caixa.SelectionChanged += ler_tipo
    for combo in combos:
        combo.SelectionChanged += habilitar
    habilitar()
    tema.conectar_preview_2d_3d_ao_vivo(win, atualizar, lambda: preview.cena(ler()) if ok.IsEnabled else None,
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

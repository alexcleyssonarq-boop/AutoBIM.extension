# -*- coding: utf-8 -*-
"""Compara o acabamento especificado com a inspeção de ambientes."""
import re
import unicodedata

from Snippets import _receita_ambiente as receitas

try:
    unicode
except NameError:
    unicode = str


def chave(texto):
    base = unicodedata.normalize("NFKD", unicode(texto or u"").lower())
    return u" ".join(u"".join(c for c in base if not unicodedata.combining(c)).split())


def _identificacao(texto):
    nome = chave(texto)
    if nome in ("piso do memorial", "forro do memorial", "revestimento do memorial", "rodape do memorial"):
        return u""
    dimensao = r"\d+(?:[.,]\d+)?(?:\s*[x×]\s*\d+(?:[.,]\d+)?)*\s*(?:mm|cm|m)"
    return re.sub(r"\s+(?:(?:ate|de|altura\s*=?|h\s*=)\s+)?" + dimensao + r"\s*$", "", nome).strip()


def candidatos(nome, ambientes):
    consulta = chave(nome)
    if not consulta:
        return []
    return [ambiente for ambiente in ambientes if consulta in (
        chave(ambiente["nome"]), chave(ambiente["numero"]),
        chave(u"{} - {}".format(ambiente["numero"], ambiente["nome"]))
    )]


def comparar(receita, inspecao):
    resultados = []
    for categoria in receitas.CATEGORIAS:
        previsto = receita.get(categoria) or {}
        if not previsto.get("ativo"):
            continue
        atual = inspecao.get("detectados", {}).get(categoria) or {}
        esperado = previsto.get("tipo_nome") or u""
        nomes = list(atual.get("materiais_acabamento") or [])
        for nome in (atual.get("tipo_nome"), atual.get("material_nome")):
            if nome and nome not in nomes:
                nomes.append(nome)
        if not inspecao.get("valido"):
            estado = u"Inspeção indisponível"
        elif not atual:
            estado = u"Acabamento não detectado"
        elif not _identificacao(esperado):
            estado = u"Especificação sem identificação"
        elif not ({chave(esperado), _identificacao(esperado)}
                  & {chave(nome) for nome in nomes}):
            estado = u"Divergência de identificação"
        elif atual.get("origem_parcial"):
            estado = u"Identificação coincide, cobertura parcial"
        else:
            estado = u"Identificação coincide"
        resultados.append(dict(chave=categoria, categoria=receitas.ROTULOS_CATEGORIA[categoria],
                               estado=estado, esperado=esperado,
                               detectado=u" / ".join(nomes), room_id=inspecao.get("room_id"),
                               fonte=receita.get("meta", {}).get("fonte_trecho") or u""))
    return resultados


def inspecionar(doc, ambiente, cache):
    from Autodesk.Revit.DB import HostObjectUtils
    from Snippets import _clonar_acabamentos as clonar
    from Snippets import _diagnostico_modelo as diagnostico

    inspecao = clonar.inspecionar_ambiente_revit(doc, ambiente, cache)
    faces_expostas = {"piso": HostObjectUtils.GetTopFaces, "forro": HostObjectUtils.GetBottomFaces}
    for categoria, obter_faces in faces_expostas.items():
        atual = inspecao["detectados"].get(categoria)
        if atual is None:
            continue
        materiais = set()
        for valor in inspecao["existentes"][categoria]["element_ids"]:
            elemento = doc.GetElement(diagnostico._revit_id(valor))
            if elemento is None:
                continue
            for referencia in obter_faces(elemento):
                face = elemento.GetGeometryObjectFromReference(referencia)
                material = doc.GetElement(face.MaterialElementId) if face is not None else None
                if material is not None:
                    materiais.add(unicode(material.Name))
        atual["materiais_acabamento"] = sorted(materiais)
    return inspecao



def abrir_resultados(doc, selecionadas, owner):
    from Autodesk.Revit.DB import BuiltInCategory, BuiltInParameter, FilteredElementCollector
    from System.Windows import TextWrapping
    from System.Windows.Controls import TextBlock
    from System.Windows.Markup import XamlReader
    from pyrevit import forms
    from Snippets import _clonar_acabamentos as clonar
    from Snippets import _diagnostico_modelo as diagnostico
    from Snippets import _ui_theme as tema

    ambientes = []
    for room in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        if room.Area <= 1e-4:
            continue
        parametro = room.get_Parameter(BuiltInParameter.ROOM_NAME)
        nome = parametro.AsString() if parametro is not None else room.Name
        ambientes.append(dict(room=room, nome=nome, numero=room.Number))
    inspecoes = {}
    cache = clonar.construir_cache_documento(doc) if ambientes else None
    rotulos = {}
    for amb in ambientes:
        room = amb["room"]
        rotulo = u"{} · {} · ID {}".format(amb["numero"], amb["nome"], diagnostico._eid_int(room.Id))
        rotulos[rotulo] = amb
    associacoes = []
    for receita in selecionadas:
        nome = receita["meta"]["room_origem"] or receita["meta"]["nome"]
        opcoes = candidatos(nome, ambientes)
        if len(opcoes) != 1 and ambientes:
            disponiveis = sorted(rotulo for rotulo, amb in rotulos.items() if not opcoes or amb in opcoes)
            escolhidos = forms.SelectFromList.show(
                disponiveis, title=u"Vincular memorial · {}".format(nome),
                multiselect=True, button_name=u"Comparar ambientes")
            opcoes = [rotulos[rotulo] for rotulo in escolhidos or []]
        associacoes.append((receita, nome, opcoes))

    def montar_linhas():
        linhas = []
        for receita, nome, opcoes in associacoes:
            if not opcoes:
                linhas.append((None, u"{} · Sem ambiente associado".format(nome),
                               receita["meta"].get("fonte_trecho") or u"", False, None))
                continue
            for amb in opcoes:
                room = amb["room"]
                eid = diagnostico._eid_int(room.Id)
                if eid not in inspecoes:
                    inspecoes[eid] = inspecionar(doc, room, cache)
                for item in comparar(receita, inspecoes[eid]):
                    categoria = item["chave"]
                    texto = u"{} · {} · {} · {}\nMemorial: {}\nModelo: {}".format(
                        amb["numero"], amb["nome"], item["categoria"], item["estado"],
                        item["esperado"] or u"—", item["detectado"] or u"—")
                    avisos = inspecoes[eid].get("diagnostico") or []
                    if avisos:
                        texto += u"\nObservações do modelo: " + u" ".join(avisos)
                    linhas.append((eid, texto, item["fonte"], item["estado"] == u"Identificação coincide",
                                   (room, categoria, receita[categoria], item["estado"])))
        return sorted(linhas, key=lambda linha: linha[3])

    janela = XamlReader.Parse(XAML_RESULTADOS)
    janela.Owner = owner
    tema.padronizar_janela(janela)
    lista = janela.FindName("resultados")
    resumo = janela.FindName("resumo")
    selecionar = janela.FindName("selecionar")
    botao_corrigir = janela.FindName("corrigir")
    from Snippets import _correcao_memorial as correcoes
    selecionados = []
    linhas = []

    def renderizar():
        lista.Items.Clear()
        linhas[:] = montar_linhas()
        resumo.Text = u"{} verificações · {} para revisar".format(
            len(linhas), sum(1 for linha in linhas if not linha[3]))
        for _, texto, fonte, _, _ in linhas:
            item = TextBlock()
            item.TextWrapping = TextWrapping.Wrap
            item.Text = texto + (u"\nFonte: " + fonte if fonte else u"")
            lista.Items.Add(item)

    def selecao_atual():
        return [linhas[lista.Items.IndexOf(item)] for item in lista.SelectedItems]

    def obter_correcao():
        atual = selecao_atual()
        if len(atual) != 1 or atual[0][4] is None:
            return None
        room, categoria, previsto, estado = atual[0][4]
        if estado not in (u"Divergência de identificação", u"Acabamento não detectado"):
            return None
        eid = atual[0][0]
        divergente = estado == u"Divergência de identificação"
        if correcoes.acao_disponivel(categoria, inspecoes[eid], divergente):
            return room, categoria, inspecoes[eid], previsto, divergente

    def corrigir(sender, args):
        alvo = obter_correcao()
        if alvo is None:
            return
        try:
            if not correcoes.corrigir(doc, *alvo):
                return
        except Exception as erro:
            forms.alert(unicode(erro), title=u"AutoBIM Check", warn_icon=True)
            return
        try:
            inspecoes.clear()
            cache.clear()
            cache.update(clonar.construir_cache_documento(doc))
            renderizar()
        except Exception as erro:
            lista.Items.Clear()
            linhas[:] = []
            resumo.Text = u"Correção aplicada. Reabra a conferência para atualizar os resultados."
            forms.alert(unicode(erro), title=u"Falha ao atualizar resultados", warn_icon=True)

    def atualizar_botoes(sender, args):
        selecionar.IsEnabled = any(linha[0] is not None for linha in selecao_atual())
        botao_corrigir.IsEnabled = obter_correcao() is not None

    def confirmar(sender, args):
        selecionados.extend(sorted({linha[0] for linha in selecao_atual() if linha[0] is not None}))
        janela.Close()

    lista.SelectionChanged += atualizar_botoes
    botao_corrigir.Click += corrigir
    renderizar()
    selecionar.Click += confirmar
    janela.FindName("fechar").Click += lambda sender, args: janela.Close()
    janela.ShowDialog()
    return selecionados


XAML_RESULTADOS = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Conferência de memorial"
 Width="840" Height="630" MinWidth="620" MinHeight="450" WindowStartupLocation="CenterOwner">
 <DockPanel Margin="16">
  <StackPanel DockPanel.Dock="Top" Margin="0,0,0,10">
   <TextBlock x:Name="resumo" FontSize="16" FontWeight="SemiBold"/>
   <TextBlock Text="Compara tipos e materiais identificados. Medidas e acabamentos não especificados ficam fora da conferência."
              TextWrapping="Wrap" Margin="0,4,0,0"/>
  </StackPanel>
  <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,10,0,0">
   <Button x:Name="fechar" Content="Fechar" Padding="14,6" Margin="0,0,8,0"/>
   <Button x:Name="corrigir" Content="Preparar correção" Padding="14,6" Margin="0,0,8,0" IsEnabled="False"/>
   <Button x:Name="selecionar" Content="Selecionar ambientes no Revit" Padding="14,6" IsEnabled="False"/>
  </StackPanel>
  <ListBox x:Name="resultados" SelectionMode="Extended" ScrollViewer.HorizontalScrollBarVisibility="Disabled"/>
 </DockPanel>
</Window>"""


def conferir_receitas(doc, receitas, ambientes=None, inspecoes=None):
    """Conferencia somente leitura (sem UI): receitas x ambientes do modelo.

    `ambientes`: lista de dicts {room, nome, numero} (padrao: coleta do doc).
    `inspecoes`: dict room_id -> inspecao pronta (testes/rotas); sem ele,
    inspeciona cada ambiente associado. Retorna dict serializavel com
    verificacoes (comparar) e receitas sem ambiente associado unico.
    A correcao continua no motor _correcao_memorial (UI ou acao MCP
    correcao_memorial com previa).
    """
    if ambientes is None:
        from Autodesk.Revit.DB import BuiltInCategory, BuiltInParameter, FilteredElementCollector
        ambientes = []
        for room in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            if room.Area <= 1e-4:
                continue
            parametro = room.get_Parameter(BuiltInParameter.ROOM_NAME)
            nome = parametro.AsString() if parametro is not None else room.Name
            ambientes.append(dict(room=room, nome=nome, numero=room.Number))
    cache = None
    verificacoes = []
    sem_associacao = []
    for receita in receitas or []:
        nome = receita["meta"].get("room_origem") or receita["meta"].get("nome") or u""
        opcoes = candidatos(nome, ambientes)
        if len(opcoes) != 1:
            sem_associacao.append(dict(ambiente_memorial=nome,
                                       candidatos=[u"{} - {}".format(a["numero"], a["nome"]) for a in opcoes],
                                       fonte=receita["meta"].get("fonte_trecho") or u""))
            continue
        amb = opcoes[0]
        room = amb["room"]
        room_id = None
        try:
            from Snippets import _diagnostico_modelo as diagnostico
            room_id = diagnostico._eid_int(room.Id)
        except Exception:
            room_id = getattr(room, "room_id", None)
        inspecao = (inspecoes or {}).get(room_id)
        if inspecao is None:
            if cache is None:
                from Snippets import _clonar_acabamentos as clonar
                cache = clonar.construir_cache_documento(doc)
            inspecao = inspecionar(doc, room, cache)
        for item in comparar(receita, inspecao):
            item = dict(item)
            item["ambiente"] = u"{} - {}".format(amb["numero"], amb["nome"])
            item["room_id"] = room_id
            item["divergente"] = item["estado"] in (
                u"Divergência de identificação", u"Acabamento não detectado")
            verificacoes.append(item)
    return dict(verificacoes=verificacoes, sem_associacao=sem_associacao,
                total=len(verificacoes),
                divergencias=sum(1 for v in verificacoes if v["divergente"]))

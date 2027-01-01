# -*- coding: utf-8 -*-
"""Extrator de Memorial Descritivo integrado às receitas e Presets Locais.

Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
Usa scripts/langextract_bim.py via subprocesso (.venv) quando houver chave de
API configurada, com fallback local offline em PT-BR e rastreabilidade exata do
trecho de origem (meta['fonte_trecho']).
"""

import json
import os
import re
import subprocess
import tempfile

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
    clr.AddReference("System")
    clr.AddReference("PresentationFramework")
    clr.AddReference("PresentationCore")
except Exception:
    pass

try:
    from System.Windows import Thickness
    from System.Windows.Controls import Border, CheckBox, StackPanel, TextBlock
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import ColorConverter, SolidColorBrush
    HAS_WPF = True
except Exception:
    Thickness = None
    Border = None
    CheckBox = None
    StackPanel = None
    TextBlock = None
    XamlReader = None
    ColorConverter = None
    SolidColorBrush = None
    HAS_WPF = False

try:
    from pyrevit import forms
except Exception:
    forms = None

import Snippets._pdf_texto as pdf
import Snippets._presets_acabamentos as pa
import Snippets._receita_ambiente as ra
import Snippets._ui_theme as uit

try:
    reload(pdf)
    reload(pa)
    reload(ra)
    reload(uit)
except Exception:
    pass

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VENV_PYTHON = os.path.join(ROOT_DIR, ".venv", "Scripts", "python.exe")
LANGEXTRACT_SCRIPT = os.path.join(ROOT_DIR, "scripts", "langextract_bim.py")


def _limpar_texto_curto(valor):
    if valor is None:
        return u""
    return re.sub(r"\s+", u" ", unicode(valor)).strip().rstrip(u".,;")


def _extrair_numero_cm(trecho, default=0.0):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(cm|mm|m)\b", trecho, re.IGNORECASE)
    if not m:
        return default
    val = float(m.group(1).replace(",", "."))
    un = m.group(2).lower()
    if un == "m":
        return round(val * 100.0, 1)
    if un == "mm":
        return round(val * 0.1, 1)
    return round(val, 1)


def _extrair_numero_m(trecho, default=2.60):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(m|cm)\b", trecho, re.IGNORECASE)
    if not m:
        return default
    val = float(m.group(1).replace(",", "."))
    un = m.group(2).lower()
    if un == "cm":
        return round(val * 0.01, 2)
    return round(val, 2)


def _recortar_clausula(corpo, padrao_inicio):
    ocorrencias = re.finditer(u"(?:(sem|nem)\\s+)?(?:{0})".format(padrao_inicio), corpo, re.IGNORECASE)
    m = next((ocorrencia for ocorrencia in ocorrencias if not ocorrencia.group(1)), None)
    if m is None:
        return u""
    resto = corpo[m.start():]
    # Parar no próximo elemento conhecido, ponto ou ponto-e-vírgula
    corte = re.search(
        u"\\s*(?:;|(?:,\\s*|\\s+e\\s+|\\s+(?=(?:sem|nem)\\s+))(?=(?:(?:sem|nem)\\s+)?"
        u"(?:piso|paredes?|revestimentos?|forros?|rodap[eé]s?|soleiras?|peitoris?)\\b)|\\.(?!\\d))",
        resto,
        re.IGNORECASE,
    )
    if corte:
        return _limpar_texto_curto(resto[:corte.start()])
    return _limpar_texto_curto(resto)


def _aplicar_trecho_em_receita(rec, categoria, trecho, attrs=None):
    txt = _limpar_texto_curto(trecho)
    if not txt or re.match(r"^(?:sem|nem)\s+", txt, re.IGNORECASE):
        return
    a = attrs if isinstance(attrs, dict) else {}
    material = _limpar_texto_curto(a.get("material") or a.get("tipo") or u"")
    dims = _limpar_texto_curto(a.get("dimensoes") or u"")
    tipo_txt = material
    if tipo_txt and dims and dims.lower() not in tipo_txt.lower():
        tipo_txt = u"{0} {1}".format(tipo_txt, dims)
    if not tipo_txt:
        # Remove prefixo da categoria para gerar nome limpo do material/tipo
        tipo_txt = re.sub(
            u"^(?:piso|paredes?|revestimentos?|forros?|rodap[eé]s?)\\s*(?:em|de|:)?\\s*",
            u"",
            txt,
            flags=re.IGNORECASE,
        )
        tipo_txt = _limpar_texto_curto(tipo_txt)
        if re.match(u"^(?:n[aã]o\\s+previst[oa]|inexistente|nenhum[ao]?)\\b", tipo_txt, re.IGNORECASE):
            return

    if categoria == "piso":
        rec["piso"]["ativo"] = True
        rec["piso"]["tipo_nome"] = tipo_txt or u"Piso do Memorial"
    elif categoria == "forro":
        rec["forro"]["ativo"] = True
        rec["forro"]["tipo_nome"] = tipo_txt or u"Forro do Memorial"
        m_tab = re.search(r"tabica\s*(?:de)?\s*(\d+(?:[.,]\d+)?\s*(?:cm|mm|m))", txt, re.IGNORECASE)
        if m_tab:
            rec["forro"]["tabica_cm"] = _extrair_numero_cm(m_tab.group(1), 2.0)
        m_pd = re.search(u"\\b(?:h|altura|p[eé][\\s-]*direito)\\s*(?:=|de)?\\s*(\\d+(?:[.,]\\d+)?\\s*(?:cm|m))\\b", txt, re.IGNORECASE)
        if m_pd:
            rec["forro"]["altura_m"] = _extrair_numero_m(m_pd.group(1), 2.60)
            if not material:
                rec["forro"]["tipo_nome"] = _limpar_texto_curto(tipo_txt.split(m_pd.group(0), 1)[0]) or u"Forro do Memorial"
    elif categoria == "revestimento":
        rec["revestimento"]["ativo"] = True
        rec["revestimento"]["tipo_nome"] = tipo_txt or u"Revestimento do Memorial"
        m_h = re.search(u"\\b(?:h|altura|at[eé])\\s*(?:=|de)?\\s*(\\d+(?:[.,]\\d+)?\\s*(?:m|cm))\\b", txt, re.IGNORECASE)
        if m_h:
            rec["revestimento"]["altura_m"] = _extrair_numero_m(m_h.group(1), 2.60)
    elif categoria == "rodape":
        rec["rodape"]["ativo"] = True
        rec["rodape"]["tipo_nome"] = tipo_txt or u"Rodapé do Memorial"
        h_src = _limpar_texto_curto(a.get("altura") or txt)
        h_cm = _extrair_numero_cm(h_src, 0.0)
        if 2.0 <= h_cm <= 40.0:
            rec["rodape"]["altura_cm"] = h_cm


def extrair_receitas_heuristica(texto):
    """Extrai receitas canônicas de acabamentos localmente (offline) com rastreabilidade."""
    if not texto or not unicode(texto).strip():
        return []

    receitas = []
    por_nome = {}
    linhas = re.split(r"[\r\n]+", unicode(texto))
    for ln in linhas:
        bruta = _limpar_texto_curto(ln)
        if not bruta:
            continue
        # Formato esperado: "Ambiente: descrição..."
        m_amb = re.match(r"^([^:]{2,80}):\s*(.+)$", bruta)
        if not m_amb:
            continue
        nome_amb = _limpar_texto_curto(m_amb.group(1)).lstrip(u"-•* ")
        corpo = _limpar_texto_curto(m_amb.group(2))
        if not nome_amb or not corpo:
            continue

        chave = nome_amb.lower()
        rec = por_nome.get(chave)
        if rec is None:
            rec = ra.criar_receita_vazia(nome=nome_amb, origem=u"memorial", room_origem=nome_amb)
            por_nome[chave] = rec
            receitas.append(rec)

        achou_algum = False
        for cat, padrao in (
            ("piso", r"\bpiso\b"),
            ("revestimento", r"\b(?:revestimento|parede(?:s)?)\b"),
            ("forro", r"\bforro\b"),
            ("rodape", u"\\brodap[eé]\\b"),
        ):
            clausula = _recortar_clausula(corpo, padrao)
            if clausula:
                _aplicar_trecho_em_receita(rec, cat, clausula)
                achou_algum = True

        if achou_algum:
            anterior = rec["meta"].get("fonte_trecho") or u""
            rec["meta"]["fonte_trecho"] = (anterior + u" | " + bruta) if anterior else bruta

    validas = []
    for rec in receitas:
        norm = ra.normalizar_receita(rec)
        if any(norm[c]["ativo"] for c in ra.CATEGORIAS):
            validas.append(norm)
    return validas


def extrair_receitas_de_resultado(payload_json):
    """Converte o JSON de saída de scripts/langextract_bim.py em receitas canônicas."""
    if isinstance(payload_json, (str, unicode)):
        dados = json.loads(payload_json)
    elif isinstance(payload_json, dict):
        dados = payload_json
    else:
        return []

    extractions = dados.get("extractions") or []
    por_nome = {}
    ordem = []

    for item in extractions:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
        amb = _limpar_texto_curto(attrs.get("ambiente") or u"") or u"Ambiente Geral"
        elem = _limpar_texto_curto(attrs.get("elemento") or u"").lower()
        trecho = _limpar_texto_curto(item.get("text") or u"")

        cat = None
        if "piso" in elem:
            cat = "piso"
        elif "forro" in elem:
            cat = "forro"
        elif "rodap" in elem:
            cat = "rodape"
        elif "parede" in elem or "revest" in elem:
            cat = "revestimento"
        if cat is None:
            continue

        chave = amb.lower()
        rec = por_nome.get(chave)
        if rec is None:
            rec = ra.criar_receita_vazia(nome=amb, origem=u"memorial", room_origem=amb)
            por_nome[chave] = rec
            ordem.append(rec)

        _aplicar_trecho_em_receita(rec, cat, trecho, attrs=attrs)
        if trecho:
            anterior = rec["meta"].get("fonte_trecho") or u""
            rec["meta"]["fonte_trecho"] = (anterior + u" | " + trecho) if anterior else trecho

    return [ra.normalizar_receita(r) for r in ordem if any(r[c]["ativo"] for c in ra.CATEGORIAS)]


def _tem_api_key_langextract():
    return bool(os.environ.get("LANGEXTRACT_API_KEY") or os.environ.get("GEMINI_API_KEY"))


def executar_extracao_memorial(texto, usar_langextract=True):
    """Executa extração via langextract (.venv) quando disponível, ou fallback local."""
    avisos = []
    python = os.environ.get("AUTOBIM_LANGEXTRACT_PYTHON") or VENV_PYTHON
    if usar_langextract and os.path.isfile(python) and os.path.isfile(LANGEXTRACT_SCRIPT):
        if _tem_api_key_langextract():
            tmp_in = None
            tmp_out = None
            try:
                f_in = tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False)
                tmp_in = f_in.name
                f_in.write(unicode(texto).encode("utf-8"))
                f_in.close()

                f_out = tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False)
                tmp_out = f_out.name
                f_out.close()

                cmd = [
                    python,
                    LANGEXTRACT_SCRIPT,
                    "--preset",
                    "acabamentos",
                    "--input",
                    tmp_in,
                    "--output",
                    tmp_out,
                ]
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                _, err = proc.communicate()
                if proc.returncode == 0 and os.path.isfile(tmp_out):
                    with open(tmp_out, "rb") as fr:
                        raw = fr.read().decode("utf-8-sig")
                    recs = extrair_receitas_de_resultado(raw)
                    if recs:
                        return (recs, u"langextract", avisos)
                    avisos.append(u"LangExtract não retornou acabamentos mapeáveis; aplicado extrator local.")
                else:
                    avisos.append(
                        u"Falha ao executar LangExtract; aplicado extrator local ({0}).".format(
                            unicode(err or b"").strip()[:120]
                        )
                    )
            except Exception as ex:
                avisos.append(u"Erro na ponte LangExtract; aplicado extrator local: {0}".format(unicode(ex)))
            finally:
                for p in (tmp_in, tmp_out):
                    if p and os.path.isfile(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
        else:
            avisos.append(u"Sem GEMINI_API_KEY/LANGEXTRACT_API_KEY — usando extrator local offline.")
    elif usar_langextract:
        avisos.append(u"LangExtract indisponível. Configure AUTOBIM_LANGEXTRACT_PYTHON com o caminho do Python que tem LangExtract instalado. Usando o extrator local.")

    recs = extrair_receitas_heuristica(texto)
    return (recs, u"local", avisos)


def ler_arquivo_memorial(caminho):
    """Le memorial de .pdf/.txt/.md. Retorna (texto, avisos). Erro legivel."""
    ext = os.path.splitext(unicode(caminho or u""))[1].lower()
    if ext == u".pdf":
        texto, meta = pdf.extrair_texto_pdf(caminho)
        avisos = [u"PDF lido localmente: {0} linhas, {1} caracteres.".format(
            meta["linhas"], meta["caracteres"])]
        return texto, avisos
    if ext in (u".txt", u".md"):
        with open(caminho, "rb") as f:
            return f.read().decode("utf-8-sig", "replace"), []
    raise ValueError(u"Formato nao suportado: use PDF, TXT ou MD (recebido: {0}).".format(ext or u"sem extensao"))


def extrair_de_arquivo(caminho, usar_langextract=True):
    """Arquivo (PDF/TXT/MD) -> receitas pelo mesmo extrator do texto colado."""
    texto, avisos = ler_arquivo_memorial(caminho)
    recs, modo, avisos_extracao = executar_extracao_memorial(texto, usar_langextract=usar_langextract)
    return recs, modo, avisos + avisos_extracao


def salvar_receitas_como_presets(receitas, pasta=None, confirmar_substituicao=None):
    """Salva uma lista de receitas revisadas como Presets Locais."""
    salvos = []
    erros = []
    for rec in (receitas or []):
        try:
            nome = (rec.get("meta") or {}).get("nome") or u"Memorial"
            try:
                salvo = pa.salvar_preset(nome, rec, pasta=pasta)
            except pa.PresetExistente:
                if confirmar_substituicao is None or not confirmar_substituicao(nome):
                    erros.append(u"{0}: preset existente preservado.".format(nome))
                    continue
                salvo = pa.salvar_preset(nome, rec, substituir=True, pasta=pasta)
            salvos.append(salvo)
        except Exception as ex:
            erros.append(unicode(ex))
    return (salvos, erros)


# =============================================================================
# INTERFACE WPF (2 COLUNAS — TEMA AUTOBIM)
# =============================================================================

_ESTILOS_XAML = u"""
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,0,0,6"/>
        </Style>
        <Style x:Key="FieldLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11.5"/>
            <Setter Property="FontWeight" Value="SemiBold"/>
            <Setter Property="Foreground" Value="#334155"/>
            <Setter Property="Margin" Value="0,0,0,4"/>
        </Style>
        <Style x:Key="HintLabel" TargetType="TextBlock">
            <Setter Property="FontSize" Value="10.5"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="TextWrapping" Value="Wrap"/>
        </Style>
"""

XAML_MEMORIAL_EXTRATOR = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM — Extrator de Memorial Descritivo"
        Width="960" Height="640" MinWidth="840" MinHeight="540"
        WindowStartupLocation="CenterScreen"
        Background="#F8FAFC"
        FontFamily="Segoe UI">
    <Window.Resources>""" + _ESTILOS_XAML + u"""
    </Window.Resources>
    <Grid>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" Background="#0F172A" Padding="20,14">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0">
                    <TextBlock Text="Extrator de Memorial Descritivo" FontSize="17" FontWeight="Bold" Foreground="#FFFFFF"/>
                    <TextBlock Text="Extrai acabamentos com rastreabilidade do texto original e salva como Presets Locais para Clonar Acabamentos."
                               FontSize="11.5" Foreground="#94A3B8" Margin="0,2,0,0"/>
                </StackPanel>
                <Border Grid.Column="1" Background="#0284C7" CornerRadius="10" Padding="10,4" VerticalAlignment="Center">
                    <TextBlock Text="Documentação" FontSize="11" FontWeight="SemiBold" Foreground="#FFFFFF"/>
                </Border>
            </Grid>
        </Border>

        <Grid Grid.Row="1" Margin="14,12,14,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="430"/>
                <ColumnDefinition Width="12"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <Border Grid.Column="0" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="12,10">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="TEXTO DO MEMORIAL DESCRITIVO" Style="{StaticResource SecTitle}"/>
                    <Button Grid.Row="1" x:Name="btn_abrir_txt" Content="Abrir arquivo (.pdf / .txt / .md)" Height="26"
                            Margin="0,0,0,8" Background="#F1F5F9" BorderBrush="#CBD5E1" Foreground="#0F172A" Cursor="Hand"/>
                    <TextBox Grid.Row="2" x:Name="tb_memorial" AcceptsReturn="True" TextWrapping="Wrap"
                             VerticalScrollBarVisibility="Auto" Padding="8" BorderBrush="#CBD5E1" FontSize="11.5"
                             Text="Sala de Estar: piso em porcelanato acetinado 90x90 cm, rodapé embutido de 10 cm, forro de gesso com tabica de 2 cm.&#x0A;Banheiro Social: piso em porcelanato fosco 60x60 cm, revestimento cerâmico branco até 2,60 m, forro de gesso liso."/>
                    <ComboBox Grid.Row="3" x:Name="cb_modo" Height="26" Margin="0,8,0,8"/>
                    <Button Grid.Row="4" x:Name="btn_extrair" Content="Extrair Acabamentos" Height="30"
                            Background="#0284C7" BorderBrush="#0284C7" Foreground="#FFFFFF"
                            FontWeight="SemiBold" Cursor="Hand"/>
                </Grid>
            </Border>

            <Border Grid.Column="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="10" Padding="14,12">
                <Grid>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="AMBIENTES EXTRAÍDOS (REVISÃO)" Style="{StaticResource SecTitle}"/>
                    <ScrollViewer Grid.Row="1" VerticalScrollBarVisibility="Auto">
                        <StackPanel x:Name="sp_receitas"/>
                    </ScrollViewer>
                    <Border Grid.Row="2" x:Name="bd_status" Background="#F0F9FF" BorderBrush="#BAE6FD"
                            BorderThickness="1" CornerRadius="6" Padding="8,6" Margin="0,8,0,0">
                        <TextBlock x:Name="tx_status" Text="Clique em 'Extrair Acabamentos' para analisar o texto."
                                   FontSize="11" Foreground="#0C4A6E" TextWrapping="Wrap"/>
                    </Border>
                </Grid>
            </Border>
        </Grid>

        <Border Grid.Row="2" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <TextBlock Grid.Column="0" x:Name="tx_rodape" Text="Os presets salvos aparecem em Modelagem → Clonar Acabamentos."
                           FontSize="11" Foreground="#64748B" VerticalAlignment="Center"/>
                <Button Grid.Column="1" x:Name="btn_cancel" Content="Fechar" Padding="16,7" Margin="0,0,8,0"
                        Background="#FFFFFF" BorderBrush="#CBD5E1" Foreground="#334155" Cursor="Hand"/>
                <Button Grid.Column="2" x:Name="btn_salvar" Content="Salvar como Presets Locais" Padding="18,7"
                        IsEnabled="False" Background="#0284C7" BorderBrush="#0284C7" Foreground="#FFFFFF"
                        FontWeight="SemiBold" Cursor="Hand"/>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


def _brush(hex_cor):
    return SolidColorBrush(ColorConverter.ConvertFromString(hex_cor))


class MemorialExtratorWindow(object):
    def __init__(self, doc=None):
        self._doc = doc
        self.ids_conferencia = []
        xaml = XAML_MEMORIAL_EXTRATOR
        if doc is not None:
            xaml = xaml.replace(u"Extrator de Memorial Descritivo", u"Conferência de memorial")
            xaml = xaml.replace(
                u"Extrai acabamentos com rastreabilidade do texto original e salva como Presets Locais para Clonar Acabamentos.",
                u"Compare o memorial com os tipos e materiais identificados nos ambientes do modelo.")
        try:
            ff = uit.obter_font_family_xaml()
            if ff:
                xaml = xaml.replace(u'FontFamily="Segoe UI"', u'FontFamily="' + ff + u'"', 1)
        except Exception:
            pass

        self.win = XamlReader.Parse(xaml)
        from Snippets._ui_theme import padronizar_janela
        padronizar_janela(self.win, (
            ("tb_memorial", u"Forneça a fonte", u"Abra um arquivo de texto ou cole o trecho do memorial."),
            ("cb_modo", u"Escolha o modo de extração", u"Selecione o modo e clique em Extrair."),
            ("sp_receitas", u"Confira as receitas", u"Revise os acabamentos e os trechos de origem antes de salvar."),
        ))
        self._tb = self.win.FindName("tb_memorial")
        self._cb_modo = self.win.FindName("cb_modo")
        self._sp = self.win.FindName("sp_receitas")
        self._tx_status = self.win.FindName("tx_status")
        self._btn_salvar = self.win.FindName("btn_salvar")
        self._checks = []
        if doc is not None:
            self.win.Title = u"AutoBIM Check — Conferência de memorial"
            self.win.FindName("tx_rodape").Text = u"Revise os acabamentos extraídos antes de comparar."
            self._btn_salvar.Content = u"Conferir com o modelo"
            self._tb.Text = u""

        self._cb_modo.Items.Add(u"Automático (LangExtract + fallback local)")
        self._cb_modo.Items.Add(u"Extrator local offline")
        self._cb_modo.SelectedIndex = 0 if doc is None else 1

        self.win.FindName("btn_abrir_txt").Click += self._on_abrir
        self.win.FindName("btn_extrair").Click += self._on_extrair
        self._btn_salvar.Click += self._on_salvar if doc is None else self._on_conferir
        if doc is not None:
            self._tb.TextChanged += self._invalidar_conferencia
            self._cb_modo.SelectionChanged += self._invalidar_conferencia
        self.win.FindName("btn_cancel").Click += lambda s, e: self.win.Close()

    def ShowDialog(self):
        return self.win.ShowDialog()

    def _on_abrir(self, sender, args):
        if forms is None:
            return
        caminho = forms.pick_file(file_ext="pdf", title=u"Selecione o memorial descritivo (.pdf/.txt/.md)")
        if not caminho:
            return
        try:
            texto, avisos = ler_arquivo_memorial(caminho)
            self._tb.Text = texto
            if avisos:
                self._tx_status.Text = u"\n".join(avisos) + u" Revise o texto e clique em Extrair."
        except Exception as ex:
            forms.alert(u"Erro ao ler arquivo: {0}".format(unicode(ex)), title=u"Extrator de Memorial")

    def _on_extrair(self, sender, args):
        usar_lx = (self._cb_modo.SelectedIndex == 0)
        recs, modo, avisos = executar_extracao_memorial(self._tb.Text, usar_langextract=usar_lx)
        self._sp.Children.Clear()
        self._checks = []

        for rec in recs:
            card = Border()
            card.Background = _brush("#F8FAFC")
            card.BorderBrush = _brush("#E2E8F0")
            card.BorderThickness = Thickness(1)
            card.CornerRadius = card.CornerRadius.__class__(8)
            card.Padding = Thickness(10, 7, 10, 7)
            card.Margin = Thickness(0, 0, 0, 6)
            sp = StackPanel()

            ck = CheckBox()
            ck.IsChecked = True
            ck.Content = rec["meta"]["nome"]
            ck.Click += lambda s, e: self._atualizar_btn()
            sp.Children.Add(ck)

            for cat in ra.CATEGORIAS:
                if rec[cat]["ativo"]:
                    tb = TextBlock()
                    tb.Text = u"{0}: {1}".format(ra.ROTULOS_CATEGORIA[cat], ra.resumir_receita_categoria(rec, cat))
                    tb.FontSize = 11
                    tb.Foreground = _brush("#334155")
                    tb.Margin = Thickness(18, 2, 0, 0)
                    tb.TextWrapping = tb.TextWrapping.__class__.Wrap
                    sp.Children.Add(tb)

            fonte = rec["meta"].get("fonte_trecho") or u""
            if fonte:
                tb_f = TextBlock()
                tb_f.Text = u"Fonte: \"{0}\"".format(fonte[:220])
                tb_f.FontSize = 10
                tb_f.Foreground = _brush("#64748B")
                tb_f.Margin = Thickness(18, 4, 0, 0)
                tb_f.TextWrapping = tb_f.TextWrapping.__class__.Wrap
                sp.Children.Add(tb_f)

            card.Child = sp
            self._sp.Children.Add(card)
            self._checks.append((ck, rec))

        msg = u"{0} ambiente(s) extraído(s) via {1}.".format(len(recs), modo)
        if avisos:
            msg += u"\n" + u"\n".join(avisos)
        self._tx_status.Text = msg
        self._atualizar_btn()

    def _atualizar_btn(self):
        self._btn_salvar.IsEnabled = any(bool(ck.IsChecked) for ck, _ in self._checks)

    def _invalidar_conferencia(self, sender, args):
        self._checks = []
        self._sp.Children.Clear()
        self._btn_salvar.IsEnabled = False
        self._tx_status.Text = u"Extraia os acabamentos do texto atualizado."

    def _on_conferir(self, sender, args):
        from Snippets import _conferencia_memorial
        selecionadas = [rec for ck, rec in self._checks if bool(ck.IsChecked)]
        try:
            self.ids_conferencia = _conferencia_memorial.abrir_resultados(self._doc, selecionadas, self.win)
            if self.ids_conferencia:
                self.win.Close()
        except Exception as erro:
            forms.alert(unicode(erro), title=u"Conferência de memorial", warn_icon=True)

    def _on_salvar(self, sender, args):
        selecionadas = [rec for ck, rec in self._checks if bool(ck.IsChecked)]
        if not selecionadas:
            return
        def confirmar(nome):
            return forms is not None and forms.alert(
                u"Substituir o preset existente ‘{0}’?".format(nome),
                title=u"Confirmar substituição", yes=True, no=True, ok=False,
            )

        salvos, erros = salvar_receitas_como_presets(selecionadas, confirmar_substituicao=confirmar)
        msg = u"Presets salvos: {0}\n{1}".format(len(salvos), u", ".join(salvos))
        if erros:
            msg += u"\n\nErros:\n" + u"\n".join(erros[:5])
        if forms is not None:
            forms.alert(msg, title=u"Extrator de Memorial", warn_icon=bool(erros))


def executar():
    if not HAS_WPF:
        return
    win = MemorialExtratorWindow()
    win.ShowDialog()

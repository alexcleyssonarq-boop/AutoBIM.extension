# -*- coding: utf-8 -*-
"""Leitura dos relatórios sintéticos oficiais do SINAPI."""
import tempfile
import os
import sys
import re
import zipfile
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from Snippets import _perfil_escritorio as perfil

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
REGIMES = {"CSD": u"Sem desoneração", "CCD": u"Com desoneração", "CSE": u"Sem encargos sociais"}
UF = set("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split())
PORTAL = "https://www.caixa.gov.br/site/Paginas/downloads.aspx#categoria_888"
LIMITE_ZIP = 40 * 1024 * 1024
IRONPYTHON = sys.platform == "cli"


class _temporario(object):
    def __init__(self, dados):
        self.dados = dados

    def __enter__(self):
        tmp = tempfile.NamedTemporaryFile(delete=False)
        self.caminho = tmp.name
        try:
            with tmp:
                tmp.write(self.dados)
        except Exception:
            os.remove(self.caminho)
            raise
        self.dados = None
        return self.caminho

    def __exit__(self, tipo, erro, tb):
        os.remove(self.caminho)


class _ZipNet(object):
    def __init__(self, caminho):
        import clr
        clr.AddReference("System.IO.Compression")
        # System.Xml antes de System.Xml.Linq: se o namespace System.Xml for
        # materializado so com o Linq, o IronPython nao enxerga o XmlReader
        # mesmo apos um AddReference tardio (Revit 2021).
        clr.AddReference("System.Xml")
        clr.AddReference("System.Xml.Linq")
        from System.IO import File
        from System.IO.Compression import ZipArchive, ZipArchiveMode
        stream = File.OpenRead(caminho)
        try:
            self.zip = ZipArchive(stream, ZipArchiveMode.Read)
        except Exception:
            stream.Dispose()
            raise

    def open(self, caminho):
        entrada = self.zip.GetEntry(caminho)
        if entrada is None:
            raise ValueError(u"Arquivo interno ausente: {}".format(caminho))
        return entrada.Open()

    def read(self, caminho):
        from System.IO import StreamReader
        leitor = StreamReader(self.open(caminho))
        try:
            return leitor.ReadToEnd()
        finally:
            leitor.Dispose()

    def namelist(self):
        return [entrada.FullName for entrada in self.zip.Entries]

    def close(self):
        self.zip.Dispose()


class _livro(object):
    def __init__(self, pacote):
        self.pacote = pacote

    def _abrir_net(self):
        from System.IO import File, Path
        externo = _ZipNet(self.pacote)
        self.caminho = Path.GetTempFileName()
        try:
            entradas = [e for e in externo.zip.Entries if re.search(r"(?i)sinapi_refer.*\.xlsx$", e.Name)]
            if len(entradas) != 1 or entradas[0].Length > LIMITE_ZIP:
                raise ValueError(u"Escolha o ZIP mensal XLSX original, com um relatório de Referência.")
            origem = entradas[0].Open()
            try:
                destino = File.Create(self.caminho)
                try:
                    origem.CopyTo(destino)
                finally:
                    destino.Dispose()
            finally:
                origem.Dispose()
            self.livro = _ZipNet(self.caminho)
            return self.livro
        except Exception:
            os.remove(self.caminho)
            raise
        finally:
            externo.close()

    def __enter__(self):
        if IRONPYTHON and isinstance(self.pacote, str):
            return self._abrir_net()
        with zipfile.ZipFile(self.pacote) as zip_externo:
            arquivos = [i for i in zip_externo.infolist() if re.search(r"(?i)sinapi_refer.*\.xlsx$", i.filename)]
            if len(arquivos) != 1 or arquivos[0].file_size > LIMITE_ZIP:
                raise ValueError(u"Escolha o ZIP mensal XLSX original, com um relatório de Referência.")
            dados = zip_externo.read(arquivos[0])
        self.temporario = _temporario(dados)
        caminho = self.temporario.__enter__()
        try:
            self.livro = zipfile.ZipFile(caminho)
        except Exception:
            self.temporario.__exit__(None, None, None)
            raise
        return self.livro

    def __exit__(self, tipo, erro, tb):
        try:
            self.livro.close()
        finally:
            if hasattr(self, "caminho"):
                os.remove(self.caminho)
            else:
                self.temporario.__exit__(tipo, erro, tb)


def _abas(livro):
    if isinstance(livro, _ZipNet):
        from System.Xml.Linq import XDocument, XName
        def carregar(caminho):
            dados = livro.open(caminho)
            try:
                return XDocument.Load(dados).Root
            finally:
                dados.Dispose()
        raiz = carregar("xl/workbook.xml")
        relacoes = carregar("xl/_rels/workbook.xml.rels")
        paths = {r.Attribute("Id").Value: r.Attribute("Target").Value for r in relacoes.Elements()}
        tag = XName.Get("sheet", NS[1:-1])
        chave = XName.Get("id", REL[1:].split("}")[0])
        abas = {}
        for aba in raiz.Descendants(tag):
            nome = aba.Attribute("name").Value
            if nome in REGIMES:
                caminho = paths[aba.Attribute(chave).Value]
                abas[nome] = caminho.lstrip("/") if caminho.startswith("/") else "xl/" + caminho
        return abas
    raiz = ET.fromstring(livro.read("xl/workbook.xml"))
    rels = ET.fromstring(livro.read("xl/_rels/workbook.xml.rels"))
    paths = {r.get("Id"): r.get("Target") for r in rels}
    return {a.get("name"): paths[a.get(REL)].lstrip("/") if paths[a.get(REL)].startswith("/")
            else "xl/" + paths[a.get(REL)] for a in raiz.iter(NS + "sheet") if a.get("name") in REGIMES}


def _strings(livro):
    if "xl/sharedStrings.xml" not in livro.namelist():
        return []
    if isinstance(livro, _ZipNet):
        from System.Xml.Linq import XDocument, XName
        dados = livro.open("xl/sharedStrings.xml")
        try:
            raiz = XDocument.Load(dados).Root
            texto = XName.Get("t", NS[1:-1])
            return [u"".join(t.Value for t in si.Descendants(texto)) for si in raiz.Elements()]
        finally:
            dados.Dispose()
    raiz = ET.fromstring(livro.read("xl/sharedStrings.xml"))
    return [u"".join(t.text or u"" for t in si.iter(NS + "t")) for si in raiz]


def _codigo_celula(valor, formula):
    if re.match(r"^[1-9]\d+$", valor) or not formula.upper().startswith("HYPERLINK("):
        return valor
    match = re.search(r"[,;]\s*([1-9]\d+)\s*\)\s*$", formula)
    return match.group(1) if match else valor


def _linha_net(row, strings, colunas, tags):
    valor_tag, formula_tag, tipo_at, ref_at, linha_at = tags
    num = int(row.Attribute(linha_at).Value)
    valores = {}
    for cel in row.Elements():
        col = cel.Attribute(ref_at).Value.rstrip("0123456789")
        if num > 10 and colunas is not None and col not in colunas:
            continue
        v = cel.Element(valor_tag)
        tipo = cel.Attribute(tipo_at)
        val = v.Value if v is not None else u""
        if tipo is not None and tipo.Value == "s":
            val = strings[int(val)]
        if col == "B" and num > 10:
            formula = cel.Element(formula_tag)
            if formula is not None:
                val = _codigo_celula(val, formula.Value)
        valores[col] = val
    return num, valores


def _linhas_net(livro, caminho, strings, colunas):
    import clr
    clr.AddReference("System.Xml")
    from System.Xml.Linq import XElement, XName
    ns = NS[1:-1]
    tags = (XName.Get("v", ns), XName.Get("f", ns),
            XName.Get("t"), XName.Get("r"), XName.Get("r"))
    try:
        from System.Xml import XmlReader
    except ImportError:
        # Sessao em que o namespace System.Xml ja foi materializado sem a
        # referencia (cache do IronPython): le a aba inteira via XDocument.
        XmlReader = None
    dados = livro.open(caminho)
    try:
        if XmlReader is None:
            from System.Xml.Linq import XDocument
            raiz = XDocument.Load(dados).Root
            for row in raiz.Descendants(XName.Get("row", ns)):
                yield _linha_net(row, strings, colunas, tags)
            return
        leitor = XmlReader.Create(dados)
        try:
            while leitor.ReadToFollowing("row", ns):
                filho = leitor.ReadSubtree()
                try:
                    row = XElement.Load(filho)
                finally:
                    filho.Dispose()
                yield _linha_net(row, strings, colunas, tags)
        finally:
            leitor.Dispose()
    finally:
        dados.Dispose()


def _linhas(livro, caminho, strings, colunas=None):
    if isinstance(livro, _ZipNet):
        return _linhas_net(livro, caminho, strings, colunas)
    return _linhas_py(livro, caminho, strings, colunas)


def _linhas_py(livro, caminho, strings, colunas):
    dados = livro.open(caminho)
    try:
        for _, row in ET.iterparse(dados, events=("end",)):
            if row.tag != NS + "row":
                continue
            valores = {}
            num = int(row.get("r"))
            for cel in row:
                col = cel.get("r", "").rstrip("0123456789")
                if num > 10 and colunas is not None and col not in colunas:
                    continue
                val = cel.findtext(NS + "v") or u""
                if cel.get("t") == "s":
                    val = strings[int(val)]
                elif cel.get("t") == "inlineStr":
                    val = u"".join(t.text or u"" for t in cel.iter(NS + "t"))
                if col == "B" and num > 10:
                    val = _codigo_celula(val, cel.findtext(NS + "f") or "")
                valores[col] = val
            row.clear()
            yield num, valores
    finally:
        dados.close()


def _dados_aba(livro, aba, strings):
    metadados = {}
    linhas = _linhas(livro, aba, strings)
    try:
        for num, linha in linhas:
            if num == 3:
                mes = linha.get("B", "")
                if not re.match(r"^(0[1-9]|1[0-2])/\d{4}$", mes):
                    raise ValueError(u"Mês de referência não encontrado.")
                metadados["mes"] = mes
            if num == 9:
                metadados["ufs"] = {uf: col for col, uf in linha.items() if uf in UF}
            if num == 10:
                cols = metadados.get("ufs", {})
                if not metadados.get("mes") or not cols or any(
                        not linha.get(c, u"").lower().startswith(u"custo") for c in cols.values()):
                    raise ValueError(u"Cabeçalho de custos do SINAPI não reconhecido.")
                return metadados
    finally:
        linhas.close()
    raise ValueError(u"Relatório de composições incompleto.")


def opcoes(pacote):
    with _livro(pacote) as livro:
        strings = _strings(livro)
        return {regime: _dados_aba(livro, aba, strings) for regime, aba in _abas(livro).items()}


def unidade(texto):
    return texto.strip().lower().replace(u"²", u"2").replace(u"³", u"3")


def carregar_base(pacote, uf, regime, mes):
    with _livro(pacote) as livro:
        aba = _abas(livro).get(regime)
        if aba is None:
            raise ValueError(u"Regime indisponível no arquivo.")
        strings = _strings(livro)
        meta = _dados_aba(livro, aba, strings)
        if meta["mes"] != mes or uf not in meta["ufs"]:
            raise ValueError(u"Mês ou UF indisponível no arquivo.")
        coluna = meta["ufs"][uf]
        itens = {}
        for num, linha in _linhas(livro, aba, strings, set(("B", "C", "D", coluna))):
            codigo = linha.get("B", "").strip()
            if num <= 10 or not re.match(r"^[1-9]\d+$", codigo):
                continue
            valor = linha.get(coluna, "").strip()
            try:
                custo = Decimal(valor.replace(",", "."))
            except InvalidOperation:
                custo = None
            if custo is not None and (not custo.is_finite() or custo <= 0):
                custo = None
            item = dict(codigo=codigo, descricao=linha.get("C", "").strip(),
                        unidade=unidade(linha.get("D", "")), custo=str(custo) if custo is not None else None)
            if codigo in itens and itens[codigo] != item:
                raise ValueError(u"Código duplicado com valores divergentes: {}".format(codigo))
            itens[codigo] = item
    if not itens:
        raise ValueError(u"Nenhuma composição válida encontrada.")
    return dict(mes=mes, uf=uf, regime=regime, itens=itens, versao=1)


def pasta_local():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "AutoBIM", "SINAPI")


def guardar_base(base, pasta=None):
    pasta = pasta or pasta_local()
    if not os.path.isdir(pasta):
        os.makedirs(pasta)
    mes, ano = base["mes"].split("/")
    nome = "base-{}-{}-{}-{}.json".format(ano, mes, base["uf"], base["regime"])
    destino = os.path.join(pasta, nome)
    perfil.salvar_json(destino, base)
    return destino


def bases_locais(pasta=None):
    pasta = pasta or pasta_local()
    if not os.path.isdir(pasta):
        return []
    return sorted([os.path.join(pasta, nome) for nome in os.listdir(pasta) if
                   re.match(r"^base-\d{4}-\d{2}-[A-Z]{2}-CS[DE]\.json$", nome)
                   or re.match(r"^base-\d{4}-\d{2}-[A-Z]{2}-CCD\.json$", nome)], reverse=True)


def ler_base(caminho):
    return perfil.ler_json(caminho)


def preco_vinculado(base, codigo, unidade_revit):
    item = base["itens"].get(codigo)
    if item is None or item["unidade"] != unidade(unidade_revit):
        return None
    return dict(codigo=codigo, descricao=item["descricao"], competencia=base["mes"],
                uf=base["uf"], regime=REGIMES[base["regime"]],
                fonte=u"CAIXA · SINAPI · {} · {} · {}".format(base["mes"], base["uf"], REGIMES[base["regime"]]),
                preco_unitario=None if item["custo"] is None else Decimal(item["custo"]))



def _config_path():
    return os.path.join(pasta_local(), "preferencias.json")


def preferencias():
    caminho = _config_path()
    return perfil.ler_json(caminho) if os.path.isfile(caminho) else {}


def salvar_preferencias(dados):
    pasta = pasta_local()
    if not os.path.isdir(pasta):
        os.makedirs(pasta)
    perfil.salvar_json(_config_path(), dados)


def _cliente():
    try:
        from urllib.parse import urlsplit
        from urllib.request import build_opener, HTTPRedirectHandler, HTTPCookieProcessor
    except ImportError:
        from urlparse import urlsplit
        from urllib2 import build_opener, HTTPRedirectHandler, HTTPCookieProcessor

    class RedirecionamentoCaixa(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            partes = urlsplit(newurl)
            if partes.scheme != "https" or partes.hostname not in ("www.caixa.gov.br", "caixa.gov.br"):
                raise ValueError(u"O portal redirecionou para fora da origem HTTPS da CAIXA.")
            return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)

    cliente = build_opener(RedirecionamentoCaixa(), HTTPCookieProcessor())
    cliente.addheaders = [("User-Agent", "AutoBIM/SINAPI"), ("Referer", PORTAL)]
    return cliente


def referencias_portal(html):
    """Extrai competências de arquivos XLSX anunciados no portal oficial."""
    return sorted(set(re.findall(r"(?i)SINAPI-(20\d{2})-(0[1-9]|1[0-2])-formato-xlsx", html)), reverse=True)


def consultar_caixa(uf, regime, atual=None):
    import json
    try:
        from urllib.parse import urlsplit
        from urllib.request import Request
    except ImportError:
        from urlparse import urlsplit
        from urllib2 import Request
    cliente = _cliente()
    # A categoria 888 do portal carrega os arquivos pelo catálogo público.
    catalogo = ("https://www.caixa.gov.br/_api/web/lists/getbytitle('Downloads')/Items?"
                "$select=Title,EncodedAbsUrl,Categoria/ID&$expand=Categoria"
                "&$filter=Categoria/ID%20eq%20888%20and%20FSObjType%20eq%200&$top=500")
    resposta = cliente.open(Request(catalogo, headers={"Accept": "application/json;odata=verbose"}), timeout=12)
    try:
        publicacoes = json.loads(resposta.read(8 * 1024 * 1024).decode("utf-8-sig"))["d"]["results"]
    finally:
        resposta.close()
    encontrados = [(ano, mes, item["EncodedAbsUrl"]) for item in publicacoes
                   for ano, mes in referencias_portal(item.get("Title") or "")]
    if not encontrados:
        raise ValueError(u"O portal não apresentou arquivos XLSX mensais nesta consulta.")
    ano, mes, url = max(encontrados)
    referencia = "{}/{}".format(mes, ano)
    if atual and (ano, mes) <= (atual[3:], atual[:2]):
        return None
    partes = urlsplit(url)
    if partes.hostname not in ("www.caixa.gov.br", "caixa.gov.br") or not partes.path.lower().endswith(".zip"):
        raise ValueError(u"O catálogo não retornou um endereço ZIP da CAIXA.")
    url = "https://www.caixa.gov.br" + partes.path + "?download=1"
    resposta = cliente.open(url, timeout=20)
    try:
        dados = resposta.read(LIMITE_ZIP + 1)
    finally:
        resposta.close()
    if len(dados) > LIMITE_ZIP or not dados.startswith(b"PK"):
        raise ValueError(u"A CAIXA não retornou um ZIP XLSX válido.")
    with _temporario(dados) as caminho:
        return carregar_base(caminho, uf, regime, referencia)


GUID_VINCULO = "baa40bf4-b501-4c85-8726-0d8b74043235"


def _schema_vinculo(criar=False):
    from Autodesk.Revit.DB.ExtensibleStorage import AccessLevel, Schema, SchemaBuilder
    from System import Guid, String
    guid = Guid(GUID_VINCULO)
    schema = Schema.Lookup(guid)
    if schema is None and criar:
        builder = SchemaBuilder(guid)
        builder.SetSchemaName("AutoBIMVinculoSinapi")
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.AddSimpleField("Codigos", String)
        schema = builder.Finish()
    return schema


def codigos(tipo):
    import json
    from System import String
    schema = _schema_vinculo()
    if schema is not None:
        entidade = tipo.GetEntity(schema)
        if entidade.IsValid():
            return json.loads(entidade.Get[String](schema.GetField("Codigos")))
    return {}


def vincular(doc, tipo, categoria, codigo):
    import json
    from Autodesk.Revit.DB import Transaction, TransactionStatus
    from Autodesk.Revit.DB.ExtensibleStorage import Entity
    from System import String
    dados = codigos(tipo)
    if codigo:
        dados[categoria] = codigo
    else:
        dados.pop(categoria, None)
    schema = _schema_vinculo(criar=True)
    entidade = Entity(schema)
    entidade.Set[String](schema.GetField("Codigos"), json.dumps(dados))
    with Transaction(doc, u"AutoBIM — Vincular composição SINAPI") as tx:
        if tx.Start() != TransactionStatus.Started:
            raise RuntimeError(u"O Revit não iniciou a gravação do vínculo.")
        tipo.SetEntity(entidade)
        if tx.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não confirmou o vínculo.")

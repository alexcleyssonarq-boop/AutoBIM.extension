# -*- coding: utf-8 -*-
"""Extracao de texto de PDF sem dependencias externas (stdlib apenas).

Parser minimo para memoriais descritivos: streams de conteudo com
FlateDecode (zlib), ASCII85Decode e ASCIIHexDecode; operadores de texto
Tj/TJ/'/"; fontes WinAnsi (cp1252), UTF-16BE e ToUnicode (bfchar/bfrange)
quando presente. Limites declarados: PDF escaneado (imagem, sem camada de
texto) nao e lido (sem OCR), PDF protegido por senha e recusado e fontes
com encoding customizado sem ToUnicode podem gerar caracteres trocados.

Compativel com IronPython 2.7 e CPython 3.
"""

import base64
import os
import re
import zlib

try:
    unicode
except NameError:
    unicode = str


class PdfSemTexto(Exception):
    """PDF sem camada de texto extraivel (ex.: escaneado)."""


class PdfInvalido(Exception):
    """Arquivo que nao e PDF legivel ou esta protegido."""


def _b(valor):
    return valor if isinstance(valor, bytes) else valor.encode("latin-1")


def _byte(dados, i):
    v = dados[i]
    return v if isinstance(v, int) else ord(v)


def _objetos(dados):
    """Retorna {numero: (dicionario_bytes, stream_bytes_ou_None)}."""
    objetos = {}
    for m in re.finditer(br"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj\b", dados, re.DOTALL):
        numero = int(m.group(1))
        corpo = m.group(3)
        stream = None
        dic = corpo
        sm = re.search(br"\bstream\r?\n", corpo)
        if sm:
            dic = corpo[:sm.start()]
            resto = corpo[sm.end():]
            fim = resto.rfind(b"endstream")
            stream = resto[:fim] if fim >= 0 else resto
            stream = stream.rstrip(b"\r\n")
        objetos[numero] = (dic, stream)
    return objetos


def _decodificar_stream(dic, stream):
    if stream is None:
        return None
    filtros = re.findall(br"/(FlateDecode|ASCII85Decode|ASCIIHexDecode|LZWDecode|RunLengthDecode)\b", dic)
    dados = stream
    for filtro in filtros:
        try:
            if filtro == b"FlateDecode":
                dados = zlib.decompress(dados)
            elif filtro == b"ASCII85Decode":
                limpo = re.sub(br"\s", b"", dados).rstrip(b"~>")
                dados = base64.a85decode(limpo, adobe=False)
            elif filtro == b"ASCIIHexDecode":
                limpo = re.sub(br"[^0-9A-Fa-f]", b"", dados.split(b">")[0])
                if len(limpo) % 2:
                    limpo += b"0"
                dados = base64.b16decode(limpo.upper())
            else:
                return None
        except Exception:
            return None
    return dados


def _parse_tounicode(texto_stream):
    """Mapa codigo -> unicode a partir de um CMap ToUnicode."""
    mapa = {}
    if not texto_stream:
        return mapa
    for bloco in re.finditer(br"beginbfchar(.*?)endbfchar", texto_stream, re.DOTALL):
        for par in re.finditer(br"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", bloco.group(1)):
            mapa[int(par.group(1), 16)] = _hex_para_unicode(par.group(2))
    for bloco in re.finditer(br"beginbfrange(.*?)endbfrange", texto_stream, re.DOTALL):
        corpo = bloco.group(1)
        for trio in re.finditer(br"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", corpo):
            ini, fim = int(trio.group(1), 16), int(trio.group(2), 16)
            base = _hex_para_unicode(trio.group(3))
            if len(base) == 1 and 0 <= fim - ini <= 65535:
                for codigo in range(ini, fim + 1):
                    mapa[codigo] = unichr(ord(base) + (codigo - ini)) if _py2() else chr(ord(base) + (codigo - ini))
        for lista in re.finditer(br"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", corpo, re.DOTALL):
            ini = int(lista.group(1), 16)
            for i, destino in enumerate(re.findall(br"<([0-9A-Fa-f]+)>", lista.group(3))):
                mapa[ini + i] = _hex_para_unicode(destino)
    return mapa


def _py2():
    try:
        unichr
        return True
    except NameError:
        return False


def _hex_para_unicode(hex_bytes):
    bruto = base64.b16decode(hex_bytes.upper()) if len(hex_bytes) % 2 == 0 else base64.b16decode(b"0" + hex_bytes.upper())
    if len(bruto) >= 2 and len(bruto) % 2 == 0:
        try:
            return bruto.decode("utf-16-be")
        except Exception:
            pass
    return bruto.decode("cp1252", "replace")


def _mapas_por_fonte(objetos):
    """{nome_recurso: mapa_tounicode} resolvendo /Font << /F1 N 0 R >>."""
    mapas_obj = {}
    for numero, (dic, stream) in objetos.items():
        dec = _decodificar_stream(dic, stream) if stream else None
        if dec and (b"beginbfchar" in dec or b"beginbfrange" in dec):
            mapas_obj[numero] = _parse_tounicode(dec)
    fonte_mapa = {}
    for numero, (dic, stream) in objetos.items():
        m = re.search(br"/ToUnicode\s+(\d+)\s+\d+\s+R", dic)
        if m and int(m.group(1)) in mapas_obj:
            fonte_mapa[numero] = mapas_obj[int(m.group(1))]
    recursos = {}
    for numero, (dic, stream) in objetos.items():
        for nome, ref in re.findall(br"/([A-Za-z0-9_+\-]+)\s+(\d+)\s+\d+\s+R", dic):
            ref = int(ref)
            if ref in fonte_mapa and nome not in recursos:
                recursos[nome] = fonte_mapa[ref]
    return recursos, list(mapas_obj.values())


def _decodificar_bytes_texto(bruto, mapa):
    if not bruto:
        return u""
    if mapa:
        dois = max(mapa.keys()) > 255 if mapa else False
        if dois and len(bruto) % 2 == 0:
            saida = []
            for i in range(0, len(bruto), 2):
                codigo = _byte(bruto, i) * 256 + _byte(bruto, i + 1)
                saida.append(mapa.get(codigo, u""))
            if any(saida):
                return u"".join(saida)
        saida = [mapa.get(_byte(bruto, i), u"") for i in range(len(bruto))]
        if any(saida):
            return u"".join(saida)
    if bruto[:2] == b"\xfe\xff":
        return bruto[2:].decode("utf-16-be", "replace")
    if len(bruto) >= 4 and len(bruto) % 2 == 0:
        zeros = sum(1 for i in range(0, len(bruto), 2) if _byte(bruto, i) == 0)
        if zeros >= len(bruto) // 4:
            return bruto.decode("utf-16-be", "replace")
    return bruto.decode("cp1252", "replace")


def _ler_string_literal(dados, i):
    """Le ( ... ) a partir de i (posicao do '('); retorna (bytes, proximo_i)."""
    saida = bytearray()
    nivel = 1
    i += 1
    escapes = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12,
               ord("("): 40, ord(")"): 41, ord("\\"): 92}
    while i < len(dados) and nivel:
        c = _byte(dados, i)
        if c == 92:  # barra invertida
            i += 1
            if i >= len(dados):
                break
            e = _byte(dados, i)
            if e in escapes:
                saida.append(escapes[e])
                i += 1
            elif 48 <= e <= 55:  # octal ate 3 digitos
                valor = 0
                for _ in range(3):
                    if i < len(dados) and 48 <= _byte(dados, i) <= 55:
                        valor = valor * 8 + (_byte(dados, i) - 48)
                        i += 1
                    else:
                        break
                saida.append(valor & 0xFF)
            elif e in (10, 13):  # continuacao de linha
                if e == 13 and i + 1 < len(dados) and _byte(dados, i + 1) == 10:
                    i += 1
                i += 1
            else:
                saida.append(e)
                i += 1
        elif c == 40:
            nivel += 1
            saida.append(c)
            i += 1
        elif c == 41:
            nivel -= 1
            if nivel:
                saida.append(c)
            i += 1
        else:
            saida.append(c)
            i += 1
    return bytes(saida), i


def _texto_do_conteudo(conteudo, recursos, mapas):
    partes = []
    mapa_atual = mapas[0] if len(mapas) == 1 else None
    pilha = []  # operandos recentes: ("str", bytes) | ("num", float) | ("nome", bytes) | ("arr", list)
    i = 0
    n = len(conteudo)
    while i < n:
        c = _byte(conteudo, i)
        if c in (9, 10, 12, 13, 32):
            i += 1
            continue
        if c == 37:  # comentario
            while i < n and _byte(conteudo, i) not in (10, 13):
                i += 1
            continue
        if c == 40:
            bruto, i = _ler_string_literal(conteudo, i)
            pilha.append(("str", bruto))
            continue
        if c == 60 and i + 1 < n and _byte(conteudo, i + 1) != 60:
            fim = conteudo.find(b">", i)
            if fim < 0:
                break
            hexs = re.sub(br"[^0-9A-Fa-f]", b"", conteudo[i + 1:fim])
            if len(hexs) % 2:
                hexs += b"0"
            try:
                pilha.append(("str", base64.b16decode(hexs.upper())))
            except Exception:
                pilha.append(("str", b""))
            i = fim + 1
            continue
        if c == 91:  # array [ ... ] (TJ)
            itens = []
            i += 1
            while i < n and _byte(conteudo, i) != 93:
                ci = _byte(conteudo, i)
                if ci == 40:
                    bruto, i = _ler_string_literal(conteudo, i)
                    itens.append(("str", bruto))
                elif ci == 60 and i + 1 < n and _byte(conteudo, i + 1) != 60:
                    fim = conteudo.find(b">", i)
                    if fim < 0:
                        break
                    hexs = re.sub(br"[^0-9A-Fa-f]", b"", conteudo[i + 1:fim])
                    if len(hexs) % 2:
                        hexs += b"0"
                    try:
                        itens.append(("str", base64.b16decode(hexs.upper())))
                    except Exception:
                        pass
                    i = fim + 1
                else:
                    m = re.match(br"[+-]?\d+(?:\.\d+)?", conteudo[i:])
                    if m:
                        itens.append(("num", float(m.group(0))))
                        i += len(m.group(0))
                    else:
                        i += 1
            i += 1
            pilha.append(("arr", itens))
            continue
        m = re.match(br"/([A-Za-z0-9_+\-]+)", conteudo[i:])
        if m:
            pilha.append(("nome", m.group(1)))
            i += len(m.group(0))
            continue
        m = re.match(br"[+-]?\d+(?:\.\d+)?", conteudo[i:])
        if m:
            pilha.append(("num", float(m.group(0))))
            i += len(m.group(0))
            continue
        m = re.match(br"[A-Za-z'\"*]+", conteudo[i:])
        if m:
            operador = m.group(0)
            i += len(operador)
            if operador == b"Tf":
                nomes = [v for t, v in pilha if t == "nome"]
                if nomes:
                    mapa_atual = recursos.get(nomes[-1], mapa_atual)
            elif operador in (b"Tj", b"'", b'"'):
                textos = [v for t, v in pilha if t == "str"]
                if operador in (b"'", b'"'):
                    partes.append(u"\n")
                if textos:
                    partes.append(_decodificar_bytes_texto(textos[-1], mapa_atual))
            elif operador == b"TJ":
                arrs = [v for t, v in pilha if t == "arr"]
                if arrs:
                    for tipo, valor in arrs[-1]:
                        if tipo == "str":
                            partes.append(_decodificar_bytes_texto(valor, mapa_atual))
                        elif tipo == "num" and valor < -120:
                            partes.append(u" ")
            elif operador in (b"Td", b"TD", b"T*"):
                partes.append(u"\n")
            elif operador == b"ET":
                partes.append(u"\n")
            pilha = []
            continue
        i += 1
    return u"".join(partes)


def extrair_texto_pdf_bytes(dados):
    """Extrai o texto de um PDF (bytes). Retorna (texto, meta)."""
    if not dados or b"%PDF-" not in dados[:1024]:
        raise PdfInvalido(u"O arquivo nao parece ser um PDF valido.")
    if b"/Encrypt" in dados:
        raise PdfInvalido(u"PDF protegido por senha: remova a protecao ou cole o texto do memorial.")
    objetos = _objetos(dados)
    recursos, mapas = _mapas_por_fonte(objetos)
    paginas = []
    streams_texto = 0
    for numero in sorted(objetos.keys()):
        dic, stream = objetos[numero]
        if stream is None or b"/Subtype /Image" in dic or b"/Subtype/Image" in dic:
            continue
        conteudo = _decodificar_stream(dic, stream)
        if not conteudo:
            continue
        if b"beginbfchar" in conteudo or b"beginbfrange" in conteudo:
            continue
        if b"Tj" not in conteudo and b"TJ" not in conteudo:
            continue
        texto = _texto_do_conteudo(conteudo, recursos, mapas)
        if texto.strip():
            streams_texto += 1
            paginas.append(texto)
    bruto = u"\n".join(paginas)
    linhas = []
    for linha in bruto.splitlines():
        linha = re.sub(r"[ \t]+", u" ", linha).strip()
        if linha:
            linhas.append(linha)
    texto = u"\n".join(linhas)
    if len(re.sub(r"\s", u"", texto)) < 10:
        raise PdfSemTexto(
            u"Nao foi encontrado texto extraivel no PDF. Se ele for escaneado "
            u"(imagem), faca OCR antes ou cole o texto do memorial.")
    meta = {
        "streams_texto": streams_texto,
        "caracteres": len(texto),
        "linhas": len(linhas),
        "tounicode": bool(mapas),
    }
    return texto, meta


def extrair_texto_pdf(caminho):
    """Extrai o texto do PDF em `caminho`. Retorna (texto, meta)."""
    if not caminho or not os.path.isfile(caminho):
        raise PdfInvalido(u"Arquivo PDF nao encontrado: {0}".format(unicode(caminho or u"")))
    with open(caminho, "rb") as f:
        return extrair_texto_pdf_bytes(f.read())

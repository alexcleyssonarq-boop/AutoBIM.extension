# -*- coding: utf-8 -*-
"""Pacotes locais de imagens e religação de texturas em materiais Revit."""

import hashlib
import json
import ntpath
import os
import re
import shutil
import tempfile

try:
    unicode
except NameError:
    unicode = str

MANIFESTO = "texturas.json"
_EXTENSAO = re.compile(r"^\.[a-z0-9]{1,8}\Z")
_ARQUIVO = re.compile(r"^[a-f0-9]{64}\.[a-z0-9]{1,8}\Z")


def _hash(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def _chave(caminho):
    return ntpath.normcase(ntpath.normpath(caminho))


def exportar(caminhos, pasta_destino):
    """Copia os arquivos legíveis para uma nova pasta e registra a origem de cada um."""
    pasta = tempfile.mkdtemp(prefix="AutoBIM-Texturas-", dir=pasta_destino)
    itens = {}
    faltantes = []
    try:
        for caminho in sorted(set(caminhos)):
            extensao = os.path.splitext(caminho)[1].lower()
            if not _EXTENSAO.match(extensao) or not os.path.isfile(caminho):
                faltantes.append(caminho)
                continue
            try:
                nome = _hash(caminho) + extensao
            except (IOError, OSError):
                faltantes.append(caminho)
                continue
            destino = os.path.join(pasta, nome)
            if not os.path.isfile(destino):
                shutil.copyfile(caminho, destino)
                if _hash(destino) != nome.split(".")[0]:
                    raise IOError(u"A textura mudou durante a exportação. {}".format(caminho))
            itens[caminho] = nome
        with open(os.path.join(pasta, MANIFESTO), "wb") as arquivo:
            arquivo.write(json.dumps({"versao": 1, "imagens": itens}, ensure_ascii=False, indent=2).encode("utf-8"))
    except Exception:
        shutil.rmtree(pasta, ignore_errors=True)
        raise
    return pasta, faltantes


def resolver_pacote(pasta, caminhos):
    """Resolve referências pelo caminho original e verifica a integridade da cópia."""
    with open(os.path.join(pasta, MANIFESTO), "rb") as arquivo:
        dados = json.loads(arquivo.read().decode("utf-8-sig"))
    if not isinstance(dados, dict) or dados.get("versao") != 1 or not isinstance(dados.get("imagens"), dict):
        raise ValueError(u"Formato de pacote de texturas incompatível.")
    imagens = {}
    for origem, nome in dados["imagens"].items():
        if not isinstance(nome, unicode) or not _ARQUIVO.match(nome):
            raise ValueError(u"O manifesto contém um nome de imagem inválido.")
        chave = _chave(origem)
        if chave in imagens and imagens[chave] != nome:
            raise ValueError(u"O manifesto contém imagens conflitantes para o mesmo caminho.")
        imagens[chave] = nome
    verificados = {}
    resultado = {}
    for caminho in caminhos:
        nome = imagens.get(_chave(caminho))
        if nome and nome not in verificados:
            copia = os.path.abspath(os.path.join(pasta, nome))
            try:
                valida = os.path.isfile(copia) and _hash(copia) == nome.split(".")[0]
            except (IOError, OSError):
                valida = False
            verificados[nome] = copia if valida else None
        resultado[caminho] = verificados.get(nome)
    return resultado


def _bitmaps(asset):
    from Autodesk.Revit.DB.Visual import Asset, AssetPropertyString

    for idx in range(asset.Size):
        propriedade = asset[idx]
        if isinstance(propriedade, AssetPropertyString) and propriedade.Name == "unifiedbitmap_Bitmap":
            if propriedade.Value:
                yield propriedade
        for conexao in range(propriedade.NumberOfConnectedProperties):
            conectado = propriedade.GetConnectedProperty(conexao)
            if isinstance(conectado, Asset):
                for bitmap in _bitmaps(conectado):
                    yield bitmap


def coletar_materiais(doc):
    """Lê os caminhos de bitmap e os nomes dos materiais que compartilham cada aparência."""
    from Autodesk.Revit.DB import AppearanceAssetElement, FilteredElementCollector, Material

    grupos = {}
    for mat in FilteredElementCollector(doc).OfClass(Material):
        grupos.setdefault(mat.AppearanceAssetId, []).append(unicode(mat.Name))
    registros = []
    for asset_id, materiais in grupos.items():
        aparencia = doc.GetElement(asset_id)
        if not isinstance(aparencia, AppearanceAssetElement):
            continue
        caminhos = sorted(set(unicode(prop.Value) for prop in _bitmaps(aparencia.GetRenderingAsset())))
        if caminhos:
            registros.append({"id": asset_id, "materiais": sorted(materiais), "caminhos": caminhos})
    return registros


def preparar_religacao(registros, pasta):
    destinos = resolver_pacote(pasta, set(c for r in registros for c in r["caminhos"]))
    return [
        {"id": reg["id"], "materiais": reg["materiais"], "origem": origem, "destino": destinos[origem]}
        for reg in registros for origem in reg["caminhos"]
    ]


def aplicar_religacao(doc, previa):
    from Autodesk.Revit.DB import Transaction, TransactionStatus
    from Autodesk.Revit.DB.Visual import AppearanceAssetEditScope

    grupos = {}
    for linha in previa:
        origem, destino = linha["origem"], linha["destino"]
        if destino and _chave(origem) != _chave(destino):
            if not os.path.isfile(destino):
                raise IOError(u"A imagem saiu da pasta do pacote. {}".format(destino))
            grupos.setdefault(linha["id"], {})[origem] = destino
    if not grupos:
        return 0
    total = 0
    with Transaction(doc, u"AutoBIM - Religar Texturas") as transacao:
        if transacao.Start() != TransactionStatus.Started:
            raise RuntimeError(u"O Revit não iniciou a transação de texturas.")
        for asset_id, destinos in grupos.items():
            with AppearanceAssetEditScope(doc) as edicao:
                editavel = edicao.Start(asset_id)
                encontrados = set()
                for prop in _bitmaps(editavel):
                    origem = unicode(prop.Value)
                    if origem in destinos:
                        prop.Value = destinos[origem]
                        encontrados.add(origem)
                        total += 1
                if encontrados != set(destinos):
                    raise RuntimeError(u"Os caminhos do projeto mudaram. Gere outra prévia.")
                edicao.Commit(True)
        if transacao.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não confirmou a religação de texturas.")
    return total

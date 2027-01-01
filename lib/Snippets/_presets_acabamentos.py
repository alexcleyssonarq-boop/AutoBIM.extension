# -*- coding: utf-8 -*-
"""Presets locais para a receita compartilhada de acabamentos."""

import hashlib
import json
import os
import tempfile
import unicodedata

from Snippets import _receita_ambiente as receitas

try:
    unicode
except NameError:
    unicode = str


class PresetExistente(ValueError):
    """O usuário precisa confirmar a substituição."""


def pasta_presets():
    raiz = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(raiz, "AutoBIM", "Presets", "Acabamentos")


def _nome(nome):
    nome = unicodedata.normalize("NFC", unicode(nome or u"").strip())
    if not nome or len(nome) > 120 or any(ord(c) < 32 for c in nome):
        raise ValueError(u"Informe um nome de 1 a 120 caracteres em uma única linha.")
    return nome


def _arquivo(nome):
    # O nome de exibição pode conter barras e outros caracteres reservados.
    return hashlib.sha256(_nome(nome).lower().encode("utf-8")).hexdigest() + ".json"


def validar_receita(receita, nome):
    if not isinstance(receita, dict) or receita.get("schema_version") != receitas.SCHEMA_VERSION:
        raise ValueError(u"Formato de receita incompatível com esta versão do AutoBIM.")
    for categoria in receitas.CATEGORIAS:
        item = receita.get(categoria)
        if not isinstance(item, dict) or not isinstance(item.get("ativo"), bool):
            raise ValueError(u"Receita inválida. Confira a categoria de {}.".format(categoria))
    rec = receitas.normalizar_receita(receita)
    if not any(rec[cat]["ativo"] for cat in receitas.CATEGORIAS):
        raise ValueError(u"Selecione pelo menos um acabamento antes de salvar.")
    rec["meta"]["nome"] = _nome(nome)
    rec["meta"]["origem"] = u"preset"
    return rec


def _ler(caminho):
    with open(caminho, "rb") as arquivo:
        dados = json.loads(arquivo.read().decode("utf-8-sig"))
    meta = dados.get("meta") if isinstance(dados, dict) else None
    nome = _nome(meta.get("nome") if isinstance(meta, dict) else None)
    if os.path.basename(caminho) != _arquivo(nome):
        raise ValueError(u"O nome do preset diverge do cadastro.")
    return validar_receita(dados, nome)


def listar_presets(pasta=None, avisos=None):
    pasta = pasta or pasta_presets()
    if not os.path.isdir(pasta):
        return []
    nomes = []
    for arquivo in os.listdir(pasta):
        if not arquivo.endswith(".json"):
            continue
        try:
            receita = _ler(os.path.join(pasta, arquivo))
            nomes.append(receita["meta"]["nome"])
        except (ValueError, IOError, OSError) as erro:
            if avisos is not None:
                avisos.append(u"{} — {}".format(arquivo, erro))
    return sorted(nomes, key=lambda nome: nome.lower())


def carregar_preset(nome, pasta=None):
    return _ler(os.path.join(pasta or pasta_presets(), _arquivo(nome)))


def salvar_preset(nome, receita, substituir=False, pasta=None):
    rec = validar_receita(receita, nome)
    pasta = pasta or pasta_presets()
    destino = os.path.join(pasta, _arquivo(nome))
    if not os.path.isdir(pasta):
        try:
            os.makedirs(pasta)
        except OSError:
            if not os.path.isdir(pasta):
                raise
    # Gravar na mesma pasta permite trocar o arquivo só após concluir o JSON.
    temporario = tempfile.NamedTemporaryFile(dir=pasta, suffix=".tmp", delete=False)
    try:
        with temporario:
            temporario.write(receitas.serializar_receita_json(rec).encode("utf-8"))
        if substituir and os.path.exists(destino):
            if hasattr(os, "replace"):
                os.replace(temporario.name, destino)
            else:
                from System.IO import File
                File.Replace(temporario.name, destino, None)
        else:
            try:
                if os.name == "nt":
                    os.rename(temporario.name, destino)
                else:
                    os.link(temporario.name, destino)
            except (IOError, OSError):
                if os.path.exists(destino):
                    raise PresetExistente(u"Já existe um preset com este nome.")
                raise
    finally:
        if os.path.exists(temporario.name):
            os.remove(temporario.name)
    return rec["meta"]["nome"]

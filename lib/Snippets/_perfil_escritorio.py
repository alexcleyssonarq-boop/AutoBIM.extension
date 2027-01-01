# -*- coding: utf-8 -*-
"""Intercâmbio local de preferências e presets do AutoBIM."""
import json
import os
import tempfile

from Snippets import _presets_acabamentos as presets

FORMATO = "AutoBIM.PerfilEscritorio"
VERSAO = 1
LIMITE = 16 * 1024 * 1024
PASTA_CONFIG = os.path.dirname(__file__)
MODULOS = {
    "audit_viz": u"Auditoria e visualização",
    "auto_join": u"União automática",
    "ceiling_height": u"Altura de forro",
    "clonar_acabamentos": u"Clonar Acabamentos",
    "conversor_blocos": u"Conversor de Blocos",
    "cortar_revestimento": u"Cortar Revestimento e Gesso",
    "doc_extra": u"Documentação complementar",
    "doc_prefeitura": u"Documentação para prefeitura",
    "doc_sheets": u"Pranchas",
    "doc_tools": u"Ferramentas de documentação",
    "esquadrias_gen": u"Gerador de Esquadrias",
    "finishes_ceilings": u"Acabamentos e forros",
    "floors": u"Pisos por Ambiente",
    "materiais_gen": u"Criador de Materiais",
    "paginacao_parede": u"Paginação de Paredes",
    "produtividade_v110": u"Ferramentas de produtividade",
    "rampas": u"Gerador de Rampas",
    "roof_extras": u"Complementos de cobertura",
    "roof_framing": u"Estrutura de cobertura",
    "section_dims": u"Cotas em corte",
}
ARQUIVOS = {"_{}_settings.json".format(chave): nome for chave, nome in MODULOS.items()}


def ler_json(caminho):
    with open(caminho, "rb") as arq:
        bruto = arq.read(LIMITE + 1)
    if len(bruto) > LIMITE:
        raise ValueError(u"O arquivo ultrapassa 16 MB.")
    return json.loads(bruto.decode("utf-8-sig"))


def salvar_json(caminho, dados, substituir=True):
    bruto = json.dumps(dados, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    if len(bruto) > LIMITE:
        raise ValueError(u"O perfil ultrapassa 16 MB.")
    tmp = tempfile.NamedTemporaryFile(dir=os.path.dirname(os.path.abspath(caminho)), delete=False)
    try:
        with tmp:
            tmp.write(bruto)
        if substituir and os.path.exists(caminho):
            if hasattr(os, "replace"):
                os.replace(tmp.name, caminho)
            else:
                from System.IO import File
                File.Replace(tmp.name, caminho, None)
        elif os.name == "nt":
            os.rename(tmp.name, caminho)
        else:
            os.link(tmp.name, caminho)
    finally:
        if os.path.exists(tmp.name):
            os.remove(tmp.name)


def _preferencias(caminho):
    dados = ler_json(caminho) if os.path.exists(caminho) else None
    if os.path.exists(caminho) and not isinstance(dados, dict):
        raise ValueError(u"Esperado um objeto de preferências.")
    return dados


def exportar(pasta_config=PASTA_CONFIG, pasta_presets=None):
    pacote = dict(formato=FORMATO, versao=VERSAO, preferencias={}, presets=[])
    avisos = []
    for arquivo in sorted(ARQUIVOS):
        try:
            dados = _preferencias(os.path.join(pasta_config, arquivo))
            if dados is not None:
                pacote["preferencias"][arquivo] = dados
        except (ValueError, IOError, OSError) as erro:
            avisos.append(u"{} — {}".format(ARQUIVOS[arquivo], erro))
    for nome in presets.listar_presets(pasta_presets, avisos):
        pacote["presets"].append(presets.carregar_preset(nome, pasta_presets))
    return pacote, avisos


def prever(pacote, pasta_config=PASTA_CONFIG, pasta_presets=None):
    if (not isinstance(pacote, dict) or pacote.get("formato") != FORMATO
            or pacote.get("versao") != VERSAO or not isinstance(pacote.get("preferencias"), dict)
            or not isinstance(pacote.get("presets"), list)):
        raise ValueError(u"Formato ou versão do perfil incompatível.")
    plano = []
    for arquivo, dados in sorted(pacote["preferencias"].items()):
        if arquivo not in ARQUIVOS or not isinstance(dados, dict):
            raise ValueError(u"Preferência desconhecida ou inválida no perfil.")
        caminho = os.path.join(pasta_config, arquivo)
        atual = _preferencias(caminho)
        anterior = atual or {}
        novos = sum(1 for chave in dados if chave not in anterior)
        conflitos = sum(1 for chave in dados if chave in anterior and anterior[chave] != dados[chave])
        plano.append(dict(tipo="preferencia", nome=ARQUIVOS[arquivo], caminho=caminho,
                          atual=atual, dados=dados, novos=novos, conflitos=conflitos))
    locais = {nome.lower(): nome for nome in presets.listar_presets(pasta_presets)}
    vistos = set()
    for receita in pacote["presets"]:
        meta = receita.get("meta") if isinstance(receita, dict) else None
        nome = meta.get("nome") if isinstance(meta, dict) else None
        dados = presets.validar_receita(receita, nome)
        nome = dados["meta"]["nome"]
        chave = nome.lower()
        if chave in vistos:
            raise ValueError(u"Há presets duplicados no perfil.")
        vistos.add(chave)
        atual = presets.carregar_preset(locais[chave], pasta_presets) if chave in locais else None
        plano.append(dict(tipo="preset", nome=nome, pasta=pasta_presets, atual=atual,
                          dados=dados, novos=int(atual is None),
                          conflitos=int(atual is not None and atual != dados)))
    return plano


def importar(plano, substituir=False):
    aplicados, falhas = 0, []
    for item in plano:
        if not (item["novos"] or substituir and item["conflitos"]):
            continue
        try:
            if item["tipo"] == "preferencia":
                atual = _preferencias(item["caminho"])
                if atual != item["atual"]:
                    raise ValueError(u"A preferência mudou após a prévia.")
                dados = dict(atual or {})
                for chave, valor in item["dados"].items():
                    if substituir or chave not in dados:
                        dados[chave] = valor
                salvar_json(item["caminho"], dados, substituir=atual is not None)
            else:
                atual = item["atual"]
                if atual is not None and presets.carregar_preset(item["nome"], item["pasta"]) != atual:
                    raise ValueError(u"O preset mudou após a prévia.")
                presets.salvar_preset(item["nome"], item["dados"],
                                     substituir=atual is not None, pasta=item["pasta"])
            aplicados += 1
        except (ValueError, IOError, OSError) as erro:
            falhas.append(u"{} — {}".format(item["nome"], erro))
    return aplicados, falhas

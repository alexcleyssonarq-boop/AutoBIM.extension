# -*- coding: utf-8 -*-
"""Motor de sincronização e versionamento do Catálogo Online da Biblioteca AutoBIM.

Etapa 1: contrato de manifesto, validação de integridade SHA-256, comparação
local x remoto, proteção contra conflitos e download atômico com backup.
Compatível com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes sem Revit).
"""

import codecs
import hashlib
import json
import os
import re
import shutil

try:
    unicode
except NameError:
    unicode = str

try:
    from urllib.request import Request as _UrlRequest, urlopen as _urlopen
except ImportError:
    from urllib2 import Request as _UrlRequest, urlopen as _urlopen

from Snippets import _biblioteca_autobim as bib

SCHEMA_VERSION = 1

STATUS_NOVO = u"novo"
STATUS_ATUALIZADO = u"atualizado"
STATUS_DESATUALIZADO = u"desatualizado"
STATUS_CONFLITO_LOCAL = u"conflito_local"
STATUS_INCOMPATIVEL_REVIT = u"incompativel_revit"

POLITICA_BLOQUEAR = u"bloquear"
POLITICA_COPIA = u"copia"
POLITICA_SUBSTITUIR = u"substituir"

ORIGENS_VALIDAS = set([u"esquadrias", u"blocos", u"nichos"])

_RE_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_RE_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RE_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,79}$")


# ==============================================================================
# SEMVER, HASH E VALIDAÇÃO DE SEGURANÇA
# ==============================================================================

def parse_semver(versao):
    """Converte string SemVer 'X.Y.Z' em tupla (X, Y, Z) ou None se inválida."""
    txt = unicode(versao or u"").strip()
    if txt.lower().startswith(u"v"):
        txt = txt[1:]
    m = _RE_SEMVER.match(txt)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def comparar_semver(ver_a, ver_b):
    """Compara duas versões SemVer: retorna 1 (a>b), -1 (a<b) ou 0 (iguais)."""
    ta = parse_semver(ver_a)
    tb = parse_semver(ver_b)
    if ta is None or tb is None:
        raise ValueError(u"Versão SemVer inválida: %r vs %r" % (ver_a, ver_b))
    if ta > tb:
        return 1
    if ta < tb:
        return -1
    return 0


def calcular_sha256_arquivo(caminho):
    """Calcula SHA-256 em hexadecimal minúsculo lendo o arquivo em blocos."""
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while True:
            bloco = f.read(65536)
            if not bloco:
                break
            h.update(bloco)
    return unicode(h.hexdigest().lower())


def calcular_sha256_bytes(dados):
    h = hashlib.sha256()
    h.update(dados)
    return unicode(h.hexdigest().lower())


def validar_url_fonte(url, permitir_local=True):
    """Valida URL permitida: HTTPS sempre; file:// ou caminho local se permitir_local=True."""
    s = unicode(url or u"").strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(u"https://"):
        return len(s) > 8
    if low.startswith(u"http://") or low.startswith(u"ftp://") or low.startswith(u"javascript:"):
        return False
    if low.startswith(u"file://"):
        return bool(permitir_local)
    if permitir_local and (os.path.isabs(s) or s.startswith(u"./") or s.startswith(u".\\")):
        return True
    return False


def _nome_arquivo_seguro_rfa(nome):
    """Valida nome de arquivo .rfa simples, sem barras nem path traversal."""
    s = unicode(nome or u"").strip()
    if not s:
        return None
    if u"/" in s or u"\\" in s or u".." in s or u":" in s:
        return None
    if not s.lower().endswith(u".rfa"):
        return None
    if len(s) <= 4 or len(s) > 180:
        return None
    return s


# ==============================================================================
# CONTRATO DO MANIFESTO REMOTO
# ==============================================================================

def normalizar_item_remoto(raw, permitir_local=True):
    """Valida e normaliza um item do catálogo remoto. Retorna (item, erros)."""
    erros = []
    if not isinstance(raw, dict):
        return (None, [u"Item remoto deve ser um objeto JSON."])

    item_id = unicode(raw.get("id") or u"").strip().lower()
    if not _RE_SLUG.match(item_id):
        erros.append(u"id inválido (use slug a-z, 0-9, '-' ou '_'): %r" % item_id)

    titulo = unicode(raw.get("titulo") or u"").strip()
    if not titulo:
        erros.append(u"Item '%s': titulo obrigatório." % item_id)

    nome_arq = _nome_arquivo_seguro_rfa(raw.get("nome_arquivo"))
    if not nome_arq:
        erros.append(u"Item '%s': nome_arquivo .rfa inválido ou inseguro." % item_id)

    origem = unicode(raw.get("origem") or u"blocos").strip().lower()
    if origem not in ORIGENS_VALIDAS:
        erros.append(u"Item '%s': origem inválida (%s)." % (item_id, origem))

    versao = unicode(raw.get("versao") or u"").strip()
    if versao.lower().startswith(u"v"):
        versao = versao[1:]
    if parse_semver(versao) is None:
        erros.append(u"Item '%s': versão SemVer inválida (%r)." % (item_id, versao))

    try:
        revit_min = int(raw.get("revit_min", 2021))
    except Exception:
        revit_min = -1
    if revit_min < 2021 or revit_min > 2035:
        erros.append(u"Item '%s': revit_min fora da faixa (2021-2035)." % item_id)

    sha256 = unicode(raw.get("sha256") or u"").strip().lower()
    if not _RE_SHA256.match(sha256):
        erros.append(u"Item '%s': sha256 inválido (esperado 64 hex)." % item_id)

    url_rfa = unicode(raw.get("url_rfa") or u"").strip()
    if not validar_url_fonte(url_rfa, permitir_local=permitir_local):
        erros.append(u"Item '%s': url_rfa inválida ou não segura." % item_id)

    url_thumb = unicode(raw.get("url_thumb") or u"").strip()
    if url_thumb and not validar_url_fonte(url_thumb, permitir_local=permitir_local):
        erros.append(u"Item '%s': url_thumb inválida ou não segura." % item_id)

    try:
        tamanho_bytes = int(raw.get("tamanho_bytes", 0) or 0)
    except Exception:
        tamanho_bytes = 0
    if tamanho_bytes < 0:
        tamanho_bytes = 0

    if erros:
        return (None, erros)

    item = {
        "id": item_id,
        "titulo": titulo,
        "nome_arquivo": nome_arq,
        "origem": origem,
        "categoria": unicode(raw.get("categoria") or u"Modelo Genérico").strip(),
        "tipo_produto": unicode(raw.get("tipo_produto") or u"").strip().upper(),
        "dimensoes": unicode(raw.get("dimensoes") or u"").strip(),
        "versao": versao,
        "revit_min": revit_min,
        "sha256": sha256,
        "tamanho_bytes": tamanho_bytes,
        "url_rfa": url_rfa,
        "url_thumb": url_thumb,
        "changelog": unicode(raw.get("changelog") or u"").strip(),
        "publicado": bool(raw.get("publicado", True)),
        "receita": dict(raw.get("receita")) if isinstance(raw.get("receita"), dict) else {},
    }
    return (item, [])


def validar_manifesto_remoto(dados, incluir_nao_publicados=False, permitir_local=True):
    """Valida o manifesto completo (dict com 'itens' ou lista direta estilo PostgREST)."""
    erros = []
    if isinstance(dados, list):
        brutos = dados
        schema_v = SCHEMA_VERSION
    elif isinstance(dados, dict):
        schema_v = int(dados.get("schema_version", SCHEMA_VERSION) or SCHEMA_VERSION)
        if schema_v != SCHEMA_VERSION:
            erros.append(u"schema_version não suportada: %d (esperada %d)." % (schema_v, SCHEMA_VERSION))
        brutos = dados.get("itens")
        if not isinstance(brutos, list):
            erros.append(u"Campo 'itens' deve ser uma lista.")
            brutos = []
    else:
        return {"ok": False, "schema_version": SCHEMA_VERSION, "itens": [], "erros": [u"Manifesto JSON inválido."]}

    itens = []
    ids_vistos = set()
    for raw in brutos:
        item, errs_item = normalizar_item_remoto(raw, permitir_local=permitir_local)
        if errs_item:
            erros.extend(errs_item)
            continue
        if item["id"] in ids_vistos:
            erros.append(u"ID duplicado no manifesto: '%s'." % item["id"])
            continue
        ids_vistos.add(item["id"])
        if not incluir_nao_publicados and not item["publicado"]:
            continue
        itens.append(item)

    return {
        "ok": len(erros) == 0,
        "schema_version": schema_v,
        "itens": itens,
        "erros": erros,
    }


# ==============================================================================
# COMPARAÇÃO LOCAL x REMOTO (PRÉVIA SOMENTE LEITURA)
# ==============================================================================

def _encontrar_registro_local(item_remoto, catalogo_local_itens, pasta_destino):
    alvo_id = item_remoto["id"]
    alvo_arq = item_remoto["nome_arquivo"].lower()
    # 1) Prioriza registro com mesmo remote_id E mesmo nome_arquivo (evita confundir com cópia)
    for reg in (catalogo_local_itens or []):
        if not isinstance(reg, dict):
            continue
        nm = unicode(reg.get("nome_arquivo") or os.path.basename(unicode(reg.get("caminho_rfa") or u""))).lower()
        if unicode(reg.get("remote_id") or u"").strip().lower() == alvo_id and nm == alvo_arq:
            return reg
    # 2) Fallback: mesmo remote_id
    for reg in (catalogo_local_itens or []):
        if not isinstance(reg, dict):
            continue
        if unicode(reg.get("remote_id") or u"").strip().lower() == alvo_id:
            return reg
    # 3) Fallback: mesmo nome_arquivo
    for reg in (catalogo_local_itens or []):
        if not isinstance(reg, dict):
            continue
        nm = unicode(reg.get("nome_arquivo") or os.path.basename(unicode(reg.get("caminho_rfa") or u""))).lower()
        if nm == alvo_arq:
            return reg
    return None


def classificar_item_catalogo(item_remoto, catalogo_local_itens, pasta_destino, revit_version=None):
    """Classifica um item remoto frente ao estado local sem modificar arquivos."""
    if revit_version is not None:
        try:
            rv = int(revit_version)
            if rv < int(item_remoto["revit_min"]):
                return {
                    "item": item_remoto,
                    "status": STATUS_INCOMPATIVEL_REVIT,
                    "caminho_local": u"",
                    "versao_local": u"",
                    "motivo": u"Requer Revit %d ou superior (atual: %d)." % (item_remoto["revit_min"], rv),
                }
        except Exception:
            pass

    reg = _encontrar_registro_local(item_remoto, catalogo_local_itens, pasta_destino)
    caminho_esperado = os.path.join(pasta_destino, item_remoto["nome_arquivo"]) if pasta_destino else u""
    caminho_local = unicode(reg.get("caminho_rfa") or u"") if reg else u""
    if (not caminho_local or not os.path.isfile(caminho_local)) and caminho_esperado and os.path.isfile(caminho_esperado):
        caminho_local = caminho_esperado

    if not caminho_local or not os.path.isfile(caminho_local):
        return {
            "item": item_remoto,
            "status": STATUS_NOVO,
            "caminho_local": caminho_esperado,
            "versao_local": u"",
            "motivo": u"Disponível para download.",
        }

    sha_local = calcular_sha256_arquivo(caminho_local)
    ver_local = unicode(reg.get("remote_versao") or u"") if reg else u""
    sha_reg = unicode(reg.get("remote_sha256") or u"").lower() if reg else u""

    if sha_local == item_remoto["sha256"]:
        return {
            "item": item_remoto,
            "status": STATUS_ATUALIZADO,
            "caminho_local": caminho_local,
            "versao_local": ver_local or item_remoto["versao"],
            "motivo": u"Já instalado e atualizado.",
        }

    # Se o arquivo no disco foi alterado manualmente desde o último download
    if sha_reg and sha_local != sha_reg:
        return {
            "item": item_remoto,
            "status": STATUS_CONFLITO_LOCAL,
            "caminho_local": caminho_local,
            "versao_local": ver_local,
            "motivo": u"Arquivo local modificado manualmente (hash diferente da versão baixada).",
        }

    if ver_local and parse_semver(ver_local) is not None:
        cmp_v = comparar_semver(item_remoto["versao"], ver_local)
        if cmp_v > 0:
            return {
                "item": item_remoto,
                "status": STATUS_DESATUALIZADO,
                "caminho_local": caminho_local,
                "versao_local": ver_local,
                "motivo": u"Nova versão disponível (%s → %s)." % (ver_local, item_remoto["versao"]),
            }

    return {
        "item": item_remoto,
        "status": STATUS_CONFLITO_LOCAL,
        "caminho_local": caminho_local,
        "versao_local": ver_local,
        "motivo": u"Existe arquivo local com mesmo nome e conteúdo diferente.",
    }


def comparar_catalogo_online(manifesto, catalogo_local, pasta_destino, revit_version=None):
    """Compara lista de itens remotos com o catálogo local e devolve resumo + itens."""
    itens_rem = manifesto.get("itens") if isinstance(manifesto, dict) else (manifesto or [])
    itens_loc = catalogo_local.get("itens") if isinstance(catalogo_local, dict) else (catalogo_local or [])

    contagem = {
        STATUS_NOVO: 0,
        STATUS_ATUALIZADO: 0,
        STATUS_DESATUALIZADO: 0,
        STATUS_CONFLITO_LOCAL: 0,
        STATUS_INCOMPATIVEL_REVIT: 0,
    }
    resultados = []
    for it in (itens_rem or []):
        res = classificar_item_catalogo(it, itens_loc, pasta_destino, revit_version=revit_version)
        st = res["status"]
        contagem[st] = contagem.get(st, 0) + 1
        resultados.append(res)

    return {
        "total": len(resultados),
        "contagem": contagem,
        "itens": resultados,
    }


# ==============================================================================
# LEITURA DE MANIFESTO E DOWNLOAD ATÔMICO COM VERIFICAÇÃO SHA-256
# ==============================================================================

def _resolver_caminho_local(url_ou_caminho):
    s = unicode(url_ou_caminho or u"").strip()
    if s.lower().startswith(u"file:///"):
        resto = s[8:]
        if os.sep == "\\":
            resto = resto.replace(u"/", u"\\")
        return resto
    if s.lower().startswith(u"file://"):
        return s[7:]
    return s


def _ler_bytes_fonte(url_ou_caminho, headers=None, timeout=10.0):
    s = unicode(url_ou_caminho or u"").strip()
    if s.lower().startswith(u"https://"):
        req = _UrlRequest(s)
        req.add_header("Accept", "application/json, application/octet-stream")
        for k, v in (headers or {}).items():
            req.add_header(str(k), str(v))
        resp = _urlopen(req, timeout=float(timeout))
        try:
            return resp.read()
        finally:
            try:
                resp.close()
            except Exception:
                pass
    caminho = _resolver_caminho_local(s)
    with open(caminho, "rb") as f:
        return f.read()


def carregar_manifesto(fonte, headers=None, timeout=10.0, permitir_local=True, fetcher=None):
    """Carrega e valida o manifesto remoto (arquivo local, file:// ou HTTPS)."""
    if not validar_url_fonte(fonte, permitir_local=permitir_local):
        return {"ok": False, "itens": [], "erros": [u"Fonte inválida ou insegura: %s" % unicode(fonte)]}
    try:
        if fetcher is not None:
            bruto = fetcher(fonte, headers=headers, timeout=timeout)
        else:
            bruto = _ler_bytes_fonte(fonte, headers=headers, timeout=timeout)
        if isinstance(bruto, (dict, list)):
            dados = bruto
        else:
            txt = bruto.decode("utf-8", "replace") if isinstance(bruto, bytes) else unicode(bruto)
            dados = json.loads(txt)
        return validar_manifesto_remoto(dados, permitir_local=permitir_local)
    except Exception as exc:
        return {"ok": False, "itens": [], "erros": [unicode(exc)]}


def _caminho_copia_livre(pasta, nome_arquivo, versao):
    base, ext = os.path.splitext(nome_arquivo)
    cand = os.path.join(pasta, u"%s (v%s)%s" % (base, versao, ext))
    if not os.path.exists(cand):
        return cand
    idx = 2
    while True:
        cand2 = os.path.join(pasta, u"%s (v%s_%d)%s" % (base, versao, idx, ext))
        if not os.path.exists(cand2):
            return cand2
        idx += 1


def _atualizar_metadados_remotos_catalogo(caminho_rfa, item_remoto, thumb_local, catalogo_path):
    bib.registrar_familia_catalogo(
        caminho_rfa=caminho_rfa,
        origem=item_remoto["origem"],
        categoria=item_remoto["categoria"],
        tipo_produto=item_remoto["tipo_produto"],
        dimensoes=item_remoto["dimensoes"],
        receita=item_remoto.get("receita"),
        thumb_path=thumb_local or u"",
        titulo=item_remoto["titulo"],
        catalogo_path=catalogo_path,
    )
    dados = bib.carregar_catalogo_json(catalogo_path)
    chave = bib._chave_caminho(caminho_rfa)
    for it in dados.get("itens") or []:
        if bib._chave_caminho(it.get("caminho_rfa", u"")) == chave:
            it["remote_id"] = item_remoto["id"]
            it["remote_versao"] = item_remoto["versao"]
            it["remote_sha256"] = item_remoto["sha256"]
            break
    bib.salvar_catalogo_json(dados, catalogo_path=catalogo_path)


def baixar_item_catalogo(
    item_remoto,
    pasta_destino,
    catalogo_path=None,
    politica_conflito=POLITICA_BLOQUEAR,
    revit_version=None,
    headers=None,
    timeout=20.0,
    downloader=None,
    registrar_local=True,
    permitir_local=True,
):
    """Baixa .rfa com verificação SHA-256, escrita atômica (.part) e proteção contra conflito."""
    item, errs = normalizar_item_remoto(item_remoto, permitir_local=permitir_local)
    if errs:
        return {"ok": False, "erro": u" ".join(errs)}

    if revit_version is not None and int(revit_version) < int(item["revit_min"]):
        return {
            "ok": False,
            "incompativel": True,
            "erro": u"Família requer Revit %d ou superior (atual: %d)." % (item["revit_min"], int(revit_version)),
        }

    if not os.path.isdir(pasta_destino):
        os.makedirs(pasta_destino)

    destino = os.path.join(pasta_destino, item["nome_arquivo"])
    backup_path = u""
    pol = unicode(politica_conflito or POLITICA_BLOQUEAR).strip().lower()

    if os.path.isfile(destino):
        sha_exist = calcular_sha256_arquivo(destino)
        if sha_exist == item["sha256"]:
            if registrar_local and catalogo_path:
                _atualizar_metadados_remotos_catalogo(destino, item, u"", catalogo_path)
            return {
                "ok": True,
                "acao": u"ja_atualizado",
                "caminho_rfa": destino,
                "backup_path": u"",
                "sha256": sha_exist,
            }
        if pol == POLITICA_BLOQUEAR:
            return {
                "ok": False,
                "conflito": True,
                "caminho_existente": destino,
                "erro": u"Já existe um arquivo local diferente com o mesmo nome. Escolha substituir ou salvar cópia.",
            }
        elif pol == POLITICA_COPIA:
            destino = _caminho_copia_livre(pasta_destino, item["nome_arquivo"], item["versao"])
        elif pol == POLITICA_SUBSTITUIR:
            backup_path = destino + u".bak"
        else:
            return {"ok": False, "erro": u"Política de conflito inválida: %s" % pol}

    tmp_part = destino + u".part"
    try:
        if downloader is not None:
            dados_rfa = downloader(item["url_rfa"], headers=headers, timeout=timeout)
        else:
            dados_rfa = _ler_bytes_fonte(item["url_rfa"], headers=headers, timeout=timeout)
        if not isinstance(dados_rfa, bytes):
            dados_rfa = bytes(dados_rfa)

        with open(tmp_part, "wb") as f:
            f.write(dados_rfa)

        sha_baixado = calcular_sha256_arquivo(tmp_part)
        if sha_baixado != item["sha256"]:
            try:
                os.remove(tmp_part)
            except Exception:
                pass
            return {
                "ok": False,
                "sha256_invalido": True,
                "erro": u"Integridade falhou: SHA-256 esperado %s, recebido %s." % (item["sha256"], sha_baixado),
            }

        if backup_path and os.path.isfile(destino):
            shutil.copy2(destino, backup_path)
        if os.path.isfile(destino):
            os.remove(destino)
        os.rename(tmp_part, destino)
    except Exception as exc:
        if os.path.isfile(tmp_part):
            try:
                os.remove(tmp_part)
            except Exception:
                pass
        return {"ok": False, "erro": unicode(exc)}

    # Miniatura (best-effort)
    thumb_local = u""
    if item["url_thumb"]:
        try:
            thumbs_dir = os.path.join(pasta_destino, ".thumbs")
            if not os.path.isdir(thumbs_dir):
                os.makedirs(thumbs_dir)
            thumb_dest = os.path.join(thumbs_dir, item["id"] + u".png")
            if downloader is not None:
                dados_th = downloader(item["url_thumb"], headers=headers, timeout=timeout)
            else:
                dados_th = _ler_bytes_fonte(item["url_thumb"], headers=headers, timeout=timeout)
            if dados_th:
                with open(thumb_dest, "wb") as ft:
                    ft.write(dados_th)
                thumb_local = thumb_dest
        except Exception:
            thumb_local = u""

    if registrar_local and catalogo_path:
        _atualizar_metadados_remotos_catalogo(destino, item, thumb_local, catalogo_path)

    return {
        "ok": True,
        "acao": u"substituido" if backup_path else (u"copia" if pol == POLITICA_COPIA and os.path.basename(destino) != item["nome_arquivo"] else u"baixado"),
        "caminho_rfa": destino,
        "thumb_path": thumb_local,
        "backup_path": backup_path,
        "sha256": item["sha256"],
    }


def salvar_manifesto_exemplo(caminho_json, itens):
    """Utilitário para gerar um manifesto JSON local de teste/curadoria."""
    pasta = os.path.dirname(caminho_json)
    if pasta and not os.path.isdir(pasta):
        os.makedirs(pasta)
    payload = {"schema_version": SCHEMA_VERSION, "itens": list(itens or [])}
    with codecs.open(caminho_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return caminho_json

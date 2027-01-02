# -*- coding: utf-8 -*-
"""Publicador administrativo do catálogo AutoBIM (CPython 3, sem pyRevit)."""

import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


BASE_URL = 'https://xnnaqrkaelipxiiekilm.supabase.co'
STORAGE = '/storage/v1/object'
TABELA = '/rest/v1/familias_catalogo'
BUCKET = 'autobim-catalog'
LIMITE_BYTES = 50 * 1024 * 1024
ORIGENS = ('esquadrias', 'blocos', 'nichos')
IMAGENS = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}


class ErroPublicacao(Exception):
    pass


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Supabase:
    def __init__(self, ambiente):
        chave = ambiente.get('SUPABASE_SECRET_KEY', '').strip()
        if not re.fullmatch(r'sb_secret_[a-zA-Z0-9_-]+', chave):
            raise ErroPublicacao(u'Configure SUPABASE_SECRET_KEY com a chave secret do projeto AutoBIM.')
        self._headers = {'apikey': chave}
        self._opener = build_opener(_SemRedirecionamento())

    def _requisitar(self, metodo, rota, operacao, dados=None, headers=None, json_resposta=False):
        request = Request(BASE_URL + rota, data=dados, method=metodo,
                          headers=dict(self._headers, **(headers or {})))
        try:
            with self._opener.open(request, timeout=60) as resposta:
                if json_resposta:
                    return json.load(resposta)
        except HTTPError as exc:
            exc.close()
            raise ErroPublicacao(u'%s: HTTP %s.' % (operacao, exc.code)) from None
        except (HTTPException, URLError, OSError, ValueError):
            raise ErroPublicacao(u'%s: conexão interrompida ou resposta inválida.' % operacao) from None
        return None

    def consultar(self, item_id):
        rota = TABELA + '?' + urlencode({'id': 'eq.' + item_id, 'select': 'versao'})
        linhas = self._requisitar('GET', rota, u'Consulta da versão atual', json_resposta=True)
        if linhas == []:
            return None
        if (not isinstance(linhas, list) or len(linhas) != 1 or not isinstance(linhas[0], dict)
                or not isinstance(linhas[0].get('versao'), str)):
            raise ErroPublicacao(u'Resposta inválida ao consultar a versão atual.')
        return linhas[0]['versao']

    def enviar(self, caminho, mime, dados):
        self._requisitar('POST', STORAGE + '/' + caminho, u'Envio de ' + caminho, dados,
                         {'Content-Type': mime, 'x-upsert': 'false'})

    def registrar(self, item, anterior):
        rota = TABELA + '?select=id,versao,publicado'
        if anterior is not None:
            rota += '&' + urlencode({'id': 'eq.' + item['id'], 'versao': 'eq.' + anterior})
        resposta = self._requisitar(
            'POST' if anterior is None else 'PATCH', rota, u'Registro no catálogo',
            json.dumps(item, allow_nan=False).encode('utf-8'),
            {'Content-Type': 'application/json', 'Prefer': 'return=representation'},
            json_resposta=True)
        if resposta == []:
            raise ErroPublicacao(u'O registro mudou durante a publicação; o catálogo não foi atualizado.')
        esperado = {campo: item[campo] for campo in ('id', 'versao', 'publicado')}
        if resposta != [esperado]:
            raise ErroPublicacao(u'Não foi possível confirmar o registro no catálogo.')


def _versao(texto):
    if not re.fullmatch(r'[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}', texto):
        raise ErroPublicacao(u'Use uma versão no formato X.Y.Z, com até 9 dígitos por componente.')
    return tuple(int(parte) for parte in texto.split('.'))


def _ler_arquivo(caminho, rotulo):
    try:
        with caminho.open('rb') as arquivo:
            dados = arquivo.read(LIMITE_BYTES + 1)
    except OSError:
        raise ErroPublicacao(u'Não foi possível ler %s.' % rotulo) from None
    if not dados or len(dados) > LIMITE_BYTES:
        raise ErroPublicacao(u'%s deve ter entre 1 byte e 50 MiB.' % rotulo)
    return dados


def _nome_rfa_valido(nome):
    return (5 <= len(nome) <= 180 and nome == nome.strip() and '..' not in nome
            and nome.lower().endswith('.rfa') and not re.search(r'\.\d{4}\.rfa$', nome, re.I)
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', nome)
            and not re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]',
                                 nome.split('.')[0].rstrip().upper()))


def preparar(args):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{1,79}', args.id):
        raise ErroPublicacao(u'Use um ID de 2 a 80 caracteres: a-z, 0-9, hífen ou sublinhado.')
    versao = '.'.join(map(str, _versao(args.versao)))
    if versao != args.versao:
        raise ErroPublicacao(u'Não use zeros à esquerda na versão.')
    if not 2021 <= args.revit_min <= 2035:
        raise ErroPublicacao(u'A versão mínima do Revit deve estar entre 2021 e 2035.')
    if not args.titulo.strip() or not args.categoria.strip():
        raise ErroPublicacao(u'Título e categoria não podem ficar vazios.')
    if not _nome_rfa_valido(args.rfa.name):
        raise ErroPublicacao(u'Informe um arquivo .rfa com nome válido, não um backup numerado.')
    receita = {}
    if args.receita:
        try:
            receita = json.loads(_ler_arquivo(args.receita, u'a receita').decode('utf-8-sig'))
            json.dumps(receita, allow_nan=False)
        except (ValueError, RecursionError):
            raise ErroPublicacao(u'A receita deve ser um JSON válido em UTF-8.') from None
        if not isinstance(receita, dict):
            raise ErroPublicacao(u'A receita deve conter um objeto JSON.')

    prefixo = '/'.join((BUCKET, args.id, versao))
    publico = BASE_URL + STORAGE + '/public/'
    dados_rfa = _ler_arquivo(args.rfa, u'a família RFA')
    chave_rfa = prefixo + '/familia.rfa'
    arquivos = [(chave_rfa, 'application/octet-stream', dados_rfa)]
    url_thumb = ''
    if args.thumb:
        ext = args.thumb.suffix.lower()
        if ext not in IMAGENS:
            raise ErroPublicacao(u'A miniatura deve ser PNG, JPEG ou WebP.')
        chave_thumb = prefixo + '/miniatura' + ext
        arquivos.append((chave_thumb, IMAGENS[ext], _ler_arquivo(args.thumb, u'a miniatura')))
        url_thumb = publico + chave_thumb
    item = {
        'id': args.id, 'versao': versao, 'titulo': args.titulo.strip(),
        'nome_arquivo': args.rfa.name, 'origem': args.origem, 'categoria': args.categoria.strip(),
        'tipo_produto': args.tipo_produto.strip().upper(), 'dimensoes': args.dimensoes.strip(),
        'revit_min': args.revit_min, 'changelog': args.changelog.strip(), 'publicado': True,
        'receita': receita, 'sha256': hashlib.sha256(dados_rfa).hexdigest(),
        'tamanho_bytes': len(dados_rfa), 'url_rfa': publico + chave_rfa, 'url_thumb': url_thumb,
    }
    return item, arquivos


def publicar(cliente, item, arquivos):
    anterior = cliente.consultar(item['id'])
    if anterior is not None and _versao(item['versao']) <= _versao(anterior):
        raise ErroPublicacao(u'A nova versão deve ser maior que a versão registrada (%s).' % anterior)
    tentados = []
    try:
        for caminho, mime, dados in arquivos:
            tentados.append(caminho)
            cliente.enviar(caminho, mime, dados)
        cliente.registrar(item, anterior)
    except ErroPublicacao as exc:
        raise ErroPublicacao(
            u'%s Publicação não confirmada. Confira o registro e os objetos no Storage antes de repetir. '
            u'Objetos possivelmente enviados: %s. Nenhum objeto foi removido automaticamente.'
            % (exc, ', '.join(tentados))) from None


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id', required=True, help=u'Identificador fixo da família (slug).')
    parser.add_argument('--rfa', required=True, type=Path, help=u'Caminho do arquivo .rfa.')
    parser.add_argument('--thumb', type=Path, help=u'Miniatura PNG, JPEG ou WebP.')
    parser.add_argument('--titulo', required=True, help=u'Título exibido no catálogo.')
    parser.add_argument('--origem', required=True, choices=ORIGENS)
    parser.add_argument('--categoria', default=u'Modelo Genérico')
    parser.add_argument('--tipo-produto', default='')
    parser.add_argument('--dimensoes', default='')
    parser.add_argument('--versao', required=True, help=u'Versão X.Y.Z.')
    parser.add_argument('--revit-min', required=True, type=int, help=u'Ano mínimo do Revit, verificado pelo operador.')
    parser.add_argument('--changelog', default='')
    parser.add_argument('--receita', type=Path, help=u'Caminho opcional de um objeto JSON em UTF-8.')
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument('--dry-run', action='store_true', help=u'Só exibe a prévia local (padrão).')
    modo.add_argument('--publicar', action='store_true', help=u'Autoriza publicar no bucket público e no catálogo.')
    return parser


def main(argv=None, ambiente=None):
    args = _parser().parse_args(argv)
    try:
        item, arquivos = preparar(args)
        if args.publicar:
            publicar(Supabase(os.environ if ambiente is None else ambiente), item, arquivos)
            print(u'Publicado: %s %s' % (item['id'], item['versao']))
        else:
            print(u'Prévia local: sem acesso ao Supabase e sem verificar a versão remota.')
            print(json.dumps(item, indent=2, allow_nan=False))
    except ErroPublicacao as exc:
        print(u'Erro: %s' % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

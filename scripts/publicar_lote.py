# -*- coding: utf-8 -*-
"""Assistente interativo em lote para publicar famílias no Catálogo AutoBIM.

Usa o mesmo motor e validações de scripts/publicar_familia_catalogo.py (CPython 3,
sem Revit, sem pyRevit e sem dependências externas).
"""

import argparse
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

try:
    from scripts import publicar_familia_catalogo as cli
except ImportError:
    import publicar_familia_catalogo as cli


EXT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PASTA = EXT_ROOT / 'generated_families'
EXTS_THUMB = ('.png', '.jpg', '.jpeg', '.webp')
BACKUP_RE = re.compile(r'\.\d{4}\.rfa$', re.IGNORECASE)


def gerar_slug(texto):
    norm = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode('ascii')
    slug = re.sub(r'[^a-z0-9]+', '-', norm.lower()).strip('-')
    slug = slug.replace('auto-bim-', 'autobim-')
    slug = slug[:80].strip('-')
    return slug if len(slug) >= 2 else 'familia-autobim'


def sugerir_metadados(nome_stem):
    low = nome_stem.lower()
    if 'nicho' in low:
        return ('nichos', u'Modelos Genéricos')
    if 'janela' in low:
        return ('esquadrias', u'Janelas')
    if 'porta' in low:
        return ('esquadrias', u'Portas')
    return ('blocos', u'Mobiliário')


def localizar_miniatura(rfa_path):
    pasta = rfa_path.parent
    stem = rfa_path.stem
    candidatos = []
    for ext in EXTS_THUMB:
        candidatos.append(pasta / (stem + ' - miniatura' + ext))
    for ext in EXTS_THUMB:
        candidatos.append(pasta / (stem + ext))
    candidatos.append(pasta / '.thumbs' / (stem + '.png'))
    for cand in candidatos:
        if cand.is_file() and cand.stat().st_size > 0:
            return cand
    return None


def listar_familias(pasta):
    if not pasta.is_dir():
        return []
    itens = []
    for arq in sorted(pasta.iterdir(), key=lambda p: p.name.lower()):
        if not arq.is_file():
            continue
        if arq.suffix.lower() != '.rfa':
            continue
        if BACKUP_RE.search(arq.name):
            continue
        origem, categoria = sugerir_metadados(arq.stem)
        itens.append({
            'rfa': arq,
            'thumb': localizar_miniatura(arq),
            'id': gerar_slug(arq.stem),
            'titulo': arq.stem,
            'origem': origem,
            'categoria': categoria,
        })
    return itens


def parse_selecao(texto, total):
    raw = texto.strip().lower()
    if not raw:
        return []
    if raw in ('t', 'todos', 'todas', '*'):
        return list(range(total))
    indices = []
    for parte in raw.split(','):
        parte = parte.strip()
        if not parte:
            continue
        if '-' in parte:
            a_s, b_s = parte.split('-', 1)
            if not (a_s.strip().isdigit() and b_s.strip().isdigit()):
                return None
            a, b = int(a_s), int(b_s)
            if a < 1 or b < a or b > total:
                return None
            for idx in range(a - 1, b):
                if idx not in indices:
                    indices.append(idx)
        else:
            if not parte.isdigit():
                return None
            val = int(parte)
            if val < 1 or val > total:
                return None
            if (val - 1) not in indices:
                indices.append(val - 1)
    return indices


def _perguntar(prompt, padrao=''):
    sufixo = u' [%s]: ' % padrao if padrao else u': '
    resp = input(prompt + sufixo).strip()
    return resp if resp else padrao


def _montar_args_preparar(dados):
    return argparse.Namespace(
        id=dados['id'],
        rfa=dados['rfa'],
        thumb=dados['thumb'],
        titulo=dados['titulo'],
        origem=dados['origem'],
        categoria=dados['categoria'],
        tipo_produto=dados.get('tipo_produto', ''),
        dimensoes=dados.get('dimensoes', ''),
        versao=dados['versao'],
        revit_min=int(dados['revit_min']),
        changelog=dados.get('changelog', ''),
        receita=None,
        dry_run=True,
        publicar=False,
    )


def _exibir_lista(familias):
    for i, it in enumerate(familias, 1):
        thumb_lbl = it['thumb'].name if it['thumb'] else u'(sem miniatura)'
        print(u'  %2d) %s' % (i, it['rfa'].name))
        print(u'      id=%s | %s/%s | thumb=%s' % (it['id'], it['origem'], it['categoria'], thumb_lbl))


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pasta', type=Path, default=DEFAULT_PASTA,
                        help=u'Pasta com arquivos .rfa (padrão: generated_families).')
    parser.add_argument('--listar', action='store_true',
                        help=u'Apenas lista as famílias encontradas e sai.')
    parser.add_argument('--versao-padrao', default='1.0.0',
                        help=u'Versão sugerida para cada família (padrão: 1.0.0).')
    parser.add_argument('--revit-min-padrao', type=int, default=2021,
                        help=u'Ano mínimo do Revit sugerido (padrão: 2021).')
    return parser


def main(argv=None, ambiente=None):
    args = _parser().parse_args(argv)
    familias = listar_familias(args.pasta)
    if not familias:
        print(u'Nenhum arquivo .rfa elegível encontrado em: %s' % args.pasta)
        return 0

    print(u'Famílias encontradas em %s (%d):' % (args.pasta, len(familias)))
    _exibir_lista(familias)
    if args.listar:
        return 0

    while True:
        escolha = input(u'\nSelecione (ex.: 1,3 ou 1-3 ou T para todas; Enter para sair): ').strip()
        if not escolha:
            print(u'Cancelado.')
            return 0
        indices = parse_selecao(escolha, len(familias))
        if indices is not None:
            break
        print(u'Seleção inválida. Tente novamente.')

    preparados = []
    for idx in indices:
        base = dict(familias[idx])
        print(u'\n--- Configurando: %s ---' % base['rfa'].name)
        base['id'] = _perguntar(u'  ID (slug)', base['id'])
        base['titulo'] = _perguntar(u'  Título', base['titulo'])
        base['origem'] = _perguntar(u'  Origem (esquadrias/blocos/nichos)', base['origem']).lower()
        base['categoria'] = _perguntar(u'  Categoria', base['categoria'])
        base['versao'] = _perguntar(u'  Versão (X.Y.Z)', args.versao_padrao)
        revit_raw = _perguntar(u'  Revit mínimo', str(args.revit_min_padrao))
        base['changelog'] = _perguntar(u'  Changelog (opcional)', '')
        try:
            base['revit_min'] = int(revit_raw)
            item, arquivos = cli.preparar(_montar_args_preparar(base))
        except (ValueError, cli.ErroPublicacao) as exc:
            print(u'  Erro ao validar: %s (item ignorado)' % exc, file=sys.stderr)
            continue
        print(u'  Prévia OK:')
        print(json.dumps({
            'id': item['id'],
            'versao': item['versao'],
            'origem': item['origem'],
            'categoria': item['categoria'],
            'revit_min': item['revit_min'],
            'tamanho_bytes': item['tamanho_bytes'],
            'sha256': item['sha256'],
            'thumb': bool(item['url_thumb']),
        }, indent=2))
        preparados.append((item, arquivos))

    if not preparados:
        print(u'\nNenhuma família válida para publicar.')
        return 1

    print(u'\nAtenção: o bucket autobim-catalog é público.')
    conf = input(u'Publicar %d família(s) agora? (s/N): ' % len(preparados)).strip().lower()
    if conf not in ('s', 'sim', 'y', 'yes'):
        print(u'Prévia concluída. Nada foi publicado.')
        return 0

    env_map = dict(os.environ if ambiente is None else ambiente)
    usou_prompt = False
    if not env_map.get('SUPABASE_SECRET_KEY', '').strip():
        chave = getpass(u'Cole a SUPABASE_SECRET_KEY (entrada oculta): ').strip()
        if not chave:
            print(u'Chave não informada. Nada foi publicado.', file=sys.stderr)
            return 1
        env_map['SUPABASE_SECRET_KEY'] = chave
        usou_prompt = True

    try:
        cliente = cli.Supabase(env_map)
    except cli.ErroPublicacao as exc:
        print(u'Erro: %s' % exc, file=sys.stderr)
        return 1
    finally:
        if usou_prompt:
            env_map.pop('SUPABASE_SECRET_KEY', None)

    sucesso = 0
    falhas = 0
    for item, arquivos in preparados:
        try:
            cli.publicar(cliente, item, arquivos)
            print(u'Publicado: %s %s' % (item['id'], item['versao']))
            sucesso += 1
        except cli.ErroPublicacao as exc:
            print(u'Falha em %s %s: %s' % (item['id'], item['versao'], exc), file=sys.stderr)
            falhas += 1

    print(u'\nResumo: %d publicada(s), %d falha(s).' % (sucesso, falhas))
    return 0 if falhas == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

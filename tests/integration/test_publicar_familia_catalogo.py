# -*- coding: utf-8 -*-
"""Exercita a CLI administrativa sem credenciais nem acesso à rede."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from scripts import publicar_familia_catalogo as cli


def resposta(objeto):
    return io.BytesIO(json.dumps(objeto).encode('utf-8'))


class TestPublicador(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.rfa = self.raiz / u'Nicho com iluminação.rfa'
        self.dados = b'familia sintetica para teste'
        self.rfa.write_bytes(self.dados)
        self.thumb = self.raiz / 'nicho.png'
        self.thumb.write_bytes(b'miniatura sintetica')
        self.receita = self.raiz / 'receita.json'
        self.receita.write_text('{"prateleiras": 2}', encoding='utf-8')
        self.args = ['--id', 'nicho-iluminado', '--titulo', u'Nicho iluminado',
                     '--origem', 'nichos', '--versao', '1.10.0', '--revit-min', '2021',
                     '--rfa', str(self.rfa), '--thumb', str(self.thumb), '--receita', str(self.receita)]
        self.chave = 'sb_secret_ficticia'
        self.ambiente = {'SUPABASE_SECRET_KEY': self.chave}
        transporte = patch.object(cli, 'build_opener')
        self.build_opener = transporte.start()
        self.addCleanup(transporte.stop)
        self.open = self.build_opener.return_value.open
        self.registro = {'id': 'nicho-iluminado', 'versao': '1.10.0', 'publicado': True}

    def executar(self, extras=(), ambiente=None):
        saida, erros = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erros):
            codigo = cli.main(self.args + list(extras), self.ambiente if ambiente is None else ambiente)
        self.assertNotIn(self.chave, saida.getvalue() + erros.getvalue())
        return codigo, saida.getvalue(), erros.getvalue()

    def requisicoes(self):
        return [chamada.args[0] for chamada in self.open.call_args_list]

    def test_previa_padrao_e_explicita_sem_rede(self):
        for modo in ((), ('--dry-run',)):
            with self.subTest(modo=modo):
                codigo, saida, _ = self.executar(modo, ambiente={})
                self.assertEqual(codigo, 0)
                item = json.loads(saida.split('\n', 1)[1])
                self.assertEqual(item['nome_arquivo'], self.rfa.name)
                self.assertEqual(item['sha256'], hashlib.sha256(self.dados).hexdigest())
                self.assertEqual(item['tamanho_bytes'], len(self.dados))
                self.assertEqual(item['receita'], {'prateleiras': 2})
        self.build_opener.assert_not_called()

    def test_primeira_publicacao_registra_apos_os_uploads(self):
        self.open.side_effect = [resposta([]), resposta({}), resposta({}), resposta([self.registro])]
        codigo, saida, _ = self.executar(('--publicar',))
        self.assertEqual(codigo, 0)
        self.assertIn('Publicado', saida)
        consulta, familia, miniatura, registro = self.requisicoes()
        self.assertEqual([r.get_method() for r in self.requisicoes()], ['GET', 'POST', 'POST', 'POST'])
        self.assertEqual(parse_qs(urlsplit(consulta.full_url).query),
                         {'select': ['versao'], 'id': ['eq.nicho-iluminado']})
        for requisicao in self.requisicoes():
            self.assertTrue(requisicao.full_url.startswith(cli.BASE_URL + '/'))
            self.assertEqual(requisicao.get_header('Apikey'), self.chave)
            self.assertIsNone(requisicao.get_header('Authorization'))
        item = json.loads(registro.data)
        self.assertEqual(registro.get_header('Prefer'), 'return=representation')
        for arquivo, campo, nome, mime in (
                (familia, 'url_rfa', 'familia.rfa', 'application/octet-stream'),
                (miniatura, 'url_thumb', 'miniatura.png', 'image/png')):
            sufixo = '/autobim-catalog/nicho-iluminado/1.10.0/' + nome
            self.assertEqual(arquivo.full_url, cli.BASE_URL + cli.STORAGE + sufixo)
            self.assertEqual(item[campo], cli.BASE_URL + cli.STORAGE + '/public' + sufixo)
            self.assertEqual(arquivo.get_header('Content-type'), mime)
            self.assertEqual(arquivo.get_header('X-upsert'), 'false')
        self.assertEqual(familia.data, self.dados)
        self.assertEqual(miniatura.data, self.thumb.read_bytes())
        self.assertEqual(item['sha256'], hashlib.sha256(familia.data).hexdigest())
        self.assertEqual(item['tamanho_bytes'], len(familia.data))

    def test_atualizacao_condicional_sem_miniatura(self):
        del self.args[self.args.index('--thumb'):self.args.index('--thumb') + 2]
        self.open.side_effect = [resposta([{'versao': '1.9.9'}]), resposta({}), resposta([self.registro])]
        self.assertEqual(self.executar(('--publicar',))[0], 0)
        registro = self.requisicoes()[-1]
        self.assertEqual(registro.get_method(), 'PATCH')
        self.assertEqual(parse_qs(urlsplit(registro.full_url).query)['versao'], ['eq.1.9.9'])
        self.assertEqual(parse_qs(urlsplit(registro.full_url).query)['id'], ['eq.nicho-iluminado'])
        self.assertEqual(json.loads(registro.data)['url_thumb'], '')

    def test_versao_igual_menor_ou_remota_invalida_nao_escreve(self):
        for anterior in ('1.10.0', '2.0.0', 'invalida'):
            with self.subTest(anterior=anterior):
                self.open.reset_mock()
                self.open.return_value = resposta([{'versao': anterior}])
                self.assertEqual(self.executar(('--publicar',))[0], 1)
                self.assertEqual([r.get_method() for r in self.requisicoes()], ['GET'])

    def test_credencial_ausente_ou_publica_nao_acessa_rede(self):
        for ambiente in ({}, {'SUPABASE_SECRET_KEY': 'sb_publishable_teste'}):
            codigo, _, erros = self.executar(('--publicar',), ambiente=ambiente)
            self.assertEqual(codigo, 1)
            self.assertIn('SUPABASE_SECRET_KEY', erros)
        self.build_opener.assert_not_called()

    def test_entradas_invalidas_nao_acessam_rede(self):
        for extras in (('--id', '../fora'), ('--versao', '01.10.0'), ('--revit-min', '2020'),
                       ('--rfa', str(self.raiz / 'Nicho.0001.rfa')), ('--titulo', ' '),
                       ('--thumb', str(self.raiz / 'nicho.svg'))):
            with self.subTest(extras=extras):
                self.assertEqual(self.executar(extras + ('--publicar',))[0], 1)
        self.receita.write_text('{"valor": NaN}', encoding='utf-8')
        self.assertEqual(self.executar(('--publicar',))[0], 1)
        self.receita.unlink()
        self.rfa.write_bytes(b'')
        self.assertEqual(self.executar(('--publicar',))[0], 1)
        self.build_opener.assert_not_called()

    def test_arquivo_acima_do_limite_e_rejeitado(self):
        with patch.object(cli, 'LIMITE_BYTES', len(self.dados) - 1):
            self.assertEqual(self.executar(('--publicar',))[0], 1)
        self.build_opener.assert_not_called()

    def test_falha_no_segundo_upload_nao_registra_nem_repassa_corpo(self):
        erro = HTTPError(cli.BASE_URL, 409, self.chave, {}, io.BytesIO(self.chave.encode('ascii')))
        self.open.side_effect = [resposta([]), resposta({}), erro]
        codigo, _, erros = self.executar(('--publicar',))
        self.assertEqual(codigo, 1)
        self.assertIn('HTTP 409', erros)
        self.assertIn('Objetos possivelmente enviados', erros)
        self.assertEqual([r.get_method() for r in self.requisicoes()], ['GET', 'POST', 'POST'])
        self.assertTrue(erro.fp.closed)

    def test_concorrencia_deixa_objetos_sem_registro_confirmado(self):
        self.open.side_effect = [resposta([{'versao': '1.9.9'}]), resposta({}), resposta({}), resposta([])]
        codigo, _, erros = self.executar(('--publicar',))
        self.assertEqual(codigo, 1)
        self.assertIn(u'O registro mudou', erros)
        self.assertIn('familia.rfa', erros)
        self.assertIn('miniatura.png', erros)
        self.assertEqual([r.get_method() for r in self.requisicoes()], ['GET', 'POST', 'POST', 'PATCH'])

    def test_redirecionamentos_nao_sao_seguidos(self):
        handler = cli._SemRedirecionamento()
        for codigo in (301, 302, 303, 307, 308):
            self.assertIsNone(handler.redirect_request(None, None, codigo, '', {}, 'https://example.org/'))


if __name__ == '__main__':
    unittest.main()

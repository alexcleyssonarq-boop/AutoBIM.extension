# -*- coding: utf-8 -*-
"""Testes do assistente interativo em lote sem rede nem credenciais reais."""

from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import publicar_lote as lote


class TestPublicarLote(unittest.TestCase):
    def test_listar_ignora_backups_e_detecta_miniatura(self):
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            porta = pasta / u'AutoBIM_PORTA MADEIRA - Giro.rfa'
            porta.write_bytes(b'porta')
            thumb = pasta / u'AutoBIM_PORTA MADEIRA - Giro - miniatura.png'
            thumb.write_bytes(b'png')
            backup = pasta / u'AutoBIM_PORTA MADEIRA - Giro.0001.rfa'
            backup.write_bytes(b'bkp')
            nicho = pasta / u'AutoBIM_Nicho_60x35.rfa'
            nicho.write_bytes(b'nicho')
            sub = pasta / '_subfamilias'
            sub.mkdir()
            (sub / 'interna.rfa').write_bytes(b'sub')

            itens = lote.listar_familias(pasta)
            self.assertEqual([i['rfa'].name for i in itens], [nicho.name, porta.name])
            self.assertEqual(itens[0]['origem'], 'nichos')
            self.assertIsNone(itens[0]['thumb'])
            self.assertEqual(itens[1]['origem'], 'esquadrias')
            self.assertEqual(itens[1]['categoria'], u'Portas')
            self.assertEqual(itens[1]['thumb'], thumb)

    def test_slug_e_selecao(self):
        self.assertEqual(
            lote.gerar_slug(u'AutoBIM_PORTA MADEIRA - Giro - 1 Folha com Visor'),
            'autobim-porta-madeira-giro-1-folha-com-visor',
        )
        self.assertEqual(lote.parse_selecao('t', 3), [0, 1, 2])
        self.assertEqual(lote.parse_selecao('1,3', 3), [0, 2])
        self.assertEqual(lote.parse_selecao('1-2,2', 3), [0, 1])
        self.assertIsNone(lote.parse_selecao('0', 3))
        self.assertIsNone(lote.parse_selecao('4', 3))
        self.assertIsNone(lote.parse_selecao('abc', 3))

    def test_fluxo_listar_sem_rede(self):
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'Janela_Correr.rfa').write_bytes(b'janela')
            saida = io.StringIO()
            with redirect_stdout(saida):
                codigo = lote.main(['--pasta', str(pasta), '--listar'])
            self.assertEqual(codigo, 0)
            self.assertIn('Janela_Correr.rfa', saida.getvalue())
            self.assertIn('esquadrias/Janelas', saida.getvalue())

    def test_fluxo_lote_confirmado_publica_com_cliente_mockado(self):
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'Nicho_A.rfa').write_bytes(b'rfa_a')
            (pasta / 'Nicho_A - miniatura.png').write_bytes(b'png_a')
            respostas = iter(['1', '', '', '', '', '', '', 'Teste inicial', 's'])
            publicados = []

            class FakeSupabase:
                def __init__(self, env):
                    self.tem_chave = bool(env.get('SUPABASE_SECRET_KEY'))

            def fake_publicar(cliente, item, arquivos):
                publicados.append((cliente.tem_chave, item['id'], item['versao'], len(arquivos)))

            saida = io.StringIO()
            with patch('builtins.input', side_effect=lambda _: next(respostas)), \
                 patch.object(lote.cli, 'Supabase', FakeSupabase), \
                 patch.object(lote.cli, 'publicar', side_effect=fake_publicar), \
                 redirect_stdout(saida):
                codigo = lote.main(
                    ['--pasta', str(pasta)],
                    ambiente={'SUPABASE_SECRET_KEY': 'sb_secret_ficticia'},
                )
            self.assertEqual(codigo, 0)
            self.assertEqual(publicados, [(True, 'nicho-a', '1.0.0', 2)])
            self.assertIn('1 publicada(s), 0 falha(s).', saida.getvalue())


if __name__ == '__main__':
    unittest.main()

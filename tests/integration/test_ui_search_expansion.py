# -*- coding: utf-8 -*-
"""Testes da expansao do SearchableCombo para seletores de tipos, materiais, templates e estilos."""

import os
import sys
import types
import unittest

try:
    unicode
except NameError:
    unicode = str

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_DIR = os.path.join(ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

import Snippets._ui_search as uis


class _Event(object):
    def __init__(self):
        self._handlers = []

    def __iadd__(self, fn):
        self._handlers.append(fn)
        return self

    def fire(self, sender=None, args=None):
        for fn in list(self._handlers):
            fn(sender, args)


class _Items(list):
    def Clear(self):
        del self[:]

    def Add(self, value):
        self.append(value)


class _ComboStub(object):
    def __init__(self):
        self.Items = _Items()
        self.SelectedIndex = -1
        self.SelectionChanged = _Event()


class _TextBoxStub(object):
    def __init__(self):
        self._text = u""
        self.TextChanged = _Event()
        self.PreviewKeyDown = _Event()

    @property
    def Text(self):
        return self._text

    @Text.setter
    def Text(self, val):
        self._text = unicode(val or u"")
        self.TextChanged.fire(self, None)

    def Focus(self):
        self._focused = True


class _AdornoStub(object):
    def __init__(self):
        self.Text = u""
        self.Foreground = None
        self.Visibility = None


class _ButtonStub(object):
    def __init__(self):
        self.Click = _Event()
        self.Visibility = None


def _instalar_stubs_wpf():
    sys_mod = types.ModuleType("System")
    win_mod = types.ModuleType("System.Windows")
    media_mod = types.ModuleType("System.Windows.Media")

    class _Vis(object):
        Visible = "Visible"
        Collapsed = "Collapsed"

    class _Color(object):
        @staticmethod
        def FromRgb(r, g, b):
            return (int(r), int(g), int(b))

    class _Brush(object):
        def __init__(self, color):
            self.Color = color

    win_mod.Visibility = _Vis
    media_mod.Color = _Color
    media_mod.SolidColorBrush = _Brush
    sys_mod.Windows = win_mod
    win_mod.Media = media_mod

    anteriores = {}
    for nome, mod in (
        ("System", sys_mod),
        ("System.Windows", win_mod),
        ("System.Windows.Media", media_mod),
    ):
        anteriores[nome] = sys.modules.get(nome)
        sys.modules[nome] = mod
    return anteriores


def _restaurar_stubs_wpf(anteriores):
    for nome, mod in anteriores.items():
        if mod is None:
            sys.modules.pop(nome, None)
        else:
            sys.modules[nome] = mod


class TestUISearchExpansion(unittest.TestCase):
    def setUp(self):
        self._stubs_ant = _instalar_stubs_wpf()

    def tearDown(self):
        _restaurar_stubs_wpf(self._stubs_ant)

    def _criar_ctrl(self, itens, initial_index=0):
        cb = _ComboStub()
        tb = _TextBoxStub()
        btn = _ButtonStub()
        ph = _AdornoStub()
        cnt = _AdornoStub()
        ctrl = uis.SearchableCombo(
            cb, tb, itens, clear_btn=btn, placeholder_el=ph, count_el=cnt, initial_index=initial_index
        )
        return ctrl, cb, tb, btn, ph, cnt

    def test_preserva_indice_original_ao_filtrar_sem_acento(self):
        itens = [
            u"Cota Padrão 2mm",
            u"Alumínio Anodizado Preto",
            u"Vidro Temperado Incolor",
            u"Madeira Nogueira Escura",
            u"Cota Eixos Automática",
        ]
        ctrl, cb, tb, btn, ph, cnt = self._criar_ctrl(itens, initial_index=0)
        self.assertEqual(ctrl.selected_index(), 0)
        self.assertEqual(ctrl.selected_text(), u"Cota Padrão 2mm")

        tb.Text = u"padrao"
        self.assertEqual(list(cb.Items), [u"Cota Padrão 2mm"])
        self.assertEqual(cb.SelectedIndex, 0)
        self.assertEqual(ctrl.selected_index(), 0)

        tb.Text = u"vidro"
        self.assertEqual(list(cb.Items), [u"Vidro Temperado Incolor"])
        self.assertEqual(cb.SelectedIndex, 0)
        self.assertEqual(ctrl.selected_index(), 2)
        self.assertEqual(ctrl.selected_text(), u"Vidro Temperado Incolor")
        self.assertEqual(cnt.Foreground.Color, (2, 132, 199))

        tb.Text = u"madeira"
        self.assertEqual(ctrl.selected_index(), 3)
        self.assertEqual(ctrl.selected_text(), u"Madeira Nogueira Escura")

        # Limpar busca restaura todos os itens mantendo a selecao filtrada (indice 3)
        btn.Click.fire()
        self.assertEqual(len(cb.Items), len(itens))
        self.assertEqual(ctrl.selected_index(), 3)
        self.assertEqual(ctrl.selected_text(), u"Madeira Nogueira Escura")

    def test_set_items_e_set_index_com_filtro_ativo(self):
        ctrl, cb, tb, _, _, _ = self._criar_ctrl([u"Aço", u"Vidro", u"Madeira"], initial_index=1)
        tb.Text = u"vidro"
        self.assertEqual(ctrl.selected_index(), 1)

        # set_index fora do filtro deve limpar a busca e selecionar o item correto
        ctrl.set_index(2)
        self.assertEqual(tb.Text, u"")
        self.assertEqual(ctrl.selected_index(), 2)
        self.assertEqual(ctrl.selected_text(), u"Madeira")

        # set_items atualiza lista mantendo indice inicial valido
        ctrl.set_items([u"Cota A", u"Cota B", u"Cota C"], initial_index=2)
        self.assertEqual(ctrl.selected_index(), 2)
        self.assertEqual(ctrl.selected_text(), u"Cota C")

    def test_busca_sem_resultados_exige_selecao_mas_lista_vazia_aceita_padrao(self):
        ctrl, _, tb, _, _, _ = self._criar_ctrl([u"Cota de projeto"])
        tb.Text = u"inexistente"
        self.assertTrue(ctrl.sem_selecao())
        tb.Text = u"projeto"
        self.assertFalse(ctrl.sem_selecao())
        vazio, _, _, _, _, _ = self._criar_ctrl([])
        self.assertFalse(vazio.sem_selecao())

    def test_tema_autobim_em_ui_search(self):
        path = os.path.join(LIB_DIR, "Snippets", "_ui_search.py")
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn("Color.FromRgb(2, 132, 199)", src)
        self.assertIn("Color.FromRgb(203, 213, 225)", src)
        self.assertNotIn("Color.FromRgb(0, 120, 212)", src)

    def test_integracao_estrutural_nos_cinco_modulos(self):
        verificacoes = {
            "_escadas_ui.py": [
                "busca_base = uis.SearchableCombo.attach_auto(",
                "busca_base.selected_index()",
            ],
            "_produtividade_v110.py": [
                "self._sc_dt = uis.SearchableCombo.attach_auto(",
                "self._sc_tpl = uis.SearchableCombo.attach_auto(",
                "self._sc_st = uis.SearchableCombo.attach_auto(",
                "self._sc_dt.selected_index()",
                "self._sc_tpl.selected_index()",
                "self._sc_st.selected_index()",
            ],
            "_section_dims.py": [
                "self._sc_tipo = uis.SearchableCombo.attach_auto(",
                "self._sc_tipo.selected_index()",
            ],
            "_audit_viz.py": [
                "import Snippets._ui_search as uis",
                "self._sc_room = uis.SearchableCombo.attach_auto(",
                "self._sc_cat = uis.SearchableCombo.attach_auto(",
                "self._sc_lvl = uis.SearchableCombo.attach_auto(",
                "self._sc_tipo = uis.SearchableCombo.attach_auto(",
                "self._sc_room.selected_index()",
                "self._sc_cat.selected_index()",
                "self._sc_lvl.selected_index()",
                "self._sc_tipo.selected_index()",
            ],
            "_materiais_gen.py": [
                "import Snippets._ui_search as uis",
                "self._sc_receita = uis.SearchableCombo.attach_auto(",
                "self._sc_hachura = uis.SearchableCombo.attach_auto(",
                "sc_h.selected_index()",
                "sc_r.selected_index()",
            ],
        }
        for arq, tokens in verificacoes.items():
            caminho = os.path.join(LIB_DIR, "Snippets", arq)
            with open(caminho, "r", encoding="utf-8") as f:
                src = f.read()
            for tok in tokens:
                self.assertIn(tok, src, "Token ausente em {}: {}".format(arq, tok))


if __name__ == "__main__":
    unittest.main()

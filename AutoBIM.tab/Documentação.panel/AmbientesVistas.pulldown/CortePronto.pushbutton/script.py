# -*- coding: utf-8 -*-
__title__ = "Modo Corte\nPronto"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Pipeline em 1 clique para Cortes e Elevações: aplica View Template (opcional), Cotas em Corte, Cotas de Nível, Tags de Ambientes/Esquadrias e Afastador de Bolhas de Nível."""

import traceback
from pyrevit import forms
import Snippets._produtividade_v110 as pv
try:
    reload(pv)
except Exception:
    pass

try:
    pv.run_corte_pronto()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title=u"Erro em Modo Corte Pronto")

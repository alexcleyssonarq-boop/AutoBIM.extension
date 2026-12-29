# -*- coding: utf-8 -*-
__title__ = "Afastar Bolhas\nde Nível"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Aplica desvio automático (elbow) em níveis próximos que colidem em Cortes e Elevações, ou restaura o alinhamento original."""

import traceback
from pyrevit import forms
import Snippets._produtividade_v110 as pv
try:
    reload(pv)
except Exception:
    pass

try:
    pv.run_afastador_bolhas_nivel()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title=u"Erro em Afastar Bolhas de Nível")

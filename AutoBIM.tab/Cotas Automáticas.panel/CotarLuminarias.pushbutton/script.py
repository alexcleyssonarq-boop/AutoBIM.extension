# -*- coding: utf-8 -*-
__title__ = "Cotar\nLuminárias"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Cota automaticamente as luminárias do ambiente/vista nos eixos X e Y referenciadas às faces internas das paredes, com opção de inserir tags."""

import traceback
from pyrevit import forms
import Snippets._produtividade_v110 as pv
try:
    reload(pv)
except Exception:
    pass

try:
    pv.run_cotar_luminarias()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title=u"Erro em Cotar Luminárias")

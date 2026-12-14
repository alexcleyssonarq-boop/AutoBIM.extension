# -*- coding: utf-8 -*-
__title__ = "Gerador de\nEsquadrias"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Gera famílias paramétricas personalizadas de Portas (Lisa, Frisada, Com Visor, Pivotante, Correr 1 e 2 Folhas, Camarão 2 e 4 Folhas) e Janelas (Correr 2 Folhas, Maxim-ar, Fixa, Basculante), com representação 2D em planta e carregamento automático no projeto."""

import traceback
from pyrevit import forms
import Snippets._esquadrias_gen as eg
try:
    reload(eg)
except Exception:
    pass

try:
    eg.run_gerador_esquadrias()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title="Erro em Gerador de Esquadrias")

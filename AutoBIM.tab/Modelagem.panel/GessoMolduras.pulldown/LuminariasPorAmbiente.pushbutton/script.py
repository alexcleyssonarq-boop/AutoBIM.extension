# -*- coding: utf-8 -*-
__title__ = "Luminárias por\nAmbiente"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Distribui automaticamente luminárias carregadas no projeto (OST_LightingFixtures) em grade uniforme dentro do perímetro do ambiente/forro, detectando a hospedagem (Forro, Face ou Nível), com opção de cotar e inserir tags."""

import traceback
from pyrevit import forms
import Snippets._produtividade_v110 as pv
try:
    reload(pv)
except Exception:
    pass

try:
    pv.run_luminarias_por_ambiente()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title=u"Erro em Luminárias por Ambiente")

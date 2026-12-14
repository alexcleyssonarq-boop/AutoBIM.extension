# -*- coding: utf-8 -*-
__title__ = "Conversor\nde Blocos"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Converte modelos 3D (.SKP, .OBJ, .STL, .3DM e .GLB) em famílias .RFA nativas com cores PBR (50-240), controle de partes/materiais e planta 2D vetorial limpa sem teia de triângulos."""

import traceback
from pyrevit import forms
import Snippets._conversor_blocos as cb
try:
    reload(cb)
except Exception:
    pass

try:
    cb.run_conversor_blocos()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title="Erro em Conversor de Blocos")

# -*- coding: utf-8 -*-
__title__ = u"Extrator de\nMemorial"
__author__ = "AutoBIM"
__version__ = "Versão 1.2"
__doc__ = u"Extrai acabamentos por ambiente de memoriais descritivos (com LangExtract ou extrator local offline) e salva como Presets Locais para Clonar Acabamentos."

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._memorial_extrator as me
try:
    reload(me)
except Exception:
    pass

me.executar()

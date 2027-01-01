# -*- coding: utf-8 -*-
__title__ = "Gerador de\nNichos"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Cria famílias paramétricas de nichos em parede (.rfa) com dimensões de instância, caixa interna, moldura frontal, prateleiras, materiais e prévia 2D/3D."""

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._nichos_gen as ng
import Snippets._nichos_preview as npv
import Snippets._nichos_ui as nui

for _mod in (ng, npv, nui):
    try:
        reload(_mod)
    except Exception:
        pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

nui.run(doc, uidoc, view)

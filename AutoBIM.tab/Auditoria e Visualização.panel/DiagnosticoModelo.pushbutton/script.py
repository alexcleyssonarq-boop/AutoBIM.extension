# -*- coding: utf-8 -*-
__title__ = u"Diagnóstico e\nLimpeza"
__author__ = "AutoBIM"
__version__ = "Versão 1.2"
__doc__ = u"Inspeciona CADs importados/vinculados, ambientes sem área, vistas fora de prancha e grupos vazios. Permite selecionar no Revit ou limpar em lote com confirmação."

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._diagnostico_modelo as dm
try:
    reload(dm)
except Exception:
    pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

dm.run(doc, uidoc, view)

# -*- coding: utf-8 -*-
__title__ = "Cortar Revest.\ne Gesso"
__author__ = "AutoBIM"
__version__ = "Versão 1.2"
__doc__ = """Detecta camadas finas de revestimento e gesso sobrepostas às paredes hospedeiras, une ou corrige a ordem de corte (JoinGeometry) para abrir portas e janelas, e aplica cortes por vazio de nichos e famílias."""

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._cortar_revestimento as cr
try:
    reload(cr)
except Exception:
    pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

cr.run(doc, uidoc, view)

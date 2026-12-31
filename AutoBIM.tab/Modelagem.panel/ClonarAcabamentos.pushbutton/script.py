# -*- coding: utf-8 -*-
__title__ = "Clonar\nAcabamentos"
__author__ = "AutoBIM"
__version__ = "Versão 1.2"
__doc__ = """Clona os acabamentos de um ambiente de origem (piso, forro, revestimento e rodapé) para um ou mais ambientes de destino com prévia segura antes de aplicar.

Diferenciais:
- Gera uma receita portátil de ambiente (sem ElementIds) reutilizável por presets e memorial.
- Preserva acabamentos existentes por padrão; substituição exige escolha explícita e bloqueia elementos compartilhados.
- Seletor rápido de portas no piso clonado (Sem tratamento, Soleira separada ou Contínuo)."""

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._clonar_acabamentos as ca
try:
    reload(ca)
except Exception:
    pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

ca.run(doc, uidoc, view)

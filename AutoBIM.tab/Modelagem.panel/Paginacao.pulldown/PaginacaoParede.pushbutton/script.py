# -*- coding: utf-8 -*-
__title__ = "Paginação de\nParede"
__author__ = "AutoBIM"
__version__ = "Versão 1.2"
__doc__ = """Alinha a origem da hachura de modelo (Model Pattern) em paredes planas verticais pelo piso acabado, canto ou eixo, com prévia 2D ao vivo.

Diferenciais (Fase 1):
- Valida se o material usa Hachura de Modelo (rejeita Drafting Pattern com aviso claro).
- Detecta automaticamente o piso acabado adjacente à frente da face selecionada.
- Permite alinhar por Canto esquerdo, Eixo horizontal, Canto direito e por Piso acabado, Base, Eixo vertical ou Topo, com deslocamento fino em cm."""

import os
import sys

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import Snippets._paginacao_parede as pp
try:
    reload(pp)
except Exception:
    pass

doc = __revit__.ActiveUIDocument.Document
uidoc = __revit__.ActiveUIDocument
view = doc.ActiveView

pp.run(doc, uidoc, view)

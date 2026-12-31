# -*- coding: utf-8 -*-
from pyrevit import revit
from Snippets import _texturas_portateis_ui

__title__ = u"Religar\nTexturas"
__doc__ = u"Localiza as imagens no pacote exportado e mostra uma prévia antes de atualizar os materiais."

_texturas_portateis_ui.religar(revit.doc)

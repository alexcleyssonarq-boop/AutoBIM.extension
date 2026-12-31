# -*- coding: utf-8 -*-
from pyrevit import revit
from Snippets import _texturas_portateis_ui

__title__ = u"Exportar\nTexturas"
__doc__ = u"Empacota as imagens dos materiais do documento para transferir junto com o projeto."

_texturas_portateis_ui.exportar(revit.doc)

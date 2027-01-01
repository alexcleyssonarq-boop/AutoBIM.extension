# -*- coding: utf-8 -*-
__title__ = u"Buscar\nComandos"
__doc__ = u"Encontre ferramentas do AutoBIM por nome, painel ou finalidade. Marque favoritos e abra novamente os comandos recentes. Para configurar um atalho, procure Buscar Comandos nos atalhos de teclado do Revit."

from Snippets import _busca_comandos

reload(_busca_comandos)
_busca_comandos.executar(__file__)

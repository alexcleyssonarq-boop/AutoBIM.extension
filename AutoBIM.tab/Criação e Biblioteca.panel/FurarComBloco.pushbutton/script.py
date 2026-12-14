# -*- coding: utf-8 -*-
__title__ = "Furar com\nBloco"
__author__ = "AutoBIM"
__version__ = "Versão 1.0"
__doc__ = """Aplica o vazio de corte (Void) de uma cuba, pia ou cooktop convertido em bancadas, pisos, paredes ou gabinetes do projeto."""

import traceback
from pyrevit import forms
import Snippets._conversor_blocos as cb
try:
    reload(cb)
except Exception:
    pass

try:
    cb.run_furar_com_bloco()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title="Erro em Furar com Bloco")

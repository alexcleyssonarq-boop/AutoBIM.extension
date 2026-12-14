# -*- coding: utf-8 -*-
__title__ = "Criador de\nMateriais"
__author__ = "AutoBIM"
__version__ = "Versão 2.0"
__doc__ = """Cria e edita materiais paramétricos no Revit com hachura 2D (.pat / FillPattern) e texturas PBR seamless (Cor, Relevo e Normal Map) sincronizadas na escala real 1:1.

Recursos completos (Fases 1 e 2):
- 34 paginações com galeria visual (Alinhado, Transpassado, Espinha Simples/Dupla/Tripla, Escama 90°, Chevron, Aparelhos Inglês/Flamengo/Americano, Dama, Cesto, Hexagonal, Losango, Cubo 3D, Triângulo, Octógono c/ Tozinho, Intertravado 16 faces, Padrão Francês, Opus Romano, Ashlar, Amarelinha, Cata-vento, Tábua Corrida, Réguas, Deck, Paralelepípedo, Pedra Irregular, Pedra em Retângulos, Cacos e Sólido);
- 10 texturas procedurais seamless para paredes e pisos monolíticos (Liso, Cimento Queimado, Grafiato, Marmorizado, Espatulado, Ranhura, Riscado, Linho, Chapiscado e Bico de Jaca) + Paleta de 20 tons de microcimento;
- 4 estilos de borda (Reta, Bisotada, Quebrada e Natural/Rústica), mistura de 2 a 6 cores ou 1 a 12 fotos reais da peça;
- Exportação/importação de arquivos .pat e aplicação direta na camada de acabamento (Piso/Parede/Forro/Telhado)."""

import traceback
from pyrevit import forms
import Snippets._materiais_gen as mg
try:
    reload(mg)
except Exception:
    pass

try:
    mg.run_criador_materiais()
except SystemExit:
    raise
except Exception:
    forms.alert(traceback.format_exc(), title="Erro em Criador de Materiais")

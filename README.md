# AutoBIM — Extensão pyRevit para Autodesk Revit

Conjunto com **56 ferramentas automatizadas** divididas em 6 painéis no Revit (**2021 a 2027**):

- **AutoBIM (1)**: Sobre e Atualizações (verificação automática no GitHub e atualização em 1 clique).
- **Modelagem (23)**: Piso por Ambiente (Sem Tratamento / Soleira / Contínuo), Forros por Ambiente, Soleiras e Peitoris, Paginação de Piso, Altura de Paredes em Lote, Revestimento e Rodapés (perfis paramétricos AutoBIM e famílias lineares do projeto com corte por vazio), Gesso e Molduras (Tabicas, Cortineiros, Sancas e Rodameios), Estrutura de Cobertura (Trama, Vidraça Inclinada, Tesouras, Pontaletes, Estrutura Metálica 3D/Vidraça, Treliças e Lista de Corte/Quantitativo com Tabela Revit + CSV) e Unir Geometria.
- **Criação e Biblioteca (5)**:
  - **Gerador de Esquadrias**: 10 portas e 4 janelas paramétricas aninhadas multitipo com chanfro a 45°, projeção ABNT, ângulo de abertura, galeria visual e prévia ao vivo em Elevação, Planta 2D e 3D interativo;
  - **Criador de Materiais**: 34 paginações geométricas, hachura `.pat` exata (motor Bezout), texturas PBR *seamless* (Cor, Relevo e Normal), 4 bordas de peça, 10 texturas procedurais monolíticas, 20 tons de microcimento e modo **Pintar à mão** (supercélula 1×1 a 6×6);
  - **Conversor de Blocos**: leitura de `.SKP`, `.OBJ`, `.STL`, `.3DM` e `.GLB` com prévia 3D/Planta/Frente, edição de partes e cores PBR (50–240), rotação nos 3 eixos, hospedagem livre/tampo/parede/forro/face, simplificação de malha, conversão em lote e geração de `.rfa` suave (`DirectShape`) com planta 2D limpa, arcos de porta e conectores hidráulicos;
  - **Furar Bancada**: corte automático de tampos, pisos e paredes em 1 clique com o vazio da peça;
  - **Biblioteca AutoBIM**: catálogo visual unificado com miniaturas, filtros, favoritos, inserção rápida e edição das famílias geradas.
- **Cotas Automáticas (9)**: Cota por Linha, Cotar por Ambiente, Cotar Paredes Selecionadas, Cotar Parede e Aberturas, e menu *Cotas em Corte* (Cota Automática no Corte em 1 clique na vertical, Cotar Seleção no Corte levando alturas para fora do desenho, Cota Rápida no Corte, Pé-Direito por Ambiente/Vão com suporte a telhado/madeiramento e Cotas de Esquadrias).
- **Documentação (14)** *(reorganizado em 6 botões com menus suspensos)*:
  - **Tag Automática** em Lote;
  - **Ambientes e Vistas**: Centralizar Tags, Pé-Direito Automático para Tags (`PD = 2,80m` / `PD = 2,60 / 3,40m`) e Vistas por Ambiente (2D/3D/Elevações);
  - **Cotas de Nível**: em Planta e em Corte;
  - **Renumerar**: Por Clique e em Lote;
  - **Quadros e Tabelas**: Quadro de Acabamentos (+ Legenda Gráfica 1:1) e **Quadro de Áreas de Prefeitura** (TO, CA, TP e Taxa de Impermeabilidade com Vista de Desenho + CSV Excel BR);
  - **Pranchas e Plotagem**: Pranchas Auto (Duplicar/Auto-Montagem), **Alinhar Vistas e Títulos (Viewports)**, **Carimbo e Revisões em Lote** e **Exportar Pranchas** (DWG Único via AutoCAD `accoreconsole.exe` + Lote PDF/DWG padronizado).
- **Auditoria e Visualização (4)**: **Colorir Elementos** por Parâmetro/Tipo (+ legenda e reset), **Section Box 3D Rápido** (por Seleção, Ambiente ou Pavimento), **Modo Fantasma (Ghost Mode)** e **Detector Rápido de Conflitos** na vista ativa (com destaque em vermelho e abertura direta do conflito no 3D).

> Todas as janelas de seleção de famílias, tipos de piso/forro/parede, materiais, modelos de vista, carimbos, pranchas, tags, tabelas e estilos de cota/texto contam com **barra de pesquisa em tempo real** (tolerante a acentos e com múltiplos termos).

---

## Requisitos

- **Autodesk Revit** (compatível com 2021–2027)
- **pyRevit** instalado ([pyrevitlabs.io](https://www.pyrevitlabs.io/))

---

## Como Instalar

### Opção A — Instalador `.exe` (Recomendado, Windows)
1. Acesse a última versão em **[Releases](https://github.com/alexcleyssonarq-boop/AutoBIM.extension/releases/latest)** aqui no GitHub.
2. Em **Assets**, baixe o instalador **`AutoBIM_Setup_vX.Y.Z.exe`**.
3. Dê duplo clique no `.exe` e siga o assistente (*ele verifica automaticamente a versão do pyRevit instalada no computador e instala na pasta correta*).
4. Abra o Revit (ou clique em **pyRevit → Reload**). A aba **AutoBIM** aparecerá automaticamente.

### Opção B — Instalador em 1 Clique (`.bat`, sem `.exe`)
1. Clique em **Code → Download ZIP** e extraia os arquivos (ou baixe a pasta `installer/`).
2. Execute **`installer/Instalar_AutoBIM.bat`** (duplo clique).
3. Abra o Revit (ou clique em **pyRevit → Reload**). A aba **AutoBIM** aparecerá automaticamente.

---

## Atualizações Automáticas

O **AutoBIM** verifica automaticamente atualizações no GitHub ao abrir o Revit (em segundo plano, sem atrasar a inicialização). Quando houver versão nova, ele oferece a atualização em 1 clique preservando todas as suas preferências locais (`*_settings.json`).

Você também pode verificar manualmente pelo botão **AutoBIM → Sobre e Atualizar** dentro do Revit.

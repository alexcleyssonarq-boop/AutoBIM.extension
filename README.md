# AutoBIM — Extensão pyRevit para Autodesk Revit

Conjunto com **70 ferramentas automatizadas** divididas em 6 painéis no Revit (**2021 a 2027**), com tema visual unificado **AutoBIM** e prévias ao vivo nas janelas:

- **AutoBIM (1)**: Sobre e Atualizações (visual renovado, verificação automática no GitHub e atualização em 1 clique).
- **Modelagem (27, em 7 itens na barra)**: **Clonar Acabamentos** com Presets Locais, **Pisos e Soleiras** (Sem Tratamento / Soleira / Contínuo + Soleiras e Peitoris), **Forros e Gesso** (Forros por Ambiente + **Planta de Forro Automática**, **Luminárias por Ambiente**, **Tabicas (Pé Solto)**, Cortineiros, Sancas e Rodameios), **Revestimento e Rodapé** (perfis paramétricos AutoBIM, famílias lineares do projeto com corte por vazio, corte esquemático ao vivo e **Cortar Revestimento e Gesso** em portas, janelas e nichos), **Paginação (Piso e Parede)** (hachura de modelo em pisos e em paredes planas com continuidade nas esquinas, nichos/aberturas e otimizador anti-filetes), **Estrutura de Cobertura** (Trama, Vidraça Inclinada, Tesouras, Pontaletes, Estrutura Metálica 3D/Vidraça, Treliças e Lista de Corte/Quantitativo com diagrama + prévia 3D e Tabela Revit/CSV) e **Ajustes e União** (Altura de Paredes em Lote + Unir Geometria).
- **Criação e Biblioteca (10)**:
  - **Circulação e Proteções**: **Tipos de Escada** (cria/edita tipos e modela escadas retas, em L ou em U entre níveis), **Gerador de Rampas (NBR 9050:2020)** (Tabelas 5 e 6, traçados Reta/L/U, prévia em planta/corte e modelagem opcional por pisos inclinados + patamares) e **Guarda-Corpos e Corrimãos** (perfis, materiais e alturas, com travessas horizontais, montantes metálicos ou vidro modular).
  - **Gerador de Esquadrias**: **10 portas e 21 janelas** paramétricas com subfamílias 3D compartilhadas (`Correr`, `Maxim-ar`, `Giro`, `Fixa`, `Guilhotina`, `Pivotante`, `Oscilobatente` e `Basculante`), molduras monolíticas sem emendas, `Recuo Interno`, pingadeira externa, guarnição sobreposta, aberturas de instância (`Ângulo de Abertura 2D/3D` com arco tracejado e `Porcentagem de Abertura`), projeção em corte/elevação/planta ABNT e prévia ao vivo em Elevação, Planta 2D e 3D interativo;
  - **Criador de Materiais**: 34 paginações geométricas, hachura `.pat` exata (motor Bezout), texturas PBR *seamless* (Cor, Relevo e Normal), 4 bordas de peça, 10 texturas procedurais monolíticas, 20 tons de microcimento e modo **Pintar à mão** (supercélula 1×1 a 6×6);
  - **Conversor de Blocos**: leitura de `.SKP`, `.OBJ`, `.STL`, `.3DM` e `.GLB` com prévia 3D/Planta/Frente, edição de partes e cores PBR (50–240), rotação nos 3 eixos, hospedagem livre/tampo/parede/forro/face, simplificação de malha, conversão em lote e geração de `.rfa` suave (`DirectShape`) com planta 2D limpa, arcos de porta e conectores hidráulicos;
  - **Furar Bancada**: corte automático de tampos, pisos e paredes em 1 clique com o vazio da peça;
  - **Exportar Texturas** e **Religar Texturas** transferem as imagens dos materiais entre computadores com prévia antes de religar.
  - **Biblioteca AutoBIM**: catálogo visual unificado com miniaturas, filtros, favoritos, inserção rápida e edição das famílias geradas.
- **Cotas Automáticas (10)**: Cota por Linha, Cotar por Ambiente, Cotar Paredes Selecionadas, Cotar Parede e Aberturas, **Cotar Luminárias** (eixos X/Y referenciados às paredes) e menu *Cotas em Corte* com diagrama visual (Cota Automática no Corte em 1 clique na vertical, Cotar Seleção no Corte levando alturas para fora do desenho, Cota Rápida no Corte, Pé-Direito por Ambiente/Vão com suporte a telhado/madeiramento e Cotas de Esquadrias).
- **Documentação (16)** *(reorganizado em 6 botões com menus suspensos)*:
  - **Tag Automática** em Lote;
  - **Ambientes e Vistas**: Centralizar Tags, Pé-Direito Automático para Tags (`PD = 2,80m` / `PD = 2,60 / 3,40m`), Vistas por Ambiente (2D/3D/Elevações com miniatura) e **Modo Corte Pronto** (no corte ou na elevação ativa, aplica um template de vista opcional, insere cotas, indicações de nível e tags e ajusta as bolhas de nível conforme as opções selecionadas).
  - **Cotas de Nível**: em Planta, em Corte e **Afastador de Bolhas de Nível** (ajuste automático de *elbow* em níveis próximos);
  - **Renumerar**: Por Clique e em Lote;
  - **Quadros e Tabelas**: Quadro de Acabamentos (+ Legenda Gráfica 1:1), **Quadro de Áreas de Prefeitura** (TO, CA, TP e Taxa de Impermeabilidade com Vista de Desenho + CSV Excel BR) e **Extrator de Memorial Descritivo** (rastreabilidade do texto + exportação para Presets Locais);
  - **Pranchas e Plotagem**: Pranchas Auto (Duplicar/Auto-Montagem com miniatura da folha), **Alinhar Vistas e Títulos (Viewports)**, **Carimbo e Revisões em Lote** e **Exportar Pranchas** (DWG Único via AutoCAD `accoreconsole.exe` + Lote PDF/DWG padronizado).
- **Auditoria e Visualização (5)**: **Colorir Elementos** por Parâmetro/Tipo (paletas clicáveis com amostras, legenda e reset), **Section Box 3D Rápido** (por Seleção, Ambiente ou Pavimento), **Modo Fantasma (Ghost Mode)**, **Detector Rápido de Conflitos** na vista ativa (com destaque em vermelho e abertura direta do conflito no 3D) e **Diagnóstico e Limpeza Rápida do Modelo** (CADs importados/vinculados, ambientes sem área, vistas fora de prancha e grupos vazios).
- **MCP (`autobim-revit`, 15 ferramentas)**: inclui consultas e prévias somente leitura de **Diagnóstico do Modelo**, **Acabamentos por Ambiente**, **Cálculo de Rampas (NBR 9050:2020)** e **Prévia de Cortes de Revestimento**.

> Todas as janelas com seletores de famílias, tipos, materiais, templates e estilos contam com **barra de pesquisa em tempo real** (tolerante a acentos e com múltiplos termos).

---

## Clonar Acabamentos e Presets Locais

Em **Modelagem → Clonar Acabamentos**, selecione um ambiente de origem ou carregue um preset local. Confira a prévia por destino e categoria antes de aplicar piso, forro, revestimento ou rodapé. O comando preserva os acabamentos existentes por padrão. A substituição exige uma escolha explícita.

Use **Salvar preset** para guardar as categorias selecionadas e o modo de portas. Use **Carregar preset** para reutilizar a receita em outro projeto. O comando procura os tipos por nome no destino e sinaliza os que estiverem indisponíveis. A prévia bloqueia a criação de pisos e forros no Revit 2021.

No **Revit 2026.5.10**, dois projetos descartáveis validaram o fluxo de piso entre projetos. O teste cobriu salvar e carregar, restaurar o modo de portas, conferir a prévia, criar o piso em projeto com um único ambiente, preservá-lo e substituí-lo por escolha explícita. Os projetos foram fechados sem salvar e a suíte passou com **198 testes**.


## Portabilidade de texturas

Em **Criação e Biblioteca → Texturas**, use **Exportar Texturas** e leve a pasta inteira junto com o projeto. O pacote reúne as imagens referenciadas pelos materiais, incluindo as do **Conversor de Blocos** e do **Criador de Materiais**.

No destino, abra o projeto e escolha **Religar Texturas**. Selecione a pasta exportada, confira os materiais afetados, os caminhos e as imagens indisponíveis, e confirme. Mantenha o pacote no local escolhido e salve o projeto.

Em projetos descartáveis no **Revit 2021.2 e 2026.5.10**, a transferência simulada confirmou que cancelar preserva os vínculos e que religar mantém os novos caminhos após salvar e reabrir. Os **200 testes automatizados** passaram.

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

**Validação do pacote v1.1.5.** O SHA-256 do instalador confere com o publicado no GitHub, e os 279 arquivos verificados após a extração correspondem à tag da versão. Em um projeto temporário no Revit 2026.5.10, o pyRevit reconheceu 6 painéis e 62 comandos do pacote. Também foram verificadas as janelas de Escadas e Guarda-Corpos e a miniatura de Cacos. O projeto foi fechado sem salvar.

**Teste pendente.** Executar o instalador publicado em um ambiente limpo com Revit e pyRevit e confirmar que a aba AutoBIM aparece automaticamente ao abrir o Revit.

### Opção B — Instalador em 1 Clique (`.bat`, sem `.exe`)
1. Clique em **Code → Download ZIP** e extraia os arquivos (ou baixe a pasta `installer/`).
2. Execute **`installer/Instalar_AutoBIM.bat`** (duplo clique).
3. Abra o Revit (ou clique em **pyRevit → Reload**). A aba **AutoBIM** aparecerá automaticamente.

---

## Atualizações Automáticas

O **AutoBIM** verifica automaticamente atualizações no GitHub ao abrir o Revit (em segundo plano, sem atrasar a inicialização). Quando houver versão nova, ele oferece a atualização em 1 clique preservando todas as suas preferências locais (`*_settings.json`).

Você também pode verificar manualmente pelo botão **AutoBIM → Sobre e Atualizar** dentro do Revit.

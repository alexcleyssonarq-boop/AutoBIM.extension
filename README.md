# AutoBIM — Extensão pyRevit para Autodesk Revit

Conjunto com **62 ferramentas automatizadas** divididas em 6 painéis no Revit (**2021 a 2027**), com tema visual unificado **AutoBIM** e prévias ao vivo nas janelas:

- **AutoBIM (1)**: Sobre e Atualizações (visual renovado, verificação automática no GitHub e atualização em 1 clique).
- **Modelagem (24)**: Piso por Ambiente (Sem Tratamento / Soleira / Contínuo, prévia atualizada), Forros por Ambiente (+ **Planta de Forro Automática** com `View Range` pela altura do forro), **Luminárias por Ambiente** (grade uniforme com prévia 2D usando famílias do projeto), Soleiras e Peitoris, Paginação de Piso, Altura de Paredes em Lote, Revestimento e Rodapés (perfis paramétricos AutoBIM e famílias lineares do projeto com corte por vazio e corte esquemático ao vivo), Gesso e Molduras (**Tabicas (Pé Solto)**, Cortineiros, Sancas e Rodameios com prévia em corte ao vivo), Estrutura de Cobertura (Trama, Vidraça Inclinada, Tesouras, Pontaletes, Estrutura Metálica 3D/Vidraça, Treliças e Lista de Corte/Quantitativo com diagrama + prévia 3D e Tabela Revit/CSV) e Unir Geometria.
- **Criação e Biblioteca (7)**:
  - **Tipos de Escada** cria e edita tipos e modela escadas retas, em L ou em U entre níveis.
  - **Guarda-Corpos e Corrimãos** configura perfis, materiais e alturas, com travessas horizontais, montantes metálicos ou vidro modular.
  - **Gerador de Esquadrias**: **10 portas e 21 janelas** paramétricas com subfamílias 3D compartilhadas (`Correr`, `Maxim-ar`, `Giro`, `Fixa`, `Guilhotina`, `Pivotante`, `Oscilobatente` e `Basculante`), molduras monolíticas sem emendas, `Recuo Interno`, pingadeira externa, guarnição sobreposta, aberturas de instância (`Ângulo de Abertura 2D/3D` com arco tracejado e `Porcentagem de Abertura`), projeção em corte/elevação/planta ABNT e prévia ao vivo em Elevação, Planta 2D e 3D interativo;
  - **Criador de Materiais**: 34 paginações geométricas, hachura `.pat` exata (motor Bezout), texturas PBR *seamless* (Cor, Relevo e Normal), 4 bordas de peça, 10 texturas procedurais monolíticas, 20 tons de microcimento e modo **Pintar à mão** (supercélula 1×1 a 6×6);
  - **Conversor de Blocos**: leitura de `.SKP`, `.OBJ`, `.STL`, `.3DM` e `.GLB` com prévia 3D/Planta/Frente, edição de partes e cores PBR (50–240), rotação nos 3 eixos, hospedagem livre/tampo/parede/forro/face, simplificação de malha, conversão em lote e geração de `.rfa` suave (`DirectShape`) com planta 2D limpa, arcos de porta e conectores hidráulicos;
  - **Furar Bancada**: corte automático de tampos, pisos e paredes em 1 clique com o vazio da peça;
  - **Biblioteca AutoBIM**: catálogo visual unificado com miniaturas, filtros, favoritos, inserção rápida e edição das famílias geradas.
- **Cotas Automáticas (10)**: Cota por Linha, Cotar por Ambiente, Cotar Paredes Selecionadas, Cotar Parede e Aberturas, **Cotar Luminárias** (eixos X/Y referenciados às paredes) e menu *Cotas em Corte* com diagrama visual (Cota Automática no Corte em 1 clique na vertical, Cotar Seleção no Corte levando alturas para fora do desenho, Cota Rápida no Corte, Pé-Direito por Ambiente/Vão com suporte a telhado/madeiramento e Cotas de Esquadrias).
- **Documentação (16)** *(reorganizado em 6 botões com menus suspensos)*:
  - **Tag Automática** em Lote;
  - **Ambientes e Vistas**: Centralizar Tags, Pé-Direito Automático para Tags (`PD = 2,80m` / `PD = 2,60 / 3,40m`), Vistas por Ambiente (2D/3D/Elevações com miniatura) e **Modo Corte Pronto** (no corte ou na elevação ativa, aplica um template de vista opcional, insere cotas, indicações de nível e tags e ajusta as bolhas de nível conforme as opções selecionadas).
  - **Cotas de Nível**: em Planta, em Corte e **Afastador de Bolhas de Nível** (ajuste automático de *elbow* em níveis próximos);
  - **Renumerar**: Por Clique e em Lote;
  - **Quadros e Tabelas**: Quadro de Acabamentos (+ Legenda Gráfica 1:1) e **Quadro de Áreas de Prefeitura** (TO, CA, TP e Taxa de Impermeabilidade com Vista de Desenho + CSV Excel BR);
  - **Pranchas e Plotagem**: Pranchas Auto (Duplicar/Auto-Montagem com miniatura da folha), **Alinhar Vistas e Títulos (Viewports)**, **Carimbo e Revisões em Lote** e **Exportar Pranchas** (DWG Único via AutoCAD `accoreconsole.exe` + Lote PDF/DWG padronizado).
- **Auditoria e Visualização (4)**: **Colorir Elementos** por Parâmetro/Tipo (paletas clicáveis com amostras, legenda e reset), **Section Box 3D Rápido** (por Seleção, Ambiente ou Pavimento), **Modo Fantasma (Ghost Mode)** e **Detector Rápido de Conflitos** na vista ativa (com destaque em vermelho e abertura direta do conflito no 3D).

### Pesquisa nos seletores

As barras de pesquisa do AutoBIM filtram por vários termos e aceitam buscas com ou sem acentos. **Calhas, Tabeiras e Rufos** tem uma busca para o material da tabeira e outra para o material metálico.

Se a busca deixar uma escolha obrigatória sem seleção, **Tipos de Escada**, **Guarda-Corpos e Corrimãos**, **Modo Fantasma**, **Cotagem** e **Corte Pronto** pedem uma seleção válida antes de aplicar. Os presets de guarda-corpo podem ser usados com a busca de tipo de origem sem resultados. No **Criador de Materiais**, o filtro é limpo ao iniciar outro material ou selecionar uma hachura recém-importada.

---

## Escadas e guarda-corpos — Fase 2

Em **Criação e Biblioteca → Tipos de Escada**, escolha **Modelar entre níveis**, selecione os níveis e o tipo de escada e defina o traçado. Para L e U, escolha o lado do giro. Em planta, clique na origem e depois na direção de subida. O comando cria o patamar entre os dois lances.

A **prévia em planta** mostra as duas dimensões totais do traçado em centímetros para escadas retas, em L e em U. O total inclui o patamar quando houver. O resumo também informa as dimensões do patamar em L e U e o vão livre entre os lances em U. Use essas medidas para conferir o espaço antes de indicar os pontos de inserção.

A sugestão de Blondel considera o piso mínimo e o espelho máximo do tipo e evita erros de arredondamento entre níveis. A prévia distingue os limites do tipo das medidas calculadas. Com desnível de 288 cm, espelho máximo de 18 cm e piso mínimo de 32 cm, a sugestão é de **18 espelhos de 16 cm e piso de 32 cm**.

Em **Guarda-Corpos e Corrimãos**, as prévias 2D e 3D seguem o arquivo auxiliar incluído na extensão. A amostra metálica representa 165 cm, com montantes a cada 27,5 cm. A de vidro representa 160 cm, com dois módulos de 80 cm e seus montantes.

Para evitar conflitos com nomes comuns em templates de projeto, o arquivo auxiliar `GuardaCorpos2021.rvt` usa o prefixo `AutoBIM_` nos subtipos e nas famílias dos dois presets, além dos materiais de vidro e aço inox polido. O arquivo mantém o formato Revit 2021.

A importação verifica o nome do tipo auxiliar e o nome escolhido para o novo tipo. Se houver definições incompatíveis, o comando cancela a cópia e preserva os tipos existentes. Se uma etapa falhar, o comando reverte a operação. A mensagem de sucesso só aparece após a confirmação do Revit.

### Aplicar à seleção

1. Selecione no Revit os guarda-corpos já modelados que receberão o novo tipo.
2. Abra **Criação e Biblioteca → Guarda-Corpos e Corrimãos**, escolha **Aplicar à seleção** no campo **Operação** e configure o novo tipo.
3. Revise a lista de guarda-corpos afetados, com o ID e o tipo atual de cada instância. A prévia também informa quantos outros elementos da seleção foram ignorados.
4. Clique em **Aplicar à seleção** e confirme. O Revit cria o tipo e o aplica aos guarda-corpos listados. Se alguma troca falhar, o comando reverte todo o lote, incluindo a criação do tipo.

### Validação

**179 de 179 testes automatizados aprovados** na suíte de integração com CPython e simulações da API do Revit. No **Revit 2026.5.10**, as janelas com as correções de busca foram validadas em um projeto temporário fechado sem salvar. O modelo ativo foi preservado.

A janela com as cotas em planta foi validada no **Revit 2026** em escadas retas, em L e em U, com ambos os giros para L e U. O projeto temporário foi fechado sem salvar e o modelo ativo foi preservado.

No **Revit 2021 e 2026**, importamos duas vezes os presets de montantes metálicos e vidro modular em projetos temporários que já continham tipos com os nomes originais e dimensões diferentes. O comando preservou as dimensões existentes e bloqueou a cópia quando encontrou um tipo prefixado com `AutoBIM_` e definição incompatível.

A validação da **Fase 2 de Escadas e Guarda-Corpos** está concluída no **Revit 2021.2, 2023.1.90 e 2025.5.10**, com 10 cenários aprovados em cada versão. Foram verificados os traçados reto, em L e em U, ambos os giros de L e U, as cotas em planta, as prévias 2D e 3D e a reversão de uma criação inválida. Os testes de guarda-corpos cobriram a aplicação seletiva dos tipos horizontal, metálico e de vidro, a importação repetida dos presets e o bloqueio de conflitos. Os projetos temporários foram fechados sem salvar e o modelo ativo foi preservado.

Em projetos temporários no **Revit 2026.5**, também foram verificados os traçados e giros, as prévias, as importações repetidas, os conflitos de tipos e a reversão após falha. A validação cobriu o cancelamento na confirmação e a troca de tipo apenas nos guarda-corpos listados.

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

# AutoBIM.extension — Guia para agentes

Extensão **pyRevit** (Revit 2021–2027) com identidade visual própria **AutoBIM**. Idioma de trabalho com o usuário: **português (PT-BR), conciso**.

## Estrutura

- `AutoBIM.tab/` — ribbon, com 6 painéis: `AutoBIM.panel`, `Modelagem.panel`, `Criação e Biblioteca.panel`, `Cotas Automáticas.panel`, `Documentação.panel`, `Auditoria e Visualização.panel`. Cada botão é uma pasta `*.pushbutton` com `script.py`, `icon.png`, `icon.dark.png`.
- `lib/Snippets/` — motores reutilizáveis (`_materiais_gen.py`, `_esquadrias_gen.py`, `_esquadrias_preview.py`, `_conversor_blocos.py`, `_biblioteca_autobim.py`, `_viewport3d_wpf.py`, `_section_dims.py`, `_doc_*.py`, `_audit_viz.py`, `_walls.py`, `_floors_by_room.py`, `_finishes_ceilings.py`, `_roof_*.py` etc.).
- `tests/integration/` — suíte automatizada (CPython, com stubs do Revit).
- `startup.py`, `extension.json`, `version.json`, `scripts/bump_version.py`, `.github/workflows/release.yml`.

## Regras obrigatórias de código

- **IronPython 2.7 e CPython 3 (testes)**: sem BOM UTF-8, **sem f-strings**, **sem type annotations**. Use `u"..."` para texto com acento/símbolo e `unicode` (os testes definem `unicode = str`).
- **Sem marcas externas**: nunca escrever `OC_`, `MAPA` (marca) ou `Oficina Criativa` em arquivos do plugin (um teste verifica isso; "Mapa de Cor" em português é permitido).
- **WPF/XAML no pyRevit**: nunca usar `FontWeight`, `FontSize`, `Foreground` ou `FontFamily` direto em `StackPanel`, `WrapPanel`, `Grid`, `Border` ou `ScrollViewer` (causa erro em runtime). Use `TextElement.*` ou aplique em `TextBlock`/`Button`. Os testes validam isso.
- Identidade visual AutoBIM: cabeçalho `#0F172A`, destaque `#0284C7`, cards `#FFFFFF` com borda `#E2E8F0`.
- **Windows PowerShell 5.1**: encadear com `;` (nunca `&&`).
- **`README.md` enxuto**: ao concluir uma entrega, atualize no `README.md` apenas a contagem total e o resumo em linha do painel correspondente. **Não adicione seções detalhadas de changelog, passo a passo de uso ou relatórios de validação no `README.md`** — registre esses detalhes apenas no `AGENTS.md` e nas notas da Release no GitHub.
- **Padrão das Releases no GitHub**: use sempre o cabeçalho `## Novidades da vX.X.X — Descrição da Novidade`, seções com emojis (ex.: `### 🧱 ...`, `### 🛠️ ...`, `### ✅ Validação`, `### 📦 Instalação`), link `**Full Changelog**` e a nota de compatibilidade Revit 2021–2027 ao final.

## Verificação

```powershell
python -m py_compile "G:\Downloads\AutoBIM.extension\lib\Snippets\_materiais_gen.py" "G:\Downloads\AutoBIM.extension\lib\Snippets\_esquadrias_gen.py" "G:\Downloads\AutoBIM.extension\lib\Snippets\_conversor_blocos.py" "G:\Downloads\AutoBIM.extension\lib\Snippets\_biblioteca_autobim.py"
python -m unittest discover -s "G:\Downloads\AutoBIM.extension\tests\integration" -p "test_*.py" -v
```

**247 de 247 testes automatizados aprovados**, incluindo as regressões da auditoria de Limpeza, Memorial, Rampas, consultas MCP, corte por vazios e Paginação de Revestimento em Paredes. A validação prática da Fase 2 de Escadas e Guarda-Corpos no Revit 2021, 2023 e 2025 está concluída. Os 10 cenários passaram em cada versão. No Revit 2026.5, a validação inclui as janelas com as correções do SearchableCombo, esquadrias (`Maxim-ar`, `Basculante`, `Giro 2F`, `Correr 2F`), tipos de circulação, escadas `Reta`/`L`/`U`, importação de presets e aplicação à seleção.

As seis correções da auditoria passaram em projetos descartáveis no Revit 2021.2 e 2026.5.10 com IronPython 2.7.12. Foram verificados a proteção contra exclusão em cascata, o Memorial local com substituição confirmada, as três rotas parametrizadas com `Request` do pyRevit, o recorte com uma família de vazio real e quatro eixos alinhados em duas paredes. No Revit 2026, a modelagem criou 5, 5 e 9 pisos e patamares nos traçados reto, L e U, com topos a 160, 160 e 320 cm. A detecção de piso distinguiu um furo e mediu a cota local em um piso inclinado. No Revit 2021, foram verificadas as prévias de rampas e a indisponibilidade da modelagem por `Floor.Create`. O modelo ativo foi preservado.

Ferramentas locais configuradas (`.venv` CPython 3.14): `ruff` (`ruff.toml`), `pyrevit-stubs-26`, `langextract` (`scripts/langextract_bim.py`, skill `langextract-bim`), servidor MCP `autobim-revit` via pyRevit Routes (`lib/Snippets/_routes_api.py`, `scripts/autobim_mcp_server.py`, `docs/routes-mcp.md`) e bridge MCP `codex` (`scripts/codex_mcp_server.py`).

## Estado dos módulos (v1.2.0)

### Criador de Materiais — `lib/Snippets/_materiais_gen.py` (concluído)
- 34 paginações, 4 bordas de peça (reta, bisotada, quebrada, natural), 10 texturas procedurais de parede/monolítico, paleta de 20 cores de microcimento.
- Hachura `.pat` exata (motor Bezout), texturas PBR seamless (cor, relevo, normal), receita JSON salva no material, UI em 2 colunas com galeria visual de padrões.
- **Pintar à mão**: supercélula 1×1 a 6×6, pincel com até 8 cores, clique/arraste, desfazer/limpar; hachura 2D na célula base e PBR na supercélula.
- Coluna direita rolável: Prévia + **Fonte da Cor** (Cor sólida/Misturar, Imagens, Pintar à mão) + Repetição da peça + Cor do rejunte. **Ajustes Finos** (Borda, Relevo, Correção PBR, Se não fechar, Hachura 2D, camada do elemento) ficam na coluna esquerda.
- Modal **"Pronto! E agora?"** após criar: Aplicar numa face (`PostableCommand.Paint`), Ver no navegador de materiais (`PostableCommand.Materials`), Criar outro.
- Corrigido o erro *"A sequência não contém elementos"* ao abrir a galeria ou trocar a paginação no IronPython 2.7. O padrão `cacos` e a função `_fundir_intervalos_periodicos` usam somas explícitas. No Revit 2021.2 e 2026.5.10, passaram os 136 casos por versão, com 34 padrões em quatro modos de prévia. Os projetos temporários foram fechados sem salvar e o modelo ativo foi preservado.

### Gerador de Esquadrias — `lib/Snippets/_esquadrias_gen.py` e `_esquadrias_preview.py` (concluído v1.1.0)
- **Opção C** — o Gerador usa os estilos compartilhados de cabeçalho claro, campos e seletores. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram a janela no tamanho mínimo, o ícone transparente, o destaque ativo, a troca entre portas e janelas, a busca na galeria, o guia e as prévias de elevação, planta e 3D. O teste da interface não gera famílias.
- **10 portas** (giro lisa/frisada/visor, pivotante, correr 1F/2F, camarão 2F/4F, balcão giro 2F, balcão correr 2F) e **21 janelas** (Correr 2F/2F Veneziana/3F/3F 2 vias laterais/4F 2 vias/4F Veneziana 2 vias/5F; Maxim-ar 1F/2F/3F/4F/Bandeira Inferior 1F; Giro 2F/Bandeira Superior 2F Veneziana/3F/4F Veneziana; Fixa 1F; Guilhotina 2F; Pivotante 1F; Oscilobatente 1F; Basculante 1F).
- Subfamílias 3D compartilhadas (`_marcar_familia_compartilhada` / `FAMILY_SHARED = 1` + `source.Value = FamilySource.Family` em `_FamLoadOpts.OnSharedFamilyFound`), respeitando o plano de corte real da planta do projeto em todas as 7 subfamílias 3D de janela.
- `OpeningCut` transparente em 3D e Elevação (`IsTransparentIn3D = True`, `IsTransparentInElevation = True`), `Recuo Interno` de instância, pingadeira na face externa, guarnição sobrepondo a moldura, parâmetros BIM (Vão Luz, Iluminação/Ventilação) e molduras **100% monolíticas sem emendas** (`_criar_extrusao_xz_com_furo` em Marco/Correr/Guilhotina/Fixa; sólido + vazio via `sdoc.CombineElements` + proteção `CutExistsBetweenElements` em `FolhaRot` e `FolhaTilt`, sem `FilledRegion`/`MaskingRegion` em subfamílias aninhadas).
- **Aberturas de instância nos 3 lotes (validados no Revit 2026.5)**:
  - **Lote 1** (*Giro, Pivotante, Oscilobatente*): `Ângulo de Abertura 3D` e `Ângulo de Abertura 2D` com arco tracejado geométrico curto (7 traços / 6 espaços).
  - **Lote 2** (*Correr, Guilhotina*): `Porcentagem de Abertura` (`Integer`, `0..100`) movendo folhas e puxadores em X ou Z.
  - **Lote 3** (*Maxim-ar, Basculante*): `Ângulo de Abertura 3D` inclinando no plano YZ, folha fechada 2D + vidro fino `ex_vidro_planta` (`2 mm`) + projeção tracejada em V em Planta e arco tracejado curto em Corte Lateral YZ (`_definir_visibilidade_apenas_corte_yz`).
- Projeções de abertura em Elevação 100% travadas via `mapa_x_win`/`mapa_z_win` (incluindo planos internos do vão luz `rp_in_e_h`/`rp_in_d_h`/`rp_in_b_h`/`rp_in_t_h`, bandeiras `rp_zf0_h`/`rp_zf1_h`, centros/dobradiças e `PMX_*` para múltiplas folhas).
- Layout 2 colunas AutoBIM com galeria visual de miniaturas, campos contextuais por modelo, amostras de acabamento, card "Vai ser criado" e prévia ao vivo (**Elevação**, **Planta 2D** e **3D Interativo** via `_viewport3d_wpf.py`) alinhada à face interna da parede com `malha_caixa_com_furo_xz_3d` (alisar fora da parede, pingadeira externa, sem linhas de emenda nos cantos).

### Conversor de Blocos 3D e Furar Bancada — `lib/Snippets/_conversor_blocos.py` (Fases 1 e 2 concluídas)
- **Opção C** — use `XAML_OPCAO_C` e `aplicar_cabecalho` de `_ui_theme.py` nas janelas migradas. Use controles retangulares com raio de 5 unidades WPF e cards principais com raio de 8. Preserve a fonte Plus Jakarta Sans, o ícone do comando, o foco azul e o campo editável do tipo de produto. O Conversor usa `ajustar_bloco=True` para enquadrar a peça conforme o tamanho da prévia. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram a janela vazia, um OBJ temporário, seletores, rolagem, ajustes, vistas 3D, Planta e Frente e retorno ao 3D em janela reduzida. Não houve criação de família ou alteração do projeto ativo.
- Leitura de `.SKP`, `.OBJ/.MTL`, `.STL`, `.3DM` e `.GLB` (seleção, drag-and-drop e lote), prévia 3D + Planta + Frente (`_viewport3d_wpf.py`), estilos (*Sombreado*, *Cores consistentes*, *Texturas*, *Arestas*), rotação nos 3 eixos (`Z`/`X`/`Y`), edição de partes/materiais, ajuste PBR (50–240) e simplificação de malha (*Alto/Médio/Leve*).
- Hospedagem em `.rft` real: Livre, Em tampo/piso, Na parede, No forro e Na face; reparo de furos na malha.
- Exportação `.OBJ` + `.MTL` com vértices soldados + clusters transitivos de normais (`angulo_suave_deg=50.0`) promovidos para `DirectShape` sem teia de polígonos em 3D, planta 2D limpa (tracejado aéreo opcional, arcos de porta 2D), vazio de corte + comando **Furar Bancada**, conectores hidráulicos e sincronização de `Color`/`AppearanceAsset` no projeto ao recarregar.

### Biblioteca AutoBIM — `lib/Snippets/_biblioteca_autobim.py` (concluído)
- Catálogo visual unificado com miniaturas, filtros por origem/categoria, favoritos, inserção rápida e edição das famílias geradas pelo Conversor de Blocos e Gerador de Esquadrias.

- **Opção C na Biblioteca** — reaproveite os estilos do cabeçalho, da busca e das ações de cartão de `XAML_OPCAO_C`. Preserve busca, filtros, favoritos, ordenação e o slider de 168 a 255. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram o foco da busca, catálogo com resultado e vazio, redimensionamento dos cartões e o guia no tamanho mínimo. O teste da interface não executa inserção ou edição de famílias.

### Overhaul Visual e Produtividade — `lib/Snippets/_ui_theme.py` e `_produtividade_v110.py` (concluído v1.1.0)
- **Tema compartilhado (`_ui_theme.py`)**: estilos, cards, pílulas, cabeçalho `#0F172A`, destaque `#0284C7` e barra de busca aplicados em todos os 3 lotes:
  - **Lote 1**: **Gesso e Molduras** (`Tabicas (Pé Solto)`, `Cortineiros`, `Sancas`, `Rodameios`), **Revestimento, Rodapés e Soleiras/Peitoris**, **Piso por Ambiente** e **Paginação de Piso** (com cortes/plantas esquemáticos ao vivo e unidades padronizadas).
  - **Lote 2**: **Estrutura de Cobertura** (corte/treliça + 3D em `_viewport3d_wpf.py`), **Pranchas Auto / Alinhar Viewports / Vistas por Ambiente** (miniatura da folha/layout).
  - **Lote 3**: **Colorir Elementos** (paletas clicáveis com amostras), **Cotas em Corte** (diagrama visual de cotas ativas) e **Sobre e Atualizações** (`_updater.py`).
- **Novas automações (`_produtividade_v110.py`)**: **Luminárias por Ambiente** (grade uniforme com prévia 2D usando famílias do projeto), **Cotar Luminárias** (eixos X/Y referenciados às paredes), **Planta de Forro Automática** (em `ForrosPorAmbiente`, ajustando `View Range` pela altura do forro), **Afastador de Bolhas de Nível** (ajuste automático de *elbow* em Cortes e Elevações) e **Modo "Corte Pronto"** (`run_corte_pronto` opera sobre o corte ou a elevação ativa. Conforme as opções selecionadas, aplica um template de vista opcional, insere cotas, indicações de nível e tags e ajusta as bolhas de nível).
- **Hotfix do Corte Pronto (v1.1.6, commit `50e1a57`)** — em `run_corte_pronto`, colete instâncias de tags de ambiente da vista ativa pela categoria `OST_RoomTags`. O filtro de classe do Revit rejeita `RoomTag`. Ao alterar o fluxo, preserve a verificação de `TaggedLocalRoomId` e rode a regressão em `tests/integration/test_produtividade_v110.py`. No Revit 2021.2 e 2026.5.10, o teste em corte reproduziu a falha anterior, manteve a tag existente, criou a que faltava e criou zero tags na segunda execução. Os projetos temporários foram fechados sem salvar e o modelo ativo foi preservado.
- **Corte Pronto (v1.1.7, commit `f7a3b48`)** — use buscas independentes com `SearchableCombo` para os tipos de tag de ambiente, porta e janela, além dos seletores de cota linear e de nível. Posicione a nova tag de ambiente no centro do trecho visível, acima da cota de nível do piso. Use o eixo horizontal da tag existente quando a projeção permanecer no ambiente. Posicione as novas tags de porta e janela acima das esquadrias e preserve a cotagem de pisos visíveis sem ambiente associado. Ao alterar o fluxo, rode `tests/integration/test_produtividade_v110.py` e valide tipos, posição e repetição em um corte temporário. No Revit 2021.2 e 2026.5.10, os cortes de teste confirmaram os tipos escolhidos, o alinhamento com tags novas e existentes e a cota do piso sem ambiente. A repetição criou zero tags e cotas de nível. Os projetos foram fechados sem salvar e o modelo ativo foi preservado.

### Guias “Como usar” em WPF

- Nas próximas janelas com ajuda, reutilize `GuiaPassos` de `lib/Snippets/_ui_guia.py`. Use uma raiz `Grid` com os estilos `PrimaryCta` e `SecondaryCta`. Cada passo define o nome do primeiro e do último controle visível na mesma área de rolagem, o título e a explicação. Use `None` para o último quando o alvo for único. Encaminhe as teclas ao guia antes do tratamento de Esc do pyRevit.
- O Conversor usa oito passos na tela principal e cinco nos ajustes. Ao migrar outra janela, teste a navegação, o fechamento sem executar o comando, a restauração da rolagem e o tamanho mínimo. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram esses fluxos no Conversor vazio e com OBJ temporário, incluindo o redimensionamento e uma lista longa de partes.

- O Criador de Materiais, o Gerador de Esquadrias e a Biblioteca AutoBIM usam `conectar_guia`. Em Materiais e Esquadrias, escolha passos próprios quando a galeria estiver aberta. Em Materiais, faça o passo de dimensões acompanhar a opção monolítica. Na Biblioteca, destaque o primeiro cartão ou o aviso de lista vazia. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram a navegação, Esc e o posicionamento dos realces no tamanho mínimo de cada janela. O teste de UI não cria materiais ou famílias.
- No Criador de Materiais, use os estilos `XAML_OPCAO_C`, o ícone do comando no cabeçalho e a prévia dimensionada pela coluna. Preserve os quatro modos de prévia, a galeria de padrões, os seletores de receitas e as ações do rodapé.

### Cabeçalho claro nas janelas da Opção C

- Use `CabecalhoClaro`, `TituloCabecalhoClaro` e `DescricaoCabecalhoClaro` de `XAML_OPCAO_C`. Exiba o PNG transparente diretamente sobre o fundo `#F8FAFC`. Confira o contraste de cada ícone antes de adotar o estilo.
- O Conversor de Blocos e o Criador de Materiais foram validados no Revit 2021.2 e 2026.5.10 no tamanho mínimo, com ícone, contraste e abertura e fechamento do guia em sessões isoladas.

### Busca em seletores WPF
- Use `SearchableCombo` em `_ui_search.py` e leia o índice na lista original com `selected_index()`. Em Escadas e Guarda-Corpos, exija tipo de origem apenas nas operações que dependem dele. Em Modo Fantasma, bloqueie a aplicação quando a busca deixar o comando sem alvo. Em Cotagem e Corte Pronto, valide os seletores usados pela operação e mantenha a mesma ordem de estilos na janela e na execução.
- No Criador de Materiais, limpe a busca de receitas ao iniciar outro material e a busca de hachuras ao selecionar uma hachura recém-importada. Em Calhas, Tabeiras e Rufos, mantenha buscas separadas para o material da tabeira e o material metálico. Preserve as preferências de materiais que não forem usados.
- Ao alterar esses fluxos, rode `tests/integration/test_ui_search_expansion.py` e valide no Revit a confirmação com filtro vazio, a recuperação da seleção e o índice retornado com a lista filtrada.

### Clonar Acabamentos e Presets Locais — concluídos no commit `a85dd93`

- Em **Modelagem → Clonar Acabamentos**, reaplique piso, forro, revestimento e rodapé a partir de um ambiente ou preset, com prévia por destino e categoria. Preserve os acabamentos existentes por padrão e reverta a aplicação no ambiente se uma substituição falhar.
- Mantenha o contrato compartilhado em `_receita_ambiente.py`. Os presets salvam receitas JSON em `%LOCALAPPDATA%\AutoBIM\Presets\Acabamentos`, com referências por nome e confirmação antes de sobrescrever. Ao carregar, restaure as categorias e o modo de portas e recalcule a prévia com os tipos do projeto de destino. A prévia bloqueia a criação de pisos e forros no Revit 2021.
- Ao alterar o fluxo, rode `test_clonar_acabamentos.py` e `test_presets_acabamentos.py`. No Revit 2026.5.10, dois projetos descartáveis validaram salvar e carregar pelo comando, restaurar o modo de portas, criar o piso em projeto com um único ambiente, preservar o piso na segunda execução e substituí-lo por escolha explícita. Os projetos foram fechados sem salvar e o modelo ativo foi preservado.

### Portabilidade de texturas — concluída

- Em **Criação e Biblioteca → Texturas**, **Exportar Texturas** empacota as imagens referenciadas nos materiais, incluindo os do Conversor de Blocos e do Criador de Materiais. **Religar Texturas** mostra os materiais afetados, os caminhos e as cópias indisponíveis antes de solicitar confirmação.
- Em `_texturas_portateis.py`, preserve a associação pelo caminho original no manifesto `texturas.json` e confira o conteúdo das imagens. Mantenha a exportação e a prévia fora da transação do Revit. Atualize os vínculos em uma transação após confirmação.
- Ao alterar o fluxo, rode `tests/integration/test_texturas_portateis.py`. No Revit 2021.2 e 2026.5.10, projetos descartáveis validaram os dois geradores, a relocação do pacote com a origem indisponível, o cancelamento e a persistência dos vínculos após salvar e reabrir. O modelo ativo foi preservado.

### Paginação de Revestimento em Paredes (Fases 1–3) — concluída

- Em **Modelagem → Paginação → Paginação de Parede** (`lib/Snippets/_paginacao_parede.py`), alinha hachuras de modelo (`Model Pattern`) em 1 ou mais paredes planas verticais em sequência, rejeitando `Drafting Pattern` e detectando automaticamente o piso acabado adjacente e aberturas/nichos hospedados.
- Suporta continuidade nas esquinas (dobra contínua ou reinício, com mesma cota vertical `Z` em um único `TransactionGroup`), prévia 2D ao vivo com nichos/aberturas e otimizador anti-filetes (`< 20%`).
- Propague a fase com a distância orientada até a esquina. Use a interseção vertical com a face superior do piso para obter a cota local e respeitar vazios. Use o mesmo plano para aplicar e renderizar cada parede selecionada. O otimizador considera as bordas e aberturas de todas as paredes da cadeia.
- Para famílias de vazio, associe cada recorte aos IDs retornados por `Wall.GetGeneratingElementIds` nas arestas da face selecionada. A projeção da caixa da família serve para dimensionar a prévia após confirmar essa associação.
- Ao alterar o fluxo, rode `tests/integration/test_paginacao_parede.py`. No Revit 2026.5.10 (`Teste AutoBIM.rvt`, revertido ao final), a cadeia de 2 paredes adjacentes alinhou `2/2` eixos em cada parede (`esquina_continua`) e validou o parsing WPF e o otimizador no IronPython 2.7.12.

### Cortar Revestimento e Gesso — concluído

- Em **Modelagem → Revestimento e Rodapé → Cortar Revestimento e Gesso** (`lib/Snippets/_cortar_revestimento.py`), detecta paredes finas (`<= espessura máx.` ou `Room Bounding = False`) paralelas e sobrepostas às hospedeiras, exibe prévia por par e executa `JoinGeometry`, correção de ordem invertida e `InstanceVoidCutUtils` para nichos/vazios.
- Combine `FindInserts` e `GetCuttingVoidInstances` para encontrar vazios da hospedeira. Valide `CanBeCutWithVoid`, `IsVoidInstanceCuttingElement` e `InstanceVoidCutExists` antes de oferecer o corte. Confira os estados das transações antes de contar operações aplicadas.
- Filtre aberturas pela extensão longitudinal e vertical de cada trecho revestido. No Revit 2021.2 e 2026.5.10, o trecho atingido recebeu o corte. O trecho distante ficou fora da prévia padrão e pôde ser unido no modo completo com zero cortes e zero erros. Os projetos temporários foram fechados sem salvar.
- Para vazios registrados em `GetCuttingVoidInstances`, projete os vértices das faces que cada vazio gerou na hospedeira, identificadas por `GetGeneratingElementIds`. Reutilize a geometria por hospedeira durante a inspeção. Nos demais inserts, use a caixa do elemento.
- Ao alterar o fluxo, rode `tests/integration/test_cortar_revestimento.py`. No Revit 2026.5.10 (`Teste AutoBIM.rvt`, revertido ao final), a 1ª passada uniu `3/3` pares com aberturas (2 portas e 1 janela), a 2ª passada retornou `0` ações pendentes (`3/3 ja_ok`) e o modo completo fechou `4/4 ja_ok` incluindo o par sem aberturas.

### Gerador de Rampas (NBR 9050:2020) — concluído

- Em **Criação e Biblioteca → Circulação e Proteções → Gerador de Rampas** (`lib/Snippets/_rampas.py`, `_rampas_preview.py`, `_rampas_ui.py`), verifica as dimensões definidas pelas Tabelas 4 e 5 da NBR 9050:2020. Use pelo menos dois lances em L/U, reserve os patamares de início e fim e mantenha cada lance em U em faixa própria. A sugestão usa a Tabela 4. A exceção em reforma exige declarar que as soluções ordinárias foram esgotadas. A interface indica o alcance dimensional da verificação e avisa sobre corrimãos e guias. A modelagem por pisos requer Revit 2022 ou posterior e confirma o estado da transação.
- Ao alterar o fluxo, rode `tests/integration/test_rampas.py` e `tests/integration/test_biblioteca_autobim.py`. No Revit 2026.5.10 (`Teste AutoBIM.rvt`, revertido ao final), os 3 traçados (`reta`, `L_esq`, `U_dir`, 160 cm @ 8,33%) criaram `3/3` peças com cota máxima exata de `160,0 cm` (`conforme: true`), além da validação WPF e renderização PNG de planta e corte no IronPython 2.7.12.

### Extrator de Memorial Descritivo — concluído

- Em **Documentação → Quadros e Tabelas → Extrator de Memorial** (`lib/Snippets/_memorial_extrator.py`), extrai acabamentos por ambiente com rastreabilidade (`meta["fonte_trecho"]`) e salva **Presets Locais** para **Clonar Acabamentos**. Exija confirmação para cada preset homônimo e preserve a extração local de negações e de alturas em cm.
- O instalador inclui `scripts/langextract_bim.py`. Para a extração por LangExtract, configure `AUTOBIM_LANGEXTRACT_PYTHON` com o caminho do executável CPython com `langextract` instalado e `GEMINI_API_KEY` ou `LANGEXTRACT_API_KEY`. No checkout, o padrão é `.venv\Scripts\python.exe`. Sem essa configuração, a extração local permanece disponível.
- Ao alterar o fluxo, rode `tests/integration/test_memorial_extrator.py`. No Revit 2026.5.10 (IronPython 2.7.12), a janela WPF gerou `2` cards revisáveis e validou salvar/recarregar presets em pasta temporária.

### Diagnóstico e Limpeza Rápida do Modelo — concluído

- Em **Auditoria e Visualização → Diagnóstico e Limpeza** (`lib/Snippets/_diagnostico_modelo.py`), inspeciona em modo somente leitura CADs importados/vinculados, ambientes sem área, vistas fora de prancha e grupos vazios, calcula índice de saúde (`0–100`) e permite selecionar ou limpar em lote com confirmação e `SubTransaction` isolada.
- Mostre todo o lote na prévia e exija confirmação antes de iniciar a transação. A inspeção lista os dependentes transitivos de cada achado (`GetDependentElements(None)` em `_dependentes_elemento`): excluir uma vista apaga os dependentes dela junto, então `planejar_limpeza` devolve `ids` (alvos primários) e `ids_aprovados` (primários + dependentes explícitos, com `pai_id`/`papel`), e bloqueia item cuja exclusão atingiria a vista ativa. Reverta o item se `Document.Delete` devolver IDs fora de `ids_aprovados`. Conte apenas exclusões confirmadas pelo Revit (`ids_removidos`).
- Ao alterar o fluxo, rode `tests/integration/test_diagnostico_modelo.py`. No Revit 2026.5.10 (`Teste AutoBIM.rvt`, somente leitura), detectou `122` achados (`3` CADs importados, `1` grupo vazio e `118` vistas fora de prancha) e validou o parsing WPF no IronPython 2.7.12.

### Ações MCP (`autobim-revit`) — 17 ferramentas

- `lib/Snippets/_routes_api.py` e `scripts/autobim_mcp_server.py` expõem **17 rotas/tools** incluindo as 4 consultas somente leitura da v1.2.0: `GET /diagnostico` (`autobim_diagnostico_modelo`), `GET /acabamentos/ambientes` (`autobim_acabamentos_ambientes`), `GET /rampas/calcular` (`autobim_calcular_rampa`) e `GET /revestimentos/cortes-previa` (`autobim_previa_cortes_revestimento`).
- **AutoBIM + IA, primeira entrega** — `lib/Snippets/_acoes_mcp.py` implementa o padrão prévia → confirmação → execução → relatório: `POST /acoes/previa` (`autobim_acao_previa`) planeja sem tocar no modelo e devolve itens afetados (antes → depois) com token de uso único e TTL de 5 min, registrado só em memória; `POST /acoes/executar` (`autobim_acao_executar`) revalida token, documento e hash do estado por replanejamento fresco e recusa se o modelo mudou. Ações: `limpeza_diagnostico`, `cortes_revestimento`, `vinculo_sinapi`, `resetar_graficos` e `criar_material`. As rotas antigas `/materiais/criar` e `/auditoria/resetar-graficos` recusam escrita direta (`previa_obrigatoria`); as tools homônimas geram a prévia. `biblioteca_carregar` e `afastar_bolhas` migraram na fase 2a (abaixo); `biblioteca_escanear` é consulta somente leitura. A correção guiada do memorial entrou na fase 2b (abaixo). Ao alterar o fluxo, rode `tests/integration/test_acoes_mcp.py` e `test_routes_mcp.py`.
- **AutoBIM + IA, segunda entrega fase 2a** — `biblioteca_escanear` reclassificada como consulta somente leitura (não grava o catálogo nem altera o modelo; sem prévia). Novas ações seguras: `biblioteca_carregar` (prévia com caminho, metadados inferidos/do catálogo, família homônima com tipos e declaração explícita de sobrescrita de valores como o Inserir da Biblioteca; tipos que entram desconhecidos até carregar; hash com SHA-256 do arquivo + homônima; execução com `_FamLoadOptsBib` sobrescrevendo, ativando símbolos e marcando uso somente se o `.rfa` já pertencer ao catálogo — `familia_por_nome`/`carregar_familia_no_documento` em `_biblioteca_autobim.py`), `afastar_bolhas` (coleta somente leitura extraída para `planejar_afastador_bolhas`/`aplicar_plano_bolhas` em `_produtividade_v110.py`, validação de `ViewSection`, prévia por nível/extremidade com deslocamento em mm de papel e leader criado/ajustado/realinhado, erros por extremidade no relatório; hash com vista, escala, parâmetros, níveis, extremidades visíveis e coordenadas dos leaders) e `clonar_acabamentos` (fonte `origem_room_id` ou `preset_nome` ou `receita` inline, destinos, categorias, política preservar/substituir e modo de portas; prévia destino × categoria com ação/motivo e tipo existente → tipo da receita, avisos de revestimento parcial, deleção na substituição sem anti-cascata e bloqueio de piso/forro no Revit 2021; hash com receita normalizada, parâmetros, existentes por destino e tipos disponíveis). Rotas antigas `/biblioteca/carregar` e `/produtividade/afastar-bolhas` recusam escrita direta (`previa_obrigatoria`); tools homônimas geram a prévia. Ferramentas seguem 17; catálogo `acoes_seguras` com 8 ações.
- **AutoBIM + IA, segunda entrega fase 2b** — ação `correcao_memorial` (correção guiada da conferência de memorial) no padrão prévia/confirmação: motor `_correcao_memorial.py` desacoplado da UI em `planejar_correcao`/`executar_correcao` (a janela do Check só coleta tipo/medida e confirma sobre o mesmo motor, comportamento inalterado). Parâmetros: `room_id`, `categoria`, `tipo_nome`, `medida` opcional na criação, `previsto` (especificação da categoria; divergência derivada por `_conferencia_memorial.comparar`) e/ou `divergente` explícito. Prévia com ambiente, divergência, ação criar/trocar tipo/bloqueado+motivo e antes → depois; bloqueios preservados (Paint/WallSweep, compartilhado/múltiplo, fixado/agrupado, tipo indisponível/incompatível, preservar ID ao trocar tipo revertendo se recriar, criar piso/forro bloqueado no Revit 2021). Sem vista ativa confiável via MCP, vale a fase do próprio ambiente (`ROOM_PHASE` + estado do elemento nela); a UI continua exigindo vista na mesma fase. Hash com room/categoria/tipo/medida/previsto normalizado/existentes (IDs, tipo, compartilhado, fixado, agrupado) e tipos disponíveis. Catálogo `acoes_seguras` com 9 ações; ferramentas seguem 17. Com a fase 2b validada (abaixo), a segunda entrega está completa (2a+2b, sem 2c) e o item 4 do roadmap (AutoBIM + IA) está concluído.
- **Validação da fase 2a** — no Revit 2021 (build 21.1.100.12) e 2026 (build 26.5.10.38), projetos descartáveis fechados sem salvar aprovaram (`ok=true` nos dois): recusas de escrita direta nas rotas antigas de carregar/bolhas (`previa_obrigatoria`), executar sem prévia, token reusado, escanear como consulta, carregar família, sobrescrita com cópia modificada do `.rfa` (`on_family_found`/`recarregada`/`sobrescreveu_valores`), recarga sem alteração (`sem_alteracao`), hash divergente (`estado_divergente`), bolhas afastar/reset com 5 aplicados na elevação North e Clonar com 8 aplicados no 2021 (piso bloqueado) e 9 no 2026 (piso criado). Correções reais encontradas na validação: `LoadFamily` com `.rfa` inalterado não chama as opções e retorna `False` (sucesso `sem_alteracao`, não recusa); geometria do leader das bolhas (End sobre a curva do datum, validada com `IsLeaderValid`); `ElementId(int)` não aceito no Revit 2026 (buscar o elemento direto, sem reconstruir o ID); leitura robusta de nome de tipos/família (`Element.Name.__get__` com fallback por parâmetro). 301 testes automatizados aprovados.
- **Validação da fase 2b** — no Revit 2021 (build 21.1.100.12, remoto, de primeira) e 2026 (build 26.5.10.38, após ajustes só no hook de teste para `Floor.Create`/`CurveLoop`), projetos descartáveis fechados sem salvar aprovaram (`ok=true` nos dois): criar revestimento (4 aplicados), criar rodapé (4 aplicados), trocar tipo do piso divergente preservando o ID do elemento, bloqueios declarados (revestimento existente, tipo inexistente, sem divergência; criar piso bloqueado no 2021 e criado com 1 aplicado no 2026), hash divergente (`estado_divergente`), token reusado e executar sem prévia recusados. 309 testes automatizados aprovados.
- **Menores, lote 1 (LoadFamily e `view_id` nas bolhas)** — helper compartilhado `carregar_e_resolver_familia`/`familia_apos_load` em `_biblioteca_autobim.py` aplicado em `_conversor_blocos.py`, `_esquadrias_gen.py` e `_finishes_ceilings.py`: o retorno booleano do `LoadFamily` não decide sucesso (`False` com família já presente e `.rfa` inalterado resolve a família no documento, mesmo critério da Biblioteca; grep sem `if doc.LoadFamily` tratando `False` como falha sem conferir presença). Ação `afastar_bolhas` aceita `view_id` opcional (corte/elevação alvo sem depender da vista ativa; sem ele, vista ativa como antes; ID inexistente ou vista que não é corte/elevação recusa com erro legível; prévia/hash/relatório usam a vista indicada, execução usa a vista da prévia). Validação no Revit 2021 e 2026, projetos descartáveis fechados sem salvar, `ok=true` nos dois: bolhas com `view_id` explícito (prévia/executar/reset), `view_id` inválido recusado, sem `view_id` inalterado e `LoadFamily` com família já presente resolvida. 313 testes automatizados aprovados. Tópicos baixados das pendências menores.
- **Validação da primeira entrega** — no Revit 2021.1.10 e 2026.5.10, projetos descartáveis fechados sem salvar (modelo ativo preservado) aprovaram os cenários completos: recusas de escrita direta nas rotas antigas (`previa_obrigatoria`), executar sem prévia, hash divergente após alterar o modelo e token reusado; vínculo SINAPI 777→104658; cortes de revestimento com 1 par unido; resetar gráficos e criar material pela prévia; e limpeza do diagnóstico removendo 11 vistas fora de prancha + 150 dependentes listados na prévia = 161 IDs, exatamente o conjunto aprovado. A prévia da limpeza inclui os dependentes de cada item (`ids_aprovados` em `_diagnostico_modelo.py`, também na UI) e a execução continua revertendo qualquer ID fora do conjunto aprovado. 282 testes automatizados aprovados.
- Leia os parâmetros HTTP no `request.query_params` do pyRevit e cubra os limites de ambientes, as dimensões e traçado da rampa e as tolerâncias de corte pelo handler da rota.
- Ao alterar rotas, rode `tests/integration/test_routes_mcp.py`. As 4 funções foram validadas no Revit 2026.5.10 (`Teste AutoBIM.rvt`, somente leitura no IronPython 2.7.12).

### Outros
Cotas automáticas, documentação (folhas, quadro de áreas, prefeitura), auditoria/visualização (colorir, conflitos, modo fantasma, section box 3D), paredes, pisos por ambiente, forros e telhados. Painéis e pulldowns padronizados sem `&` (usando `e`). O repositório reúne **73 ferramentas** em 6 painéis (painel `Modelagem` consolidado em 7 itens).

## Roadmap acordado (v1.1.5 / v1.2.0)

1. **Fechamento da v1.1.5 — melhorias atuais e validação**:
   - **Gerador de Escadas e Guarda-Corpos / Corrimões (painel *Criação e Biblioteca*)**:
   - **Fase 1 (concluída — commit `fe359fc`, 100% API + `.rfa`)**: `lib/Snippets/_escadas*.py` com `GeradorEscadas` e `GeradorGuardaCorpos` (`StairsType` / `StairsRunType` / `StairsLandingType`, calculadora de Blondel / NBR 9077:2025, `TopRailType`, `HandRailType`, `NonContinuousRailStructure`, NBR 9050:2020, perfis `.rfa` e prévia 2D/3D em `_viewport3d_wpf.py`).
   - **Fase 2 concluída e revisada** nos commits `cbcf896` e `620462e`. Ao alterar esses fluxos, mantenha a cobertura de `tests/integration/test_escadas_fase2.py` e execute a suíte completa antes da validação no Revit.
     - **Escadas** — `_escadas_modelar.py` usa `StairsEditScope` entre níveis para reta, L e U. Normalize a conversão de pés para cm antes de calcular Blondel. Considere o espelho máximo e o piso mínimo do tipo ao sugerir a quantidade de espelhos. Mostre esses limites separadamente das dimensões calculadas. Para 288 cm de desnível e limites de 18/32 cm, espere 18 espelhos de 16 cm e piso de 32 cm.
     - **Importação** — `_escadas_presets.py` copia `AutoBIM_Vertical_01` ou `AutoBIM_Vidro_01` de `lib/Snippets/GuardaCorpos2021.rvt` via `ElementTransformUtils.CopyElements`. Verifique os nomes auxiliar e final antes da cópia. Aborte conflitos de definição e preserve os tipos existentes. Confira os retornos de `Start`, `Commit` e `Assimilate`, reverta o grupo ativo em caso de falha e feche o auxiliar sem salvar.
     - **Dependências dos presets** — mantenha o auxiliar no formato Revit 2021. O prefixo `AutoBIM_` identifica os 8 subtipos (6 símbolos de família e 2 tipos de trilho superior), as 6 famílias de origem e os materiais `AutoBIM_Glass` e `AutoBIM_Metal - Stainless Steel,Polished`. No destino, o Revit pode reutilizar famílias existentes. Ao testar, confira os IDs e as dimensões dos subtipos. Repita a importação com homônimos antigos de dimensões diferentes e confirme que os valores do projeto foram preservados. Para homônimos prefixados incompatíveis, exija `DuplicateTypeAction.Abort`.
     - **Prévias** — ao mudar o RVT, confira os passos em `_escadas_presets.py`, a geometria 2D/3D em `_escadas_preview.py` e a legenda em `_escadas_ui.py`. A amostra metálica tem 6 módulos de 27,5 cm. A de vidro tem 2 módulos de 80 cm com montantes, painéis de 5 mm e afastamentos inferior e superior de 10 cm.
     - **Cotas em planta** — em **Tipos de Escada → Modelar entre níveis**, a prévia em `_escadas_preview.py` deriva as duas dimensões totais em cm da geometria desenhada. O resumo detalha o patamar em L e U e o vão livre entre lances em U. Ao alterar a geometria ou as cotas, preserve a cobertura de `tests/integration/test_escadas_fase2.py` para os três traçados, ambos os giros e mudanças no piso e na largura.
     - **Validação prática concluída** — no Revit 2021.2, 2023.1.90 e 2025.5.10, os projetos temporários cobriram os cinco traçados (reta, L e U com ambos os giros), cotas em planta, prévias 2D/3D, reversão de criação inválida, aplicação seletiva dos tipos horizontal, metálico e de vidro, importação repetida dos presets e bloqueio de conflitos. Os projetos temporários foram fechados sem salvar e o modelo ativo foi preservado. O Revit 2026.5 também passou na validação dos traçados, cotas em planta, prévias, importações repetidas, conflitos e reversão após a cópia.
   - **Aplicar à seleção** — selecione os guarda-corpos no Revit antes de abrir **Guarda-Corpos e Corrimãos**. Escolha a operação, revise os IDs e tipos atuais na prévia e confirme. Em `_escadas_ui.py`, mantenha a prévia 2D/3D disponível mesmo com o botão desativado por falta de alvos. Em `_escadas_selecao.py`, aplique somente aos guarda-corpos listados e agrupe a criação do tipo e a troca das instâncias para reverter todo o lote em caso de falha. Ao alterar esse fluxo, rode `tests/integration/test_escadas_selecao.py` na suíte completa e valide confirmação, cancelamento e reversão em um projeto temporário.
   - **Pacote v1.1.5 validado** — o SHA-256 do instalador baixado confere com o publicado no GitHub. Os 279 arquivos verificados após a extração correspondem à tag `v1.1.5`. Em uma sessão separada no Revit 2026.5.10, o pyRevit reconheceu 6 painéis e 62 comandos. Foram verificadas as janelas de Escadas e Guarda-Corpos e a miniatura de Cacos. O projeto temporário foi fechado sem salvar.
2. **Próximo ciclo (v1.2.1 / v1.3.0)**:
   - **Tipografia e redesign de janelas (Opção C)** — tema compartilhado e Conversor de Blocos concluídos. O Criador de Materiais também usa a Opção C. A Biblioteca AutoBIM usa o cabeçalho claro e os controles da Opção C, com guia e ajuste de tamanho das miniaturas.
   - **Linha de cota temporária ao vivo (concluída)** — Em `CotaPorLinha` e `CotarCorteLinha`, use `segundo_ponto` de `_cota_ao_vivo.py` para exibir a varredura em planta ou a medida no eixo dominante em corte. Mantenha `ShowActivated=False`, `IsHitTestVisible=False` e o retorno `HTTRANSPARENT` para preservar a seleção. Ao alterar o fluxo, rode `test_cota_ao_vivo.py`. No Revit 2021.2 e 2026.5.10, projetos temporários validaram a projeção, o zoom e a atualização durante o segundo `PickPoint` com posições simuladas, clique automatizado e Esc. A janela e o temporizador foram descartados nos dois casos.
   - **Expansão MCP (`autobim-revit`) — concluída (item 4, AutoBIM + IA)**: ações de escrita seguras com prévia e confirmação (`_acoes_mcp.py`, 9 ações; escanear é consulta); segunda entrega completa nas fases 2a (biblioteca, bolhas, clonar) e 2b (correção guiada do memorial via MCP), validada no Revit 2021/2026.
   - **Perfil do Escritório (concluído)** — exporta presets de acabamento e preferências locais em JSON versionado. O importador valida os destinos, mostra a prévia e preserva os conflitos por padrão. A substituição exige escolha explícita e confirmação. Use `test_perfil_escritorio.py` ao alterar o fluxo. No Revit 2021 e 2026, sessões isoladas validaram o guia, a exportação e as duas formas de importação em pastas temporárias. 252 testes aprovados.
   - **Catálogo Online da Biblioteca AutoBIM**: ciclo próprio de sincronização e permissões.

## Agent skills

As skills de engenharia e produtividade do Matt Pocock e as skills de UI/animação do Emil Kowalski estão instaladas em `.agents/skills/` (50 skills; a skill `prototype` do Emil foi renomeada para `emil-prototype` para não colidir com `prototype` do Matt).

### Issue tracker

GitHub Issues no repositório `alexcleyssonarq-boop/AutoBIM.extension` via `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

5 rótulos canônicos padrão (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Layout `single-context` (`GLOSSARY.md` + `docs/adr/` na raiz do repositório). See `docs/agents/domain.md`.

### Fluxo automático por etapa (Matt Pocock)

Acionar automaticamente a skill correspondente à etapa atual do trabalho (em caso de dúvida, consultar `ask-matt`):

1. **Descoberta e alinhamento**: `grill-with-docs` (código/arquitetura com glossário e ADRs) ou `grill-me` (planos gerais), apoiadas por `grilling` e `domain-modeling`. Para pesquisas profundas em fontes primárias, usar `research`; para explorar alternativas de design, usar `prototype`.
2. **Especificação**: `to-spec` para consolidar o alinhamento em uma spec publicada no GitHub Issues (aplicando `codebase-design` para módulos profundos). Para iniciativas grandes multi-sessão, usar `wayfinder`.
3. **Quebra em tarefas**: `to-tickets` para decompor a spec em tickets tracer-bullet com dependências (`blocked-by`) no GitHub Issues; usar `triage` para classificar issues existentes.
4. **Implementação e validação**: `implement` (feature/tickets na branch atual) ou `implement-spec` (spec inteira em paralelo), conduzindo `tdd` (red-green-refactor) nos pontos de teste, `diagnosing-bugs` para depuração disciplinada, `code-review` antes de commitar e `pr` para descrição de PRs.
5. **Manutenção e continuidade**: `improve-codebase-architecture` (auditoria periódica de módulos), `retro` (melhorias do ambiente do agente) e `handoff` (passagem de contexto entre sessões).

### Design, UI e Animações (Emil Kowalski)

Sempre que projetar, revisar ou polir interfaces (WPF/XAML, previews HTML/web, componentes interativos ou animações), carregar proativamente as skills do Emil Kowalski em `.agents/skills/` (consultar `ask-emil` se houver dúvida):

- **Design e engenharia de interface**: `emil-design-eng` (base obrigatória), `ui-research` (pesquisa de referências antes de construir), `emil-prototype` (gerar variações de UI comparáveis), `apple-design`, `pick-ui-library`, `mobile-native`.
- **Animações e movimento**: `animate`, `choreograph`, `gestures`, `animation-performance`, `animation-vocabulary`, `find-animation-opportunities`, `remove-animations`.
- **Revisão, polimento e robustez**: `review-animations`, `improve-animations`, `break-ui` (dados extremos), `fix-layout-shift`, `interrupt-ui`, `learn-taste` (registrar preferências em `DESIGN.md`).

- Gerador de Esquadrias: preserve o cabeçalho claro, o ícone transparente e os estilos compartilhados na galeria e nos campos. As prévias 3D de Esquadrias e do Conversor usam contornos pretos finos e suavização por renderização ampliada ao parar a câmera. Durante a interação, mantenha o Viewport3D ativo. No Revit 2021.2 e 2026.5.10, sessões isoladas validaram as duas janelas sem alterar o modelo ativo. 248 testes aprovados.

### Padronização das janelas WPF

- As janelas próprias do AutoBIM usam `padronizar_janela` em `_ui_theme.py` para aplicar cabeçalho claro, ícone e botão Como usar. Configure passos específicos nos comandos longos com realces de controles. Preserve o guia durante Esc e a posição de rolagem.
- As prévias 3D compartilhadas usam contornos pretos suavizados ao parar a câmera. Validação em sessões isoladas do Revit 2021 e 2026, com modelo ativo preservado. O Revit 2021 bloqueou a importação de `_finishes_ceilings.py` pela ausência de `SketchEditScope`. 249 testes automatizados aprovados.

### Fundo das janelas e contraste

- O tema compartilhado usa fundo azul acinzentado `#EAF0F6`, cabeçalho `#F1F5F9` e cartões brancos. Em Sobre e Atualizações, versão e data aparecem em linha própria com texto `#1E3A56`. Validado no Revit 2026 em Sobre e Atualizações e Gerador de Esquadrias, com modelo ativo preservado. 252 testes aprovados.

### Largura e redimensionamento das janelas

- O Quadro de Acabamentos e outras janelas compactas receberam largura inicial maior. As janelas de comando antes bloqueadas agora aceitam redimensionamento. No Revit 2026, os quatro seletores do Quadro mostraram o texto completo e cresceram com a janela. 252 testes aprovados.

### AutoBIM Check

- Acesse pelo Diagnóstico e Limpeza. As listas de parâmetros de instância de portas, janelas e ambientes são gravadas no projeto por ação explícita. Use `@marca` para o parâmetro nativo Marca. A auditoria é somente leitura e a seleção de achados usa IDs do documento atual.
- A falta de tags é avaliada por vista, considerando elementos locais coletados pelo Revit. O conjunto de vistas escolhidas pode ser combinado com as vistas em pranchas. Use as vistas coletadas como candidatas à revisão de tags.
- Validação do primeiro recorte: 255 testes aprovados. No Revit 2021 e 2026, projetos descartáveis validaram a janela WPF, a persistência dos critérios e a detecção da falta de tag antes e depois de identificar um ambiente. Projetos fechados sem salvar.
- O teste do instalador no notebook foi concluído pelo usuário e saiu da lista de pendências.
- Em AutoBIM Check → Conferir memorial descritivo, compare tipos e materiais identificados na inspeção com a receita extraída. Vincule nomes duplicados ou sem correspondência manualmente. Mostre o trecho fonte. A comparação não aplica alterações e não verifica medidas.
- Conferência de memorial validada em projetos descartáveis no Revit 2021 e 2026. O teste verificou a abertura das janelas, a detecção de piso ausente e a correspondência pelo tipo de piso depois da modelagem. 258 testes automatizados aprovados.
- A correção guiada oferece criação do acabamento ausente e troca de tipo compatível em pisos e forros individuais. Mostre o ambiente, o tipo, a operação e a medida aplicável antes da confirmação. Preserve o ID ao trocar tipo e reverta qualquer troca que recrie o elemento. Bloqueie alvos compartilhados, fixados ou agrupados.
- Validação final: 260 testes automatizados aprovados. A troca de tipo de um piso em projeto descartável preservou seu ID no Revit 2021 e 2026. A criação usa o planejador e as transações de Clonar Acabamentos e exige uma versão do Revit compatível com a categoria escolhida.

### Modo Projeto Executivo

- Em Documentação → Projeto Executivo, selecione as etapas e abra os comandos existentes individualmente. Marque cada etapa como revisada ou pule-a. A revisão final exige confirmação explícita para abrir o exportador de pranchas.
- Validação no Revit 2021 e 2026 com projetos descartáveis e respostas automatizadas nos diálogos. As seis etapas geraram cotas de nível, tags em planta e corte, quadro, duas plantas por ambiente e uma prancha duplicada. A revisão bloqueou o exportador até a confirmação. DWG validado nas duas versões e PDF no Revit 2026, respeitando o nome configurado. 260 testes aprovados.

### Quantitativos e Orçamento

- Em Documentação → Quadros e Tabelas, meça a área de pisos, forros e revestimentos e a extensão de rodapés detectados pela inspeção de acabamentos. Preserve IDs de origem e a fase. Peças compartilhadas ficam sem atribuição por ambiente e são contadas uma vez por pavimento de origem. A inspeção usa os acabamentos predominantes detectados e não é um levantamento integral do modelo.
- Aplique perdas percentuais e importe preços de um CSV com categoria, tipo, unidade, código, descrição, preço unitário e fonte. Identificadores e fonte mantêm o vínculo com a composição SINAPI ou tabela própria. Gere o relatório CSV UTF-8 para planilha. Valores sem preço ou sem medida ficam sem subtotal.
- No Revit 2021 e 2026, projetos descartáveis validaram dois ambientes sobre um piso compartilhado, a contagem por pavimento, a importação de um preço, perdas de 10% e a exportação CSV.
- SINAPI: importe o ZIP mensal XLSX da CAIXA e escolha competência, UF e regime. As bases ficam em `%LOCALAPPDATA%\AutoBIM\SINAPI`. Os vínculos entre categoria e código ficam no tipo do projeto. A planilha identifica competência, UF e regime. Preserve a distinção entre composição sem custo e custo calculado. A consulta mensal é opcional e usa o catálogo público da categoria 888.
- Validação SINAPI no Revit 2021.1.10 e 2026.5.10, em projetos descartáveis fechados sem salvar e com o modelo ativo preservado: importação do ZIP 11/2026 nos três regimes (CSD/CCD/CSE), com 27 UFs e 10.757 composições por regime (2.207 sem custo); vínculo da composição 104658 (SP, sem desoneração, R$ 208,46/m2) ao tipo de piso; agrupando por pavimento, 36,418 m2 orçados em R$ 7.591,69, com o custo de volta ao fechar e reabrir a janela; consulta à CAIXA sem novidade. 267 testes automatizados aprovados.

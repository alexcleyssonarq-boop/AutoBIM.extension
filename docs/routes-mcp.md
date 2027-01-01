# AutoBIM Routes + MCP

Esta integração expõe consultas e ações dos motores do **AutoBIM** via **pyRevit Routes** (HTTP local dentro do Revit) e conecta o Antigravity pela ponte **MCP** em CPython 3 (`scripts/autobim_mcp_server.py`).

## 1. Habilitar o pyRevit Routes Server no Revit

1. Abra o **Revit** com a extensão **AutoBIM** carregada.
2. Acesse a aba **pyRevit** → **Settings**.
3. Na seção **Rotas**, ative apenas **Servidor de Rotas (Beta)** (porta padrão: `48884`).
4. Clique em **Salvar configurações e recarregar** (ou reinicie o Revit).

## 2. Rotas HTTP e ferramentas MCP

| Método | Rota (`/autobim/...`) | Tool MCP (`autobim-revit`) | Função |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | `autobim_health` | Status da extensão e do documento ativo |
| `GET` | `/catalog` | `autobim_catalog` | Lista endpoints, capacidades e ações seguras |
| `GET` | `/biblioteca` | `autobim_biblioteca` | Consulta a Biblioteca AutoBIM (`filtro`, `origem`) |
| `GET` | `/model/summary` | `autobim_model_summary` | Contagem de níveis, ambientes, paredes, portas, janelas e vistas |
| `GET` | `/esquadrias/modelos` | `autobim_esquadrias_modelos` | Lista modelos de portas e janelas do Gerador de Esquadrias |
| `GET` | `/materiais/receitas` | `autobim_materiais_receitas` | Lista materiais AutoBIM com receita JSON no projeto |
| `POST` | `/materiais/criar` | `autobim_criar_material` | **Recusa escrita direta**; a tool gera a prévia da ação `criar_material` |
| `POST` | `/biblioteca/escanear` | `autobim_biblioteca_escanear` | **Consulta somente leitura**: reescaneia `generated_families` em memória, sem gravar o catálogo nem alterar o modelo |
| `POST` | `/biblioteca/carregar` | `autobim_biblioteca_carregar` | **Recusa escrita direta**; a tool gera a prévia da ação `biblioteca_carregar` |
| `POST` | `/produtividade/afastar-bolhas` | `autobim_afastar_bolhas` | **Recusa escrita direta**; a tool gera a prévia da ação `afastar_bolhas` |
| `POST` | `/auditoria/resetar-graficos` | `autobim_resetar_graficos` | **Recusa escrita direta**; a tool gera a prévia da ação `resetar_graficos` |
| `GET` | `/diagnostico` | `autobim_diagnostico_modelo` | Diagnóstico somente leitura (CADs, ambientes vazios, vistas soltas, grupos vazios, famílias pesadas e avisos repetidos) |
| `GET` | `/acabamentos/ambientes` | `autobim_acabamentos_ambientes` | Inspeciona acabamentos detectados por ambiente (`limite`) |
| `GET` | `/rampas/calcular` | `autobim_calcular_rampa` | Verifica dimensões de rampa (NBR 9050:2020, Tabelas 4 e 5) |
| `GET` | `/revestimentos/cortes-previa` | `autobim_previa_cortes_revestimento` | Prévia de pares hospedeira × revestimento/gesso pendentes |
| `GET` | `/memorial/pdf` | `autobim_memorial_pdf` | **Consulta somente leitura**: extrai receitas de memorial em PDF/TXT/MD (`caminho`) e, com `conferir=1`, compara com os ambientes do modelo |
| `POST` | `/acoes/previa` | `autobim_acao_previa` | Planeja ação de escrita sem alterar o modelo; devolve itens afetados e token |
| `POST` | `/acoes/executar` | `autobim_acao_executar` | Executa prévia aprovada, revalidando token, documento e estado |

### Ações de escrita seguras (AutoBIM + IA)

Escrita no modelo exige **prévia + confirmação explícita do usuário**:

1. `autobim_acao_previa(acao, parametros)` planeja sem tocar no modelo e
   devolve os itens afetados (antes → depois), um `previa_id` de **uso único**
   e validade de **5 minutos** (registro só em memória, no processo do Revit).
2. O agente mostra a prévia ao usuário e só executa com a aprovação dele:
   `autobim_acao_executar(previa_id)`.
3. Antes de aplicar, o AutoBIM revalida token, documento e o **hash do estado**
   por replanejamento fresco. Se o modelo mudou desde a prévia, a execução é
   recusada (`estado_divergente`) e uma nova prévia é exigida.

Ações disponíveis (detalhes e parâmetros em `autobim_catalog`, campo
`acoes_seguras`): `limpeza_diagnostico`, `cortes_revestimento`,
`vinculo_sinapi`, `resetar_graficos`, `criar_material`,
`biblioteca_carregar`, `afastar_bolhas`, `clonar_acabamentos` e
`correcao_memorial`. As rotas
antigas `/materiais/criar`, `/auditoria/resetar-graficos`,
`/biblioteca/carregar` e `/produtividade/afastar-bolhas` recusam escrita
direta com `previa_obrigatoria`; as tools homônimas geram a prévia.
`biblioteca_escanear` é **consulta somente leitura** (não grava o catálogo
nem altera o modelo), por isso não exige prévia.

Na `biblioteca_carregar`, a prévia mostra caminho, metadados e a família
homônima existente com seus tipos, declarando que os **valores dos
parâmetros serão sobrescritos** (mesma semântica do Inserir da Biblioteca);
os tipos que entram só são conhecidos após carregar. O uso no catálogo só é
marcado se o `.rfa` já pertencer ao catálogo. Na `afastar_bolhas`, a prévia
lista por nível/extremidade o deslocamento da bolha e se o *leader* será
criado, ajustado ou realinhado (`modo_reset`); aceita `view_id` opcional
para indicar o corte/elevação alvo sem depender da vista ativa (sem ele,
vale a vista ativa; ID inexistente ou vista que não é corte/elevação
recusa com erro legível) e o relatório traz a vista (`view`/`view_id`) e
erros por extremidade. Na `clonar_acabamentos`, os
parâmetros são `origem_room_id` **ou** `preset_nome` **ou** `receita`
(inline), `destinos_room_ids`, `categorias`, `politica`
(`preservar`/`substituir`) e `modo_portas`; a prévia mostra por
destino × categoria a ação/motivo e tipo existente → tipo da receita, com
avisos (revestimento parcial vira perímetro todo; substituir deleta o
existente sem a proteção anti-cascata da limpeza; criar piso/forro é
bloqueado no Revit 2021). Na `correcao_memorial` (correção guiada da
conferência de memorial), os parâmetros são `room_id`, `categoria`
(`piso`/`forro`/`revestimento`/`rodape`), `tipo_nome` escolhido, `medida`
(opcional, só na criação: offset do piso em cm, altura de forro/revestimento
em m, altura do rodapé em cm), `previsto` (especificação da categoria no
memorial, para derivar a divergência pela conferência) e/ou `divergente`
(bool explícito). A prévia mostra ambiente, divergência detectada, ação
(criar acabamento ausente, trocar tipo de piso/forro divergente ou
bloqueado com motivo) e antes → depois; bloqueios preservados da UI
(Paint/WallSweep, compartilhado/múltiplo, fixado/agrupado, tipo
indisponível/incompatível, criar piso/forro no Revit 2021). Sem vista ativa
confiável via MCP, vale a fase do próprio ambiente.
A consulta `GET /diagnostico` também devolve, sem quebrar os campos
antigos, `familias_pesadas` (top 15 por peso estimado: faces amostradas de
1 símbolo × max(1, instâncias) + tipos × 10 + aninhadas distintas × 50;
geometria amostrada em até 120 famílias e 2.000 objetos por família, com
`total_familias`/`geometria_amostrada_em`/`amostragem_parcial`/`metrica`
declarando o limite; CAD dentro da família não é verificado, pois exigiria
abrir o `.rfa`) e `avisos_repetidos` (`GetWarnings` agrupado por definição,
com ocorrências, total de elementos e IDs de exemplo, mais repetidos
primeiro). Ambos somente leitura, sem ação de escrita nova.

Na `limpeza_diagnostico`, a prévia lista por item os **dependentes** que o
Revit remove junto (ex.: elementos da vista excluída, com `papel:
"dependente"` e `pai_id`) e o resumo traz `total_dependentes`; a execução
só aceita o conjunto aprovado (alvos + dependentes) e relata
`ids_removidos` com todos os IDs efetivamente excluídos.

## 3. Testar no PowerShell

```powershell
Invoke-RestMethod http://127.0.0.1:48884/autobim/health
Invoke-RestMethod http://127.0.0.1:48884/autobim/esquadrias/modelos
Invoke-RestMethod http://127.0.0.1:48884/autobim/materiais/receitas
Invoke-RestMethod -Method Post http://127.0.0.1:48884/autobim/biblioteca/escanear
```

## 4. Validar a ponte MCP localmente

```powershell
.venv\Scripts\python.exe scripts\autobim_mcp_server.py --check
```

Variáveis de ambiente opcionais:
- `AUTOBIM_ROUTES_URL` (padrão: `http://127.0.0.1:48884/autobim`)
- `AUTOBIM_ROUTES_TIMEOUT` (padrão: `10.0` segundos)

## 5. Registro em `mcp_config.json`

Configurado em `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "pyrevit": {
      "command": "G:\\Arquivos de Programas\\pyRevit-Master\\bin\\pyrevit.exe",
      "args": ["mcp"]
    },
    "autobim-revit": {
      "command": "G:\\Downloads\\AutoBIM.extension\\.venv\\Scripts\\python.exe",
      "args": [
        "G:\\Downloads\\AutoBIM.extension\\scripts\\autobim_mcp_server.py"
      ],
      "env": {
        "AUTOBIM_ROUTES_URL": "http://127.0.0.1:48884/autobim"
      }
    }
  }
}
```

A consulta `GET /memorial/pdf` (`autobim_memorial_pdf(caminho, conferir)`)
lê o memorial em PDF, TXT ou MD somente leitura: o PDF é extraído
localmente, sem dependência externa (`_pdf_texto.py`: streams
FlateDecode/ASCII85/ASCIIHex, operadores Tj/TJ, WinAnsi, UTF-16BE e
ToUnicode; PDF escaneado sem camada de texto e PDF com senha retornam erro
legível — sem OCR), alimenta o mesmo extrator local das receitas e, com
`conferir=1`, compara com os ambientes do modelo
(`_conferencia_memorial.conferir_receitas`), devolvendo verificações,
divergências e receitas sem ambiente associado único. A correção continua
na ação segura `correcao_memorial` com prévia e confirmação.

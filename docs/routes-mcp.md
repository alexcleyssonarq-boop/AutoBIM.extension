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
| `POST` | `/biblioteca/escanear` | `autobim_biblioteca_escanear` | Reescaneia `generated_families` e devolve o resumo |
| `POST` | `/biblioteca/carregar` | `autobim_biblioteca_carregar` | Carrega uma família `.rfa` no documento ativo |
| `POST` | `/produtividade/afastar-bolhas` | `autobim_afastar_bolhas` | Aplica ou remove *elbows* em níveis próximos na vista ativa |
| `POST` | `/auditoria/resetar-graficos` | `autobim_resetar_graficos` | **Recusa escrita direta**; a tool gera a prévia da ação `resetar_graficos` |
| `GET` | `/diagnostico` | `autobim_diagnostico_modelo` | Diagnóstico somente leitura (CADs, ambientes vazios, vistas soltas, grupos vazios) |
| `GET` | `/acabamentos/ambientes` | `autobim_acabamentos_ambientes` | Inspeciona acabamentos detectados por ambiente (`limite`) |
| `GET` | `/rampas/calcular` | `autobim_calcular_rampa` | Verifica dimensões de rampa (NBR 9050:2020, Tabelas 4 e 5) |
| `GET` | `/revestimentos/cortes-previa` | `autobim_previa_cortes_revestimento` | Prévia de pares hospedeira × revestimento/gesso pendentes |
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
`vinculo_sinapi`, `resetar_graficos` e `criar_material`. As rotas antigas
`/materiais/criar` e `/auditoria/resetar-graficos` recusam escrita direta com
`previa_obrigatoria`. `biblioteca_escanear`, `biblioteca_carregar` e
`afastar_bolhas` ainda executam direto e migram na segunda entrega.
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

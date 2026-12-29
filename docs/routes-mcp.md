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
| `GET` | `/catalog` | `autobim_catalog` | Lista endpoints e capacidades do AutoBIM |
| `GET` | `/biblioteca` | `autobim_biblioteca` | Consulta a Biblioteca AutoBIM (`filtro`, `origem`) |
| `GET` | `/model/summary` | `autobim_model_summary` | Contagem de níveis, ambientes, paredes, portas, janelas e vistas |
| `GET` | `/esquadrias/modelos` | `autobim_esquadrias_modelos` | Lista modelos de portas e janelas do Gerador de Esquadrias |
| `GET` | `/materiais/receitas` | `autobim_materiais_receitas` | Lista materiais AutoBIM com receita JSON no projeto |
| `POST` | `/materiais/criar` | `autobim_criar_material` | Cria/atualiza material PBR + hachura `.pat` |
| `POST` | `/biblioteca/escanear` | `autobim_biblioteca_escanear` | Reescaneia `generated_families` e devolve o resumo |
| `POST` | `/biblioteca/carregar` | `autobim_biblioteca_carregar` | Carrega uma família `.rfa` no documento ativo |
| `POST` | `/produtividade/afastar-bolhas` | `autobim_afastar_bolhas` | Aplica ou remove *elbows* em níveis próximos na vista ativa |
| `POST` | `/auditoria/resetar-graficos` | `autobim_resetar_graficos` | Limpa overrides gráficos por elemento na vista ativa |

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

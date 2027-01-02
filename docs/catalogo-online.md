# Publicação no Catálogo Online AutoBIM

O publicador administrativo roda em CPython 3, sem Revit, pyRevit ou dependências externas. Ele envia apenas os arquivos informados na linha de comando. Use famílias e miniaturas que você pode distribuir publicamente e confirme no Revit a menor versão capaz de abrir cada família.

## Prévia local

Na raiz do repositório, em PowerShell:

```powershell
python scripts/publicar_familia_catalogo.py `
  --id nicho-retangular --titulo 'Nicho retangular' --origem nichos `
  --categoria 'Modelos genéricos' --versao 1.0.0 --revit-min 2021 `
  --rfa 'C:\Biblioteca\Nicho retangular.rfa' --thumb 'C:\Biblioteca\Nicho.png' --dry-run
```

A prévia é o modo padrão. Mostra os metadados, o SHA-256, o tamanho do `.rfa` e as URLs planejadas. Não usa credenciais nem verifica a versão remota. `--thumb`, `--tipo-produto`, `--dimensoes`, `--changelog` e `--receita` são opcionais. A receita, se usada, deve ser um objeto JSON em UTF-8. O limite é de 50 MiB por arquivo; extensões aceitas para miniaturas: `.png`, `.jpg`, `.jpeg` e `.webp`. O CLI não abre a família no Revit para validar seu conteúdo ou compatibilidade.

## Publicação

1. Em uma sessão administrativa, injete a chave **Secret** (`sb_secret_…`) do projeto `autobim-catalog` na variável de ambiente `SUPABASE_SECRET_KEY`, de preferência pelo gerenciador de segredos da sua organização. Não a coloque no comando, histórico, repositório ou plugin. A chave pública da Biblioteca não serve para publicar.
2. Revise a prévia, troque `--dry-run` por `--publicar` e execute novamente. O publicador recusa versões iguais ou menores e não sobrescreve objetos existentes no Storage. O catálogo só é atualizado depois que todos os arquivos forem enviados.
3. Para atualizar uma família, mantenha o mesmo `--id`, aumente `--versao` e informe todos os metadados da nova versão. Se omitir a miniatura, a nova linha terá `url_thumb` vazia. A tabela guarda apenas a versão corrente; os objetos de versões anteriores permanecem no Storage.

> [!IMPORTANT]
> O bucket é público. Arquivos enviados podem ser baixados pela URL direta mesmo antes de aparecerem no catálogo, ou se o registro falhar. Não use esse fluxo para arquivos privados.

## Falha durante o envio

O Storage e a tabela não fazem parte da mesma transação. Após uma falha parcial, um ou mais objetos podem existir sem registro — ou o registro pode ter sido aceito sem que o CLI tenha recebido a confirmação. Confira primeiro a versão registrada e os caminhos indicados na mensagem. O CLI não apaga objetos automaticamente. Se um objeto órfão ocupar a versão, após conferir o registro, use uma versão maior e inédita para voltar a publicar.

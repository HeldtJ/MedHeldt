# Como Atualizar o Catálogo do MedHeldt

Este guia explica passo a passo como publicar uma nova plataforma de estudos, atualizar um arquivo existente ou ocultar um rascunho na página inicial (**Início**) do **MedHeldt**.

---

## 1. Visão geral do fluxo

O catálogo da página inicial não depende da API do GitHub e não lê pastas dinamicamente no navegador. Ele funciona em três etapas simples:

1. Você coloca o arquivo `.html` da plataforma no repositório.
2. Você registra ou ajusta a entrada correspondente no arquivo `plataformas.json`.
3. Você executa o script `tools/atualizar_catalogo.py`, que lê o histórico do Git e gera o arquivo `catalogo.json`.

---

## 2. Como adicionar uma nova plataforma

### Passo 1: Salvar o arquivo no repositório

1. Coloque o arquivo `.html` revisado na raiz do repositório (ou em uma subpasta organizada, se desejar, mantendo o mesmo caminho em `plataformas.json`).
2. **Botão discreto de retorno ao Início:** certifique-se de que o cabeçalho da nova plataforma inclui o botão discreto com o ícone do MedHeldt (`<a class="medheldt-home-btn" href="./index.html" aria-label="Voltar ao Início do MedHeldt" title="Voltar ao Início do MedHeldt"><img src="./icons/icon-192.png" alt="" width="30" height="30"></a>`, sem `target="_blank"`).
3. **Atenção às letras maiúsculas e minúsculas:** o servidor do GitHub Pages diferencia maiúsculas de minúsculas. Se o arquivo se chama `Neuroanatomia_Prova_1.html`, use exatamente essa grafia no catálogo.

### Passo 2: Editar `plataformas.json`

Abra `plataformas.json` e adicione um novo objeto dentro da lista `"plataformas"`:

```json
{
  "arquivo": "Neuroanatomia_Prova_1.html",
  "título": "Neuroanatomia — Prova 1",
  "módulo": "Segundo Ano",
  "disciplina": "Anatomia, Neuroanatomia",
  "ano": 2026,
  "publicar": true
}
```

#### Campos de cada entrada

| Campo | Descrição | Exemplo |
|---|---|---|
| `arquivo` | Caminho relativo do arquivo `.html` com maiúsculas e minúsculas exatas | `"Cardio.html"` |
| `título` | Nome completo apresentado no cartão da página inicial, em português natural e sem siglas soltas | `"CardioElectro — Eletrofisiologia, Ciclo Cardíaco e Eletrocardiograma"` |
| `módulo` | Módulo ou período do curso utilizado nos botões de filtro (pode expandir para `"Terceiro Ano"`, `"Quarto Ano"` e assim por diante) | `"Segundo Ano"` |
| `disciplina` | Uma ou mais disciplinas separadas por vírgula (o filtro separa cada disciplina automaticamente) | `"Fisiologia, Biofísica"` |
| `ano` | Ano letivo correspondente em número inteiro | `2026` |
| `publicar` | Use `true` para exibir no **Início** ou `false` para manter o arquivo catalogado como rascunho oculto | `true` |

No topo de `plataformas.json`, o campo `"diasNovidade"` define por quantos dias após a data de adição uma plataforma recebe o selo **Novidade** (o padrão é `14`).

---

## 3. Como gerar o `catalogo.json`

**Jeito mais fácil (clique duplo no Windows):** dê clique duplo em `tools\ATUALIZAR_CATALOGO.bat`. A janela mostrará claramente `[OK]` ou qualquer `[ERRO]` antes de fechar.

Ou, se preferir pelo terminal (funciona a partir de qualquer pasta):

```bash
python tools/atualizar_catalogo.py
```

O script executa automaticamente as seguintes verificações:

- Consulta `git ls-files` para validar que o caminho em `plataformas.json` corresponde exatamente às letras maiúsculas e minúsculas rastreadas pelo Git.
- Consulta `git log --follow` para descobrir a data original de adição (`adicionadoEm`) e a data da última atualização (`atualizadoEm`), mesmo que o arquivo tenha sido renomeado anteriormente. Se o arquivo ainda não tiver sido incluído em nenhum commit, o script usa a data de modificação no disco e exibe um aviso informativo.
- Filtra apenas as entradas com `"publicar": true`.
- Marca `"novidade": true` quando o conteúdo foi adicionado nos últimos `diasNovidade` dias (inclusive).
- Ordena da plataforma atualizada mais recentemente para a mais antiga, usando a data de adição e, em seguida, o título em ordem alfabética como critérios de desempate.
- Exibe avisos no terminal se houver algum arquivo `.html` no repositório que ainda não esteja listado em `plataformas.json` (ignorando `index.html` e `instalar.html`).

### Opções úteis da linha de comando

- Alterar temporariamente a janela de novidades:
  ```bash
  python tools/atualizar_catalogo.py --dias-novidade 21
  ```
- Falhar caso exista qualquer `.html` fora de `plataformas.json` (útil antes de publicar):
  ```bash
  python tools/atualizar_catalogo.py --estrito
  ```

---

## 4. Quando atualizar `CACHE_VERSION` no `sw.js`

O arquivo `sw.js` gerencia o cache offline do aplicativo com duas áreas separadas: o núcleo do **Início** e as plataformas individuais.

- **Ao adicionar ou editar apenas uma plataforma `.html` e atualizar `catalogo.json`:** o `sw.js` já busca `index.html` e `catalogo.json` pela rede primeiro (ignorando o cache HTTP de 10 minutos do GitHub Pages) e revalida cada plataforma em segundo plano. Não é obrigatório alterar `CACHE_VERSION`, embora você possa aumentá-la se quiser forçar a renovação imediata de todo o cache principal.
- **Ao modificar `index.html`, `instalar.html`, `manifest.webmanifest`, ícones ou regras do `sw.js`:** altere `CACHE_VERSION` no topo do `sw.js` (por exemplo, de `'v1'` para `'v2'`). Assim, o navegador baixa os novos arquivos do núcleo, remove os caches antigos na ativação e exibe o aviso **Nova versão disponível** para os colegas.

---

## 5. Checklist rápido antes do commit e push

1. Rode `python tools/atualizar_catalogo.py` e verifique se não há erros nem arquivos `.html` esquecidos fora de `plataformas.json`.
2. Confira `git status` para garantir que `plataformas.json`, `catalogo.json` e os arquivos novos ou alterados estão corretos.
3. Faça o commit e envie para a ramificação `main`. Após alguns minutos, o GitHub Pages publicará a atualização em `https://heldtj.github.io/MedHeldt/`.

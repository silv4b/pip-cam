<!-- markdownlint-disable MD013 MD033 MD045 -->

# Fluxo de Trabalho com Git e GitHub

Este documento descreve o passo a passo do fluxo de trabalho adotado no projeto **PiP Cam**, baseado em **Git Flow**. O mesmo procedimento é apresentado de duas formas: com comandos `git` puros e com a CLI do GitHub (`gh`).

## 1. Visão Geral do Fluxo

O projeto usa duas branches principais:

| Branch | Papel |
| :--- | :--- |
| `main` | Branch de **produção**. Nada é enviado diretamente para cá. Só recebe merges de `develop` quando uma versão está aprovada. |
| `develop` | Branch de **integração**. Todas as features e correções entram aqui primeiro, onde você e os colegas testam. |

As **releases** são criadas por meio de **tags** (`vX.Y.Z`). Ao enviar uma tag para o GitHub, o workflow (`build-windows.yml`) compila o instalador e publica o release automaticamente.

```bash
feature/*  →  develop  →  main  →  tag vX.Y.Z  →  release
```

## 2. Convenção de Commits

Siga a convenção semantic release (em pt-BR), conforme descrito no [`AGENTS.md`](../AGENTS.md):

- `feat:` — novas funcionalidades
- `fix:` — correções de bugs
- `chore:` — tarefas de manutenção (formatação, lint, dependências)
- `docs:` — alterações de documentação
- `refactor:` — refatorações sem mudança de comportamento
- `test:` — adição/ajuste de testes

Antes de cada commit, rode a verificação:

```bash
uv run ruff check .
.venv\Scripts\python.exe -m pytest tests/ --tb=short -q
```

## 3. Passo a Passo

### Passo 1 — Atualizar a `develop` e criar a branch de feature

Toda feature nasce da `develop` atualizada.

```bash
# git
git checkout develop
git pull origin develop
git checkout -b feature/minha-feature

# gh
gh repo sync
git switch -c feature/minha-feature develop
```

### Passo 2 — Desenvolver e commitar em lotes

Agrupe mudanças relacionadas em commits independentes (ver regras no `AGENTS.md`).

```bash
git add <arquivos>
git commit -m "feat: adicionar tal funcionalidade"
```

### Passo 3 — Publicar a branch de feature

```bash
# git
git push -u origin feature/minha-feature

# gh
gh repo sync
```

### Passo 4 — Abrir o Pull Request para `develop`

O PR **sempre** aponta para `develop`, nunca para `main`.

```bash
# gh — abre o PR de forma interativa
gh pr create

# gh — abre o PR de forma direta (base develop)
gh pr create --base develop --title "feat: minha feature" --body "Descrição da mudança"
```

### Passo 5 — Revisão e testes

Você e os colegas testam a branch no ambiente de integração (`develop`).

```bash
# gh — listar PRs abertos
gh pr list

# gh — ver o status dos checks (CI)
gh pr checks

# gh — baixar um PR para revisão local
gh pr checkout <numero-do-pr>
```

### Passo 6 — Merge do PR na `develop`

Quando tudo for aprovado:

```bash
# gh — merge (com opção de squash ou merge simples)
gh pr merge <numero-do-pr> --merge

# gh — ou com squash
gh pr merge <numero-do-pr> --squash
```

Após o merge, atualize a `develop` local e remova a branch de feature:

```bash
git checkout develop
git pull origin develop
git branch -d feature/minha-feature

# opcional: apagar a branch remota da feature
git push origin --delete feature/minha-feature
```

### Passo 7 — Publicar a release (merge na `main` + tag)

Somente quando a `develop` estiver estável e aprovada, publique para produção.

```bash
# 1. Garantir que develop está atualizada
git checkout develop
git pull origin develop

# 2. Ir para main e atualizar
git checkout main
git pull origin main

# 3. Mesclar develop na main (merge explícito)
git merge --no-ff develop

# 4. Enviar main para o GitHub
git push origin main

# 5. Criar a tag de versão (Semantic Versioning)
git tag v1.4.0

# 6. Enviar a tag — este comando dispara o build/release no GitHub Actions
git push origin v1.4.0
```

> Dica: use `git log v1.3.2..HEAD --oneline` para listar os commits que entrarão na release antes de criar a tag.

## 4. Tabela de Comandos Úteis

| Tarefa | git | gh |
| :--- | :--- | :--- |
| Listar branches | `git branch -a` | `gh repo view` |
| Listar PRs | — | `gh pr list` |
| Criar PR | — | `gh pr create --base develop` |
| Ver checks de um PR | — | `gh pr checks` |
| Baixar PR para revisar | — | `gh pr checkout <n>` |
| Fazer merge de PR | — | `gh pr merge <n> --merge` |
| Fechar PR | — | `gh pr close <n>` |
| Listar tags | `git tag` | `gh release list` |
| Apagar tag local | `git tag -d v1.0.0` | — |
| Apagar tag remota | `git push origin --delete v1.0.0` | `gh release delete v1.0.0` |
| Ver releases | — | `gh release list` |

## 5. Limpeza e Cuidados

### Tags órfãs que causam ambiguidade

Este repositório possui tags chamadas `main` e `rm`, que fazem o git emitir o warning `refname 'main' is ambiguous` e atrapalham comandos como `git log main`. Para removê-las:

```bash
# apagar localmente
git tag -d main rm

# apagar do GitHub
git push origin :refs/tags/main :refs/tags/rm
```

### Branches obsoletas

A branch remota `refactor` está parada. Para removê-la do GitHub:

```bash
git push origin --delete refactor
```

## 6. Versionamento (Semantic Versioning)

- **vX.Y.Z** — padrão oficial.
- **Z (Patch)**: correção de bug (`fix`).
- **Y (Minor)**: nova funcionalidade (`feat`).
- **X (Major)**: mudança incompatível ou refatoração total.

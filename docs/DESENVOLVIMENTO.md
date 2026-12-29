# Desenvolvimento e testes

Use Python 3.12 com uv e Node.js 24.15 ou superior na série 24, com npm. Preserve `backend/uv.lock` e `frontend/package-lock.json`.

## Backend

A partir da raiz, prepare um banco de desenvolvimento novo.

```sh
cd backend
uv sync --locked
uv run python -m finance_app.auth bootstrap-owner --offline --new --output ../data/desenvolvimento.db
export FINANCE_DB_PATH="$PWD/../data/desenvolvimento.db"
uv run uvicorn finance_app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

O bootstrap é executado uma vez e solicita credenciais no terminal. Em execuções posteriores, selecione o mesmo FINANCE_DB_PATH e inicie Uvicorn. O diretório data é ignorado pelo Git.

## Frontend

Em outro terminal, a partir da raiz.

```sh
cd frontend
npm ci
npm run dev
```

Abra http://127.0.0.1:5173. O Vite encaminha /api para o backend na porta 8000. Use VITE_API_TARGET para mudar esse destino.

## Verificações

Dentro de backend.

```sh
uv run pytest -q tests
uv run ruff check . ../e2e ../docker-health.py
uv run ruff format --check . ../e2e ../docker-health.py
uv run mypy
```

Dentro de frontend.

```sh
npm run lint
npm run format
npm run typecheck
npm test
npm run build
```

## E2E e Docker

Instale Firefox e geckodriver e conclua o build do frontend. Em backend, execute `uv run pytest ../e2e -q`. Indique os binários em FINANCE_E2E_FIREFOX e FINANCE_E2E_GECKODRIVER se necessário. Firefox via Snap pode exigir --basetemp em um diretório acessível dentro do workspace. Use um nome que corresponda a *-dummy-* para ignorá-lo no Git.

Na raiz, `python3 e2e/docker_smoke.py` constrói a imagem e verifica login, persistência, rebuild e restauração com projetos aleatórios e volumes sintéticos. O teste remove somente os próprios volumes e exige acesso ao daemon Docker.

## Contribuições

Leia [AGENTS.md](../AGENTS.md) e os documentos de produto antes de alterar o domínio. Descreva mudança, testes e limitações no pull request. Consultas financeiras exigem titular explícito e testes A/B. Valores monetários usam centavos inteiros. Mantenha bancos, backups, .env, perfis de navegador e dados pessoais fora de commits e issues.

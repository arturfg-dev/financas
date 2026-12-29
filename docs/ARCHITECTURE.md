# Arquitetura e decisões técnicas

## AUTH-4 · Autoridade e consumo de links

O monólito FastAPI usa o esquema existente da 0007. A aplicação registra [rotas de identidade](../backend/src/finance_app/auth/management.py) separadas de financial_session. O servidor lê o papel e a sessão novamente após reservar o escritor para controlar a concorrência com revogação e a desativação do último administrador. As leituras administrativas usam uma fotografia SQLite com paginação. O acesso ao histórico e cada mutação exigem confirmação recente.

A [aceitação de convites e recuperação](../backend/src/finance_app/auth/grants.py) reserva limites persistentes antes do hash, libera o SQLite durante Argon2id e repete a autorização no BEGIN IMMEDIATE final. A criação de usuário e catálogo herda o titular recém-inserido na sessão exclusivamente anônima. Os serviços de alteração, reset e recuperação offline compartilham [invalidação de credenciais](../backend/src/finance_app/auth/revocation.py). O painel futuro usará as projeções administrativas que omitem credenciais, preferências e finanças. Não existe envio de e-mail ou dependência de fila.

## AUTH-3 · Identidade e autorização no servidor

Cada roteador de domínio exige financial_session. As dependências de sessão fornecem titular, papel e confirmação recente por requisição. As mutações de identidade são serializadas no SQLite. A aplicação reserva tentativas, libera o escritor para Argon2id e verifica novamente a identidade na transação final. Um worker limita duas operações Argon2 simultâneas. O IP vem do par TCP, sem cabeçalhos de proxy. A configuração HTTPS recusa origens HTTP e desativa o OpenAPI em produção. As tabelas são as mesmas da 0007. Contratos e limites em [AUTH](AUTH.md) e [SECURITY](SECURITY.md).

## Revisão 0007 · transição offline

Preservamos o monólito, um worker e o volume SQLite. A CLI prepara um arquivo separado usando Alembic, um administrador explícito e publicação exclusiva. As rotas usam uma sessão SQLAlchemy por requisição, com identidade autenticada, consultas explícitas e filtro ORM adicional. [Escopo e transações](AUTH.md). Os diagnósticos têm roteador próprio. Veja [Migração](MIGRATION_MULTIUSER.md) e [Segurança](SECURITY.md).

## 1. Direção

Começar com um **monólito modular**. Para um produto pessoal/local, separar backend e frontend por responsabilidades é suficiente; microsserviços aumentariam a complexidade sem benefício real.

### Stack recomendada

| Camada | Escolha | Motivo |
|---|---|---|
| Linguagem backend | Python 3.12+ (ou versão estável suportada escolhida na implementação) | Ecossistema maduro e produtivo. |
| Gerência Python | `uv` | Gerencia projeto, ambiente e lockfile. |
| API | FastAPI | API HTTP tipada, documentação OpenAPI e validação Pydantic. |
| ORM | SQLAlchemy 2.x | Persistência explícita e flexível. |
| Migrações | Alembic | Evolução controlada do schema. |
| Banco | SQLite | Simples, local, sem serviço de banco separado. |
| Frontend | React + TypeScript + Vite | Ecossistema amplo e desenvolvimento rápido. |
| Rotas | React Router | Navegação conhecida e simples de manter. |
| Dados remotos | TanStack Query | Cache, loading, erros e invalidação da API. |
| UI | Tailwind CSS + shadcn/ui | Componentes acessíveis e customizáveis, sem impor um design fechado. |
| Formulários | React Hook Form + Zod | Validação e formulários eficientes. |
| Gráficos | Recharts | Gráficos comuns de dashboard. |
| Testes backend | Pytest + HTTPX2 | Testes unitários e de API; compatível com o TestClient atual do Starlette. |
| Testes frontend | Vitest + Testing Library | Testes de componentes e lógica. |
| E2E | Firefox + geckodriver via WebDriver e pytest | Testar o build real com banco temporário, sem dependências de teste no frontend. |
| Container | Docker + Docker Compose | Implantação repetível e volume persistente. |

O agente deve conferir as versões estáveis e oficialmente suportadas ao iniciar o projeto, escolher versões compatíveis entre si e registrar os intervalos em `pyproject.toml`/`package.json`. Versões experimentais exigem justificativa. Os lockfiles registram as versões resolvidas e devem ser versionados, não editados manualmente.

## 2. Visão em alto nível

```text
Navegador
   │
   ▼
React + TypeScript (Vite build)
   │  HTTP / JSON
   ▼
FastAPI
   ├── Routers (contratos HTTP)
   ├── Services (regras de negócio e cálculos)
   ├── Repositories / SQLAlchemy (persistência)
   └── SQLite (arquivo em volume persistente)
```

Em desenvolvimento, frontend e backend rodam em processos separados com proxy Vite para `/api`. Em produção local, o build do frontend é servido pelo FastAPI, com um único worker. O objetivo inicial é ter um único serviço Docker e um único volume de dados.

## 3. Estrutura sugerida do repositório

```text
personal-finance/
├── AGENTS.md
├── SPEC.md
├── ARCHITECTURE.md
├── DATA_MODEL.md
├── UX.md
├── ROADMAP.md
├── PROMPTS.md
├── README.md
├── .gitignore
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/
│   ├── src/
│   │   └── finance_app/
│   │       ├── __init__.py
│   │       ├── main.py
│   │       ├── config.py
│   │       ├── database.py
│   │       ├── api/
│   │       │   ├── router.py
│   │       │   └── routes/
│   │       ├── domains/
│   │       │   ├── transactions/
│   │       │   ├── categories/
│   │       │   ├── accounts/
│   │       │   ├── cards/
│   │       │   ├── recurring/
│   │       │   ├── dashboard/
│   │       │   └── planning/
│   │       └── shared/
│   └── tests/
│       ├── unit/
│       └── api/
├── frontend/
│   ├── package.json
│   ├── package-lock.json (ou lockfile do gerenciador escolhido)
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── src/
│       ├── app/
│       ├── components/
│       ├── features/
│       │   ├── dashboard/
│       │   ├── transactions/
│       │   ├── planning/
│       │   ├── recurring/
│       │   └── settings/
│       ├── lib/
│       ├── routes/
│       └── styles/
├── data/                 # volume local; não versionar o banco
└── docs/
```

A estrutura é uma referência, não uma exigência para criar diretórios vazios. O agente pode simplificar, mas deve preservar separação entre API, domínio, persistência e UI.

## 4. Backend: organização por domínio

Cada domínio deve seguir, quando fizer sentido, a separação:

- `models.py`: modelos SQLAlchemy.
- `schemas.py`: schemas Pydantic de entrada/saída.
- `repository.py`: consultas e persistência.
- `service.py`: regras e operações de negócio.
- `router.py`: endpoints HTTP finos.

Não obrigar todos os arquivos para features minúsculas. Evitar abstrações genéricas antes de haver repetição real.

### Contrato de API

- Prefixo `/api/v1`.
- JSON em `snake_case` no backend; frontend pode mapear para o padrão que adotar.
- Erros consistentes com código legível e mensagem sem detalhes internos.
- Paginação e filtros para listas.
- Datas ISO 8601 (`YYYY-MM-DD` para datas civis; timestamp com timezone quando for instante).
- Valor monetário em centavos inteiros e código de moeda, por exemplo `{"amount_minor": 12345, "currency": "BRL"}`.

Endpoints ilustrativos (ajustar durante implementação):

```text
GET/POST       /api/v1/transactions
GET/PATCH/DELETE /api/v1/transactions/{id}
GET/POST       /api/v1/categories
GET/POST       /api/v1/accounts
GET/POST       /api/v1/credit-cards
GET            /api/v1/dashboard/monthly?year=2026&month=12
GET            /api/v1/dashboard/yearly?year=2026
GET/POST       /api/v1/recurring-rules
GET/POST       /api/v1/planning/scenarios
GET            /api/v1/planning/projection?horizon_months=3
POST           /api/v1/planning/simulate
GET/POST       /api/v1/planning/scenarios
PUT/DELETE     /api/v1/planning/scenarios/{id}
GET            /api/v1/planning/scenarios/{id}/projection
POST           /api/v1/planning/scenarios/{id}/convert
GET/PATCH      /api/v1/settings/profile
GET            /api/v1/exports/transactions
POST           /api/v1/backups
GET            /api/v1/backups/{filename}
```

Não criar todos os endpoints de uma vez. Implementar conforme as fases do `ROADMAP.md`.

O domínio de planejamento usa uma transação de leitura SQLite para compor uma base comum a todos os cenários comparados. O calendário de cartão e o saldo das contas usam os serviços dos respectivos domínios. A migração `0005` é aditiva. A confirmação usa `BEGIN IMMEDIATE` para revalidar o calendário e gravar registros financeiros e recibo na mesma transação.

## 5. Banco de dados

- SQLite em arquivo persistente, por exemplo `/app/data/finance.db`.
- Habilitar chaves estrangeiras em cada conexão.
- Considerar WAL para melhorar comportamento de leitura/escrita local, com teste e documentação; não presumir que WAL resolve qualquer cenário de concorrência.
- Definir e documentar timeout razoável para lock e a estratégia de concorrência; se WAL for adotado, testar e documentar suas implicações.
- Criar migrações Alembic desde o início; não depender apenas de `create_all` em produção.
- Evitar guardar estado derivado que possa ser recalculado, exceto quando necessário à integridade histórica: atribuições e datas aplicadas de faturas e compras devem ser persistidas, não recalculadas a partir da configuração atual do cartão.
- A primeira revisão Alembic não cria tabelas financeiras; seu registro de versão permite verificar a persistência na Fase 0.
- Criar índices em `transaction_date`, `due_date`, `status`, `category_id`, `account_id` e relações de recorrência conforme consultas usadas.

## 6. Dinheiro, datas e números

- Persistir dinheiro como inteiro em centavos (`amount_minor`).
- A moeda deve ser `BRL` por padrão. Mesmo com apenas uma moeda inicialmente, manter `currency` no contrato/modelo onde fizer sentido.
- Nunca usar `float` para somar ou persistir dinheiro.
- Frontend formata com `Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })`.
- Datas de competência e vencimento são datas civis (`date`), não timestamps UTC.
- Timestamps de criação/atualização são timezone-aware, armazenados em UTC.
- Fuso operacional padrão: `America/Sao_Paulo`.
- Regras de mês curto, fim de mês, parcelas e arredondamento devem estar em serviços de domínio e possuir testes.

## 7. Frontend: práticas

- Uma feature por diretório com páginas, componentes e hooks relacionados.
- Um cliente central de API que trate base URL, erros e serialização.
- TanStack Query para dados do servidor; não copiar esses dados para um store global.
- React Hook Form + Zod para os formulários.
- Componentes de dinheiro/data compartilhados para evitar formatos divergentes.
- Charts devem ter títulos, unidades, legendas e uma alternativa textual/tabela.
- Design tokens para espaçamento, cores, bordas, tipografia e estados.
- O visual deve priorizar legibilidade, consistência e hierarquia, não excesso de cartões, sombras ou gradientes.

## 8. Docker e execução

### Desenvolvimento

- Backend: `uv sync` e `uv run ...` dentro de `backend/`.
- Frontend: instalar dependências com o gerenciador escolhido e executar o servidor Vite dentro de `frontend/`.
- Documentar comandos exatos no README depois de criar scripts.

### Produção local

- Dockerfile multi-stage: compilar frontend e instalar backend no estágio final.
- `docker-compose.yml` com serviço da aplicação e volume para `/app/data`.
- Porta do host vinculada a `127.0.0.1` por padrão.
- Healthcheck em `/api/v1/ready` com leitura do SQLite.
- O runtime usa UID/GID 10001, sistema raiz somente leitura, `/tmp` temporário e volume de dados gravável.
- `.dockerignore` deve excluir `.venv`, `node_modules`, `.git`, caches, arquivos locais e o banco de dados.
- Banco não pode ficar dentro da camada efêmera da imagem.
- O container deve aplicar migrações de forma controlada no startup ou via comando documentado, sem sobrescrever o banco.

## 9. Observabilidade e segurança

- Logs estruturados e úteis, sem descrições/valores de transações.
- Não adicionar telemetria externa por padrão.
- Não expor Swagger/OpenAPI em ambiente público sem decisão explícita.
- CORS restrito ao frontend de desenvolvimento quando necessário.
- Considerar e testar, quando aplicável, validação de `Origin` e `Host` contra requisições indevidas de outras origens; não usar CORS permissivo indiscriminadamente.
- Backups usam a API de cópia online do SQLite. Restauração offline valida a cópia e preserva o banco anterior antes de substituí-lo.
- Como não há autenticação na primeira versão, não expor a aplicação na internet. Documentar isso com destaque.

## 10. Decisões a reavaliar no futuro

- Se haverá mais de um usuário ou acesso remoto, adicionar autenticação, autorização e análise de segurança antes de liberar acesso externo.
- Se o volume ou a concorrência crescerem, reavaliar SQLite; não começar com PostgreSQL por antecipação.
- Se existir necessidade real de sincronização multi-dispositivo, desenhar sincronização/backup antes de introduzir nuvem.


## 11. Documentação primária para consultar durante a implementação

O agente deve consultar a documentação oficial correspondente às versões escolhidas, em vez de confiar em snippets desatualizados:

- `uv` — projetos, ambientes e lockfile: https://docs.astral.sh/uv/guides/projects/
- `uv` — integração com Docker: https://docs.astral.sh/uv/guides/integration/docker/
- FastAPI — build e execução em containers: https://fastapi.tiangolo.com/deployment/docker/
- TanStack Query: https://tanstack.com/query/latest/docs/framework/react/overview
- React: https://react.dev/
- Vite: https://vite.dev/guide/
- Tailwind CSS: https://tailwindcss.com/docs/installation/using-vite
- shadcn/ui: https://ui.shadcn.com/docs/installation/vite
- SQLAlchemy: https://docs.sqlalchemy.org/
- Alembic: https://alembic.sqlalchemy.org/
- SQLite: https://www.sqlite.org/docs.html

## AUTH-5

SessionGate valida a identidade antes da montagem do App. O cliente em lib/api.ts controla CSRF, cancelamento e vínculo da aba à sessão inclusive no download CSV. A página fica oculta até revalidação ao voltar do segundo plano. Veja [contrato](AUTH.md#auth-5).

## AUTH-6 · TLS e fronteira de implantação

O container termina TLS diretamente quando configurado para produção. A origem pública é explícita e cabeçalhos de proxy são ignorados. O override docker-compose.tls.yml monta certificados somente para leitura. Essa escolha preserva a política de sessão e dispensa confiança em cabeçalhos externos. A CSP permite scripts e conexões da própria origem e estilos inline necessários ao frontend. Respostas de documentos, erros e API usam no-store. Consulte docs/OPERACAO.md para renovação e recuperação.

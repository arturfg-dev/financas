# Finanças

Aplicação para organizar finanças pessoais e familiares, com dados separados por usuário. Inclui contas, receitas e despesas, cartões e parcelas, recorrências, dashboards e planejamento de compras. O SQLite fica no volume Docker da sua instalação.

## Rodar localmente com Docker

Você precisa de Git, Docker Engine e Docker Compose v2. Python, uv e Node.js são usados durante o build, sem instalação no host. Os exemplos usam shell POSIX, como Linux, macOS ou WSL.

Clone este repositório pelo botão **Code** do GitHub e entre na pasta clonada. Execute na raiz.

### 1. Construir a imagem

```sh
docker compose -p financas-local build app
```

### 2. Criar o primeiro administrador

Execute uma única vez para um volume novo.

```sh
FINANCE_ENV=local FINANCE_ORIGIN= docker compose -p financas-local run --rm --no-deps app \
  python -m finance_app.auth bootstrap-owner --offline --new \
  --output /app/data/finance.db
```

Informe e-mail, nome e uma senha de 15 a 128 caracteres. A senha é solicitada sem eco no terminal. O comando prepara o banco e as configurações iniciais. Se o arquivo já existir, ele recusa sobrescrevê-lo.

### 3. Iniciar

```sh
FINANCE_ENV=local FINANCE_ORIGIN= FINANCE_PORT=18000 \
  docker compose -p financas-local up -d --wait app
```

Abra **http://localhost:18000** e entre com o administrador criado. Complete o onboarding e cadastre uma conta. Convide familiares em **Administração → Convites**, compartilhando o link particularmente. O cadastro exige convite.

A porta é publicada somente no computador local. Um convite com `localhost` funciona nesse computador. Para outros dispositivos, configure um endereço HTTPS alcançável por eles conforme [operação](docs/OPERACAO.md).

Use o mesmo projeto `financas-local` nos próximos comandos para acessar o mesmo volume. Se a porta estiver ocupada, troque `18000` por uma porta livre.

## Parar e atualizar

Para parar preservando os dados.

```sh
docker compose -p financas-local down
```

Para iniciar novamente, repita o passo 3. Após obter uma versão nova compatível com o banco, faça um [backup](docs/OPERACAO.md#backup-e-restauração) e reconstrua a imagem.

```sh
FINANCE_ENV=local FINANCE_ORIGIN= FINANCE_PORT=18000 \
  docker compose -p financas-local up -d --build --wait app
```

O volume `financas-local_finance-data` contém o banco. Reinícios, rebuilds e `down` preservam o volume. **`down -v` exclui os dados do projeto.** A revisão atual é `0007`. Atualizações de esquema exigem o procedimento da versão. O servidor verifica o banco na inicialização.

## Configuração e diagnóstico

As variáveis estão em [.env.example](.env.example). Você pode copiar esse arquivo para `.env` e ajustar a porta. Mantenha credenciais e certificados fora do repositório.

```sh
docker compose -p financas-local ps
docker compose -p financas-local logs --tail=50 app
```

Se aparecer a mensagem de banco não preparado, confira o passo 2 e o nome do projeto. Se o banco já existir, use as credenciais cadastradas ou siga a [recuperação administrativa](docs/OPERACAO.md#recuperação-do-administrador). Instalações antigas usam a [migração offline](docs/MIGRATION_MULTIUSER.md).

## Como usar

- **Configurações** permite cadastrar contas, categorias e a renda principal esperada.
- **Transações** registra receitas, despesas, transferências, aportes e resgates.
- **Cartões e faturas** permite acompanhar parcelas, pagar faturas e editar compras após revisar o impacto.
- **Recorrências** prevê salários e despesas. Confirme cada ocorrência quando acontecer.
- **Planejamento** estima o caixa futuro e compara cenários.
- **Minha conta** gerencia senha e sessões. **Administração** gerencia identidades e convites.

A exportação CSV contém somente dados do titular. O backup completo exige acesso do operador e inclui toda a instalação. O operador tem acesso privilegiado aos arquivos. Administradores que emitem links de recuperação têm capacidade indireta de assumir contas.

## Documentação

O [índice](docs/README.md) reúne operação, segurança, arquitetura, domínio financeiro, desenvolvimento e testes. A [análise de SaaS em EC2 e EKS](docs/SAAS_AWS.md) descreve a evolução necessária para uma oferta hospedada.

Para contribuir, comece por [desenvolvimento](docs/DESENVOLVIMENTO.md) e [AGENTS.md](AGENTS.md). O projeto usa FastAPI, SQLAlchemy, Alembic, SQLite, React, TypeScript e Vite.

## Licença

Distribuído sob a [licença MIT](LICENSE). As dependências mantêm suas próprias licenças.

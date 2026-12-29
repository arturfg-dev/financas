# Operação

A instalação nova está no [README](../README.md). Os exemplos usam o projeto financas-local. Ajuste o nome se sua instalação usar outro projeto.

## Persistência

O arquivo /app/data/finance.db fica no volume financas-local_finance-data. O container roda com UID/GID 10001, raiz somente leitura, capacidades removidas e no-new-privileges. Mantenha uma única instância e um worker por SQLite. Antes de atualizar, faça backup e confira as migrações exigidas. O servidor valida a revisão 0007 sem migrar automaticamente.

## Backup e restauração

O CSV individual é baixado pela interface. O backup completo inclui autenticação e finanças de todos os usuários e exige acesso do operador.

Com o serviço iniciado, gere a cópia consistente.

```sh
docker compose -p financas-local exec -T app python -m finance_app.portability backup
```

O comando imprime o caminho dentro do container. Substitua ARQUIVO.sqlite3 pelo nome retornado e copie para um local privado.

```sh
docker compose -p financas-local cp app:/app/data/backups/ARQUIVO.sqlite3 ./backup-privado.sqlite3
chmod 600 ./backup-privado.sqlite3
```

Guarde cópias fora do host com acesso restrito e criptografia. Ensaie a restauração periodicamente em um projeto separado. Para restaurar, pare o serviço e preserve uma cópia do estado atual.

```sh
docker compose -p financas-local stop app
docker compose -p financas-local run --rm --no-deps -T app \
  python -m finance_app.portability restore --offline - < /caminho/privado/backup.sqlite3
FINANCE_ENV=local FINANCE_ORIGIN= FINANCE_PORT=18000 \
  docker compose -p financas-local up -d --wait app
```

A restauração invalida sessões, pré-sessões, convites e recuperações. Confira usuários, administradores e senhas, que retornam ao estado do backup. Confira contas, lançamentos, faturas e totais antes de retomar o uso. Backups antigos exigem versão compatível e o guia de [migração](MIGRATION_MULTIUSER.md).

## Recuperação do administrador

Pare a aplicação e use a CLI em terminal privado.

```sh
docker compose -p financas-local stop app
docker compose -p financas-local run --rm --no-deps app \
  python -m finance_app.auth recover-admin --offline --database /app/data/finance.db
```

Informe o e-mail administrativo e a nova senha. A CLI guarda cópia privada e revoga credenciais temporárias. Retome o serviço pelo comando do README. O acesso ao Docker concede privilégios de operador. Para usuários comuns, a interface permite recuperação assistida após confirmação de identidade por canal confiável.

## HTTPS e outros dispositivos

O Compose padrão publica HTTP em loopback. Para acesso pela rede privada ou VPN, prepare um domínio e certificado confiável. O container termina TLS diretamente e ignora cabeçalhos forwarded.

Guarde fullchain.pem e privkey.pem em diretório externo privado. Conceda ao UID 10001 a leitura necessária e restrinja os demais acessos. Configure .env com FINANCE_ENV=production, FINANCE_ORIGIN=https://financas.example.org, FINANCE_TLS_DIR=/caminho/absoluto/tls e FINANCE_PORT. Substitua o domínio de exemplo.

```sh
docker compose -p financas-local -f docker-compose.yml -f docker-compose.tls.yml config --quiet
docker compose -p financas-local -f docker-compose.yml -f docker-compose.tls.yml up -d --build --wait app
```

A publicação permanece em 127.0.0.1. Disponibilize-a por encaminhamento TCP restrito à VPN ou configuração de rede revisada. Uma camada que termina TLS e encaminha HTTP exige adaptação e novos testes. O nome do certificado e da origem deve corresponder ao endereço final. O healthcheck confia na cadeia montada e dispensa apenas a comparação do nome público com o endereço interno.

Renove o certificado antes de vencer e recrie o serviço para recarregá-lo. Valide login, logout, convites e backup pelo endereço final. A documentação OpenAPI fica bloqueada em produção.

## Limitações

SQLite tem um escritor por vez e timeout de bloqueio de cinco segundos. A aplicação não coordena múltiplas instâncias. O operador acessa os arquivos e administradores que emitem recuperações podem assumir contas. Logs de acesso estão desativados para proteger consultas e descrições. Preserve isso nas camadas de rede.

A [análise de SaaS](SAAS_AWS.md) descreve a evolução para uma oferta hospedada.

# AUTH-1 · Preparação offline da revisão 0007

**Esta revisão é para ensaios em ambiente isolado.** A AUTH-3 preserva a revisão 0007, a inicialização offline e exige [sessão](AUTH.md) para finanças e CSV. O backup completo é exclusivo da CLI. A prontidão verifica apenas o estado da base. Não publique a imagem, não substitua o volume em uso e não altere o caminho do servidor para fazer um ensaio.

## O que o operador precisa decidir

O administrador inicial será o proprietário de **todo** o histórico legado, inclusive categorias personalizadas, preferências, renda e onboarding. Se houver dados de titulares distintos, pare e solicite orientação sobre a divisão. Não há reivindicação web, senha padrão, modo anônimo de configuração ou divisão automática. A origem deve ser confiável. A manutenção requer exclusividade offline e conta local autorizada.

## Preparação e comandos

1. Pare o aplicativo e clientes SQLite da instalação a ser ensaiada. Obtenha uma cópia consistente pela API de backup SQLite. Conserve uma segunda cópia validada, cifrada e fora do volume, além da versão anterior da aplicação. Use um diretório privado com espaço para origem, backup, preparo, tabelas reconstruídas, journal e destino.
2. Execute em terminal sem gravação. Use a partir de `backend/` com `uv sync --locked`. Os caminhos abaixo representam um diretório de ensaio privado. Forneça sempre um nome de saída novo e mantenha o banco em uso fora desse diretório.
3. Para uma cópia legada de revisão 0002 a 0006, execute com origem explícita.

```sh
uv run --locked python -m finance_app.auth bootstrap-owner --offline \
  --source /ensaio/legado.db --output /ensaio/candidato.db
```

Para um banco totalmente novo, use em vez disso o comando abaixo. A revisão 0002 fornece a configuração e as 15 categorias iniciais uma única vez.

```sh
uv run --locked python -m finance_app.auth bootstrap-owner --offline \
  --new --output /ensaio/novo.db
```

No Docker, apenas em um projeto de ensaio com volume separado e terminal interativo, use `docker compose -p financas-ensaio run --rm --no-deps app python -m finance_app.auth bootstrap-owner --offline --new --output /app/data/candidato.db`. O serviço de manutenção requer acesso do UID da aplicação ao diretório. O Docker não promove a cópia. Use caminhos privados e um sistema de arquivos local com suporte a hard links.

Informe e-mail, nome e senha de 15 a 128 caracteres solicitada duas vezes sem eco. Não use redirecionamento, argumentos de senha, arquivo de configuração ou senha em variável de ambiente. O diretório de destino recebe a trava exclusiva `.bootstrap-owner.lock`. Se a trava restar após interrupção, verifique primeiro se todos os processos saíram e examine os arquivos de preparo em diretório protegido. Remova a trava órfã só depois dessa verificação. Não abra a cópia parcial para uso normal.

## Protocolo de preservação

- O comando valida a origem, salva um backup consistente em `backups/` junto à origem, confere revisão, integridade e referências e copia o backup para um arquivo privado no diretório de destino. Uma origem anterior à 0006 também recebe a proteção própria da 0006 na cópia de trabalho. O caminho configurado no servidor não é usado como destino implícito.
- Alembic executa a revisão 0007 em transação imediata, mantendo as FKs ativas. A revisão cria um único administrador por parâmetros internos e atribui todas as linhas ao ID gerado. As tabelas antigas são reconstruídas em ordem de dependências. Colunas históricas, inclusive datas, centavos e chaves, são comparadas nos dois sentidos por EXCEPT antes de descartar as tabelas temporárias. Os contadores globais permanecem em sua tabela.
- A parcela recebe o cartão do plano e a alocação recebe a fatura do pagamento. O banco exige que os demais vínculos concordem. Divergências interrompem o preparo.
- O recibo antigo fica em `legacy_transaction_ids`, imutável. A ordem e os números são conferidos com `planning_conversion_transactions`. Exclusões mantêm números reservados. IDs repetidos, malformados ou fora dos limites, planos conflitantes e divergências entre a compra e um lançamento vivo impedem a publicação. Um lançamento editado legitimamente também pode exigir revisão. Use backup anterior à 0006 para esclarecer. Não edite o histórico para forçar a migração.
- O operador recebe o destino somente depois das validações, por publicação exclusiva do arquivo privado no mesmo diretório. O programa não troca o banco instalado, não aceita saída preexistente e recusa reivindicar uma origem 0007. A entrada Docker e o comando comum de atualização recusam a transição sem inicialização administrativa.

## Conferência e recuperação

Confirme no candidato com SQLite em modo somente leitura. A primeira consulta deve retornar 0007, a segunda ok, a terceira nenhuma linha, a quarta 1 e a quinta 0.

```sql
SELECT version_num FROM alembic_version;
PRAGMA integrity_check;
PRAGMA foreign_key_check;
SELECT count(*) FROM users WHERE role='admin' AND is_active=1;
SELECT count(*) FROM users u LEFT JOIN user_settings s ON s.user_id=u.id WHERE s.id IS NULL;
```

Antes de qualquer promoção, compare também os totais mensais e anuais, saldos por conta, caixa, aportes e resgates, faturas, pagamentos parciais, parcelas, alocações, recibos e projeções com data-base fixa. Os testes automatizados fazem essa comparação com dados sintéticos. Uma base real exige ensaio e autorização próprios.

Em erro, o banco de origem permanece disponível para a versão anterior. Preserve o backup e isole a saída incompleta. Para testar a recuperação, use `FINANCE_DB_PATH=/ensaio/recuperado.db uv run --locked python -m finance_app.portability restore --offline /ensaio/backups/ARQUIVO.sqlite3` com destino de ensaio novo. Confira a revisão restaurada antes de escolher o executável compatível. O downgrade da 0007 é bloqueado. Voltar a uma cópia anterior após novas gravações exige conciliação e autorização explícita.

Ao restaurar uma cópia 0007, a rotina remove sessões, pré-sessões, convites e tokens de redefinição no arquivo temporário antes da substituição. Revise contas desativadas, administradores, alterações de senha posteriores e a possibilidade de senhas antigas voltarem a valer. Guarde cópias completas como material confidencial. Acesso aos arquivos e às cópias equivale a acesso privilegiado à instalação.

## Evidências do ensaio AUTH-1

Os testes em `backend/tests/test_multiuser_migration.py` criaram bases sintéticas novas e cópias nas revisões 0005 e 0006. A origem foi conferida byte a byte. O teste de reconciliação comparou as colunas anteriores de cada tabela por titular, os recibos em ordem, lançamentos excluídos, os contadores e as alocações. Outro teste usou views temporárias somente na origem sintética para que os mesmos serviços financeiros pudessem consultar as duas revisões. Foram comparados o painel anual de 2024, os três primeiros meses, saldo, projeções de 3, 6 e 12 meses e o CSV.

O SQLite retornou `ok` em integrity_check e nenhuma violação em foreign_key_check. Foram verificadas 23 referências financeiras compostas. Os ensaios cobriram contas A/B, gravações SQL incompatíveis, divergência de cartão e fatura, cancelamento de ocorrência, não reutilização, dados ambíguos, bloqueio concorrente, repetição, erro de backup, restauração de cópia anterior, WAL e descarte de credenciais temporárias da 0007. Na AUTH-1, os testes HTTP sem o titular sintético confirmaram 503 nas 39 operações. Na AUTH-3 as 37 operações financeiras exigem login e as duas rotas de backup foram retiradas.

A suíte de backend passou com 55 testes. Ruff, formato, mypy e a validação do lockfile passaram. O comando interativo de instalação nova foi verificado com terminal sintético sem eco. A compilação da imagem, as regressões de interface e o ensaio com dados de produção permanecem fora desta validação. A fase não autoriza publicação.

## Validação final AUTH-6

Os 22 casos de migração passaram em bancos sintéticos, incluindo o ensaio final de backup e restauração com comparação integral das linhas financeiras, configurações, usuários, contadores e versão Alembic. A origem permaneceu byte a byte idêntica. PRAGMA integrity_check e PRAGMA foreign_key_check passaram. Os ensaios existentes comparam totais e relatórios, relações históricas, falhas e WAL. A restauração invalida sessões, convites e recuperações.

Execute novamente a validação sobre uma cópia administrativa do banco real antes de aprovar sua promoção. Os ensaios sintéticos não estabelecem a integridade desse arquivo particular.

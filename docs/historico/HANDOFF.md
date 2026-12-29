# Handoff — Finanças pessoais

## AUTH-6

Passaram 114 testes de backend, 11 de frontend, 12 E2E Firefox e 22 casos da suíte de migração. O Docker foi validado em HTTP local, TLS e falhas de configuração com tmpfs sintético. Veja SECURITY.md e OPERACAO.md para evidências e limites. O volume real exige autorização específica.

## AUTH-5

Use a interface em instalação sintética 0007. Execute e2e/test_identity.py após compilar o frontend para verificar troca A → B → A, convites, recuperação, revogação e descarte de rascunho entre abas. Implantação e validação operacional ficam para AUTH-6.

## AUTH-4 · Gestão de identidades no servidor

A [API](../AUTH.md#auth-4) usa SQLite 0007 sem migração. O administrador emite convites e links de recuperação de uma só utilização, controla o estado da conta e as sessões e consulta auditoria paginada. A [recuperação do administrador](../OPERACAO.md#recuperar-o-administrador-offline) exige acesso protegido ao servidor. A entrega é manual. A interface de aceitação, o login visual e o painel de gestão pertencem à AUTH-5. O código do fragmento precisa ser retirado antes da montagem da navegação e permanecer somente em memória.

Os [testes de administração](../../backend/tests/test_management.py) cobrem as 9 operações protegidas, concorrência, expiração no intervalo do hash, reversão de cadastro, vínculos de titularidade, troca de senha, credenciais antigas e CLI. O [E2E Firefox](../../e2e/test_auth.py) verifica o fluxo por fetch com origem, cookies e CSRF reais. Docker e a exposição da instalação continuam pendentes para a AUTH-6. A próxima fase exige autorização.

### Validação final da AUTH-4

Na instalação sintética, 110 testes de backend passaram, incluindo os 15 de gestão administrativa, além dos 4 testes de frontend e 8 E2E em Firefox com Uvicorn local. Ruff, formatação, mypy e verificação do lockfile passaram. O volume de operação e as credenciais reais ficaram fora do ensaio. A imagem Docker não foi executada nesta fase. Aguarde autorização para iniciar a interface da AUTH-5.

## Histórico · AUTH-3 · Domínio por titular

A API usa a revisão 0007 com titular obrigatório em todas as 14 tabelas pessoais. Cada consulta filtra por user_id, inclusive os cálculos, a previsão, os recebimentos, os vínculos históricos de conversão e o CSV. O ORM protege consultas adicionais e valida inserções, alterações e exclusões. A conexão SQLite mantém as FKs compostas da AUTH-1. O backup completo exige acesso local à CLI. [Contrato e inventário](../AUTH.md) e [testes A/B](../../backend/tests/test_isolation.py).

### Validação da AUTH-3

Passaram 95 testes do backend em SQLite temporário, 4 do frontend e 7 no Firefox real com Uvicorn em loopback. Os fluxos financeiros entram pela API real no perfil de teste. O ensaio móvel usa uma janela própria de 360 px, pois a política de enquadramento rejeita iframe. O login visual e a limpeza de estado ao alternar contas são de AUTH-5. O Docker smoke foi ajustado para identidade sintética e backup via CLI. A conexão ao socket Docker foi recusada pelo ambiente e o ensaio de container segue pendente. A instalação real continua separada. Aguarde aprovação para a AUTH-4.

## Histórico · AUTH-2

A API de identidade em /api/v1/auth funciona em bases de ensaio 0007. A barreira de manutenção permanece nas rotas financeiras e de portabilidade, mesmo com login de admin. O formulário do navegador é de AUTH-5. Leia [AUTH.md](../AUTH.md), [SECURITY.md](../SECURITY.md) e [a migração offline](../MIGRATION_MULTIUSER.md). Os testes de AUTH-2 passaram com 94 casos de backend e um teste real de identidade no Firefox. O próximo incremento exige autorização expressa para auditar e limitar consultas, totais e CSV. Não aplicar sobre a instalação real. As seções seguintes descrevem a versão anterior.

### Validação da AUTH-2

Em bases sintéticas, 94 casos do backend passaram, incluindo 39 casos específicos de autenticação e segurança. O ensaio real Firefox/Uvicorn passou com perfil temporário. O backend depende exclusivamente da revisão anterior, 0007. Não foi necessário migrar dados para a AUTH-2. A imagem não foi publicada. A suíte de navegador financeira preexistente continua pendente devido à manutenção. Não substitua a barreira de produção por um usuário de teste. Execute as regressões funcionais completas após os próximos marcos.

## Objetivo

Aplicação web local e single-user para registrar finanças pessoais, acompanhar receitas e despesas e, em fases posteriores, planejar compras. Não movimenta dinheiro nem oferece recomendações de investimento. Fontes de verdade: `SPEC.md`, `DATA_MODEL.md`, `ARCHITECTURE.md`, `UX.md`, `ROADMAP.md` e `DECISIONS.md`.

## Arquitetura

- Monólito modular: FastAPI/Pydantic, SQLAlchemy 2.x, Alembic e SQLite em `backend/`; React/TypeScript/Vite em `frontend/`.
- `uv` e `backend/uv.lock`; npm e `frontend/package-lock.json`. Docker serve o frontend pelo FastAPI e mantém o banco em volume persistente.
- Aplicação acessível em localhost por padrão, sem autenticação ou HTTPS. `README.md` contém comandos e avisos de segurança.

## Decisões e motivos

- Dinheiro em centavos inteiros para evitar imprecisão binária; divisão e percentuais exigem arredondamento explícito.
- Transferências são um único registro entre contas e não são receita nem consumo; aportes e resgates são apresentados separadamente.
- Saldo inicial desconhecido não é zero; mudanças de saldo inicial exigem confirmação. As datas de lançamento e de liquidação são distintas.
- Faturas históricas devem preservar atribuição; pagamento de fatura não é segunda despesa. O ciclo persistido é identificado pelo mês de fechamento. A competência do cartão usa o mês de vencimento. A regra completa está na D-033.
- SQLite, uma instalação local e um worker mantêm a operação simples. `foreign_keys` é ativado por conexão; a porta Docker é vinculada a localhost.
- Movimentos comuns liquidados usam a data do lançamento para competência e a data de liquidação para caixa. Compras no cartão usam a competência da fatura e pagamentos entram no caixa pela data efetiva. Valores são calculados no backend. Gráficos usam proporções normalizadas, não valores monetários em ponto flutuante.

## O que funciona

- Fases 0–6 concluídas em `ROADMAP.md`. A migração `0004` adiciona cartões, faturas, planos, itens, pagamentos e alocações, regras e ocorrências, além da marca de conta de benefícios.
- O painel separa competência e caixa, exibe gastos no crédito e próximos vencimentos. As faturas permitem pagamento parcial ou antecipado e correção de parcelas sem alocação, com prévia e confirmação.
- Recorrências têm previsão calculada sob demanda e confirmação idempotente. Assinaturas em conta ou cartão mostram custo equivalente mensal e anual. Renda principal é opcional e pode usar os dados de onboarding como ponto de partida.
- Planejamento projeta caixa em 3, 6 ou 12 meses, compara hipóteses à vista e parceladas e mostra vencidos, saldos restritos e dados desconhecidos. D-035 define a separação entre previsão e efetivação.
- A migração aditiva `0005` cria `planning_scenarios` para hipóteses e recibos de conversão. Salvar cenário grava apenas a hipótese. Na conversão, calendário e confirmação são revalidados na mesma transação SQLite que grava os lançamentos.
- A Fase 5 passou com 23 testes backend, 4 frontend e verificações de qualidade e build. O fluxo de projeção, comparação e conversão foi exercitado em Firefox com dados sintéticos e largura de 360 px.

- A Fase 6 acrescenta exportação CSV e backup SQLite em Configurações. A restauração é offline pelo comando `python -m finance_app.portability restore --offline`, documentado em `docs/OPERACAO.md`.
- O teste de produção Docker verificou porta no loopback, usuário 10001, healthcheck, persistência após recriação e restauração em um volume novo. A exportação sintética foi aberta no LibreOffice Calc. Passaram 26 testes de backend, 4 de frontend e 4 E2E no Firefox, incluindo teclado, downloads e telas a 360 px.

- Revisão de UX feita no Firefox. Transações abre no histórico com atalho global de lançamento, criação de categoria em contexto e busca de compras no crédito. O painel prioriza os quatro valores principais e Planejamento direciona o foco à comparação. Evidências e P2 pendentes em `docs/UX_AUDITORIA.md`.

- A migração `0006` reserva IDs de cenários e lançamentos e cria backup de segurança em bases já instaladas. A auditoria de domínio vinculou a confirmação ao ciclo preciso da fatura e endureceu a validação da conversão. Passaram 34 testes de backend, 4 de frontend e 6 E2E. Consulte `docs/QA_DOMINIO_FINANCEIRO.md`.

## O que falta

- Não há fases pendentes no roadmap atual.

## Problemas conhecidos e incertezas

- Sem autenticação e HTTPS: não expor a aplicação à rede ou à internet.
- A lista de lançamentos ainda não tem paginação. Backups gerados no servidor têm retenção manual.
- O limite do cartão é informativo. A conversão no crédito exige que a data da compra já tenha chegado. Contas de benefícios são identificadas sem inferir elegibilidade.

## Próximo passo

Consultar `docs/OPERACAO.md` para instalação local, backup, restauração e limites de segurança.

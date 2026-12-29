# Roadmap de desenvolvimento

## Transição para instalação familiar

- [x] AUTH-0 · Diagnóstico, inventário, plano de migração e proposta aprovados.
- [x] AUTH-1 · Modelos, revisão 0007, CLI offline, referências por titular, ensaios sintéticos de preservação, integridade e recuperação.
- [x] AUTH-2 · Login, sessões, cookies, CSRF, limitação de abuso e revogação.
  - Evidências de AUTH-2 em [SECURITY.md](SECURITY.md). Na AUTH-2, as 39 operações de domínio ficaram bloqueadas após login.
- [x] AUTH-3 · Autorização de serviços e consultas, CSV e isolamento A/B por operação. Retirada definitiva do backup HTTP.
  - Testes em bases temporárias com login real e dois titulares em [test_isolation.py](../backend/tests/test_isolation.py). Resultados e limites em [Handoff](historico/HANDOFF.md).
- [x] AUTH-4 · Convites, recuperação assistida, auditoria e gestão administrativa.
  - [API e prazos](AUTH.md), [recuperação offline](OPERACAO.md) e [regressão administrativa](../backend/tests/test_management.py). A distribuição de links é manual.
- [x] AUTH-5 · Interface autenticada, ciclo de cache, transição de abas e E2E.
- [x] AUTH-6 · Segurança de implantação, ensaio de restauração, regressão, Docker e revisão final.

A revisão 0007 admite ensaios locais de isolamento via API. A validação sintética AUTH-6 passou. O uso familiar exige certificado e verificação pelo endereço final. A validação em banco real e a publicação necessitam de autorizações próprias. Ver [procedimento](MIGRATION_MULTIUSER.md).

## Histórico das fases locais até 0006

O cronograma abaixo registra a versão anterior à manutenção.

## Fase 0 — Descoberta técnica e fundação

**Objetivo:** criar o esqueleto executável, decisões básicas e ferramentas de qualidade.

Entregas:
- [x] estrutura do repositório;
- [x] backend FastAPI gerenciado por `uv`;
- [x] frontend React + TypeScript + Vite;
- [x] integração de desenvolvimento entre frontend e API;
- [x] SQLite e primeira migração Alembic sem tabelas financeiras;
- [x] lint, format, typecheck e testes mínimos;
- [x] Docker inicial e volume persistente;
- [x] README com comandos.

Aceite:
- [x] aplicação inicia localmente;
- [x] `/health` responde;
- [x] frontend consegue consultar backend;
- [x] container inicia e reinicia sem perder o banco;
- [x] revisão Alembic permanece registrada após reinício; `foreign_keys` é verificada em todas as conexões testadas;
- [x] lockfiles são gerados e adicionados ao índice Git; versões estáveis e compatíveis são verificadas;
- [x] timeout, estratégia de concorrência e eventuais implicações de WAL são documentados;
- [x] verificações de qualidade, testes mínimos e build são executados com resultados registrados;
- [x] nenhum segredo/dado local é versionado.

Validação de 2026-12-23: backend — `uv run pytest` (3 testes), `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` e `uv lock --check`; frontend — `npm run lint`, `npm run format`, `npm run typecheck`, `npm run test` (3 testes) e `npm run build`. Integração real verificada em Chromium via Vite e container, inclusive a 360 px; revisão Alembic e dado sintético preservados após restart e rebuild do container. As portas 8000/5173 estavam ocupadas no ambiente de teste; usadas 18765/15173 e 18088 no host para validação isolada. As fases financeiras ainda não foram implementadas.

## Fase 1 — Preferências, onboarding e base visual

**Objetivo:** criar a primeira experiência e configurações pessoais.

Entregas:
- [x] layout responsivo, navegação e design tokens;
- [x] configuração de locale/moeda/fuso padrão;
- [x] onboarding com dia de recebimento da renda principal e opção de pular;
- [x] formulário de edição dessas preferências;
- [x] categorias padrão e tela de gerenciamento básica.

Aceite:
- [x] o usuário consegue completar ou pular onboarding;
- [x] dia 1–31 é validado e persistido;
- [x] preferência aparece corretamente após reiniciar a aplicação;
- [x] estados vazio/erro/carregamento estão implementados.

Validação de 2026-12-23: testes backend de regras de data, validação, migrações, categorias e proteção de origem; testes frontend de valor monetário, onboarding, validação de dia e erro. Chromium validou o fluxo completo em container e o fluxo de pular/editar pelo proxy Vite, com banco sintético; preferências persistiram após reinício. Subcategorias, contas e recorrência permanecem fora desta fase.

## Fase 2 — Transações essenciais

**Objetivo:** tornar o lançamento manual muito bom.

Entregas:
- [x] modelos de contas e transações;
- [x] criação/edição/exclusão de receita e despesa;
- [x] transferências entre contas;
- [x] aportes e resgates de investimento;
- [x] lista com busca e filtros básicos;
- [x] formulário de lançamento rápido;
- [x] testes de domínio para centavos, transferência e investimentos.

Aceite:
- [x] transação criada aparece imediatamente na lista quando corresponde aos filtros;
- [x] valor permanece exato em centavos;
- [x] transferências não afetam totais de receita/despesa;
- [x] aportes não aparecem como despesa de consumo;
- [x] filtros por período/tipo/categoria funcionam.

Validação de 2026-12-23: `uv run pytest` (9 testes), Ruff, mypy; lint, format, typecheck, Vitest e build do frontend. Em Chromium com banco sintético isolado, foram verificados criação, edição, filtros e exclusão de lançamentos, arquivamento/restauração de conta, os cinco tipos de movimentação, preservação de formulário no erro e largura de 360 px. Lançamentos persistiram após reinício do container. Cartões e faturas continuam na Fase 4.

## Fase 3 — Dashboard e relatórios

**Objetivo:** transformar os registros em compreensão.

Entregas:
- [x] visão mensal e anual;
- [x] receitas, despesas, investimento e resultados com rótulos claros;
- [x] pizza/rosca por categoria;
- [x] gastos por método de pagamento;
- [x] evolução mensal no ano;
- [x] comparação com período anterior quando existir dado;
- [x] drill-down dos gráficos para transações.

Aceite:
- [x] valores do dashboard batem com consultas de referência/testes;
- [x] filtros de mês/ano atualizam todos os componentes;
- [x] gráficos não contam transferências ou investimentos como consumo;
- [x] indicadores por competência são distinguidos das movimentações efetivas de caixa;
- [x] estados sem dados são compreensíveis.

Validação de 2026-12-23. Backend com `uv run --offline --no-sync pytest` (12 testes), `uv run --offline --no-sync ruff check .`, `uv run --offline --no-sync ruff format --check .` e `uv run --offline --no-sync mypy`. Frontend com `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. Os testes da API cobrem exclusões de consumo, competência e caixa em meses diferentes, ano bissexto, períodos vazios e precisão em centavos acima do limite de inteiros seguros do JavaScript. Em Firefox com banco temporário e dados sintéticos, foram verificados filtros mensal/anual, estados vazios, cliques na rosca e nas barras, detalhamento por teclado com retorno de foco e layout a 360 px.

## Fase 4 — Cartões, parcelas e recorrências

**Objetivo:** representar compromissos futuros com regras consistentes.

Entregas:
- [x] cadastro de cartão, fechamento e vencimento;
- [x] compras no crédito e planos de parcelamento;
- [x] faturas/parcelas com status;
- [x] faturas com atribuição histórica persistida e correção explícita; múltiplos pagamentos integrais, parciais e antecipados, sem exceder o saldo devido;
- [x] regras recorrentes para receitas e despesas;
- [x] renda principal opcional com frequência mensal padrão e opções semanal, quinzenal, anual e personalizada; outras rendas recorrentes vinculáveis a contas, inclusive de benefícios com utilização restrita;
- [x] assinaturas com custo mensal/anual equivalente;
- [x] visão de próximos vencimentos com faturas em aberto, lançamentos pendentes e recorrências;
- [x] proteção contra geração duplicada de ocorrências.

Aceite:
- [x] compra parcelada gera parcelas que somam o total;
- [x] pagamentos de fatura não duplicam despesas;
- [x] regra recorrente não duplica ocorrência;
- [x] datas de fim de mês são cobertas por testes;
- [x] compra no dia do fechamento entra no próximo ciclo; mudanças do cartão não alteram faturas existentes;
- [x] pagamentos alteram caixa e passivo uma única vez; correções preservam pagamentos históricos;
- [x] alterações de parcelas futuras mostram impacto e exigem confirmação, preservando parcelas liquidadas.

Validação de 2026-12-23. Backend com `uv run --offline --no-sync pytest` (18 testes), `uv run --offline --no-sync ruff check .`, `uv run --offline --no-sync ruff format --check .` e `uv run --offline --no-sync mypy`. Frontend com `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. Os testes da API cobrem migração aditiva, meses curtos, arredondamento, pagamentos parciais e antecipados, concorrência, correção de fatura, cancelamento de parcela futura e idempotência de ocorrências. Em Firefox, com dados sintéticos, foram verificados cadastro de cartão, compra parcelada, pagamento parcial antecipado, assinatura em conta e cartão, confirmação, totais consolidados e layout a 360 px.

## Fase 5 — Planejamento e simulação

**Objetivo:** prever o efeito de uma compra.

Entregas:
- [x] projeção base de receitas/despesas/compromissos;
- [x] uso da data de recebimento da renda principal;
- [x] simulador à vista e parcelado;
- [x] comparação cenário atual x cenário com compra;
- [x] salvar/renomear/excluir cenários;
- [x] converter cenário em lançamento real mediante confirmação explícita e proteção contra duplicação acidental;
- [x] explicação de premissas e alertas informativos.

Aceite:
- [x] simular não cria nem altera transação real;
- [x] projeção considera recorrências e parcelas futuras;
- [x] comparação usa as mesmas premissas nos dois cenários;
- [x] projeção identifica dados ausentes e apresenta totais parciais;
- [x] compromissos vencidos entram uma única vez na data de referência pelo saldo restante, destacados sem alterar registros reais;
- [x] conversão confirmada não duplica lançamentos; simulação isolada nunca altera dados financeiros reais.

Validação de 2026-12-23. Backend com `uv run --offline --no-sync pytest` (23 testes), `uv run --offline --no-sync ruff check .`, `uv run --offline --no-sync ruff format --check .` e `uv run --offline --no-sync mypy`. Frontend com `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. Os testes verificam saldo de partida, parcelas e renda no fim do mês, faturas parcialmente pagas, vencidos, comparação com a mesma base e separação entre hipótese e lançamento. Em Firefox com dados sintéticos, foram exercitados horizontes, simulação à vista e parcelada, comparação de cenário salvo, confirmação explícita e layout a 360 px.

## Fase 6 — Robustez, backup e polimento

**Objetivo:** preparar para uso diário contínuo.

Entregas:
- [x] exportação CSV;
- [x] backup e restauração documentados;
- [x] revisão de acessibilidade e mobile;
- [x] testes E2E de lançamento, faturas, recorrências, planejamento e downloads;
- [x] revisão de segurança para aplicação local;
- [x] exportação com consultas em lotes e liberação da leitura antes do download;
- [x] documentação final de instalação Docker.

Aceite:
- [x] backup é restaurável em instalação limpa;
- [x] exportação CSV abre corretamente em planilha;
- [x] fluxos principais passam E2E;
- [x] aplicação continua funcional após rebuild/restart;
- [x] limitações de segurança do modo sem autenticação estão destacadas.

Validação de 2026-12-23. Backend com `uv run --offline --no-sync pytest` (26 testes), `uv run --offline --no-sync ruff check . ../e2e`, `uv run --offline --no-sync ruff format --check . ../e2e` e `uv run --offline --no-sync mypy`. Frontend com `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. A suíte `uv run --offline --no-sync pytest ../e2e -q` passou com quatro testes no Firefox, usando a compilação de produção, bancos temporários, navegação por teclado e telas a 360 px. O comando `python3 e2e/docker_smoke.py` verificou, em Docker Engine 29.10.2, build sem banco ou arquivos de ambiente, usuário não-root, healthcheck, porta no loopback, reinício, rebuild com recriação e restauração em volume novo. O CSV sintético baixado no navegador foi aberto e conferido no LibreOffice Calc.

## Revisão de UX das tarefas frequentes

- [x] auditoria no navegador com evidência dos fluxos;
- [x] correções P1 e regressões de lançamento, categoria, busca, análise, assinatura e planejamento;
- [x] validação final com 26 testes backend, 4 frontend e 6 E2E, verificações de qualidade e build.

A lista priorizada, medições antes e depois e itens P2 pendentes estão em [UX_AUDITORIA.md](historico/UX_AUDITORIA.md).

## Auditoria de domínio financeiro

- [x] revisar código, schema, migrações e testes contra `DATA_MODEL.md`;
- [x] corrigir reprodução de conversões indevidas, reutilização de IDs de lançamento e confirmação de ciclo divergente;
- [x] validar preservação e falha de backup em migração sintética, reconciliação de 24 meses e distribuição em centavos;
- [x] executar 34 testes de backend, 4 de frontend e 6 E2E no Firefox, além das verificações de qualidade e build.

Ver [relatório de riscos e regressões](historico/QA_DOMINIO_FINANCEIRO.md) para severidades e pendências médias.

## Priorização

**P0:** lançamento simples, categorias, visão mensal, cálculos corretos, persistência.

**P1:** visão anual, métodos de pagamento, investimentos separados, dia do salário, recorrências, cartão/parcelas, planejamento.

**P2:** refinamentos visuais, cenários múltiplos avançados, tags, atalhos de teclado, importação CSV, tema escuro.

Não implementar P2 antes de P0 estar estável.

## Definição de pronto por funcionalidade

- Fluxo feliz implementado.
- Validações e erros tratados.
- Loading/empty/error/success tratados na UI.
- Testes de domínio/API/UI adequados.
- Layout responsivo e teclado revisados.
- Regras e decisões documentadas.
- Nenhum mock silencioso substitui persistência real.
- README/ROADMAP atualizados.

## Correção de compras no crédito

Em Cartões e faturas, cada item oferece Editar compra. A edição altera descrição, categoria e total da compra inteira. A prévia apresenta valores anteriores e novos por parcela, com vencimentos, antes da confirmação explícita. O restante em centavos segue a distribuição pelas primeiras parcelas.

Cartão, data, quantidade de parcelas, IDs e faturas atribuídas são preservados, inclusive parcelas movidas manualmente. Compras com parcelas canceladas ou com qualquer pagamento alocado são bloqueadas para preservar histórico. A categoria atual arquivada pode ser mantida. Uma nova categoria deve ser uma despesa ativa do titular.

GET /api/v1/credit/purchases/{id}, POST /api/v1/credit/purchases/{id}/preview e PUT /api/v1/credit/purchases/{id} exigem sessão e propriedade. A gravação usa BEGIN IMMEDIATE, recalcula o impacto confirmado e rejeita alterações concorrentes. A prévia não grava dados. Após salvar, o frontend atualiza consultas financeiras. A edição não modifica a regra recorrente ou o cenário que originou a compra.

Validação da edição de crédito em 2026-12-29 concluída. Passaram 121 testes de backend com uv run --offline --no-sync pytest -q -p no:cacheprovider --tb=short tests, 11 testes de frontend com npm test e 13 E2E Firefox com pytest ../e2e. Build, lint, formatação, Ruff e mypy passaram. Os sete testes novos de API cobrem centavos, prévia sem escrita, confirmação adulterada, propriedade A/B, categoria de outro titular, pagamentos posteriores à prévia, cancelamentos, confirmações concorrentes, atribuição manual de fatura e categoria atual arquivada. O E2E verifica edição, persistência após recarga e bloqueio após pagamento. Os dados usados são sintéticos. A funcionalidade não exige migração.

## Preparação para publicação pública

- [x] README com instalação Docker em banco novo e criação offline do administrador.
- [x] Documentação técnica e operacional reunida em docs, com índice.
- [x] Notas pessoais retiradas e regras de exclusão de dados privados ampliadas.
- [x] Guia de operação, desenvolvimento e análise de SaaS EC2/EKS.
- [x] Regressão com 121 testes backend, 11 frontend, build, lint, format, typecheck, Ruff e mypy.
- [x] Docker com volume sintético, persistência, rebuild e restauração validados.
- [x] Definir licença MIT de distribuição.
- [ ] Configurar os controles do repositório GitHub.

A revisão de publicação não reexecutou a suíte Firefox. A última execução de edição de crédito, registrada acima, passou com 13 E2E. A busca local por padrões de chaves, tokens e notas de sessão não encontrou ocorrências na árvore publicável revisada. Essa busca não equivale a uma auditoria exaustiva de segredos.

## Identidade visual e sinais de lançamentos

- [x] Ícone original de carteira verde com moeda, integrado à entrada e ao menu.
- [x] Favicon PNG 32×32, ícone PNG 256×256 e suporte no build Docker.
- [x] Receita com sinal de mais verde e despesa com menos vermelho, ambos com contorno preto, no seletor e na lista.
- [x] Radios nativos com foco visível e rótulos textuais.
- [x] Validação desktop e 360 px, 14 E2E e rechecagem final de cores e teclado.
- [x] npm test com 11 testes, npm run lint, npm run format, npm run typecheck, npm run build, Ruff e teste Docker de ícones, persistência e restauração.

As verificações usaram dados sintéticos. O backend financeiro não foi alterado. A origem da imagem e o prompt estão em IDENTIDADE_VISUAL.md.

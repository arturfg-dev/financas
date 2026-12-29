# Registro de decisões (ADR leve)

## AUTH-3 · Domínio por titular

**2026-12-25 · Autorização na transação de domínio.** Os totais e o CSV podem divulgar dados mesmo quando os IDs diretos têm validação. Escolhemos consultas explícitas com titular obrigatório e um segundo filtro ORM para relacionamentos, aliases e agregações. Depender apenas de filtros automáticos deixaria SQL textual e consultas Core fora da garantia. Depender só de filtros locais facilitaria omissões ao adicionar relatórios. O SQLite continua com as chaves compostas da 0007 e validação de referências na mesma transação da mutação. O custo é uma verificação adicional da sessão por operação e serialização das escritas. O backup global migrou para a CLI porque inclui credenciais e dados de todos os usuários. [Contrato](AUTH.md) e [regressão de isolamento](../backend/tests/test_isolation.py).

Use este arquivo para registrar decisões de produto, arquitetura ou domínio que afetem mais de uma parte da aplicação. Uma decisão deve ter data, contexto, escolha, alternativas consideradas e consequência.

## D-001 — Aplicação local-first e single-user

- **Status:** aceita
- **Contexto:** primeira versão voltada ao uso pessoal, com dados financeiros privados.
- **Decisão:** não implementar cadastro público nem sincronização em nuvem. Persistir no SQLite local e disponibilizar via Docker com porta vinculada a localhost por padrão.
- **Consequência:** reduz complexidade inicial; acesso remoto não deve ser habilitado sem autenticação, HTTPS e revisão de segurança.

## D-002 — Stack web

- **Status:** aceita
- **Decisão:** backend Python com `uv`, FastAPI, SQLAlchemy 2.x, Alembic e SQLite; frontend React + TypeScript + Vite, React Router, TanStack Query, Tailwind CSS e shadcn/ui.
- **Consequência:** monólito modular, uma API HTTP e um banco local. Conferir versões estáveis e compatibilidade no início da implementação.

## D-003 — Valores monetários em centavos inteiros

- **Status:** aceita
- **Decisão:** persistir valores como inteiro em centavos (`amount_minor`), nunca `float`.
- **Consequência:** regras de divisão, parcelas, taxas e arredondamento precisam de implementação explícita e testes.

## D-004 — Separar consumo, investimento e transferência

- **Status:** aceita
- **Decisão:** receitas, despesas de consumo, aportes/resgates e transferências são tipos de movimentação distintos. Transferências não são receita/despesa; investimentos não são consumo.
- **Consequência:** dashboards devem apresentar os indicadores separadamente e explicar o resultado/fluxo de caixa usado.

## D-005 — Cartão de crédito sem dupla contagem

- **Status:** aceita como regra de domínio; detalhes operacionais devem ser fechados na Fase 4
- **Decisão:** compra no cartão é registrada uma única vez; pagamento da fatura liquida o passivo e não cria nova despesa.
- **Consequência:** modelar compra/parcela e liquidação de fatura separadamente. Cobrir fechamento, vencimento e fim de mês com testes.

## D-006 — Localização inicial

- **Status:** aceita
- **Decisão:** idioma `pt-BR`, moeda padrão `BRL` e timezone `America/Sao_Paulo`.
- **Consequência:** formatar datas e dinheiro para o Brasil; armazenar datas civis como `date` e instantes como timestamps timezone-aware.

## D-007 — Atribuição de compra à fatura

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** compra no dia do fechamento e relação entre vencimento e fechamento geram ambiguidade.
- **Decisão:** calcular a fatura de referência por `(ano, mês)` do vencimento. Compra com `transaction_date <= closing_day` do mês M entra na fatura que fecha no mês M; compra após o fechamento entra na fatura seguinte. Para o vencimento, se `due_day > closing_day` (ou igual), vence no mesmo mês do fechamento; se `due_day < closing_day`, vence no mês seguinte. Dias inexistentes usam o último dia do mês. Valores calculados no domínio a partir dos dados do cartão, sem persistir a fatura derivada.
- **Consequência:** regra determinística e testável; como o cálculo é derivado, mudar a regra ou os dias do cartão não corrompe dados, apenas recalcula. Alterar fechamento/vencimento exige aviso de que parcelas futuras mudam de mês.

## D-008 — Base temporal dos relatórios mensais

- **Status:** substituída pela D-028 e pelas definições de relatório em `DATA_MODEL.md`; texto histórico abaixo não é regra vigente.
- **Contexto:** `DATA_MODEL.md` recomenda competência da parcela/fatura para cartão, mas não fecha os demais tipos.
- **Decisão:** o dashboard mensal usa competência: `transaction_date` para receitas, despesas à vista e parcelas (competência da parcela); `settled_at` não define o mês. Previsões (`planned`, `pending`, ocorrências `forecast`) ficam fora dos totais realizados. Uma visão por data de pagamento fica fora da v1.
- **Consequência:** um único rótulo e uma única consulta de referência para todos os totais; não há seletor de base temporal na v1.

## D-009 — Pagamento de fatura e passivo do cartão

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** pagar a fatura não pode duplicar despesa nem ser confundido com compra.
- **Decisão:** compras de cartão são transações `expense` com `credit_card_id`, sem conta bancária debitada na compra. A fatura é uma entidade derivada (cartão + mês de vencimento) e seu pagamento é um evento de liquidação (`invoice_payment`) que debita a conta de origem e quita a fatura, sem `kind=expense` e sem entrar em relatórios de consumo. Saldo consolidado de contas ignora compras de cartão até o pagamento da fatura.
- **Consequência:** o passivo do cartão aparece separado do saldo das contas; o pagamento não duplica despesas; a conciliação de fatura completa pode ser adicionada depois sem mudar o modelo dos itens.

## D-010 — Fim de mês em recorrências e renda principal

- **Status:** proposta
- **Decisão:** regras recorrentes guardam o dia desejado original (âncora). Se o dia não existir no mês de destino, usar o último dia do mês; no mês seguinte volta-se à âncora (dia 31 em fevereiro vira 28/29, mas em março volta a 31). A mesma regra vale para renda principal e dias de cartão.
- **Consequência:** preserva a intenção do usuário sem "deriva" para o dia 28; testes cobrem ano bissexto e meses de 30/31 dias.

## D-011 — Saldo inicial e saldo de contas

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Decisão original:** saldo de conta é sempre derivado: `opening_balance_minor` + movimentações liquidadas da conta (transferências, receitas/despesas liquidadas, aportes/resgates, pagamentos de fatura). Não persistir saldo atual nem oferecer conciliação de extrato na v1. Ajustes manuais de saldo são feitos criando uma transação de ajuste com descrição própria, não editando o saldo inicial sem confirmação.
- **Consequência:** elimina divergência entre saldo armazenado e lançamentos; se o volume exigir cache, adicionar com testes de reconciliação.

## D-012 — Projeção de caixa: linhas e datas

- **Status:** proposta
- **Decisão:** a projeção usa data de caixa: renda principal e recorrências na data prevista (com fim de mês da D-010), parcelas de cartão na data de vencimento da fatura, despesas pendentes em `due_date` (ou `transaction_date` se ausente). Cada linha carrega sua origem (confirmado/previsto) e o cálculo nunca grava transações. Cenário com compra reaproveita exatamente as linhas do cenário base e só acrescenta o item simulado.
- **Consequência:** comparativo base x compra é auditável; dados ausentes (sem renda configurada, sem saldo inicial) são exibidos como premissas faltantes, não como zero silencioso.

## D-013 — Exclusão de transações e integridade de parcelas

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Decisão original:** transações comuns são excluídas com confirmação explícita (sem soft delete na v1). Excluir uma parcela ou um plano de parcelamento exige escolha: excluir somente parcelas futuras ou o plano inteiro, preservando parcelas já liquidadas; nunca alterar ocorrências recorrentes já confirmadas ao editar a regra. Não implementar "desfazer exclusão" na v1.
- **Consequência:** menos estado oculto; exclusões são auditáveis pelo usuário no momento da confirmação e os relatórios refletem imediatamente.

## D-014 — Status, realizado e pendente

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** `DATA_MODEL.md` usa `settled` como realizado, mas compras de cartão são realizadas na competência mesmo antes do pagamento da fatura.
- **Decisão:** `realizado` inclui apenas `status=settled`. `planned`, `pending` e `cancelled` ficam fora dos totais realizados e aparecem como compromissos/previsão. Lançamento comum imediato nasce `settled`. Compra de cartão nasce `settled` (despesa confirmada) com `settled_at` nulo; o pagamento da fatura é evento separado (D-009/D-016) e não altera o status da compra. `cancelled` nunca entra em total algum.
- **Consequência:** o dashboard mensal não depende de a fatura já ter sido paga; liquidação de caixa é controlada por `settled_at`/pagamento de fatura e pelo saldo derivado (D-011).

## D-015 — Competência de parcelas e vencimentos

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** `installment_plans` e `planning_items` preveem `first_due_date`, mas compras no cartão já tinham vencimento derivado pela D-007.
- **Decisão:** no cartão, a fatura de cada parcela é sempre derivada pela D-007 (a partir da data da compra); a data de competência/lançamento de cada parcela é a data de vencimento da sua fatura, e as parcelas seguintes avançam um mês mantendo a âncora do dia de vencimento (D-010). A data original da compra fica no plano. Para parcelamentos sem cartão, `first_due_date` é obrigatória e define as datas mensais das parcelas com a mesma regra de âncora. Entrada/sinal, se existir, é uma transação separada e o valor restante é o parcelado.
- **Consequência:** dashboard mensal, projeção e faturas usam o mesmo vencimento derivado; `first_due_date` de cartão é apenas exibição/derivada e não pode divergir da D-007.

## D-016 — Pagamento de fatura na v1

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** a D-009 definia o evento, mas o `DATA_MODEL.md` ainda não tinha tabela para ele nem regra de pagamento parcial.
- **Decisão:** criar `credit_card_invoice_payments` (`credit_card_id`, mês de referência da fatura, `amount_minor`, `account_id`, `paid_at`), com unicidade por cartão e mês de fatura. Na v1 o pagamento é da fatura inteira, não cria transação `expense` e não entra em relatórios de consumo. Pagamento parcial ou antecipado fica fora da v1. Editar compra/cartão que altere uma fatura já paga exige confirmação explícita e não altera o pagamento registrado automaticamente.
- **Consequência:** evita dupla contagem e pagamento duplicado; faturas pagas funcionam como registro imutável para conciliação.

## D-017 — Recorrências: previsão sob demanda

- **Status:** proposta
- **Decisão:** ocorrências `forecast` não são persistidas. Calcula-se a previsão sob demanda para o horizonte pedido. Persistem-se apenas ocorrências acionadas (`confirmed`, `skipped`, `cancelled`), com o índice único `(recurring_rule_id, scheduled_date)`. Confirmar cria a transação e a ocorrência na mesma operação. Editar a regra afeta apenas datas futuras não acionadas. Se o valor esperado for nulo, a projeção mostra lacuna/premissa faltante, nunca zero. Custo mensal/anual de assinatura é estimado com `Decimal` e arredondamento explícito.
- **Consequência:** evita inflar o banco com previsões e elimina duplicação; a projeção continua somente leitura.

## D-018 — Renda principal como recorrência especial

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Contexto:** RF-11 pede frequência e data de início, ausentes em `user_settings`; RF-09 já prevê recorrência com idempotência.
- **Decisão:** a renda principal é representada por uma regra recorrente mensal marcada como renda principal (no máximo uma ativa), sincronizada com as configurações de dia, valor e nome. A projeção usa o mesmo motor das recorrências (D-010/D-017); converter em receita real confirma a ocorrência e vincula a transação, evitando soma da previsão com a receita criada. Frequência diferente de mensal fica para depois.
- **Consequência:** um único mecanismo de projeção e idempotência; configuração continua editável no onboarding/configurações.

## D-019 — Investimentos como fluxo de caixa

- **Status:** proposta
- **Decisão:** na v1 `investment_contribution` e `investment_withdrawal` registram apenas fluxo de caixa, exigem `account_id` (conta de caixa debitada/creditada), não usam categoria e não controlam posição, cotas, rendimento ou saldo de investimento. Resgates não são limitados por posição inexistente. Aporte/resgate liquidado altera o saldo da conta e aparece separado do consumo; aporte líquido = aportes − resgates.
- **Consequência:** patrimônio de investimentos fora da v1; cálculos de consumo permanecem limpos.

## D-020 — Campos obrigatórios por tipo e moeda única

- **Status:** proposta
- **Decisão:** `amount_minor > 0` e `currency` igual à moeda configurada (`BRL` na v1; outras moedas rejeitadas). Receita/despesa: `transaction_date` obrigatória; `account_id` obrigatória exceto compra no crédito (onde `account_id` é nula e `credit_card_id` obrigatório com método `credit`); categoria opcional ("Sem categoria"). Transferência: origem e destino obrigatórios e distintos, sem categoria/cartão. Investimento: `account_id` obrigatório, sem categoria/cartão. Validações também no domínio/banco quando viável.
- **Consequência:** evita lançamentos ambíguos e impede mistura de moedas fora de escopo.

## D-021 — Data de referência e duplicidade na projeção

- **Status:** substituída pela D-028; texto histórico abaixo não é regra vigente.
- **Decisão original:** a projeção parte do saldo derivado das contas na data de referência (hoje em `America/Sao_Paulo`), considerando apenas movimentações liquidadas; o passivo de cartão não entra no saldo das contas. O horizonte começa no mês corrente. Entram uma única vez: transações `pending`/`planned` (na data de caixa da D-012), parcelas de cartão ainda não pagas (no vencimento da fatura), recorrências previstas e renda principal não confirmada. Uma ocorrência confirmada substitui sua previsão. Falta de renda, saldo inicial ou conta é exibida como premissa faltante, nunca como zero silencioso.
- **Consequência:** cenário base e cenário com compra compartilham exatamente as mesmas linhas, mudando apenas o item simulado.

## D-022 — Onboarding e configuração única

- **Status:** proposta
- **Decisão:** `user_settings` tem uma única linha (`id=1`) criada pela migração `0002`, com indicador de onboarding concluído/pulado persistido. Pular onboarding não bloqueia o uso e as preferências podem ser editadas depois. Categorias iniciais são semeadas uma única vez e arquivadas em vez de apagadas. Subcategorias, quando implementadas, terão um nível e tipo herdado do pai.
- **Consequência:** primeiro acesso determinístico e sem estado escondido no frontend.

## D-023 — Backup e restauração

- **Status:** aplicada na Fase 6
- **Decisão:** backup usa a API de backup online do SQLite (ou `VACUUM INTO`) para gerar arquivo consistente mesmo com WAL, salvo em `data/backups/` com timestamp; a interface informa o caminho e permite baixar. Restauração na v1 é offline e documentada. O comando valida o backup e a revisão de migração, preserva uma nova cópia do banco anterior, verifica se não restaram arquivos auxiliares ativos e substitui o arquivo por renomeação no mesmo volume.
- **Consequência:** evita backup corrompido; restauração exige parada controlada, sem risco de sobrescrita em execução.

## D-024 — Exclusão de transação ligada a ocorrência

- **Status:** proposta
- **Decisão:** excluir uma transação confirmada de recorrência marca a ocorrência como `cancelled` (não volta a `forecast`), impedindo regeneração automática. Alteração ou cancelamento de parcela/plano segue a D-028 e preserva pagamentos históricos. Exclusões comuns são definitivas na v1.
- **Consequência:** não há ressurgimento inesperado de lançamentos excluídos.

## D-025 — Base técnica de execução da Fase 0

- **Status:** aceita, com WAL sujeito a avaliação e teste.
- **Decisão:** usar `npm` no frontend e Python estável 3.12+ com `uv`; desenvolvimento com Vite proxy para `/api`; produção com FastAPI servindo o build estático e um único worker Uvicorn. SQLite com `PRAGMA foreign_keys=ON` por conexão, timeout de bloqueio documentado e migrações controladas sem substituir banco existente. O frontend converte entrada monetária diretamente para centavos inteiros (sem `float`) e envia `amount_minor`. Datas civis em `date` e timestamps em UTC.
- **Consequência:** ambiente local simples e reproduzível; escrita concorrente limitada, adequada ao uso single-user.

## D-026 — Versões resolvidas na Fase 0

- **Status:** aplicada na Fase 0; lockfiles registram as versões instaladas.
- **Contexto:** conferir versões estáveis atuais e compatíveis no início da implementação (D-002).
- **Decisão:** na Fase 0, verificar documentação oficial e escolher versões estáveis, compatíveis e oficialmente suportadas; versões experimentais exigem justificativa. Instalar as dependências e versionar `backend/uv.lock` e `frontend/package-lock.json`.
- **Histórico:** foram anteriormente afirmadas como instaladas e verificadas, sem evidência no repositório: Python 3.12.16, `python:3.12-slim`, uv 0.14.0, FastAPI 0.168.4, SQLAlchemy 2.1.10, Alembic 1.20.1, Uvicorn 0.58.0, Pydantic Settings 2.16.4, Node 24, React 19.3.1, Vite 8.4.5, TypeScript 7.1.2, React Router 8.5.5, TanStack Query 5.108.9, Tailwind 4.3.5 e shadcn/ui. Essa lista não é decisão vigente.
- **Consequência:** os lockfiles, após gerados, registram a resolução efetiva; atualizações exigem nova verificação e execução de testes/build.
- **Resolução inicial:** Python 3.12.16, uv 0.14.0, FastAPI 0.168.4, SQLAlchemy 2.1.10, Alembic 1.20.1, Uvicorn 0.58.0; Node 24.24.0, React 19.3.1, Vite 8.4.5, TypeScript 6.0.3, React Router 7.18.8, TanStack Query 5.108.9 e Tailwind 4.3.5. Demais versões constam dos lockfiles.

## D-027 — Migração inicial sem modelo financeiro

- **Status:** aceita
- **Contexto:** a Fase 0 exige SQLite e uma primeira migração, mas as entidades e regras financeiras pertencem às fases seguintes.
- **Decisão:** criar na Fase 0 uma revisão Alembic inicial sem tabelas de domínio e verificar a persistência pela versão da migração no banco, inclusive após reiniciar o container.
- **Alternativa considerada:** antecipar tabelas financeiras apenas para testar a persistência.
- **Consequência:** a fundação é verificável sem antecipar decisões de domínio; as tabelas de produto serão introduzidas nas fases correspondentes.

## D-028 — Consolidação financeira e de produto

- **Data:** 2026-12-23.
- **Status:** aceita; substitui D-007, D-008, D-009, D-011, D-013, D-014, D-015, D-016, D-018 e D-021 onde conflitarem.
- **Contexto:** decisões aprovadas antes da Fase 0 para evitar alterações históricas e dupla contagem.
- **Decisão:** persistir a atribuição de compras e parcelas às faturas e preservar as datas originalmente aplicadas; alterações do cartão afetam novas compras e novas faturas, não registros existentes. No dia do fechamento, a compra entra no próximo ciclo; meses curtos usam o último dia válido sem perder a âncora. Correção histórica é explícita, apresenta impacto e mantém pagamentos consistentes.
- **Faturas:** múltiplos pagamentos integrais, parciais ou antecipados de valores já devidos, com valor, data efetiva e conta; débito em caixa e redução do passivo, nunca nova despesa. Saldo em aberto e status são derivados; bloquear pagamento acima do saldo. Juros rotativos, renegociação e financiamento não fazem parte do escopo inicial.
- **Parcelas e investimentos:** preservar total e data da compra, soma exata em centavos, parcelas liquidadas e pagamentos históricos. Alterar ou cancelar parcelas futuras não liquidadas exige mostrar impacto e confirmar. Aportes/resgates são fluxos de caixa separados; não representam consumo/receita operacional nem posição investida. Não criar tipo de ajuste sem especificação e aprovação.
- **Renda e recorrência:** renda principal é opcional, mensal por padrão e configurável como semanal, quinzenal, anual ou personalizada; outras rendas recorrentes podem ser vinculadas a contas, inclusive de benefícios com utilização restrita. Confirmação substitui previsão, ocorrências são idempotentes e histórico confirmado é preservado.
- **Projeção:** usar datas de caixa e saldo disponível; compromissos vencidos não pagos entram uma única vez na data de referência, destacados como atrasados e apenas pelo saldo restante, sem alterar a data original ou criar liquidação. Dados desconhecidos são indicados como lacunas. Cenários não alteram dados reais; conversão exige confirmação e proteção contra duplicidade.
- **Alternativas consideradas:** recalcular faturas com o cartão atual; limitar pagamentos a uma quitação integral; limitar renda principal à frequência mensal; desconsiderar atrasos. Rejeitadas por prejudicar histórico ou não atender aos requisitos aprovados.
- **Consequência:** `SPEC.md` e `DATA_MODEL.md` definem os requisitos operacionais; detalhes ainda não especificados devem ser resolvidos antes de implementar a respectiva fase, sem antecipar funcionalidades.

## D-029 — Detalhes da fundação implementada

- **Data:** 2026-12-23.
- **Status:** aceita.
- **Contexto:** escolhas reversíveis necessárias para executar e testar a Fase 0.
- **Decisão:** usar `FINANCE_DB_PATH` para o arquivo SQLite, com timeout de 5 segundos e `foreign_keys` por conexão. Não ativar WAL: o modo padrão atende à fundação single-user; reavaliar mediante necessidade, testes e documentação. Migrações rodam explicitamente no desenvolvimento e antes do servidor no container. O proxy Vite aceita `VITE_API_TARGET` para contornar portas ocupadas.
- **Dependências:** TypeScript 6.0 foi escolhido porque a versão 7 não satisfazia o intervalo suportado pelo `typescript-eslint` consultado. HTTPX2 substitui HTTPX nos testes por ser o cliente suportado pelo TestClient atual do Starlette; não integra a imagem de produção.
- **Segurança:** validar `Host` com `TrustedHostMiddleware`, não configurar CORS permissivo e manter a porta publicada somente em localhost. A proteção de `Origin` foi implementada na Fase 1 antes das rotas de escrita, conforme D-030. Isso não substitui autenticação ou revisão de segurança.
- **Alternativas consideradas:** WAL já na fundação e dependências mais recentes incompatíveis. Rejeitadas por complexidade sem benefício demonstrado e incompatibilidade, respectivamente.
- **Consequência:** fundação simples; concorrência de escrita limitada pelo SQLite. `VITE_API_TARGET` é apenas de desenvolvimento.

## D-030 — Preferências e categorias da Fase 1

- **Data:** 2026-12-23.
- **Status:** aceita.
- **Contexto:** a primeira configuração precisa distinguir ausência de escolha e renda sem dia fixo, sem antecipar recorrências.
- **Decisão:** persistir estados de dia `unset`, `fixed` e `irregular` e de onboarding `new`, `completed` e `skipped`; valores opcionais de renda são inteiros em centavos. Idioma, moeda e fuso são os padrões aprovados, sem suporte a escolhas adicionais nesta fase. A migração insere preferências e categorias iniciais uma única vez; exclusão de categoria é substituída por arquivamento reversível.
- **Segurança:** escritas exigem `Origin` exatamente igual ao esquema e `Host`; o proxy Vite preserva o host original. Requisições sem `Origin` são recusadas para escritas. Proteção não substitui autenticação.
- **Alternativas consideradas:** não distinguir dia irregular de configuração adiada; recriar categorias a cada acesso; permitir escritas sem `Origin`. Rejeitadas por perda de intenção, duplicação e segurança.
- **Consequência:** recorrência e projeção permanecem para fases posteriores; clientes HTTP locais de escrita precisam enviar `Origin`.

## D-031 — Contas e lançamentos comuns da Fase 2

- **Data:** 2026-12-23.
- **Status:** aceita.
- **Contexto:** registrar movimentações comuns sem antecipar o modelo de fatura da Fase 4.
- **Decisão:** saldo inicial nulo significa desconhecido; se informado, corresponde ao início da data de referência. O saldo atual é derivado das movimentações liquidadas até hoje, sem incluir previsões. Alterar o saldo/data exige confirmação; a nova data não pode deixar lançamentos liquidados anteriores a ela. Uma transferência é uma única movimentação com origem e destino distintos.
- **Datas e totais:** a data efetiva de liquidação da Fase 2 é uma data civil, sem inventar horário; por padrão coincide com a data do lançamento e pode ser alterada. Previsto, pendente e cancelado não afetam caixa nem os totais liquidados da lista. Aportes e resgates são separados; cartão e pagamento de fatura não são implementados.
- **Privacidade:** os comandos Uvicorn documentados e do container desativam o log de acesso, pois buscas por descrição são enviadas em parâmetros de URL.
- **Alternativas consideradas:** tratar saldo desconhecido como zero; editar saldo sem confirmação; criar duas transações independentes para transferência. Rejeitadas por risco de erro ou inconsistência.
- **Consequência:** usuários podem cadastrar contas sem saldo conhecido; faturas e distinção entre despesa confirmada no cartão e pagamento ficam para a Fase 4.

## D-032 — Relatórios de movimentos comuns

- **Data:** 2026-12-23.
- **Status:** adotada para a Fase 3; sujeita à evolução do modelo de cartões.
- **Decisão:** calcular no backend a competência pela data do lançamento e o caixa pela data de liquidação, incluindo apenas movimentos comuns liquidados nos resultados realizados. Previstos e pendentes são separados. Valores são transmitidos como strings de centavos e gráficos usam proporções inteiras normalizadas.
- **Motivo:** distinguir ocorrência de liquidação e preservar a precisão monetária sem antecipar o modelo de confirmação e faturas da Fase 4.
- **Interação:** os gráficos e as tabelas usam os mesmos agrupamentos do backend. Os botões das tabelas permitem abrir os lançamentos com teclado. O foco segue para o título do detalhamento e retorna ao botão acionado ao fechar.

## D-033 — Ciclos persistidos, parcelas e pagamentos

- **Decisão:** identificar a fatura pelo cartão e mês de fechamento. A competência é o mês do vencimento persistido. Compras estritamente anteriores ao fechamento efetivo entram naquele ciclo. Compras no fechamento ou depois entram no seguinte. Dias inexistentes são limitados ao último dia válido, recalculado a cada mês a partir do dia configurado.
- **Primeiro vencimento:** usar o mês de fechamento se o dia configurado de vencimento for maior que o de fechamento e o vencimento ajustado ainda for posterior ao fechamento. Nos demais casos, usar o mês seguinte com o dia de vencimento configurado. As próximas parcelas ocupam ciclos de fechamento consecutivos. Se o ciclo já tiver fatura, prevalecem suas datas persistidas, inclusive para decidir o corte da compra naquele ciclo.
- **Exemplo:** para fechamento 30 e vencimento 31, uma compra em 27/02/2025 entra no ciclo que fecha em 28/02 e vence em 31/03. Uma compra em 28/02 entra no ciclo que fecha em 30/03 e vence em 31/03. As faturas continuam distintas pelo ciclo de fechamento.
- **Parcelamento:** dividir em centavos inteiros e distribuir o resto pelas primeiras parcelas. Uma compra à vista no crédito é um plano de uma parcela. Registrar as parcelas como itens de consumo do cartão, com data original preservada no plano.
- **Pagamento:** alocar os pagamentos pela ordem dos itens incluídos na fatura e preservar essa alocação. Itens com qualquer centavo alocado ficam protegidos de alterações de valor, cancelamento ou mudança de fatura. Correções de itens sem alocação exigem prévia e confirmação. Serializar escritas financeiras com uma transação SQLite iniciada em modo imediato.

## D-034 — Recorrências, assinaturas e renda principal

- **Decisão:** prever ocorrências sob demanda. Personalizada significa intervalo fixo entre 1 e 365 dias. Mensal e anual mantêm o dia de início como âncora, com ajuste pelo último dia válido. Para renda principal mensal, uma data de início e o dia configurado determinam a primeira ocorrência. Renda sem dia fixo pode permanecer sem regra automática.
- **Confirmação:** persistir uma ocorrência por regra e data. O lançamento comum ou plano da cobrança no crédito é criado na mesma transação. Excluir o lançamento mantém a ocorrência cancelada. Mudanças de configuração atuam a partir da data da edição e mantêm as ocorrências já confirmadas, puladas ou canceladas. A ação de configurar renda principal na tela de recorrências usa as preferências como valores iniciais para criar a regra.
- **Assinaturas:** anualizar semanal e quinzenal com 52 e 26 cobranças por ano. Frequência personalizada usa 365 dividido pelo intervalo. Mensal usa 12 e anual usa 1. Calcular equivalências com Decimal, arredondando cada resultado ao centavo com ROUND_HALF_UP. Valores variáveis são apresentados como estimativas.
- **Conta de benefícios:** identificar o tipo na conta. Adotar vínculo explícito sem impor regras de elegibilidade de gastos.

## D-035 — Comparação de caixa e conversão de cenários

- **Referência:** a projeção abre com o saldo apurado em hoje no fuso `America/Sao_Paulo`. O horizonte de 3, 6 ou 12 meses inclui o mês corrente. Liquidações até a referência são mostradas como contexto e já estão no saldo inicial. Todos os cenários usam os mesmos movimentos de base na mesma transação de leitura.
- **Compromissos:** lançamentos pendentes ou previstos usam vencimento ou data de lançamento. Faturas entram uma vez pelo saldo nominal menos pagamentos efetuados até a referência. Compromissos vencidos são deslocados para a referência apenas na projeção. Recorrências não confirmadas são estimadas a partir da referência. A cobrança recorrente no crédito usa o vencimento previsto da fatura e cede lugar à fatura real após confirmação.
- **Disponibilidade:** agregar contas sem restrição, inclusive arquivadas. Mostrar contas de uso restrito em separado, sem presumir elegibilidade. Transferências internas ao conjunto têm efeito zero, e transferências entre conjuntos alteram o caixa disponível sem serem rotuladas como receita ou consumo. Dados desconhecidos tornam os totais parciais. Sem saldo conhecido, mostrar a diferença exata entre cenários e deixar os saldos absolutos desconhecidos.
- **Renda principal:** quando existe regra explícita, ela controla a previsão, inclusive em pausa ou encerramento. Sem regra, usar as preferências para estimar as próximas datas mensais quando há dia fixo. Dias inexistentes usam o último dia válido. O recebimento confirmado pela regra substitui a previsão. Preferências sem uma regra vinculada não fazem associação automática com receitas lançadas manualmente.
- **Pagamento simulado:** a entrada sai na data da compra e é deduzida do total antes de dividir o restante. Parcelas sem cartão usam a primeira data opcional ou a data da compra como âncora mensal e distribuem o resto em centavos pelas primeiras parcelas. Com cartão, aplicar D-033 e respeitar ciclos persistidos. Exibir também parcelas posteriores ao horizonte.
- **Persistência e conversão:** salvar a hipótese grava somente `planning_scenarios`. A conversão exige cenário salvo e confirmação explícita do calendário exibido. Uma transação SQLite imediata revalida as datas, grava pagamentos sem cartão como despesas pendentes e compras já ocorridas no crédito como plano de cartão, junto com o recibo da conversão. Repetições devolvem o recibo. Excluir um cenário não exclui registros que já foram efetivados.

## D-036 — Portabilidade local, testes e execução de produção

- **CSV:** produzir UTF-8 com BOM, ponto e vírgula, valores inteiros em centavos e datas ISO. Parcelas de cartão e pagamentos de fatura usam origens distintas. Proteger campos livres com prefixo de texto quando puderem ser lidos como fórmula.
- **Leitura:** usar consultas com junções e leitura em lotes. Materializar o CSV em um buffer que passa a usar o diretório temporário acima de 1 MiB. Encerrar a transação de leitura antes do download.
- **Backup:** manter as cópias no diretório irmão `backups/` com nomes únicos e acesso de download apenas a nomes gerados. A restauração exige aplicação parada e confirmação `--offline`. Não há restauração por rota HTTP.
- **E2E:** usar Firefox com a interface WebDriver e pytest para testar a compilação real com bancos temporários. Verificar persistência e restauração também com a imagem Docker e volumes independentes.
- **Docker:** manter o processo não-root, raiz somente leitura, diretório temporário em memória e banco no volume persistente. O contexto de build usa lista de inclusão e o healthcheck verifica uma leitura SQLite. O Compose publica a porta em loopback.

## D-037 — Organização das tarefas frequentes

- **Decisão:** apresentar o histórico como entrada de Transações e abrir o formulário compacto pela ação Lançar. Selecionar automaticamente apenas a única conta ativa e preservar a última conta e método escolhidos após um novo lançamento na mesma tela. A categoria volta a Sem categoria.
- **Decisão:** usar o endpoint existente de faturas para localizar compras por descrição junto à busca textual. Manter o recorte dos filtros e dos totais liquidados explícito para lançamentos comuns.
- **Decisão:** priorizar os indicadores de receitas, consumo, resultado operacional e fluxo líquido no painel. Expandir os demais indicadores sob demanda. Preservar as definições e os resultados fornecidos pela API.
- **Validação:** revisar em navegador real, com dados sintéticos e duas larguras. Registrar evidências e itens P2 em `docs/UX_AUDITORIA.md`.

## D-038 — Identidade e confirmação de movimentos financeiros

- **Contexto:** o SQLite pode reutilizar uma chave inteira após a exclusão do último registro. Isso permitiu que confirmações de um cenário atingissem outro e que IDs preservados em recibos apontassem para lançamentos diferentes.
- **Decisão:** a revisão aditiva `0006` inicializa contadores pelos IDs conhecidos, incluindo os recibos de conversão. A alocação e a inserção são atômicas. A revisão faz cópia SQLite em instalações existentes, verifica sua integridade e interrompe a atualização se houver falha. As tabelas financeiras continuam com suas chaves e restrições originais.
- **Confirmação:** exigir `confirmed: true` como booleano JSON e centavos inteiros na conversão. Correções de parcelas comparam os ciclos e as datas efetivas de fechamento, além dos demais valores de impacto.
- **Limite:** IDs apagados sem registro antes da migração e colisões históricas preexistentes não podem ser deduzidos com segurança. Não reconstruir recibos, renumerar lançamentos ou modificar históricos automaticamente.

## D-039 — Propriedade explícita e transição offline

- **Estado** aprovado em AUTH-0 e implementado na persistência de AUTH-1. Substitui D-001, D-022, D-023, D-025 e D-036 nos pontos em conflito. A versão intermediária mantém o acesso financeiro bloqueado.
- **Decisão** manter o monólito e as PKs históricas. Atribuir o legado ao primeiro administrador via terminal, com Alembic sobre cópia privada e saída inédita. A publicação exclusiva exige links físicos e manutenção offline. O Docker recusa atualização automática. Uma versão antiga deve usar sua cópia compatível.
- **Integridade** impor FKs compostas, chaves únicas, titular imutável, cartões iguais e fatura comum na alocação. A configuração é única por pessoa. Limpar somente a referência opcional ao excluir um lançamento, mantendo ocorrência cancelada e recibo histórico. O serviço usa a ordem da associação normalizada. O JSON permanece somente como evidência legada imutável.
- **IDs** manter os contadores globais D-038. A aplicação calcula o próximo valor no INSERT e o gatilho avança o contador na mesma escrita, rejeitando IDs reservados. As demais PKs financeiras simples sujeitas à exclusão usam AUTOINCREMENT. Não inferir registros anteriores apagados sem vestígios. Em dúvida, bloquear o preparo e solicitar revisão de domínio.
- **Dependência** pwdlib com Argon2id permite proteger a senha inicial com salt da biblioteca. Custo de memória limitado e parâmetros documentados em [SECURITY.md](SECURITY.md). A identidade do administrador e o arquivo do operador integram a fronteira de confiança.

## D-040 — Sessões opacas e proteção de credenciais no SQLite

- **Situação** adotada em AUTH-2. A revisão 0007 já dispõe de todos os campos necessários.
- **Escolha** armazenar digests em SQLite, transportar apenas cookie HttpOnly e expor um desafio CSRF separado por sessão. Headers de origem e contexto de navegação complementam a validação. O tempo máximo é sete dias, com inatividade de 24 horas e renovação de atividade espaçada. Reautenticação rotaciona a chave mantendo a data final e vale cinco minutos para ações sensíveis. O administrador não ganha acesso financeiro global.
- **Concorrência** reservar a tentativa em escrita curta antes de iniciar Argon2id, com nova conferência depois do trabalho caro. Limites persistentes por conta, origem de rede e instalação. Em um worker, dois hashes simultâneos limitam a memória de trabalho dos KDFs. IPs compartilhados dividem a cota e o limite da identidade pode gerar espera temporária de até quinze minutos. Não confiar em forwarded. O plano de proxy exige configuração e ensaio próprios.
- **Efeito** cada validação de sessão consulta o servidor e a revogação é observável no próximo acesso. A troca de senha encerra inclusive a sessão solicitante. O isolamento de serviços continua pendente. A barreira de manutenção é independente da sessão.

## AUTH-4 · Distribuição assistida e recuperação offline

**2026-12-25.** Sem provedor de e-mail, a emissão fica sob responsabilidade de um administrador com senha confirmada nos últimos cinco minutos. Optamos por material aleatório de 32 bytes em fragmento da URL e entrega manual por canal privado. O identificador administrativo é independente. A alternativa de cadastrar sem convite abriria uma superfície pública. As validades iniciais são 48 horas para convidar e 30 minutos para redefinir. A substituição invalida a emissão anterior. O cadastro exige e-mail normalizado coincidente, cria somente o papel user e termina sem login automático.

A API só emite recuperações para pessoas ativas com papel user. Administradores ativos dependem do operador no servidor. A CLI usa terminal protegido, confirmação de parada e cópia privada antes da mudança de senha. A pessoa que controla o servidor é privilegiada. O administrador que emite um link de recuperação também pode usá-lo para assumir a conta. A auditoria oferece rastreabilidade local, sujeita a esse limite de confiança. [Segurança](SECURITY.md) e [operação](OPERACAO.md).

## AUTH-5 · 2026-12-28

Cada documento atende uma sessão. A troca encerra requisições, limpa o QueryClient e recarrega o documento para descartar formulários e estado derivado. O custo é perder rascunhos. BroadcastChannel avisa outras abas sem credenciais. A verificação ao ganhar foco e a cada 30 segundos em primeiro plano complementa o aviso.

## AUTH-6 · TLS e fronteira de implantação

O container termina TLS diretamente quando configurado para produção. A origem pública é explícita e cabeçalhos de proxy são ignorados. O override docker-compose.tls.yml monta certificados somente para leitura. Essa escolha preserva a política de sessão e dispensa confiança em cabeçalhos externos. A CSP permite scripts e conexões da própria origem e estilos inline necessários ao frontend. Respostas de documentos, erros e API usam no-store. Consulte docs/OPERACAO.md para renovação e recuperação.

## Correção de compras no crédito

Em Cartões e faturas, cada item oferece Editar compra. A edição altera descrição, categoria e total da compra inteira. A prévia apresenta valores anteriores e novos por parcela, com vencimentos, antes da confirmação explícita. O restante em centavos segue a distribuição pelas primeiras parcelas.

Cartão, data, quantidade de parcelas, IDs e faturas atribuídas são preservados, inclusive parcelas movidas manualmente. Compras com parcelas canceladas ou com qualquer pagamento alocado são bloqueadas para preservar histórico. A categoria atual arquivada pode ser mantida. Uma nova categoria deve ser uma despesa ativa do titular.

GET /api/v1/credit/purchases/{id}, POST /api/v1/credit/purchases/{id}/preview e PUT /api/v1/credit/purchases/{id} exigem sessão e propriedade. A gravação usa BEGIN IMMEDIATE, recalcula o impacto confirmado e rejeita alterações concorrentes. A prévia não grava dados. Após salvar, o frontend atualiza consultas financeiras. A edição não modifica a regra recorrente ou o cenário que originou a compra.

## Preparação pública em 2026-12-29

A raiz mantém README, AGENTS, o ponto de entrada SECURITY e os arquivos de execução. O conteúdo operacional e técnico fica em docs. Auditorias de etapas antigas ficam em docs/historico. Notas de sessões e prompts pessoais foram retirados da distribuição e preservados em cópia privada fora do repositório.

O histórico local é consolidado em um commit inicial na branch main com o estado funcional revisado. A cópia de recuperação anterior permanece fora da árvore publicável. O mantenedor aprovou a licença MIT para esta distribuição. O copyright usa o nome do autor configurado no Git e o ano de 2026. Mudanças futuras de licença devem respeitar as permissões das versões já distribuídas e os direitos de terceiros. O documento SAAS_AWS.md é uma análise de evolução, sem implementação ou provisionamento AWS.

## Marca e identificação de lançamentos

A marca de carteira verde aparece na entrada da aplicação, no menu lateral e no favicon. No formulário, receita e despesa usam seleção por radios com sinais de mais verde e menos vermelho, ambos com contorno preto. A lista repete os símbolos junto às descrições. Cor e símbolo acompanham texto. As demais modalidades financeiras mantêm sua classificação. Ativos e decisões visuais estão em [Identidade visual](IDENTIDADE_VISUAL.md).

# Auditoria de domínio financeiro e QA

## Relatório de riscos antes das correções

Revisão de 24/12/2026 contra `DATA_MODEL.md`, seções 1 a 10, D-033, D-034 e D-035. Base inicial com migrações Alembic de `0001` a `0005`. Reproduções com dados sintéticos em SQLite temporário, pela API local. Crítico indica possibilidade de efetivação sem a confirmação correspondente. Alto indica risco de afetar o registro financeiro errado ou comprometer a rastreabilidade. Médio identifica distorções informativas ou lacunas de defesa sem alteração comprovada de saldo.

| Severidade | Evidência na versão auditada | Impacto e correção proposta |
| --- | --- | --- |
| Crítica | `planning/routes.py`, `planning/conversion.py` e migração `0005`. Converti A, excluí a hipótese e salvei B com valor e calendário iguais. Os dois receberam ID 1. A confirmação de A reenviada recebeu 200 e gerou um segundo lançamento, referente a B. | A confirmação passa a autorizar uma compra diferente. Impedir a reutilização do identificador do cenário e testar reenvios após exclusão e sob concorrência. |
| Alta | `transactions.py`, `planning/models.py`, migrações `0003` e `0005`. O SQLite pode reutilizar o maior ID excluído. O recibo de conversão conserva os IDs de lançamentos em JSON mesmo após exclusão. | Um recibo pode identificar um lançamento diferente e uma edição atrasada atingir o registro errado. Proteger os IDs futuros, considerando também os recibos legados. |
| Alta | `credit/routes.py`, `change_impact` e `apply_change`. Cartão com fechamento 30 e vencimento 31. As prévias de movimento para fevereiro e março de 2024 eram idênticas, pois ambas as faturas venciam em 31/03. Enviar a prévia de fevereiro para mover para março retornou 200. | Atribuição histórica a um ciclo diferente do revisado. Incluir os ciclos persistidos na prévia e revalidar a identidade do destino na gravação. |
| Alta | `planning/schemas.py`: a validação de `ConversionInput` interpretou `confirmed: 1` como `true`. | Uma confirmação numérica indevida podia efetivar a compra. Exigir o booleano JSON verdadeiro e centavos inteiros estritos na confirmação. |
| Média | `recurrence.py`, `rule_output`. Assinatura de 153 centavos a cada 6 dias. A API retornou 9.307 centavos anuais. A equivalência exata é 55.845 ÷ 6 = 9.307,5 centavos, arredondada para 9.308 pela D-034. | Diferença de um centavo na estimativa. Proposta de multiplicar antes de dividir e arredondar cada estimativa apenas no fim. Fora do escopo de correções críticas e altas. |
| Média | As migrações usam afinidade inteira SQLite e restrições de valor positivo, sem verificar `typeof` em todas as colunas monetárias. | Escritas SQL externas podem introduzir valores fracionários. Os contratos de escrita da aplicação validam centavos inteiros. Reavaliar a restrição em eventual revisão de schema com backup. |

## Correções e resultados

| Risco | Resultado verificado | Regressão |
| --- | --- | --- |
| Reenvio de conversão após exclusão | O endereço do cenário excluído retorna 404 e a segunda hipótese permanece intacta. O reenvio para o mesmo cenário existente conserva o recibo original. | `test_deleted_scenario_cannot_redirect_a_retry_to_another_purchase` e `test_conversion_requires_confirmation_and_is_atomic_on_retry`. |
| Identificador reutilizado em recibo | Após excluir o lançamento, uma atualização antiga retorna 404 e o lançamento posterior preserva conteúdo e valor. Uma base com lançamento 7 e recibo para o ID 42 passou a emitir o ID 43. | `test_deleted_entry_cannot_be_replaced_in_a_conversion_receipt` e `test_0006_backups_preserves_financial_history_and_reserves_deleted_receipts`. |
| Confirmação atribuída à fatura errada | A API retorna 409 se o ciclo de destino diverge da prévia. A fatura permanece intacta até uma confirmação compatível. A tela exibe as datas de fechamento de origem e destino. | `test_preview_is_bound_to_closing_cycle_even_with_equal_due_and_balance`. |
| Confirmação não booleana | A API recusa número, string e falso com 422. Também recusa centavos em ponto flutuante, texto ou booleano no calendário. Os dados reais permanecem intactos. | `test_only_explicit_boolean_and_integer_schedule_can_commit`. |

As três primeiras regressões falharam na versão de referência, com HTTP 200, antes das correções. A quarta falha foi reproduzida diretamente no validador Pydantic e coberta pela API após a correção.

## Verificações de domínio

- **Valores monetários:** inteiros nos lançamentos e planos, `BigInt` na entrada/formatação web e limites de inteiro seguro na API. Percentuais e estimativas usam `Decimal`. Proporções normalizadas são destinadas à visualização.
- **Classificação:** `ledger.py` e `dashboard.py` separam receitas, consumo, aportes e resgates. Transferências usam origem e destino no mesmo registro. O planejamento distingue o caixa disponível do caixa de uso restrito.
- **Cartão:** `dashboard.credit_activity` inclui parcelas não canceladas na competência do vencimento. Pagamentos aparecem no caixa pela data efetiva. A projeção recebe somente o saldo em aberto. O rateio em `credit.service.split_amount` usa quociente e resto inteiros.
- **Previsões e ocorrências:** `recurrence.get_forecasts` ignora chaves já registradas. Há unicidade por regra/data na migração `0004`, escrita serializada e vínculos únicos com os lançamentos confirmados.
- **Cenários:** a simulação utiliza leitura; o calendário do crédito é calculado sem adicionar faturas à sessão. Salvar a hipótese grava apenas o cenário. A conversão exige calendário confirmado e uma transação imediata.
- **Períodos:** o painel usa competência no lançamento comum e vencimento no cartão. Caixa usa liquidação e data de pagamento. A lista de lançamentos filtra por data de lançamento. As datas anuais e mensais são inclusivas e os meses são ancorados no calendário civil.


## Regressões adicionais e limites

- `test_december_january_cash_competence_and_annual_filters_reconcile` reconcilia os 12 meses de 2023 e os 12 de 2024 com os relatórios anuais. Uma compra sintética de 10.000 centavos com parcelas de 3.334, 3.333 e 3.333 centavos vence no ano seguinte. Antecipação de 1.500 centavos e complemento de 1.834 entram no caixa em anos diferentes. As categorias e os métodos fecham com o consumo e os investimentos e transferências ficam segregados.
- `test_split_amount_matches_every_cent_at_all_supported_counts` verifica de uma a 120 parcelas, incluindo o menor total possível para cada quantidade, restos e o máximo seguro da API. A suíte existente também cobre ano bissexto, âncora 31, saldo restante de fatura, histórico de atribuições, concorrência em pagamentos e ocorrências e simulação sem efeitos persistentes.
- A migração `0006` acrescenta dois contadores de identificação, sem reescrever tabelas de domínio. Em banco preexistente, antes da criação dos contadores, produz um backup SQLite da revisão `0005` e valida sua integridade, referências e revisão. O teste de falha do backup confirma que o banco permanece em `0005` e os contadores não são instalados. O teste de preservação compara os registros sintéticos antes e depois e verifica que a aplicação repetida da migração conserva a mesma cópia.
- A proteção cobre IDs ainda registrados no momento da atualização, IDs de transações presentes nos recibos conservados e IDs emitidos pela aplicação desde a atualização. Um ID apagado antes da atualização sem qualquer vestígio não é recuperável pelo estado atual. Uma colisão histórica já ocorrida exige conciliação com cópias anteriores e decisão explícita do responsável.
- Não foram examinados saldos ou históricos pessoais. Esta revisão não executou upgrade em bancos de uso diário. As validações usaram somente bases isoladas. O SQLite mantém uma conexão com chaves estrangeiras ativadas e serializa a escrita dos identificadores na mesma transação de seus registros.
- A estimativa anual de assinatura personalizada e o reforço dos tipos exigidos para SQL externo permanecem classificados como médios. O arredondamento de estimativas anuais é independente do parcelamento efetivo.

## Validação executada

No diretório `backend/`: `uv run --offline --no-sync pytest -q --tb=short` (34 testes), `uv run --offline --no-sync ruff check . ../e2e`, `uv run --offline --no-sync ruff format --check . ../e2e`, `uv run --offline --no-sync mypy` e `uv run --offline --no-sync pytest ../e2e -q` (6 testes com Firefox). No diretório `frontend/`: `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. As verificações finais passaram. A correção da prévia de ciclo foi exercitada pela API. Os testes E2E existentes incluem compra e pagamento no cartão e conversão pelo planejamento.

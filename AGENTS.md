# Instruções permanentes para o agente de desenvolvimento

## Regra permanente de isolamento financeiro

Nenhuma funcionalidade financeira nova poderá ser implementada sem autenticação, autorização no servidor, escopo obrigatório do usuário e testes de isolamento A/B, inclusive para filtros, relatórios, exportações e caminhos internos. O papel admin não expande o escopo financeiro. Toda rota financeira deve usar financial_session e toda consulta deve restringir o titular, inclusive em subconsultas e exportações. Backup completo somente na CLI do operador. A migração 0007 só admite inicialização administrativa offline em cópia isolada. Não execute a transição em volume real sem autorização específica.

## Segurança de convites e recuperação

Exija papel administrativo no servidor, CSRF e confirmação recente em toda ação administrativa sensível. Mantenha o escopo financeiro individual. A aceitação de convites e o consumo de recuperações exigem transação atômica, validação final após Argon2id, pré-sessão e ensaio de uso único concorrente. Preserve o último administrador ativo. Nunca entregue segredos em listagens, auditoria, logs ou URLs de requisição. Recuperação administrativa somente pela CLI offline do operador. Não execute essa CLI em base real sem autorização específica.

## 1. Fonte da verdade

Antes de implementar qualquer funcionalidade, leia:

1. `docs/SPEC.md`
2. `docs/ARCHITECTURE.md`
3. `docs/DATA_MODEL.md`
4. `docs/UX.md`
5. `docs/ROADMAP.md`

Em caso de conflito, siga esta ordem: requisito explícito mais recente do usuário → `docs/SPEC.md` → `docs/DATA_MODEL.md` → `docs/ARCHITECTURE.md` → `docs/UX.md` → decisões de implementação. Se uma decisão de implementação mudar um documento, atualize o documento no mesmo commit/entrega.

## 2. Modo de trabalho

- Trabalhe em incrementos pequenos, verticais e testáveis.
- Antes de cada fase, apresente um plano curto com arquivos que pretende criar/alterar e critérios de aceite.
- Não implemente o produto inteiro em uma única resposta ou grande lote de mudanças.
- Não avance para a próxima fase enquanto a atual não estiver funcional, testada e documentada.
- Não faça perguntas sobre detalhes que possam ser resolvidos por uma decisão reversível e razoável. Registre a suposição em `docs/DECISIONS.md` (crie-o quando necessário).
- Faça perguntas somente quando uma ambiguidade bloquear uma decisão de domínio importante ou puder causar perda de dados.
- Não invente funcionalidades, integrações ou dados reais.
- Prefira uma solução simples e explícita a abstrações prematuras.

## 3. Qualidade obrigatória

- Código tipado, legível, modular e com nomes claros.
- Backend organizado por domínio/feature, sem concentrar toda a lógica em `main.py` ou nos endpoints.
- Frontend organizado por páginas, componentes reutilizáveis, hooks e módulos de API.
- Separar regras de negócio de apresentação e acesso a dados.
- Validar entradas no backend mesmo quando o frontend também valida.
- Tratar estados de carregamento, erro, vazio e sucesso nas telas.
- Exibir mensagens de erro úteis para uma pessoa usuária, sem expor stack traces.
- Adicionar testes para cálculos financeiros e fluxos críticos antes de considerar uma entrega pronta.
- Evitar dependências sem necessidade clara. Justificar bibliotecas relevantes adicionadas.
- Não deixar `TODO`, mocks ou dados estáticos como substitutos silenciosos de funcionalidades descritas como concluídas.

## 4. Regras financeiras invioláveis

- Nunca usar ponto flutuante binário (`float`) para representar dinheiro.
- Persistir valores monetários em unidades mínimas inteiras (ex.: R$ 12,34 = `1234` centavos), com código ISO da moeda quando aplicável.
- Não somar transferências entre contas como renda nem como despesa de consumo.
- Não contar o pagamento de uma fatura de cartão como uma segunda despesa quando as compras já foram registradas.
- Preservar atribuições e datas históricas de faturas; pagamentos parciais ou antecipados reduzem caixa e passivo, sem exceder o saldo devido.
- Não classificar automaticamente aportes em investimentos como consumo. Exibi-los separadamente.
- Diferenciar data da compra/competência, vencimento e liquidação/pagamento quando esses conceitos forem relevantes.
- Não apresentar resultado por competência como variação efetiva de caixa; projeções de atrasados usam o saldo restante sem modificar registros reais.
- Não alterar transações reais durante uma simulação de planejamento.
- Usar `Decimal` para cálculos intermediários quando houver divisão, taxas ou percentuais; arredondar de forma explícita e testar o resultado.
- Definir e testar as regras de fechamento/vencimento de cartão, parcelamento, recorrência e meses com menos dias.

## 5. Segurança e privacidade

- A instalação familiar usa isolamento por titular e cadastro somente por convite. É proibido o cadastro público.
- Não enviar dados financeiros para serviços de terceiros.
- Não incluir dados reais de finanças em fixtures, logs, screenshots ou testes.
- Não registrar valores/descrições financeiras em logs desnecessários.
- Não incluir segredos no repositório. Usar variáveis de ambiente e `.env.example` sem valores secretos.
- Por padrão, o Docker deve expor a aplicação somente em `127.0.0.1` no host. Documentar que acesso externo exige autenticação, HTTPS e revisão de segurança.
- Considerar validação de `Origin` e `Host` quando aplicável; não liberar CORS indiscriminadamente.
- Fazer backup do banco antes de migrações destrutivas ou operações de manutenção.

## 6. Backend

- Gerenciar Python e dependências com `uv`.
- Manter `pyproject.toml` e `uv.lock` versionados; não editar `uv.lock` manualmente.
- Usar FastAPI com schemas Pydantic para contratos de entrada/saída.
- Usar SQLAlchemy 2.x para persistência e Alembic para migrações.
- Rotas HTTP devem ser finas: validar, chamar serviço de domínio e retornar schema.
- Centralizar cálculos financeiros em serviços testáveis, não em componentes de UI ou queries improvisadas.
- Criar índices para campos usados em filtros por data, conta, categoria e status.
- Ativar e testar integridade referencial do SQLite (`PRAGMA foreign_keys=ON`).
- Documentar timeout de bloqueio e estratégia de concorrência; se WAL for adotado, testar e documentar suas implicações.

## 7. Frontend

- Usar React + TypeScript + Vite.
- Usar React Router para navegação e TanStack Query para estado remoto/cache.
- Usar Tailwind CSS e shadcn/ui como base visual, personalizando os componentes para manter consistência.
- Usar React Hook Form + Zod para formulários, sem duplicar regras complexas de domínio no cliente.
- Usar Recharts para visualizações, com alternativas textuais/tabelas para os dados essenciais.
- Não criar um estado global complexo sem uma necessidade demonstrada.
- Usar componentes acessíveis, labels explícitos, navegação por teclado, foco visível e contraste adequado.
- Datas e valores devem ser formatados em `DD/MM/AAAA`, `pt-BR` e `BRL` por padrão.
- Todo campo de valor devera ter o R$ na frente, com formatacao visual de ponto e virgula (e.g. R$1.000.230,52)
- Evitar modais para fluxos longos. Para lançamento rápido, preferir diálogo/painel curto com poucos campos e defaults inteligentes.

## 8. Testes e comandos

- Backend: `uv run pytest` e ferramentas de lint/format configuradas no projeto.
- Frontend: scripts equivalentes do `package.json` para lint, typecheck e testes.
- Criar testes unitários para regras de domínio; testes de API para endpoints críticos; testes de fluxo E2E para lançamento e planejamento quando a infraestrutura estiver pronta.
- Antes de concluir uma fase, executar todos os testes relevantes e informar exatamente quais comandos passaram/falharam.
- Não declarar um teste como aprovado sem executá-lo.

## 9. Documentação e entrega

Ao concluir cada fase:

1. Atualize `docs/ROADMAP.md` marcando apenas o que foi realmente entregue.
2. Atualize `README.md` com comandos de instalação/execução quando eles mudarem.
3. Registre decisões de arquitetura ou domínio em `docs/DECISIONS.md`.
4. Liste funcionalidades entregues, limitações conhecidas, testes executados e próximos passos.
5. Mostre os caminhos dos arquivos mais importantes alterados.

## 10. Fora de escopo sem autorização explícita

Não adicionar integração bancária/Open Finance, login social, telemetria, analytics de terceiros, anúncios, monetização, compartilhamento de dados, consultoria/recomendação de investimentos ou execução de operações financeiras.

## AUTH-6

A revisão 0007 foi validada em ensaios sintéticos de migração e restauração. A promoção do volume real exige autorização específica e conferência em cópia offline. O container de produção termina TLS com certificados externos montados para leitura. Preserve origem canônica, descarte de sessões entre contas e os testes de isolamento. Consulte docs/SECURITY.md e docs/OPERACAO.md.

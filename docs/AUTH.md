# Identidade e autorização

## AUTH-1 · Persistência e inicialização

O [procedimento de manutenção](MIGRATION_MULTIUSER.md) cria o administrador inicial exclusivamente por CLI offline. A tabela `users` tem ID inteiro estável, e-mail original, chave normalizada única, nome de exibição, hash Argon2id de leitura adiada, papel, estado e instantes UTC em segundos Unix. A comparação de e-mail usa NFC, remoção de espaços externos, casefold da parte local e domínio IDNA minúsculo. Pontos e sufixos permanecem significativos. Não há envio de e-mail ou prova de titularidade pelo provedor.

A migração cria também `auth_sessions`, `auth_pre_sessions`, `auth_rate_limits`, `auth_audit_events`, `user_invitations` e `password_reset_tokens`. Há colunas para digests, validade, consumo e revogação, índices de limpeza e restrições de unicidade. O evento de bootstrap identifica o operador lógico sem incluir credenciais ou dados financeiros. Preferências e categorias padrão para uma identidade futura são criadas por initialize_preferences dentro da transação de cadastro com titular explícito.

## Limite operacional

A prontidão verifica a revisão, a presença de administrador ativo e as preferências. Os testes de domínio usam login, cookies e CSRF reais em instalações sintéticas. Administrar identidades mantém o mesmo escopo financeiro.

## AUTH-2 · Contrato do backend

A primeira identidade continua a ser criada offline. O servidor aceita sessões de usuários ativos na revisão 0007. Login habilita finanças e CSV do titular. A aplicação pode usar a API de identidade com o banco de ensaio preparado em AUTH-1. O navegador exige login antes de carregar finanças.

### Sequência para o cliente

1. Faça `GET /api/v1/auth/csrf` com as credenciais de mesma origem. Mantenha o campo `csrf_token` somente em memória. O navegador guarda o cookie HttpOnly anônimo válido por dez minutos.
2. Envie `POST /api/v1/auth/login` com JSON contendo `email` e `password`, o cabeçalho `X-CSRF-Token` e a origem exata. A pré-sessão é consumida uma vez no sucesso. O navegador recebe um novo cookie. A resposta contém somente o perfil.
3. Recarregue o desafio após login ou reautenticação. Cada aba recebe o mesmo desafio para a sessão vigente. Descarte desafios antigos. Na recarga da aplicação consulte `GET /api/v1/auth/me` antes de montar dados privados.
4. Cada escrita requer Origin e um único X-CSRF-Token vinculado ao respectivo cookie. Envie credenciais somente em JSON com Content-Length e até 8 KiB. Não envie parâmetros de autenticação na URL. As respostas da API usam Cache-Control no-store.
5. Após logout, revogação local ou troca de senha, descarte os dados da identidade no cliente e redirecione ao login. Em 401 de sessão, limpe primeiro o estado privado. Em 403 por CSRF, obtenha um desafio novo e revalide a conta antes de repetir uma ação. Não repita operações de escrita automaticamente.

### Rotas sob /api/v1/auth

| Método e caminho | Contrato | Sucesso |
|---|---|---|
| GET /csrf | Pré-sessão ou sessão vigente. Retorna o desafio de CSRF | 200 |
| POST /login | email, password. Consome pré-sessão e gira a credencial | 200 |
| GET /me | id, email, display_name e role confirmados no servidor | 200 |
| GET /sessions | Sessões ativas do próprio usuário, com ID público, indicador da atual, instantes UTC e família de navegador | 200 |
| POST /reauthenticate | password. Rotaciona cookie e CSRF, preservando o prazo absoluto | 204 |
| POST /change-password | current_password e new_password. Exige senha atual, revoga todas as sessões e redefinições pendentes, exige novo login | 204 |
| POST /logout | Encerra a sessão presente e apaga o cookie | 204 |
| POST /logout-all | Encerra todas as sessões do titular, incluindo esta | 204 |
| DELETE /sessions/{session_id} | Revoga por ID público próprio. Também expira o cookie se atingir a sessão atual | 204 |

O identificador exibido na lista de dispositivos não serve para autenticar. Uma tentativa de revogar sessão inexistente, encerrada ou de outra pessoa retorna 404 inclusive para administradores. A API usa 401 para falha de credenciais ou sessão, 403 para origem ou CSRF rejeitados, 409 para tentativa de trocar a identidade sem logout, 413/415/422 para contratos inválidos, 429 com Retry-After para excesso e 503 para indisponibilidade. Na AUTH-2, o cadastro e a recuperação estavam pendentes. O bootstrap continua offline.

### Identidade no servidor

`auth/sessions.py` fornece dependências de sessão, papel administrativo e reautenticação recente. A identidade é resolvida no banco a cada chamada, com verificação de titular ativo, expiração dupla, revogação e data de alteração da senha. A sessão SQLAlchemy recebe o ID obtido do servidor. Uma confirmação recente vale cinco minutos. A reconfirmação exige a senha atual, gera novo segredo e mantém a data limite original.

A restauração offline invalida sessões, pré-sessões, convites e credenciais de recuperação. Alterações de papel e ativação via ORM invalidam sessões e tokens de recuperação na mesma transação.

## AUTH-3 · Contrato financeiro em 0007

A autenticação e o CSRF são comuns às 37 operações abaixo, sob `/api/v1`. A API responde 401 para sessão ausente, expirada ou revogada, 403 para origem ou CSRF inválido, 404 para alvo ausente ou alheio e 422 para associação inválida. Filtros por chave externa retornam o mesmo conjunto vazio de uma chave inexistente. As respostas têm Cache-Control no-store.

| Área | Operações |
|---|---|
| Preferências e onboarding | GET e PUT settings |
| Categorias | GET e POST categories, PUT categories/order e categories/{id} |
| Contas | GET e POST accounts, PUT accounts/{id} |
| Lançamentos | GET e POST transactions, PUT e DELETE transactions/{id} |
| Painéis | GET dashboard por ano e mês opcional |
| Crédito | GET e POST credit/cards, PUT credit/cards/{id}, POST credit/purchases, GET credit/invoices, POST credit/invoices/{id}/payments, POST credit/installments/{id}/preview e /change |
| Recorrências | GET e POST recurring, PUT recurring/{id}, GET recurring/forecast, POST recurring/{id}/occurrences/{dia}/confirm e /skip |
| Planejamento | GET planning/projection, POST planning/simulate, GET e POST planning/scenarios, PUT e DELETE planning/scenarios/{id}, GET planning/scenarios/{id}/projection, POST planning/scenarios/{id}/convert |
| Exportação | GET exports/transactions |

A dependência financial_session renova a atividade quando necessário e revalida o cookie dentro da transação financeira. Leituras usam BEGIN. Mutações usam BEGIN IMMEDIATE para serializar validação, cálculo e escrita. A autorização vale para a operação iniciada no instantâneo. Revogar a sessão bloqueia operações posteriores. Um CSV já preparado pode terminar de ser transmitido.

A sessão SQLAlchemy tem um titular único por requisição. A consulta usa owner_id, find_owned ou require_owned, inclusive nas referências opcionais. A ordenação confere exatamente as categorias da pessoa. O servidor calcula o titular na inclusão e impede sua troca. O ORM aplica critérios adicionais a modelos pessoais, aliases e relacionamentos. As referências compostas de 0007 mantêm o titular e as chaves de cartão e fatura. Os recibos usam os vínculos por titular e cenário, preservando os números históricos mesmo após exclusão. Os contadores de ID são internos e globais.

O CSV inclui apenas lançamentos, parcelas e pagamentos próprios. A criação e o download de backup SQLite saíram da API inclusive para admin. Os diagnósticos de processo e prontidão fornecem apenas estado. O cliente web usa o desafio CSRF na memória do documento. Consulte a integração da AUTH-5 abaixo.

## AUTH-4

O prefixo é `/api/v1`. A instalação atual continua em 0007. Horários usam segundos Unix UTC. O servidor recusa identidade, papel, situação, hash e outros campos adicionais nos formulários. Listagens retornam apenas os campos necessários. As respostas usam no-store e no-referrer.

### Administração

Autentique como admin. Toda escrita usa o cookie HttpOnly, a origem exata e o X-CSRF-Token da sessão. A emissão de links, cancelamento, demais mutações e leitura da auditoria exigem senha confirmada há menos de cinco minutos. O login conta como confirmação. Após 403 por confirmação vencida, faça POST /auth/reauthenticate com a senha atual e leia GET /auth/csrf de novo antes de reenviar uma ação deliberada. O papel user recebe 403 em toda a área. O escopo financeiro do admin continua pessoal.

| Método e caminho relativo | Entrada e efeito |
|---|---|
| GET /admin/users | Perfis, estado, criação e último login. Paginação por after e limit |
| POST /admin/invitations | JSON com email. Cria convite para 48 horas. Reemitir para o mesmo endereço cancela o anterior |
| GET /admin/invitations | Metadados com offset e limit. Calcule vencimento com expires_at e observe accepted_at e revoked_at |
| DELETE /admin/invitations/{invitation_id} | Revoga o ID público do convite pendente. Retorna 204 |
| POST /admin/users/{user_id}/disable | Desativa, revoga sessões e credenciais pendentes. O último admin ativo recebe 409 |
| POST /admin/users/{user_id}/enable | Reativa a conta. O próximo acesso precisa de novo login |
| POST /admin/users/{user_id}/revoke-sessions | Invalida todos os dispositivos do titular |
| POST /admin/users/{user_id}/password-reset | Emite recuperação para conta user ativa por 30 minutos. Cancela a autorização anterior |
| GET /admin/audit-events | Eventos em ordem decrescente de ID com before exclusivo e limit |

As três listas têm limite padrão de 50 e máximo de 100. A ativação e o encerramento de sessões retornam 204. Emissão retorna 201 com id, link e expires_at. Apenas a resposta de emissão contém o link. Para cancelar um convite use o id público. A consulta posterior omite o segredo. Não existe promoção, exclusão física ou cadastro livre. Não há integração SMTP.

### Consumo por pessoa sem sessão autenticada

O operador confere a identidade por canal previamente conhecido e entrega o link diretamente. O endereço base vem de FINANCE_ORIGIN em HTTPS ou do loopback aceito em desenvolvimento. O fragmento é `#invite=…` ou `#reset=…`. Abrir a página não aceita a operação. Abra o link após sair da conta anterior. O formulário envia o código no corpo JSON. Evite parâmetros de URL, logs, histórico de comandos e persistência de corpos em coleções de API.

Obtenha GET /auth/csrf com o navegador desconectado. Envie o cookie de pré-sessão e o X-CSRF-Token com Origin exata. Uma sessão ativa deve sair antes de trocar a identidade. Use JSON de até 8192 bytes.

| POST | Campos JSON | Efeito |
|---|---|---|
| /auth/validate-invitation | token, email | 204 para a combinação válida. Permite validar antes de cadastrar e preserva o convite |
| /auth/register | token, email, display_name, password | 201. Cria usuário ativo com papel user, preferências novas, onboarding inicial e 15 categorias próprias. Preserva contas e saldos dos demais titulares |
| /auth/reset-password | token, new_password | 204. Altera a senha, consome o token e invalida todas as sessões e outros resets do titular |

O e-mail segue a política da AUTH-1. A comparação é com o endereço convidado. O nome visível tem até 100 caracteres e a senha de 15 a 128. O erro 400 agrupa código desconhecido, utilizado, revogado, expirado e vínculo incorreto. 403 exige conferir origem e pré-sessão. Em 409 confira a sessão ativa. 422 indica dados fora do contrato. Em 429 respeite Retry-After. Após sucesso, obtenha outro desafio antes do login. A pré-sessão anterior é consumida. Cada conta inicia sem cópias das finanças ou da personalização da pessoa que a convidou.

Para recuperar um administrador ativo consulte [o procedimento offline](OPERACAO.md#recuperar-o-administrador-offline).

## AUTH-5

O navegador consulta /auth/me antes de montar a área privada. /conta oferece sessões e senha. /administracao exige admin e permite consultar auditoria, gerir usuários e convites. Após confirmação de senha a sessão gira e a pessoa confirma novamente a operação. O desafio CSRF fica em memória.

X-Session-View contém o ID público da sessão. O servidor rejeita divergência com o cookie mesmo quando a aba recebe um CSRF novo. Clientes anteriores podem omitir o cabeçalho. X-Session-Check passive permite validar a identidade sem renovar a inatividade. X-Session-Until orienta o temporizador local. O servidor decide a validade.

## AUTH-6 · TLS e fronteira de implantação

O container termina TLS diretamente quando configurado para produção. A origem pública é explícita e cabeçalhos de proxy são ignorados. O override docker-compose.tls.yml monta certificados somente para leitura. Essa escolha preserva a política de sessão e dispensa confiança em cabeçalhos externos. A CSP permite scripts e conexões da própria origem e estilos inline necessários ao frontend. Respostas de documentos, erros e API usam no-store. Consulte docs/OPERACAO.md para renovação e recuperação.

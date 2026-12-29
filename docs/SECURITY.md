# Segurança da instalação familiar

## AUTH-4 · Convites, recuperação e auditoria

O administrador que entrega uma recuperação para uma conta comum **pode assumir essa conta** se utilizar o código. O operador do servidor também é privilegiado. O papel administrativo continua sujeito às mesmas regras de titularidade das demais sessões. A redefinição de administradores exige a [CLI offline](OPERACAO.md#recuperar-o-administrador-offline). O link entregue manualmente comprova posse do código. O endereço não é verificado por provedor. Confira a identidade da pessoa por outro canal antes de emitir a recuperação.

A API de emissão entrega o link uma vez. São 32 bytes gerados por secrets.token_urlsafe, codificados sem padding. O banco conserva somente o SHA-256 da representação textual. O ID de gestão é independente e a rota de cancelamento exige papel e proteção de origem. O endereço vinculado e a validade são verificados no servidor. Validação não consome o código. A pessoa ainda precisa consentir por POST. Consumir o código e criar as preferências ou revogar as credenciais são operações atômicas. Abrir a URL, visualizar uma prévia da mensagem e repetir o GET não realizam nenhuma dessas escritas. Cadastro e reset exigem pré-sessão desconectada. Os erros públicos não revelam a existência de conta. O fluxo exige novo login. Referências [orientação OWASP para recuperação](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) e [geração de segredos em Python](https://docs.python.org/3/library/secrets.html).

Use a origem configurada em HTTPS durante a futura implantação. A URL transporta o código no fragmento. O servidor recebe o segredo apenas no JSON durante validação e consumo. O cliente deve ler o fragmento, removê-lo imediatamente com history.replaceState, descartar a referência ao terminar e evitar analytics e prévias. Fragmentos podem ser lidos por scripts do documento, extensões, sincronização do histórico e aplicativos de mensagem. Em caso de exposição, revogue ou substitua o convite. Reemita a recuperação para invalidar o token anterior. Se houver suspeita de tomada de conta, suspenda o titular, revise eventos e sessões, valide a identidade e conduza nova recuperação. Trate o backup integral como credencial privada.

A verificação sintética da AUTH-4 cobriu as nove operações administrativas por perfil, origem e CSRF, confirmação recente vencida, abuso persistente, aceitação e recuperação concorrentes, revogação e expiração durante Argon2id, proteção da última conta administrativa e falha de criação da cópia offline. Os testes de Firefox usaram uma conta criada com link pela API real. Os comandos de ensaio estão no [README](../README.md).

### Abuso e retenção

A reserva persistente de 15 minutos distingue emissão de convites, emissão de reset, validação, cadastro e consumo do reset. Cada fluxo aceita até 5 reservas por chave, 30 por IP direto e 120 globais. O convite usa o emissor na emissão e o digest do código na validação e no cadastro. A recuperação usa o destino na emissão e o digest do código no consumo. As chaves dos contadores são novamente resumidas. Códigos inválidos e tentativas simultâneas entram no orçamento. O Argon2id usa os dois slots já configurados, com bloqueio do escritor liberado. O relógio, o estado do emissor e o código são verificados novamente antes da gravação serializada. Senha alterada revoga sessões e resets pendentes. Troca de senha ou recuperação administrativa offline revoga também as entregas pendentes do emissor. Desativação ou alteração de papel via ORM invalida as sessões e os links relacionados. Reativar preserva a revogação.

A consulta de eventos é exclusiva de administradores com confirmação recente. O livro local registra instante, código de evento, sucesso, IDs internos de ator e alvo quando conhecidos. Recusas de privilégio ou de confirmação recente têm registro limitado por pessoa e globalmente. Os eventos cobrem autenticação, encerramento, recusas relevantes, manutenção de contas, convites e recuperação. Senhas, hashes, códigos, cookies, e-mails e dados financeiros ficam fora dos eventos. Identificadores, endereços convidados e os próprios arquivos SQLite continuam sensíveis. A limpeza oportunista remove até 100 registros por tabela a cada reserva admitida, após 90 dias para eventos, 90 dias após o vencimento dos convites e um dia após o vencimento de resets. Uma instalação ociosa pode manter registros por mais tempo. O operador com escrita no arquivo pode adulterar o histórico. [Cobertura e casos de concorrência](../backend/tests/test_management.py).

Use apenas bases sintéticas isoladas. A autorização da API combina sessão ativa, verificação CSRF em mutações, consultas por titular e chaves estrangeiras compostas. O SQLite exige foreign_keys ativo por conexão. A camada ORM recusa leituras de modelos pessoais sem titular e alterações financeiras em lote. SQL textual, conexões diretas e acesso aos arquivos são privilegiados. Restrinja-os ao operador.

O bootstrap usa pwdlib com Argon2id, salt da biblioteca, 64 MiB, três iterações e paralelismo 1. A senha admite espaços e Unicode, com 15 a 128 caracteres e sem truncamento. Hash e instantes de criação são gravados na cópia offline. Não registre credenciais, URLs de recuperação, cookies ou conteúdo financeiro. Instalações e backups precisam de diretórios privados e armazenamento externo cifrado. O operador consegue ler os arquivos e um administrador que pode emitir links de redefinição poderá assumir contas indiretamente.

O administrador também fica limitado à própria carteira. O backup integral sai da superfície HTTP. A AUTH-4 acrescenta a gestão de identidades e a recuperação assistida por API. A proteção de estado entre contas no navegador e a implantação segura seguem pendentes. Mantenha acesso em loopback.

## AUTH-2 · Controles ativos na API de identidade

### Senhas

A CLI e o endpoint de troca compartilham a validação de 15 a 128 caracteres Unicode, sem retirar espaços, sem truncamento e sem exigências de composição. O e-mail segue a comparação documentada em [AUTH.md](AUTH.md). Uma senha incorreta, conta ausente ou inativa produz o mesmo erro genérico. A verificação de usuário ausente ou inativo usa um hash fictício de mesmo custo. Hash válido com parâmetros legados é atualizado no login após revalidação. O salt vem da biblioteca.

Para a instalação familiar, avaliamos uma lista local de senhas comprometidas. Sem um corpus local confiável com processo de atualização, essa checagem fica pendente. Nenhuma senha ou parte dela é enviada a fornecedores. O operador deve usar frases-senha únicas ou um gerenciador. Não há rotação periódica obrigatória.

O custo do Argon2id foi medido com cinco rodadas com senha aleatória no ambiente de desenvolvimento. Medianas de 123 ms por geração e 122 ms por verificação, 64 MiB por trabalho. O processo limita o cálculo simultâneo a dois trabalhos sem fila de espera. Uma instalação com um worker deve reservar pelo menos 128 MiB para os dois cálculos, além do processo, SQLite e outras requisições. Refazer a medição no hardware de destino antes da publicação.

### Cookies, CSRF e expiração

O cookie transporta 32 bytes aleatórios codificados em base64url. Somente o digest SHA-256 é persistido. Cada navegador pode abrir diversas abas com um desafio comum derivado por HMAC-SHA-256 com separação de domínio. O servidor compara o digest do desafio com compare_digest. O segredo do cookie nunca integra o perfil, o desafio, a listagem de dispositivos ou uma URL. O navegador deve manter o desafio CSRF apenas em memória. O cabeçalho e a sessão são verificados também em logout e revogação.

Em HTTPS os cookies usam prefixo __Host-, Secure, HttpOnly, SameSite=Lax, Path=/ e nenhum Domain. O modo HTTP de ensaio admite Host localhost ou 127.0.0.1, exige a origem completa nas escritas e não aceita CORS com credenciais. Não misture o perfil de teste local com outros serviços HTTP locais não confiáveis, pois cookies não separam portas. Requisições com Host, Origin, Sec-Fetch-Site ou cabeçalhos de CSRF ambíguos são rejeitadas. As credenciais não são aceitas via Authorization, query string ou corpo de formulário. HTTPS deve ser validado antes de qualquer publicação.

Por padrão o prazo por inatividade é 24 h, com absoluto de sete dias. O limite da implementação é de 60 segundos a 30 dias, com inatividade menor ou igual ao absoluto. A atualização do último uso ocorre somente em acesso autenticado elegível, após cinco minutos ou um quarto do intervalo ocioso, o que for menor. Uma sessão pode portanto terminar até cinco minutos antes da atividade observada pelo usuário. O prazo nunca supera o limite absoluto. O logout invalida a credencial em SQLite antes de devolver a expiração do cookie. Após troca de senha todas as sessões são encerradas, inclusive a atual.

### Limites e concorrência

Janela fixa de 15 minutos, persistida no SQLite. O cliente recebe 429 e Retry-After em segundos, e uma nova recusa não amplia a janela de bloqueio.

| Operação | Identidade | Endereço direto | Instalação |
|---|---:|---:|---:|
| Nova pré-sessão | — | 60 | 300 |
| Login | 5 | 30 | 120 |
| Reautenticação e alteração de senha combinadas | 5 | 30 | 120 |

A chave do login usa e-mail normalizado e a de confirmação usa o ID da identidade. A reserva é feita sob BEGIN IMMEDIATE antes do trabalho Argon2. Sucesso devolve uma reserva de conta, preservando falhas e outras tentativas em andamento. IP e teto global incluem sucessos. O backend confirma senha, estado ativo, CSRF, credencial e revogação quando retoma a escrita. Nenhum bloqueio de escrita é mantido durante o hash. O limite de paralelismo também responde 429 com espera curta. Falhas de banco deixam a operação sem autorização.

A dimensão de origem usa o par direto da conexão, agregando IPv6 por /64. O servidor ignora cabeçalhos forwarded e o entrypoint usa --no-proxy-headers e --no-access-log. Pessoas atrás de um proxy ou NAT podem compartilhar a cota. Uma sequência deliberada contra a mesma conta pode causar espera de até 15 minutos. Não há bloqueio permanente. O armazenamento usa digests das chaves de contagem, que são pseudônimos correlacionáveis e não anonimização.

Há limpeza oportunista em lotes de até 100 por tabela nas reservas admitidas. Removem-se janelas e pré-sessões vencidas, sessões com validade encerrada há mais de um dia e eventos anteriores a 90 dias. As verificações de acesso são imediatas e independem da coleta. A auditoria atual registra resultado, evento, instante e identificadores necessários. Logs de aplicação, acesso e proxy devem excluir corpo, query string, credenciais de autenticação, cookies, cabeçalhos sensíveis, segredos, campos financeiros e parâmetros SQL. Não ative debug em produção.

### Referências de implementação

- [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) e [pwdlib](https://frankie567.github.io/pwdlib/guide/).
- [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [OWASP CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) e [OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html).
- [Argon2-cffi](https://argon2-cffi.readthedocs.io/en/stable/api.html), [cookies do Starlette](https://starlette.dev/responses/), [HMAC do Python](https://docs.python.org/3/library/hmac.html) e [transações SQLite](https://www.sqlite.org/lang_transaction.html).

## Evidências da AUTH-2

A suíte [test_auth.py](../backend/tests/test_auth.py) usa SQLite temporário, relógio controlado e clientes distintos. Cobriu autenticação e sessão A/B, autorização administrativa e confirmação recente em rotas de ensaio, custo fictício para credencial ausente ou inativa, rehash, troca de senha, sessão encerrada e reativação sem reviver credenciais. Verificou também cookie HTTPS, host e origem, fixação, CSRF anônimo e autenticado, cabeçalhos duplicados, submissão por formulário, expiração, repetição, redirecionamento entre contas, credenciais em entradas inválidas, limites concorrentes e falha de banco com rollback. Na revisão de AUTH-2, 39 operações foram testadas em manutenção com e sem identidade.

O [ensaio Firefox](../e2e/test_auth.py) usa uma cópia nova, Uvicorn em loopback e perfil temporário. Verifica login, leitura de perfil, inacessibilidade do cookie a document.cookie, ausência de credenciais no armazenamento local e de sessão, rejeição de logout sem CSRF e com o desafio antigo, bloqueio financeiro sem sessão na AUTH-2 e invalidação após sair. O navegador usou HTTP local. A validação de cookies Secure e origem HTTPS foi feita com o cliente ASGI. A infraestrutura TLS, a bateria financeira de navegador e o uso por familiares exigem as próximas fases.

## AUTH-3 · Verificação de isolamento

[test_isolation.py](../backend/tests/test_isolation.py) usa sessões independentes de administrador e usuário comum. O teste compara as respostas antes e depois da atividade do outro, executa mutações cruzadas concorrentes nos dois sentidos, verifica filtros, relações, comparações, recibos, dashboards e arquivos CSV. Testa também recusa de sessão ORM sem contexto, consultas por chave, troca de titular, atualização coletiva, CSRF cruzado e logout. O inventário OpenAPI percorre 37 operações para verificar autenticação e CSRF. [Integridade SQLite](../backend/tests/test_multiuser_migration.py).

Os IDs globais estáveis podem revelar lacunas na sequência. O servidor continua obrigado a validar a propriedade. Um arquivo CSV baixado permanece acessível a quem tiver acesso à pasta de downloads. O papel admin não protege contra o operador do sistema de arquivos.

Para revisar novas consultas, verifique o [escopo de carga no SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/queryguide/api.html#sqlalchemy.orm.with_loader_criteria) e a [orientação de autorização da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html). Consultas ORM que só retornam contagens podem ter a lista de mapeadores de saída vazia. A suíte exercita este caso, somatórios e uma subconsulta com registros dos dois titulares.

## AUTH-6 · Implantação validada em ensaio

A imagem executa com UID/GID 10001, raiz somente leitura, capacidades removidas e no-new-privileges. O Compose publica em 127.0.0.1. Para acesso familiar, use rede privada ou VPN com encaminhamento TCP até a porta TLS. Cabeçalhos forwarded são ignorados. Proxies que terminam TLS e encaminham HTTP precisam de uma configuração adicional e de novo ensaio.

Prepare fullchain.pem e privkey.pem em diretório externo privado, legíveis pelo UID 10001. Restrinja o diretório e a chave, concedendo somente a leitura necessária ao processo. Defina FINANCE_ENV=production, FINANCE_ORIGIN com a origem HTTPS canônica e FINANCE_TLS_DIR com o caminho absoluto. Use docker-compose.yml junto com docker-compose.tls.yml. O certificado deve corresponder ao domínio e ser confiável para os navegadores da família. Renove o certificado e recrie o serviço antes de vencer. As chaves ficam fora do contexto de build.

O entrypoint exige banco 0007 preparado offline e certificado legível. A aplicação continua responsável pela validação de Host e Origin. O healthcheck usa loopback e a cadeia montada como âncora de confiança, dispensando a comparação do nome público com o endereço interno. Somente o healthcheck usa essa exceção de nome. A confiança TLS dos clientes continua obrigatória.

Antes de iniciar a instalação, confira o projeto Compose e o volume selecionado. Prepare e valide a cópia conforme MIGRATION_MULTIUSER.md, mantenha o backup privado, confira titulares e administradores ativos e só então promova a cópia mediante autorização. A restauração limpa sessões, pré-sessões, convites e recuperações. Revise o estado de contas e senhas antigas que retornam ao estado do backup.

O comando de configuração pode ser conferido sem iniciar serviços.

```sh
docker compose -f docker-compose.yml -f docker-compose.tls.yml config --quiet
```

Para a inicialização autorizada após a preparação do volume, use os mesmos dois arquivos com up -d --wait. A publicação continua em loopback. Configure a VPN ou o encaminhamento TCP separadamente e teste acesso, certificado, login, logout e backup pelo endereço final.


## Evidências e limites da AUTH-6

Na execução final passaram 114 testes do backend, incluindo o ensaio adicional de restauração, 11 testes de frontend e 12 E2E no Firefox, incluindo desktop, 360 px, troca de titular, convites e recuperação. Build, typecheck, lint, formatação, Ruff e mypy passaram. A imagem Docker foi construída e executada com rede externa desabilitada e armazenamento tmpfs sintético. Foram verificados HTTP local, HTTPS com certificado temporário, cookie Secure, HSTS, documentação bloqueada e recusa de banco ausente ou certificado ausente.

Os ensaios de migração cobrem 0005 e 0006, banco novo, IDs, contadores, referências históricas, totais, invariantes SQLite, falhas, WAL e invalidação de credenciais temporárias restauradas. O teste final compara todas as linhas persistidas financeiras após backup e restauração.

O certificado usado no ensaio é temporário e local. A confiança pública, renovação automatizada, domínio real e caminho VPN precisam ser verificados na implantação escolhida. Os E2E foram executados no Firefox. Não foi executado pentest externo nem auditoria de CVEs das dependências nesta fase. O operador do servidor tem acesso privilegiado aos arquivos e os administradores capazes de emitir recuperações podem assumir contas. SQLite mantém um escritor e um worker. A CSP admite estilos inline para a interface existente. Mantenha arquivos exportados e área de transferência sob controle do dispositivo.

A revisão dos cabeçalhos e transporte consultou a [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html), as [configurações Uvicorn](https://www.uvicorn.org/settings/) e a [publicação de portas Docker](https://docs.docker.com/engine/network/port-publishing/).

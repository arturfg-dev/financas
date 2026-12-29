# Evolução do Finanças para SaaS na AWS

Análise de 29/12/2026, baseada no código deste repositório e nas fontes oficiais vinculadas. Este documento é uma proposta de evolução. O produto entregue continua sendo uma instalação autogerida com SQLite. A infraestrutura descrita exige implementação, testes e aprovação próprios.

## Recomendação

Começar com EC2 e um piloto por convite, mantendo uma instância e um escritor SQLite em EBS. Medir carga, restauração e suporte antes de oferecer disponibilidade contratual. Para abrir uma oferta comercial com múltiplas réplicas, evoluir o banco para PostgreSQL gerenciado e separar a administração do serviço da administração de cada cliente. Adotar EKS quando houver necessidade de operação Kubernetes e equipe para mantê-lo.

A escolha de orquestrador deve seguir os objetivos de isolamento, operação e custo do produto. Esses aspectos são tratados pela AWS como parte da arquitetura SaaS. [AWS SaaS Lens](https://docs.aws.amazon.com/wellarchitected/latest/saas-lens/saas-lens.html).

## Evidências e limitações atuais

| Área | Implementação observada | Consequência para hospedagem |
| --- | --- | --- |
| Persistência | SQLite em arquivo, timeout de 5 s e PRAGMAs em database.py | Banco e processo dependem do mesmo armazenamento local |
| Escritas | financial.py e autenticação usam BEGIN IMMEDIATE | Coordenação pensada para escritor SQLite |
| Identificadores | financial_id_counters e atualização transacional | A estratégia precisa ser portada e testada em outro motor |
| Identidade | Sessões opacas, CSRF, convites e auditoria no banco | Estado centralizável, sem necessidade imediata de JWT |
| Recursos de login | Argon2id com dois slots por processo em auth/passwords.py | Réplicas multiplicam o consumo potencial de memória e CPU |
| Rede | TLS direto, origem única, cabeçalhos forwarded ignorados | Proxy precisa de integração deliberada |
| Autorização | Titular individual e papel admin da instalação | Falta distinguir equipe do provedor e administração do cliente |
| Recuperação | Links emitidos por admin e CLI offline | Suporte humano privilegiado exige governança e rastreabilidade |
| Backup | Cópia SQLite completa e restauração offline | Restore de um cliente isolado ainda precisa de projeto |
| Operação | Um worker, limpeza oportunista, sem fila de tarefas | HA, tarefas agendadas e escala exigem alterações |

As evidências estão em [database.py](../backend/src/finance_app/database.py), [financial.py](../backend/src/finance_app/financial.py), [autenticação](../backend/src/finance_app/auth/) e [portabilidade](../backend/src/finance_app/portability/). Não houve benchmark AWS nesta entrega. Quantidade de usuários suportada, custo mensal e SLA devem ser medidos.

## Definir o cliente e a fronteira de dados

Há duas decisões diferentes de produto.

1. Cada pessoa pode ser um cliente independente, preservando o escopo user_id atual.
2. Uma família ou organização pode ser um cliente com vários membros. Nesse modelo serão necessárias entidades de organização e associação, além de regras explícitas de compartilhamento.

A opção inicial proposta é manter finanças pessoais isoladas e cadastro por convite. O papel admin atual não deve virar automaticamente administrador global do SaaS. Uma pessoa que administra o provedor não deve ganhar acesso financeiro pelo simples fato de operar o serviço.

Para organizações futuras, definir tenant_id, memberships e papéis antes de alterar o esquema. Recursos que continuarem individuais devem validar tenant e usuário. Convites, categorias padrão, preferências, exportações, auditoria e chaves de cache devem obedecer à fronteira escolhida. Testes devem combinar dois clientes e duas pessoas dentro de um cliente, incluindo relações compostas e consultas agregadas.

O modelo de banco compartilhado com chaves por titular permite operação centralizada, mas exige disciplina contínua de autorização. Uma alternativa com banco separado por cliente facilita restauração e reduz o conjunto atingido por uma falha de consulta, ao custo de migrações e provisionamento por banco. Escolher essa estratégia antes da abertura comercial. Um namespace Kubernetes sozinho não estabelece isolamento de dados da aplicação.

## EC2 para piloto controlado

Arquitetura proposta para um piloto pequeno com disponibilidade limitada.

```mermaid
flowchart LR
    U[Usuários autorizados] --> T[Entrada HTTPS]
    T --> A[EC2 com monólito e um worker]
    A --> D[EBS com SQLite]
    A --> B[Backup consistente]
    B --> S[S3 privado e criptografado]
```

O EBS deve manter o diretório de dados fora da camada descartável do container. Preparar o usuário inicial offline, criptografia do volume, IAM mínimo, monitoramento de espaço e backup SQLite consistente. Uma cópia do arquivo durante escrita ou um snapshot de disco sem coordenação não substitui a rotina de backup validada.

O piloto aceita parada para atualizações e recuperação da instância. O plano de desastre precisa incluir reconstruir EC2, anexar ou restaurar dados, invalidar sessões e tokens e comparar saldos. Uma falha de zona pode exigir restauração em outra zona. Não prometer failover automático do aplicativo baseado nessa topologia.

O acesso operacional deve usar um canal administrado e rastreado, preferencialmente sem SSH público. Imagens ficam em registro com versão e digest. Separar produção e homologação em contas ou fronteiras IAM claras. Contas humanas devem ter MFA. O host precisa de atualizações do sistema e rotina de renovação de certificados.

## Entrada HTTPS e proxies

A implementação atual aceita produção somente quando o próprio request é HTTPS e o Host corresponde à origem. Ela ignora forwarded. Portanto, colocar um ALB com TLS e target HTTP diante da imagem atual causa rejeição de requisições válidas.

Duas estratégias podem ser implementadas e testadas.

- Usar HTTPS no target e manter o transporte seguro até o monólito. Verificar Host, healthcheck, ciclo de certificados internos e origem.
- Terminar TLS no balanceador e adaptar a aplicação para aceitar metadados somente de proxies comprovadamente confiáveis. O tráfego direto ao backend deve ser bloqueado por rede e a cadeia de IPs precisa ser validada.

O ALB pode acrescentar informações de encaminhamento. A aplicação deve considerar a cadeia e a configuração do balanceador antes de usar um endereço para rate limiting. Sem essa integração, todos os clientes podem compartilhar a cota do proxy. [Cabeçalhos do ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/x-forwarded-headers.html).

Manter uma origem para frontend e API simplifica cookies, CSRF e CORS. TLS, Secure, HttpOnly, SameSite, Origin e Host continuam obrigatórios. Não colocar documentos autenticados em cache compartilhado. CDN deve servir apenas assets públicos versionados após revisão do comportamento.

## PostgreSQL e disponibilidade

Para múltiplas instâncias, a proposta é RDS PostgreSQL. Essa alteração deve ser uma fase própria, preservando a distribuição autogerida com SQLite enquanto houver suporte a ela.

Portar o código exige revisar SQL bruto, PRAGMAs, schema de migração, bootstrap, validação da revisão, contadores, geração de IDs e backup. BEGIN IMMEDIATE precisa ser substituído por transações e locks apropriados ao motor. SQLAlchemy não torna esses caminhos automaticamente portáveis.

Convites e resets precisam de consumo único mediante locks ou atualizações condicionais. A proteção do último administrador precisa serializar as alterações pertinentes. Pagamentos concorrentes não podem exceder a fatura. Conversões e confirmações de recorrência precisam de unicidade e idempotência. Os testes atuais SQLite devem continuar e ganhar execução equivalente em PostgreSQL real, inclusive deadlocks, retries e rollback.

No RDS Multi-AZ com um standby, a réplica síncrona permite failover, mas não serve como réplica de leitura. O desenho de leitura da aplicação precisa preservar consistência para sessões e finanças. Réplicas assíncronas podem fornecer dados atrasados. [Multi-AZ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html), [réplicas de leitura](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html).

Migração proposta.

1. Gerar snapshot consistente da origem e ensaiar a conversão.
2. Importar IDs e datas sem alterações financeiras e posicionar os geradores de IDs após o maior valor reservado.
3. Validar contagens, centavos, relações, históricos de exclusão, recibos de conversão e preferências.
4. Comparar dashboards, projeções e exportações por titular, mês e ano.
5. Fazer corte em janela de manutenção com origem bloqueada para escrita.
6. Disponibilizar somente depois das validações e revogação dos tokens copiados.
7. Preservar rollback anterior ao corte. Depois de novas gravações, rollback exige conciliação explícita.

## EKS após remover o estado local

Arquitetura proposta para uma operação com múltiplas réplicas.

```mermaid
flowchart LR
    U[Clientes] --> L[Entrada HTTPS]
    L --> P[Pods FastAPI em zonas distintas]
    P --> R[RDS PostgreSQL]
    P --> S[S3 privado para backups e exportações temporárias]
    P --> M[Métricas e eventos sanitizados]
```

Frontend pode continuar servido pelo monólito para preservar a arquitetura. A aplicação deve ficar sem dependência de arquivo local persistente para finanças e sessões. O deploy deve ter requests e limits, probes, graceful shutdown, distribuição entre zonas, PodDisruptionBudget e política de atualização compatível com o banco.

Executar uma migração por release em Job exclusivo, com backup e revisão do esquema antes de promover os pods. Readiness deve testar capacidade de servir sem expor dados. Liveness não deve gerar ciclos de restart por uma indisponibilidade transitória do banco. HPA precisa considerar memória e pressão de autenticação, além de CPU. Dimensionar o pool de conexões multiplicando pods e workers e reservando capacidade administrativa no RDS.

A imagem atual pode funcionar em um único pod com EBS e estratégia Recreate, mas preserva o limite de um escritor e interrupções de troca do pod. Não usar um SQLite compartilhado em EFS para permitir réplicas concorrentes. A documentação SQLite alerta para falhas de locking e comportamento em arquivos de rede. EBS no EKS depende do driver e possui restrições de execução, como ausência de suporte a volumes EBS em pods Fargate. [SQLite sobre rede](https://www.sqlite.org/useovernet.html), [EBS no EKS](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html).

Manter identidades de workload com IAM mínimo, bloqueio de acesso indevido a metadados, políticas de rede, runtime sem root, volumes somente leitura e controle de imagens. A operação de IAM, workloads, rede e upgrades continua sob responsabilidade do operador do cluster. [Segurança EKS](https://docs.aws.amazon.com/eks/latest/best-practices/security.html).

## Identidade, abuso e suporte

Manter sessões no servidor. Banco compartilhado pode coordenar revogação e rate limiting entre réplicas, desde que as reservas sejam atômicas. Redis só deve ser avaliado depois de medir contenção e latência.

Argon2id consome 64 MiB por execução na configuração atual. Dois slots por processo exigem orçamento de memória adicional ao aplicativo e ao runtime. O limite agregado cresce com pods e workers. Medir login legítimo e rajadas de abuso antes de definir limites e autoscaling.

A recuperação assistida atual pressupõe administradores confiáveis. Um SaaS precisa decidir quem pode emitir resets, quais verificações de identidade são aceitas e se haverá recuperação self-service por e-mail. Integração de e-mail implica verificação real, reputação de envio, expiração, prevenção de enumeração e custos. MFA para operadores e ações de suporte com justificativa e expiração devem entrar antes da abertura ampla.

Cadastro público, cobrança e integrações externas são trabalhos futuros sujeitos a autorização. Antes deles, definir plano de cancelamento, exportação, exclusão, retenção e suporte. Aplicar cotas a exportações e relatórios pesados para que um cliente não esgote recursos de outros. Tasks futuras devem carregar contexto explícito de titular e chave de idempotência.

## Backups, observabilidade e privacidade

Definir RPO e RTO com objetivos mensuráveis. Exemplo de proposta a negociar para uma versão comercial é RPO de 15 minutos e RTO de 2 horas. Esses valores não foram medidos nem garantidos.

RDS oferece recuperação pontual para uma nova instância. Um restore precisa incluir reconfiguração da aplicação, invalidação das credenciais temporárias restauradas e conferência financeira. Backups continuam precisando de retenção, criptografia, testes e acesso segregado. [Recuperação pontual RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html).

Medir disponibilidade, latência p95, erros, locks, uso de conexões, falhas de login, limites de Argon2, crescimento do banco, idade do backup e tempo de restauração. Logs devem usar IDs operacionais e eventos sanitizados. Remover descrições financeiras, parâmetros de busca, senhas, cookies e links temporários.

Definir classificação de dados, retenção por finalidade, exclusão/exportação por titular e acesso de suporte. Submeter política de privacidade, contratos, bases legais, comunicação de incidentes e tratamento por terceiros a revisão jurídica adequada aos mercados atendidos. Criptografia de discos não impede o operador autorizado de ler os dados. Evidências de conformidade exigem processos e verificação próprios.

## Custos e decisão EC2 versus EKS

| Critério | EC2 | EKS |
| --- | --- | --- |
| Início com SQLite | Uma instância e disco persistente, operação simples | Um pod persistente mantém o mesmo limite e adiciona operação Kubernetes |
| Alta disponibilidade | Exige banco externo e múltiplas instâncias | Exige banco externo, múltiplos pods e configuração de disponibilidade |
| Operação | Sistema, Docker, deploy e backup | Cluster, nodes, add-ons, workloads, rede e banco |
| Escala | Vertical inicialmente, horizontal após portar o estado | Horizontal após portar o estado e validar concorrência |
| Adequação proposta | Piloto e primeira oferta com equipe pequena | Operação com Kubernetes já justificada por equipe e carga |

Estimar EC2 ou nodes, EBS, RDS, balanceador, tráfego, NAT ou endpoints, backups, logs, KMS e suporte humano. EKS acrescenta plano de controle e operação dos add-ons. Sem região, carga, retenção e SLO definidos, um preço mensal seria especulativo. Usar a calculadora AWS com esses parâmetros e medir custo por cliente ativo, incluindo suporte e restauração.

## Plano e critérios de liberação

| Fase | Resultado exigido |
| --- | --- |
| Descoberta | Cliente/tenant definido, política de recuperação, privacidade, SLO e orçamento aprovados |
| Piloto EC2 | TLS, backup externo, alertas, restore e instalação reproduzível validados com dados sintéticos |
| Portabilidade | PostgreSQL com preservação integral, invariantes e testes concorrentes aprovados |
| Operação comercial | Suporte auditado, retenção/exclusão, processo de incidentes e teste de carga demonstrados |
| Réplicas | Sessões, limites e operações financeiras consistentes entre instâncias |
| EKS | Migração por release, failover, probes, escalabilidade e rollout ensaiados |

A decisão recomendada é validar a oferta e sua operação em EC2 antes de adotar EKS. A liberação comercial depende da medição dos critérios acima e de revisão de segurança independente. Este documento não cria recursos AWS nem altera o banco ou a arquitetura executável.

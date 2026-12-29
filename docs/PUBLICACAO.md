# Preparação do repositório público

A distribuição inclui código, testes, migrações, lockfiles e documentação. Os documentos de produto e manutenção ficam em docs. AGENTS.md e SECURITY.md permanecem na raiz como pontos de entrada para contribuidores e relatos.

Anotações pessoais de sessões, prompts de desenvolvimento e memórias de agentes foram retirados da distribuição. Dados, bancos, backups, chaves, ambientes locais, dependências e caches devem permanecer ignorados. O contexto Docker usa uma lista explícita de arquivos necessários.

## Histórico Git

A preparação substitui os commits de desenvolvimento por um commit inicial contendo o estado revisado, na branch main. Uma cópia privada de recuperação do histórico e da árvore anterior é mantida fora do repositório de publicação.

Após essa reescrita, clones antigos conservam o histórico anterior. Para publicar, use um repositório GitHub vazio e revise o conteúdo antes do primeiro push. Reescrever histórico local não remove cópias já compartilhadas. Qualquer credencial que tenha sido exposta deve ser rotacionada independentemente do Git.

## Verificação antes de publicar

- Revisar os arquivos rastreados, especialmente documentação, exemplos e fixtures.
- Conferir que Git ignora .env, bancos, backups, certificados e perfis de teste.
- Construir a imagem e ensaiar instalação e restauração em volume sintético.
- Confirmar licença de distribuição e atribuições de dependências.
- Habilitar private vulnerability reporting no GitHub e proteção da branch principal.
- Fazer o primeiro push apenas depois da revisão do mantenedor.

Os relatórios de validação anteriores estão no roadmap e em historico. O fluxo atual de instalação está no README e os testes reproduzíveis estão em DESENVOLVIMENTO.md.

## Validação desta preparação

Passaram 121 testes de backend e 11 de frontend, build, lint, formatação, typecheck, Ruff e mypy. O ensaio e2e/docker_smoke.py validou imagem sem banco ou segredos, usuário não-root, publicação em loopback, login, persistência, rebuild e restauração em volume novo. Os links locais dos documentos foram conferidos. A suíte Firefox não foi repetida nesta reorganização. O último resultado de 13 E2E está registrado no roadmap.

A distribuição atual usa a licença MIT, aprovada pelo mantenedor, com texto em LICENSE na raiz e cópia na imagem Docker. A busca por padrões de segredos na árvore final é limitada a formatos conhecidos e não comprova ausência de toda informação privada. Um trecho potencialmente sensível do README foi removido. Se correspondia a uma credencial real, sua rotação deve ocorrer antes de compartilhar a instalação ou o repositório.

## Licenciamento

A licença MIT permite uso, modificação e distribuição, inclusive comercial, com preservação dos avisos de copyright e licença. O mantenedor pode avaliar outros termos para versões futuras. As cópias já distribuídas sob MIT conservam as permissões concedidas. Contribuições e componentes de terceiros exigem consideração dos respectivos direitos antes de uma mudança de licença.

Referências oficiais do texto e permissões estão na [OSI](https://opensource.org/license/mit) e no [Choose a License](https://choosealicense.com/licenses/mit/).

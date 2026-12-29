# Identidade visual

A marca combina uma carteira verde com moeda clara, contorno escuro e fundo transparente. O nome continua em texto no componente Brand para preservar legibilidade. O ícone é decorativo quando acompanha o nome.

A imagem original foi gerada com a ferramenta integrada image_gen, usando o prompt abaixo. O original está em assets/financas-icon-source.png. A exportação para PNG 256×256 e favicon 32×32 foi feita por canvas do navegador, preservando transparência e sem novas dependências. Os arquivos distribuídos ficam em frontend/public.

> Create one finished app icon for an original Brazilian personal-finance web app called Finanças. No text, no lettering, no wordmark. Minimal flat graphic logo: a friendly compact upright wallet silhouette in deep forest green with a mint green front flap and a small warm cream coin peeking above, bold near-black crisp outlines, gently rounded corners. Centered compact silhouette, straight-on, balanced asymmetry. Premium simple editorial identity, calm and approachable. Must read extremely clearly at 32px and on pale sage backgrounds. Very few large shapes, uniform thick contour. No gradients, no shadows, no mockup, no chart, no border tile, no background. Actual transparent background. Square image, icon fills most of canvas with 6 percent clear margin.

O componente DirectionIcon usa sinais tipográficos com preenchimento verde para receita e vermelho para despesa, com contorno preto. Esses sinais acompanham rótulos textuais e usam aria-hidden. O seletor usa radios nativos com foco visível e os mesmos valores anteriores de tipo. Transferências, aportes e resgates permanecem distintos de receitas e despesas. O formulário e a lista mantêm as validações e o escopo autenticado existentes.

O Docker copia frontend/public durante o build. O teste de imagem verifica que os PNGs são servidos, e o E2E verifica alternância entre receita e despesa, persistência dos tipos, saldo resultante e layout móvel.

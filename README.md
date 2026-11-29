# Mais Vendidos do Dia

Site de afiliado que mostra, todo dia, os produtos mais vendidos de cada categoria do Mercado Livre.

## Como funciona

1. Todo dia às 06:00 (Brasília), o GitHub Actions roda `build.py`.
2. O script consulta a API oficial do Mercado Livre:
   - `/highlights/MLB/category/{id}`: os 20 mais vendidos de cada categoria
   - `/trends/MLB`: as buscas em alta
3. Ele compara com o ranking de ontem (`data/history.json`) para mostrar quem subiu, quem caiu e o que é novo.
4. Gera as páginas em `public/`, com links de afiliado (`matt_word` e `matt_tool`), sitemap, robots.txt e dados estruturados para o Google.
5. Publica no GitHub Pages, no domínio maisvendidosdodia.com.br.

Se a API falhar num dia, o site é refeito com os dados da última atualização, para não sair do ar.

## Segredos (Settings > Secrets and variables > Actions)

| Nome | O que é |
|---|---|
| `ML_CLIENT_ID` | Client ID do app em developers.mercadolivre.com.br |
| `ML_CLIENT_SECRET` | Secret Key do mesmo app |
| `ML_REFRESH_TOKEN` | Refresh token inicial (o robô troca sozinho a cada dia) |
| `GH_PAT` | Token do GitHub com permissão "Secrets: read and write" só neste repositório, para o robô guardar o novo refresh token |

Variáveis opcionais: `AFF_WORD` (etiqueta de afiliado) e `AFF_TOOL`.

## Atualizar na hora

Aba **Actions > Atualizar site > Run workflow**.

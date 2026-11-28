# Desenhos do Claude Design

Desenhos das telas novas. Decisões e contexto em
`Olho na Pista/Hackathon/Decisões de produto (telas e agentes).md`.

**Para ver:** dê dois cliques no `.html` da tela. É um arquivo único, com as imagens embutidas, e mostra todas as
pranchas do canvas uma abaixo da outra. São **desenho**, não a tela funcionando: os números são exemplos
coerentes com o que o backend produz.

| Arquivo | Tela | Pranchas |
|---|---|---|
| `na-rua.html` | Na rua | replay às 09:05 (estado principal), o agente descarta um sinal, placar do fim do dia |
| `gestao.html` | Hoje, Chamados e Rotas | uma prancha por tela, com o painel "O que o agente está fazendo" em cada uma |

A tela Rotas é só desenho: o agente de rotas e as ferramentas que aparecem nela (`chamados_abertos`,
`equipes_do_dia`, `conferir_rota` e as outras) ainda não existem no código.

As pastas com o mesmo nome (`na-rua/`, `gestao/`) guardam a fonte do canvas (`canvas.json` e um `.dc.html` por prancha).
Servem para regerar o HTML ou republicar o canvas; não abrem sozinhas no navegador.

Para servir a pasta localmente: `python -m http.server 8767 --directory design/claude-design` (configuração
`desenhos` em `.claude/launch.json`).

---
tags: [olho-na-pista, hackathon, decisoes, produto]
atualizado: 2026-11-28 15h20 (horário do Rio)
autor: time Gente Boa (registrado com Claude)
---

# Decisões de produto: telas e agentes

Voltar para [[00 - Início]]. Registro do que o time decidiu na conversa das 14h30 às 15h20 de 28/11. Substitui o
desenho antigo de [[Tickets do time]] e [[Escopo do MVP e cortes]] no que conflitar.

## Decidido

1. **O produto não é um chat.** É uma aplicação de gestão: a pessoa abre e encontra o trabalho dos agentes já
   feito. A pessoa lê, confirma o que o agente deixou em dúvida e aprova.
2. **Todo mundo vê o mesmo aplicativo.** Sem perfis e sem seletor de órgão. O órgão aparece como dado (coluna,
   cor da rota), não como modo de uso.
3. **Cinco telas:** Boas-vindas, Hoje, Na rua, Chamados e Rotas (detalhe abaixo).
4. **Três agentes, e cada um aparece numa tela:** percepção (Na rua), julgamento (Chamados) e rotas (Rotas).
5. **A rota é feita por um agente, não por código comum.** Ele recebe vários pontos e monta várias rotas.
6. **As rotas são para os órgãos da Prefeitura:** cada problema vai para a equipe do órgão que resolve aquilo
   (buraco para a Conservação, galho ou árvore caída para a Comlurb). **Não podemos errar o protocolo da
   Prefeitura.**
7. **Cenários simulados.** Um botão escolhe o cenário do dia (exemplo: "Madrugada de chuva forte", com
   alagamentos, árvores caídas e bueiros) e o sistema mostra o que faria com ele. É como mostramos o produto ao
   júri sem dados reais.
8. **A página de boas-vindas é a primeira coisa que o jurado vê:** uma animação esquemática, só de front
   (JavaScript), com o ônibus andando, o acelerômetro e a câmera, o solavanco no buraco e o dado sendo processado.

## As telas

| Tela | Pergunta que responde | Agente que aparece | O que a pessoa faz | Estado em 28/11, 15h20 |
|---|---|---|---|---|
| **Boas-vindas** | O que é este produto? | Os três, em animação | Assiste e entra | Não existe. Base: a cena `V1_Site/site/nascimento/` |
| **Hoje** | O que aconteceu e o que precisa de mim? | Resumo dos três | Escolhe o cenário, roda o dia, abre as pendências | Parte dos números sai de `GET /api/pos-dado/painel` |
| **Na rua** | O que os ônibus estão sentindo? | Percepção | Só assiste (replay do dia simulado) | Existe como cena gravada; desenho novo pronto |
| **Chamados** | O que foi encontrado e de quem é? | Julgamento, escancarado para o júri | Confirma o duvidoso, dá baixa no reparo | É a Central do operador (`/operador`) |
| **Rotas** | Quem vai onde nos próximos dias? | Rotas | Aprova a rota ou pede outra | Não existe: falta o agente e a tela |

## Frentes de construção (uma pessoa por frente)

| Frente | O que entra | Dono |
|---|---|---|
| 1 | Página de Boas-vindas e tela Hoje | a definir |
| 2 | Rotas: o agente que calcula as rotas (e a página, junto com a frente 3) | a definir |
| 3 | Página Rotas | a definir |
| 4 | Tela Chamados, com o agente do pós-dado escancarado para o júri | a definir |

> [!warning] A confirmar pelo time
> Na divisão falada, "Rotas" apareceu em duas frentes (2 e 3) e a tela **Na rua ficou sem dono**. Confirmar se a
> frente 3 é mesmo a página Rotas ou se era a Na rua. Preencher os nomes na coluna Dono.

## Desenhos (Claude Design)

Os links são privados: quem criou precisa compartilhar pelo menu Share da página para o resto do time abrir.
Os arquivos-fonte ficam em `design/claude-design/`, para qualquer pessoa (ou o Claude de cada um) ler o desenho
direto do repositório. Eles não abrem sozinhos no navegador: são a fonte do canvas, e as imagens apontam para o
artefato.

| Tela | Link | Fonte no repositório |
|---|---|---|
| Na rua (estado principal, descarte de um sinal, placar do fim do dia) | https://claude.ai/artifact/FBXb9YkqeFfPohwkGgv7FG | `design/claude-design/na-rua/` |
| Hoje, Chamados e Rotas | em produção; o link entra aqui quando ficar pronto | `design/claude-design/gestao/` |
| Mapa do que existe hoje (fluxo, agentes, telas, duplicações) | https://claude.ai/artifact/F3hEAWgazBWHebPySgM9pe | — |

## Recomendações ainda não confirmadas pelo time

- **Protocolo da Prefeitura numa tabela no código, com a fonte de cada linha.** O agente de rotas consulta a
  tabela por ferramenta (como `verificar_jurisdicao` já faz) e não decide o órgão sozinho. Hoje só 3 dos 16 tipos
  têm prazo de fonte oficial (buraco 6 dias úteis, obra de concessionária 15, semáforo 3); os outros 13 são
  aproximação do time (`backend/data/subtipos_catalogo.csv`). Conferir na carta de serviços, começando pelos
  tipos do cenário de chuva, e pedir a um mentor da Prefeitura para olhar.
- **"Replay do dia simulado", nunca "ao vivo".** O processamento é em lote e tudo é simulado; a animação de
  boas-vindas leva o rótulo "ilustração". Simulado sem aviso desclassifica.
- **Um app só, no Railway,** com a Boas-vindas na raiz, para o jurado ter um link.
- **Fio caído é da Light** (não é órgão da Prefeitura): o chamado encaminha, a rota não manda equipe municipal.

## Pendências que vêm de antes (não resolvidas)

- [ ] Produção sem `OPENAI_API_KEY`: o `/health` do Railway está "degraded" e o julgamento decide por `regras-v1`.
      O README e o pitch dizem que o `gpt-5.5` decide em produção.
- [ ] Clicar **Reiniciar demo** em `/operador` antes de enviar o formulário (há dados de teste).
- [ ] Mapa do site com 100 mil pontos sintéticos sem selo SINTÉTICO.
- [ ] O site mostra a regra antiga (0,5 a 0,75 vai para revisão); o código usa 0,45 e exige 3 ônibus para abrir.
- [ ] Formulário até **17h30**.

---
tags: [olho-na-pista, hackathon, demo]
---

# Roteiro da demo

Voltar para [[00 - Início]].

## Teste do jurado sozinho (vai no README)

O jurado precisa concluir sem ajuda. Quatro passos, cada um com o resultado esperado:

1. **Abrir a aba Simulador → "Rodar 1 hora de frota".**
   Espera: picos aparecendo no mapa (selo SIMULADO). Em segundos, a Sentinela abre alguns chamados, anexa evidências a outros e manda 1 ou 2 para a fila de revisão.
2. **Aba Chamados → "Novo chamado" → enviar uma foto de buraco e clicar no mapa.**
   Espera: a Sentinela diz se é buraco, a gravidade, a rua oficial, se já existia chamado perto e de quem é a via.
3. **Aba Agenda → "Planejar a semana".**
   Espera: uma proposta com os chamados por equipe e por dia, os atrasos marcados e o motivo de cada um. Escrever "a equipe 2 está de folga na sexta" e aprovar a nova versão.
4. **Aba Rota → "Rota de hoje, equipe 1".**
   Espera: paradas numeradas no mapa, km antes e depois, horário de cada parada. Dar baixa na primeira parada.

Em qualquer chamado: **"Linha do tempo"** mostra o que cada agente decidiu e quem aprovou.

## Pitch de 6 minutos (finalistas)

| Tempo | O quê |
|---|---|
| 0:00–0:45 | **Dor:** o buraco só existe para a Prefeitura quando alguém liga para o 1746. Prazo de 6 dias úteis, fila sem critério visível. Citar o usuário entrevistado |
| 0:45–1:15 | **Ideia:** a frota de ônibus como sensor da cidade e um ciclo fechado com três agentes |
| 1:15–4:15 | **Demo ao vivo:** simulador → Sentinela abre e manda revisar → aprovar uma revisão → Planejador propõe a semana e explica um atraso → ajuste do gestor → Roteirizador monta a rota → linha do tempo |
| 4:15–5:00 | **Números:** buracos achados contra o gabarito, chamados no prazo contra a ordem de chegada, km economizados |
| 5:00–5:40 | **Honestidade:** o que é simulado (sensores de ônibus) e o que é real; o próximo passo é o piloto com os dados do COM Rio e a integração com o sistema de atendimento |
| 5:40–6:00 | Fecho em uma frase |

## Plano B da demo

- Vídeo de 60 segundos gravado antes, só para emergência (não substitui o deploy).
- Botão "Carregar cenário de demonstração" que recria um estado conhecido, com selo e aviso de que é um cenário.
- `LLM_FAKE=1` como último recurso, avisando o júri.

Ver também: [[Rubrica]], [[Escopo do MVP e cortes]].

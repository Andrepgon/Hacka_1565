---
tags: [olho-na-pista, pesquisa, pitch]
---

# Diferença para o ChatGPT

Voltar para [[00 - Início]].

> [!quote] Frase do pitch
> O ChatGPT olha uma foto e diz "é um buraco, ligue 1746". O Olho na Pista acha o buraco que ninguém reportou, sabe se já existe chamado, de quem é a via, em que dia a equipe vai e por onde ela passa. E registra quem aprovou cada passo.

## O teste

| Pergunta | ChatGPT com a foto | Olho na Pista |
|---|---|---|
| É um buraco? | Sim, responde bem | Sim, e devolve gravidade, pista ou calçada e sinal de concessionária num formato validado |
| Onde exatamente? | Depende do que o usuário escrever | Trecho oficial de logradouro (`cl`, rua, bairro, hierarquia) |
| Já existe chamado? | Não sabe | Procura no raio de 30 m e anexa a evidência |
| De quem é a via? | Chuta | Regra em código: lista de vias concedidas + camada do DNIT + exclusões do 1746 |
| E o buraco que ninguém reportou? | Não tem como ver | Os picos de vibração de vários ônibus confirmam |
| Quando consertar? | Não tem a fila nem as equipes | Agenda por prazo em dias úteis, capacidade e impacto no ônibus |
| Por onde a equipe vai? | Não | Rota otimizada com janelas fora do pico |
| Foi consertado mesmo? | Não | Os próximos ônibus confirmam ou pedem reabertura |
| Quem decidiu? | Ninguém | Registro de cada proposta e de cada aprovação |

## Os três testes que usamos para nos julgar

1. **Sem o LLM, sobra produto?** Sim: o agrupamento de vibração, as regras de responsável, a agenda e a rota funcionam em código. O LLM lê imagens, traduz pedidos do gestor e explica.
2. **O produto fala primeiro?** Sim: a frota encontra o buraco antes de qualquer reclamação.
3. **Termina em ação registrada?** Sim: chamado aberto, agenda aprovada, rota executada e verificada.

Ver também: [[02 - Visão do produto]], [[Casos de referência]].

---
tags: [olho-na-pista, hackathon, observacoes, pos-dado]
autor: Gabriel (com Claude)
data: 2026-11-28
---

# Pontos de observação

Voltar para [[00 - Início]]. Leitura das regras do desafio (repositório `jucmaluco/builders-day-rio`), do cofre e do código até o commit `cacde9b`.

> [!abstract] Em uma frase
> O pré-dado está forte e o deploy está no ar. O que falta para pontuar é o **pós-dado**: o agente que julga, chama o humano e fecha o ciclo (verifica o conserto). Isso precisa aparecer **na tela**.

## 1. Como seremos avaliados (o que importa)

- **Primeiro, o jurado testa sozinho.** Ele abre o deploy, segue o exemplo do README e testa **sem ninguém do time ajudando**. Só os 5 melhores vão para o palco às 18h30. **Prazo do formulário: 17h30.**
- **Desclassifica:** deploy que só roda em `localhost` e resultado fixo apresentado como ao vivo. Tudo que for simulado leva o selo **SIMULADO**.
- **Pesos:** Impacto 30 · Fluxo agêntico 20 · Produto 15 · Engenharia 15 · Ideia 10 · Apresentação 10.
- **Fluxo agêntico nota 4–5:** o agente usa ferramentas, decide os passos, confere o próprio resultado, **chama o humano** quando há risco e cada decisão fica rastreável. Chat em cima de prompt ou sequência fixa vale nota 1–2.
- **Pitch:** 6 minutos com demo ao vivo, cortado no tempo. Slides são opcionais.

## 2. Estado atual

| Peça | Estado |
|---|---|
| Pré-dado (simulador, detectores, agente de percepção, API) | ✅ 102 testes, 9 de 9 do gabarito, lombadas filtradas |
| Deploy no Railway | ✅ No ar, `/health` ok. **Mas:** LLM falso, visão simulada e dados em **memória** (somem a cada deploy) |
| Pós-dado | ❌ Nenhum código |
| Telas do front | ❌ Só o template (sem `pages/`) |
| Chave do LLM, imagens, `DATABASE_URL` no deploy | ❌ Pendentes |

## 3. Pontos de atenção

1. **O pós-dado é onde estão os 20 pontos de fluxo agêntico.** O agente de percepção do pré-dado é quase todo regra. O júri vai procurar a decisão com revisão humana, e ela mora no pós-dado.
2. **O diferencial do pitch não pode ficar para o fim.** Vendemos o **ciclo fechado** (verificação do conserto), mas no [[Escopo do MVP e cortes]] ele está no P2. Precisa ir para o P0, mesmo em versão simples.
3. **O "9 de 9" contra o próprio gabarito pode parecer circular.** O `PUT /api/pre-dado/mundo` resolve: vira um botão "mudar o gabarito e rodar de novo" na tela, e o placar aparece depois disso.
4. **Ligar o deploy de verdade:** chave do LLM, `DATABASE_URL` e imagens. Hoje o jurado veria tudo simulado e em memória.
5. **Usuário com nome (30 pontos).** Usar o achado do relatório da Seconserva: meta de 90% de buracos no prazo contra 86,1% realizado, e 83% dos servidores podendo se aposentar. Melhor ainda se der para conversar com um mentor da Prefeitura e citar.

## 4. O enquadramento do pitch: mobilidade

**Não é "achar todo buraco da cidade". É "proteger a malha que o transporte público usa".**

- Transforma a limitação ("só vemos onde o ônibus passa") em critério ("cuidamos de onde passa mais gente").
- Encaixa na trilha de mobilidade.
- No sistema: cada ocorrência ganha **viagens de ônibus por dia no trecho** (GTFS, dado real), e a prioridade sai disso. Na tela: *"este buraco afeta 340 viagens/dia de 6 linhas"*.

## 5. Perguntas do comprador → funcionalidade

Fizemos o exercício de pensar como a Prefeitura contratante. Em vez de responder com argumento, o programa responde:

| Pergunta do comprador | Como o programa responde | Prioridade |
|---|---|---|
| Vai piorar meu indicador de prazo? | Chamado do ônibus entra como **detecção proativa**, separado do cidadão. O agente encaixa primeiro o que tem prazo | P0 |
| Quanto da cidade vocês cobrem? | **Mapa de cobertura** dos trechos monitorados, pintados pela frequência de ônibus | P0 |
| Sem gravidade, como priorizar? | Pontuação = viagens/dia + nº de ônibus que sentiram + tempo aberto + prazo | P0 |
| Falso positivo custa caro | **Placar contra o gabarito** + filtro das ~5,8 mil lombadas do OSM | P0 |
| E o chamado duplicado do cidadão? | O agente procura chamado a 30 m e **anexa** em vez de abrir outro | P0 |
| "Sumiu" pode ser só falta de ônibus | Só fecha com N passagens sem sinal; senão mostra "aguardando passagens" | P1 |
| Serve de prova contra a empreiteira? | **Dossiê do ponto** (antes e depois, ônibus, datas, imagens borradas) | P1 |
| Remendo rugoso não é buraco | Compara a intensidade antes e depois: caiu = ok, voltou = reabre | P1 |
| Mais uma tela para pouca gente | Saída no formato de chamado do 1746/SGRC (simulado) | P1 |
| Quem compra o resto (semáforo, árvore)? | Cada ocorrência já sai com o **órgão responsável**; filtro por órgão | P2 |
| Quem instala o sensor? | Funciona com câmera, acelerômetro ou os dois. Estudo em [[Onde instalar o acelerômetro (OF 1721-59)]] para o slide de próximos passos | P2 |

Contratação, preço, SLA e lock-in não têm resposta no sistema. Resposta honesta no júri: "próximo passo é um piloto numa gerência da Zona Oeste".

## 6. Proposta para o pós-dado até 17h30

**Um agente só, bem feito**, em vez de Planejador e Roteirizador completos:

1. Lê `GET /api/pre-dado/ocorrencias`.
2. Para cada ocorrência, usa ferramentas:
   - busca a evidência (`/capturas/{id}`, `/eventos/{id}`);
   - procura chamado aberto a 30 m;
   - verifica de quem é a via (jurisdição);
   - conta as viagens de ônibus por dia no trecho (GTFS).
3. Decide **abrir chamado (simulado), anexar, mandar para revisão ou descartar**, sempre com o motivo.
4. Tela de **revisão humana** (Confirmar e Descartar) e **linha do tempo** de cada chamado.
5. **Verificação:** roda mais um dia no pré-dado, e o agente fecha ou reabre o chamado com evidência.

**Demo em três telas:** "Rodar dia" (pré-dado) → "Fila do agente" (pós-dado) → "Fechar ou reabrir" (verificação). Se sobrar tempo, a agenda entra como ordenação simples por passageiros afetados e prazo.

## 7. Checklist de entrega

- [ ] Pós-dado com revisão humana e linha do tempo no deploy
- [ ] Chave do LLM, `DATABASE_URL` e imagens no Railway
- [ ] Botão de mudar o gabarito + placar na tela
- [ ] Selo SIMULADO em tudo que é simulado
- [ ] README: time, integrantes, trilha, problema (com o usuário), solução, arquitetura, **o que veio pronto**, deploy e **passo a passo do jurado**
- [ ] Formulário enviado até **17h30**
- [ ] Pitch de 6 minutos ensaiado (dor → ideia → demo → números → honestidade)

# Roteiro da demo: Olho na Pista

Tela principal: **`<URL do deploy>/operador`**. Tudo que aparece com o selo **SIMULADO** é simulado: ônibus, câmera,
acelerômetro e chamados do 1746. São reais o trajeto da linha 867 e as viagens/dia (GTFS da SMTR) e as ruas
(camada oficial de logradouros, quando a Prefeitura responde).

Antes de subir no palco: abrir `/operador`, clicar em **Reiniciar demo**, deixar a aba aberta e ter este roteiro no
celular.

## Passos (cerca de 3 minutos de tela)

| # | O que fazer | O que aparece | Frase | Tempo |
|---|---|---|---|---|
| 1 | Clicar em **▶ Rodar um dia de ônibus** | Faixa azul: "12 viagens simuladas · 10 decisões do agente · 7 chamados abertos". Indicadores: **fila 2**, **abertos 7** | "Isto é um dia da linha 867. Doze viagens, seis ônibus. Ninguém ligou para o 1746." | 30 s |
| 2 | Rolar até a **Fila do operador** e ler o 1º card | Ocorrência com score ~0,57, "4/12 passagens com sinal · 4 ônibus · **800 viagens de ônibus/dia útil** · 15 linhas" e o motivo do agente | "O agente consultou evidência, duplicata, órgão e o GTFS da SMTR. A evidência é intermediária, então a regra da Prefeitura manda para uma pessoa. Ele não abre sozinho." | 40 s |
| 3 | Escrever uma nota e clicar em **Confirmar e abrir chamado** | Faixa: "Confirmado: chamado aberto no 1746 (simulado)". O chamado aparece na lista com protocolo `SIM-1746-…` e prazo | "Decisão humana registrada: quem, quando e por quê." | 20 s |
| 4 | Num chamado de **buraco**, clicar em **Equipe: reparo bem feito**. Noutro buraco, em **Equipe: reparo malfeito** | Os dois viram `reparado` com o aviso "Aguardando os ônibus confirmarem o reparo" | "A equipe diz que consertou. Hoje a Prefeitura acredita ou manda um fiscal. Nós perguntamos aos ônibus." | 30 s |
| 5 | Clicar em **▶ Rodar um dia de ônibus** de novo | Faixa: "**1 fechados e 1 reabertos pelos ônibus**". Indicadores: reabertos 1, fechados 1 | "O reparo bem feito: cinco passagens sem sinal, o chamado fecha sozinho. O malfeito: o sinal voltou, e o chamado reabriu com evidência." | 30 s |
| 6 | Abrir **Linha do tempo** do chamado reaberto | aberto → equipe deu baixa → **reaberto pelos ônibus**: "O sinal voltou depois do reparo: N passagens com sinal, 6 ônibus. Reparo não resolveu (evidência para a fiscalização)" | "Isto é o que o TCM cobra da Seconserva: a qualidade do asfalto. Agora com prova, ônibus por ônibus." | 30 s |
| 7 | Rolar até **O que o agente decidiu** | Cada decisão com ação, faixa, motivo, quem decidiu, ferramentas e travas | "Cada decisão é rastreável. Quando o modelo propõe algo fora da regra, o código trava e registra." | 20 s |

## Plano B
- **Sem chave do LLM ou sem rede para o modelo:** a demo é a mesma. O pós-dado cai para `regras-v1` (mesmas
  ferramentas, mesmas travas) e cada decisão mostra "Decidido por regras-v1". Foi o que rodamos nos testes do
  roteiro. Dizer ao júri: "sem chave, as regras decidem e dizem isso".
- **Deploy fora do ar:** rodar local com `cd backend && LLM_FAKE=1 uv run uvicorn app.main:app --port 8000` e abrir
  `localhost:8000/operador`. Avisar o júri (o deploy continua sendo o que vale para a avaliação).
- **Estado bagunçado:** botão **Reiniciar demo** (zera pré-dado, pós-dado e o gabarito).
- **A Prefeitura não responder o endereço:** as ocorrências mostram coordenadas em vez de rua. Não quebra nada.
- **Vídeo de 60 s** gravado antes, só para emergência.

## O que não prometer
- O LLM com chave decide de forma parecida, mas não idêntica às regras. Não ler um motivo "decorado".
- Os números de ocorrências e de chamados variam com o dia simulado. O ciclo (fila → confirmar → baixa → fechar e
  reabrir) é o que se repete sempre (teste `test_ciclo_completo_abre_confirma_fecha_e_reabre`).

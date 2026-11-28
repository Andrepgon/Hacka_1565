---
tags: [olho-na-pista, hackathon, riscos]
---

# Riscos e perguntas abertas

Voltar para [[00 - Início]].

## Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Sensores de ônibus sem dado real | Jurado acha que é "de mentira" | Selo SIMULADO, trajetos reais, gabarito medido, frase honesta no README ([[O que é real e o que é simulado]]) |
| Falta o usuário com nome | Impacto (30 pontos) cai | Entrevistar um mentor da Prefeitura ou alguém da Seconserva logo cedo |
| Três agentes não ficam prontos | Demo quebrada | Cortes em [[Escopo do MVP e cortes]]; um fluxo inteiro antes de qualquer refinamento |
| Quebra-molas e trilhos viram chamado falso | Credibilidade | Velocidade mínima, vários ônibus, lista de falsos positivos alimentada pela revisão |
| LLM classifica mal a foto | Chamado errado | Saída estruturada validada; confiança média vai para revisão humana |
| OSRM fora do ar | Rota não sai | Plano B em linha reta × fator, sem rede |
| Custo do LLM com imagem | Orçamento | Imagem reduzida; uma chamada por evento; teto por turno |
| Imagem com rosto e placa | LGPD | Guardar só o recorte da pista; nada de imagem real de ônibus na demo |
| Sentinela grava sem `confirm` | Fere a regra da base | Exceção explícita, só em confiança alta, só no banco do produto, testada e escrita no README |

## Perguntas abertas

**Para o usuário (entrevista):**
- Como a Seconserva decide hoje o trabalho do dia seguinte? Há sistema ou planilha?
- Quantas equipes, de onde saem, quanto cada uma fecha por dia?
- O prazo de 6 dias úteis é cobrado? Qual a taxa de cumprimento?
- Vocês confiariam num chamado aberto por sensor de ônibus? O que precisaria?

**Para verificar:**
- ~~As câmeras dos ônibus são internas ou também frontais?~~ Respondida: os ônibus novos do Sistema RIO têm câmera frontal Full HD por contrato, e as imagens chegam no fim da jornada ([[Câmeras e sensores dos ônibus]]). Continua aberto: quando sai a especificação da API de imagens, e se a frota antiga tem alguma câmera externa.
- O DVR ou o ADAS dos ônibus novos registram impacto (sensor G) e expõem isso por API?
- Os editais IplanRio 03/2025 e 04/2025 já têm parceiro escolhido?
- Qual serviço vale para buraco na calçada: "Reparo de buraco na calçada" ou "Fiscalização de buraco na calçada"?
- A Linha Amarela tem prazo próprio no serviço de fiscalização da pavimentação?
- O BigQuery abre com conta pessoal (sandbox) para o `datario`?
- Licença do RDD2022 (CC BY 4.0 ou CC BY-SA 4.0)?

**Decisões do time:**
- Nome final do produto.
- Trilha: Aberta (problema escolhido pelo time) ou não. Pela leitura das regras, o desafio da Prefeitura é o Monitor de Mobilidade. Esta ideia é da trilha Aberta.
- A Sentinela abre chamado sozinha em confiança alta, ou tudo passa por revisão?

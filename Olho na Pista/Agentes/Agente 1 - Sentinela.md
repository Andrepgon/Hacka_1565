---
tags: [olho-na-pista, agente]
agente: sentinela
---

# Agente 1 — Sentinela (abre os chamados)

Voltar para [[00 - Início]]. Fluxo geral em [[03 - Fluxo ponta a ponta]].

> [!abstract] Missão
> Transformar sinais soltos (foto do cidadão, pico de vibração, imagem do ônibus) em **um chamado certo**: no lugar certo, sem duplicar, no serviço certo e com o responsável certo. Na dúvida, chama um humano.

## Entradas

| Origem | Campos | Observação |
|---|---|---|
| Cidadão | foto, lat/lon, texto opcional | Foto real, enviada pelo jurado na demo |
| Ônibus: acelerômetro | `vehicle_id`, linha, ts, lat/lon, velocidade, pico vertical (g) | Não está na telemetria mínima do contrato do Sistema RIO (hipótese: sensor de impacto do DVR/ADAS ou módulo extra). **SIMULADO** sobre trajetos GPS reais. Ver [[Câmeras e sensores dos ônibus]] |
| Ônibus: câmera frontal | quadro da câmera frontal Full HD, com geolocalização | Existe por contrato nos ônibus novos do Sistema RIO. As imagens chegam por API no fim da jornada (análise em lote, D+1); tempo real só sob pedido. **SIMULADO** na demo com imagens públicas ou fotos do time |

## Passos (o agente escolhe a ordem e quais usar)

1. **Onde é:** `reverse_geocode_street` devolve o trecho de logradouro oficial (código `cl`, nome, bairro, hierarquia).
2. **O que é:**
   - Com imagem, `classify_road_image` (LLM com visão, saída estruturada): é buraco? tipo (buraco, afundamento, tampão desnivelado, remendo ruim)? gravidade de 1 a 5? pista ou calçada? há sinais de obra de concessionária (vala, cone, tampão de concessionária)?
   - Só com vibração, `cluster_vibration_events` agrupa os picos de vários ônibus perto do ponto.
3. **Já existe?** `find_nearby_tickets` procura chamado aberto no raio.
4. **De quem é:** `check_road_jurisdiction` decide se a via é municipal, concedida, federal ou estadual, e em qual serviço do 1746 o caso se encaixa.
5. **Decide** (regra em código, com base no que as ferramentas devolveram) e explica em uma frase.

Detalhes de cada ferramenta em [[Ferramentas dos agentes]].

## Regras em código (valores iniciais, a calibrar)

| Regra | Valor inicial | Por quê |
|---|---|---|
| Raio do agrupamento de vibração | 15 m | Erro típico de GPS urbano |
| Mínimo para confirmar só por vibração | 3 ônibus distintos de 2 linhas, em 7 dias | Um ônibus só pode ser ruído |
| Velocidade mínima do evento | 15 km/h | Abaixo disso, o pico pode ser manobra ou freada |
| Raio de duplicado | 30 m, mesmo serviço | O FixMyStreet usa raio por categoria |
| Confiança alta | foto classificada como buraco com confiança ≥ 0,8, ou ≥ 5 ônibus | Abre direto |
| Confiança média | foto entre 0,5 e 0,8, ou 3 a 4 ônibus | Vai para revisão humana |
| Falsos positivos conhecidos | lista de pontos: quebra-molas, trilhos do VLT, juntas de viaduto, tampões | O Pothole Patrol cita tampões, drenos e paralelepípedo; uma replicação na CMU cita lombadas e trilhos |

## Quem é o responsável (regra fixa)

| Situação | Serviço / responsável | Prazo |
|---|---|---|
| Pista em via municipal | "Reparo de buraco, deformação ou afundamento na pista" (Seconserva) | 6 dias úteis |
| Indício de obra de concessionária | "Fiscalização de obras de concessionárias de serviços públicos" | 15 dias úteis |
| Calçada | Serviço de buraco na calçada (há "Reparo" e "Fiscalização"; confirmar qual vale) | a confirmar |
| Linha Amarela (`cl` 273631) | "Fiscalização da manutenção da pavimentação da Linha Amarela" (concessionária Lamsa) | a confirmar |
| Transolímpica (`cl` 599159) | Concessionária ViaRio | encaminhar |
| Rodovia federal (camada do DNIT) | DNIT ou concessão federal | encaminhar |

Fontes em [[Fontes de dados]] e [[Contexto do Rio]].

## Saídas possíveis

- **Abrir chamado** (status `aberto`) com evidências, prazo calculado em dias úteis e motivo.
- **Anexar** a um chamado existente: soma um relato e pode subir a gravidade.
- **Mandar para revisão** (status `em_revisao`).
- **Descartar**, com motivo registrado (ex.: "quebra-molas conhecido").
- **Encaminhar**, quando não é da Seconserva.

## Verificação depois do conserto

Quando a equipe dá baixa, a Sentinela observa os próximos ônibus que passam no ponto. Com N passagens sem pico (ex.: 5), marca `verificado`. Se o pico continuar, sugere reabrir. É o mesmo sensor checando o resultado.

## Privacidade

Imagem de ônibus pode mostrar rostos e placas. Guardar só o recorte da pista, borrar o resto e não guardar o quadro inteiro (LGPD). O edital 03/2025 da IplanRio também pede criptografia e logs auditáveis.

## Como medir

- **Imagens:** um conjunto de 30 fotos rotuladas (RDD2022 e fotos do time), medindo precisão e recall do "é buraco?".
- **Vibração:** o simulador tem gabarito (os buracos escondidos), então dá para medir quantos buracos a Sentinela achou e quantos alarmes falsos abriu.
- **Revisão:** concordância entre a Sentinela e o operador nos casos revisados.

Ver também: [[Agente 2 - Planejador]], [[Decisões humanas e auditoria]].

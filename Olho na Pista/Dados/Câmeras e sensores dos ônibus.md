---
tags: [olho-na-pista, dados, onibus]
verificado_em: 2026-11-28
---

# Câmeras e sensores dos ônibus

Voltar para [[00 - Início]]. Usado pela [[Agente 1 - Sentinela]].

> [!answer] Resposta curta
> **Não são todos os ônibus.** Os ônibus novos do **Sistema RIO**, a nova concessão municipal, são obrigados por contrato a ter **câmera frontal externa** (Full HD), **câmera traseira** e câmeras de ponto cego. A frota antiga não tem essa exigência, e não achamos dado público sobre o que ela tem.

## O que o contrato exige (Anexo I.5, Descritivo de ITS, SMTR, julho de 2025)

**Câmeras mínimas por veículo:**

| Câmera | Para quê | Resolução |
|---|---|---|
| Condutor | Rosto e corpo do motorista, volante, cobrança e porta de embarque | ≥ 1280×720 |
| Porta entre eixos | Desembarque pela porta com rampa | ≥ 1280×720 |
| **Eventos externos (frontal)** | Visão geral à frente, inclusive à noite | **≥ 1920×1080, 30 FPS** |
| Pontos cegos | Nas laterais, acima dos retrovisores, e na traseira, junto ao para-choque | ≥ 1280×720 |
| **Traseira** | Segurança, campo de pelo menos 10 m; liga com a marcha a ré | não especificada à parte |
| Salão (2) | Interior, incluindo a última porta | ≥ 1280×720 |

Todas com sensibilidade de 0,01 lux e imagem colorida. O gravador (DVR) tem 8 canais e guarda 30 dias, com as imagens indexadas por prefixo do veículo, data e hora.

**Como as imagens chegam à Prefeitura:**
1. Ficam gravadas no DVR do ônibus.
2. No **fim de cada jornada**, vão automaticamente para um servidor da concessionária na garagem, que guarda por 30 dias.
3. A Prefeitura acessa por uma **API**, com metadados: veículo, horário, câmera, tipo de evento (automático ou manual) e **geolocalização**. O acesso é "direto, irrestrito e autônomo", integrado ao centro de controle e ao COR.
4. **Transmissão em tempo real só mediante requisição.**
5. O formato precisa servir para **visão computacional**: o anexo cita YOLO em Python e proíbe compressão com perda que prejudique a nitidez.

**Telemetria** (CAN-Bus, padrão SAE J1939, via 4G e API), lista mínima: odômetro, motor ligado ou desligado, horímetro, data e hora, **velocidade**, falhas em componentes críticos, portas e ar-condicionado. A Prefeitura pode exigir outros parâmetros disponíveis no barramento.
**Não há acelerômetro na lista mínima.**

**ADAS e DMS em todos os veículos:**
- ADAS: alertas de colisão frontal (veículos, pedestres, ciclistas), saída de faixa, ponto cego e proximidade em manobras, além de monitorar o comportamento do condutor.
- DMS: alertas de distração, fadiga e comportamento de risco.
- Há API para saber se os dois sistemas estão ativos.
- A apresentação da Etapa 2 diz que as câmeras vão avaliar condutas como freadas bruscas.

## Onde esses ônibus já rodam

- **Etapa 1:** contratos assinados em 12/03/2026. O lote A2 (Santa Cruz) foi para a TUSE e o B2 (Campo Grande) para a GTU, ambas do Grupo Comporte.
- **Entregas de 2026:**
  - 115 ônibus em Santa Cruz;
  - 54 em Campo Grande, circulando desde 30/08/2026, com garagem pública na Estrada do Campinho;
  - mais 147 previstos até dezembro, chegando a 316 na região.
- **Equipamentos dos ônibus entregues:** câmeras internas, ADAS e DMS, telemetria, GPS e botão contra assédio.
- **Etapa 2:** homologada em agosto de 2026 (Sancetur nos lotes A1-B6 e C1-C2; Jabour no B1-B8, Campo Grande e Guaratiba). São 34 lotes previstos até 2028.
- **BRT:** pregão separado da MOBI-Rio para rastreamento, telemetria e câmeras inteligentes em até 781 ônibus. Os protótipos estavam em avaliação em janeiro de 2026.

## O que isso muda no produto

1. **A câmera frontal é a fonte mais forte, mas chega no dia seguinte.** As imagens saem da garagem no fim da jornada. A Sentinela roda a análise de imagem em lote (D+1), o que cabe no prazo de 6 dias úteis.
2. **Tempo real só sob pedido.** Quando houver sinal de buraco (vibração ou vários alertas no mesmo ponto), a Sentinela pode pedir o trecho de vídeo daquele ponto. Hipótese: depende da API, que ainda será especificada.
3. **O acelerômetro não está garantido.** Caminhos possíveis, a confirmar:
   - parâmetro extra do barramento CAN, se existir algum útil;
   - sensor de impacto do DVR ou do ADAS, comum nesses aparelhos mas não exigido no anexo;
   - um módulo extra.
   No hackathon segue **SIMULADO**, e o pitch diz isso.
4. **O piloto realista é na Zona Oeste** (Santa Cruz e Campo Grande), onde já rodam os ônibus novos. No simulador, priorizar linhas dessa região. A linha **867** (Barra de Guaratiba – Terminal Campo Grande) tem GPS de exemplo no repositório do desafio.
5. **Privacidade.** A câmera frontal pega pedestres e placas. Processar no ambiente da Prefeitura, guardar só o recorte da pista e nunca expor imagem bruta na tela (LGPD).

## Fontes

- [SMTR: Anexo I.5, Descritivo do ITS](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2025/07/ANEXO-I.5-Descritivo-de-ITS.pdf)
- [SMTR: apresentação da Etapa 2 do edital](https://transportes.prefeitura.rio/wp-content/uploads/sites/31/2026/05/Audiencia-Online-Edital-RIO-Etapa-2-.pdf)
- [Diário do Transporte: histórico da licitação](https://diariodotransporte.com.br/2026/08/28/confira-o-historico-completo-da-nova-licitacao-dos-onibus-do-rio-de-janeiro/)
- [Diário do Transporte: 34 lotes até 2028](https://diariodotransporte.com.br/2026/09/09/fundo-de-mobilidade-do-rio-de-janeiro-aprova-recursos-para-subsidios-e-confirma-homologacao-da-etapa-2-do-sistema-rio-veja-os-34-lotes-previstos-ate-2028/)
- [Correio da Manhã: 54 ônibus em Campo Grande](https://www.correiodamanha.com.br/rio-de-janeiro/2026/08/315278-prefeitura-do-rio-entrega-54-novos-onibus-e-inaugura-garagem-publica-em-campo-grande.html)
- [Correio da Manhã: 115 ônibus em Santa Cruz](https://www.correiodamanha.com.br/rio-de-janeiro/2026/08/313580-prefeitura-do-rio-entrega-115-novos-onibus-do-sistema-rio-na-regiao-de-santa-cruz.html)
- [Diário do Transporte: pregão de ITS do BRT](https://diariodotransporte.com.br/2026/01/30/mobi-rio-cria-comissao-tecnica-para-avaliar-prototipos-do-pregao-de-its-em-ate-781-onibus-do-brt/)

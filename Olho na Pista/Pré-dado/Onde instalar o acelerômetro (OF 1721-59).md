---
tags: [olho-na-pista, pre-dado, sensor, hardware, onibus]
fonte: Ficha técnica Mercedes-Benz OF 1721/59 (março/2026), enviada pelo time
data: 2026-11-28
status: estudo, com valores típicos a validar em campo
---

# Onde instalar o acelerômetro no ônibus (Mercedes-Benz OF 1721/59)

Voltar para [[00 - Início]]. Liga com [[00 - Nascimento do dado]], [[Tabelas de evidência (capturas e eventos_sinal)]] e [[Câmeras e sensores dos ônibus]].

> [!success] Recomendação
> **Três sensores (IMUs) parafusados na longarina do chassi, que é a parte de cima da suspensão (massa suspensa):** dois **logo atrás do eixo dianteiro** (lado esquerdo e lado direito) e um **sobre o eixo traseiro**. Mais o barramento **CAN/FMS** do próprio ônibus para ler velocidade, freio e rotação.
> Esse arranjo dá três filtros físicos contra falso positivo: **qual roda bateu**, **atraso entre os eixos** e **sinal do primeiro pico**.

## O veículo (dados da ficha)

| Item | Valor | Por que importa |
|---|---|---|
| Tipo | **OF**: motor **dianteiro**, piso alto, 4x2 | O motor fica junto do eixo dianteiro e é a maior fonte de ruído ali |
| **Entre-eixos** | **5.950 mm** | Dá o atraso dianteiro→traseiro do mesmo buraco |
| Balanço dianteiro / traseiro | 2.275 / 2.712 mm | Distância entre o eixo e a frente do veículo, para corrigir a posição |
| Comprimento do chassi | 10.937 mm (carroceria de 11,3 a 13,2 m) | |
| Largura | 2.478 mm | |
| Ângulos de entrada / saída | 11°24' / 13° | Lombada alta ou buraco fundo podem raspar o veículo |
| **Suspensão** | **Feixe de molas semielípticas** na frente e atrás, com amortecedores e barra estabilizadora | A mola de feixe é rígida e filtra pouco, então o chassi "sente" bem o buraco |
| Peso por eixo (técnico) | 6,5 t na frente / 10,5 t atrás (PBT 17 t) | Com mais carga, a resposta muda: normalizar o sinal |
| Pneus | 275/80 R22.5 (diâmetro ≈ 1,01 m, perímetro ≈ 3,18 m) | Desbalanceamento da roda: ~4,4 Hz a 50 km/h |
| Motor | OM 924 LA, 4 cilindros, 800 a 2.200 rpm | Vibração do motor de **~27 Hz (marcha lenta) a ~73 Hz** (2ª ordem = rpm/30) |
| Sistema elétrico | **24 V** (2 × 12 V) | O módulo precisa de conversor 24→5 V com proteção |
| **Telemetria** | **Preparação para gateway FMS v04.00** + **MB FleetBus pré-instalado** | Velocidade, freio e rpm já existem no CAN, sem sensor extra |

## As opções de posição

| Posição | Sinal do buraco | Ruído | Robustez | Veredito |
|---|---|---|---|---|
| **Longarina, logo atrás do eixo dianteiro (E e D)** | Forte, primeiro a sentir, com lado definido | Motor dianteiro próximo: filtrar pela rpm | Boa: protegida, parafusada no aço | ✅ **Principal** |
| **Longarina sobre o eixo traseiro** | Forte (rodado duplo, mais carga) | Baixo | Boa | ✅ **Confirmação** pelo atraso |
| No próprio eixo, junto ao assento da mola (fora da suspensão) | **Máximo**, impacto puro | Baixo | Ruim: choques acima de 50 g, água, lama, cabo flexionando | 🟡 Só com sensor industrial IP67 de ±200 g |
| Assoalho da cabine, perto do motorista | Médio | Alto: pedal, passageiros, coxins | Ótima | 🟡 **Demo com celular** |
| Salão / carroceria | Fraco (coxins da carroceria filtram) | Alto: portas, passageiros | Ótima | ❌ |
| Junto ao motor | — | Muito alto | — | ❌ |

## Os três filtros físicos (o diferencial do arranjo)

1. **Atraso entre eixos.** Um defeito na pista bate **primeiro no eixo dianteiro e depois no traseiro**, com atraso `Δt = 5,95 m ÷ velocidade`.
   - 20 km/h → **1,07 s**; 30 km/h → **0,71 s**; 40 km/h → **0,54 s**; 60 km/h → **0,36 s**.
   - Freada, porta batendo ou passageiro **não** geram esse par. **Sem par, não é pista.**
   - O próprio atraso também confirma a velocidade.
2. **Qual roda bateu (esquerda × direita).**
   - **Buraco:** em geral **uma roda só**, então o sinal aparece num lado só.
   - **Quebra-molas:** as **duas rodas ao mesmo tempo**, com sinal simétrico.
   - Isso também diz **em que lado da faixa** está o buraco, o que ajuda a equipe.
3. **Sinal do primeiro pico no eixo vertical.**
   - **Buraco:** a roda **cai primeiro**, então o primeiro pico é para baixo.
   - **Lombada:** a roda **sobe primeiro**, então o primeiro pico é para cima.

E dois filtros vindos do **CAN/FMS**:
- **Freio acionado** ou desaceleração forte: o pico longitudinal é do freio, não da pista. Descartar ou baixar a confiança.
- **Velocidade abaixo de 15 km/h:** ignorar.
- A **rpm do motor** serve para um filtro *notch* que corta a frequência do motor (rpm/30 Hz).

## Especificação do módulo (piloto)

| Item | Escolha | Motivo |
|---|---|---|
| Microcontrolador | **ESP32** (Wi-Fi + mais memória que o Arduino Uno) | Descarrega na garagem por Wi-Fi, como o DVR do contrato |
| Acelerômetro/IMU (chassi) | ADXL345 ou MPU-6050, **±16 g** | Suficiente na massa suspensa |
| Acelerômetro (no eixo, opcional) | ADXL375, **±200 g**, em caixa IP67 | Aguenta o impacto direto |
| Amostragem | **≥ 200 Hz** (ideal 400 Hz) | Um buraco de 0,5 m a 30 km/h dura ~60 ms. A 200 Hz são ~12 amostras |
| GNSS próprio | u-blox, **5 a 10 Hz** | **O GPS da frota vem a cada ~10 s** (mediana do desafio), o que dá ~110 m a 40 km/h. Não localiza buraco. Alternativa: interpolar com o odômetro do CAN |
| CAN | Transceptor (ex.: MCP2515) **somente leitura** no gateway FMS | O FMS existe justamente para leitura por terceiros, sem mexer no veículo |
| Fixação | Suporte metálico **parafusado** na longarina, eixo Z vertical | Fita ou ímã atenuam e soltam |
| Energia | 24 V → 5 V com proteção contra transientes | |
| Saída | SD + envio na garagem (D+1), com evento crítico por 4G | Mesmo fluxo do DVR exigido no contrato do Sistema Rio |

## Calibração com o que já existe na rua
- **As ~5.800 lombadas mapeadas** (ver [[Órgãos por tema (vias, semáforos, quebra-molas, ônibus, rodovias)]]) são um **estímulo de calibração gratuito**: todo dia cada ônibus passa por dezenas delas em posição conhecida. Isso permite ajustar o ganho por veículo, carga e modelo e detectar sensor solto ou com defeito.
- **Calibrar por modelo.** Feixe de molas (este OF) responde diferente da suspensão a ar dos ônibus novos e do BRT. Guardar `modelo_veiculo` no evento.
- **Correção de posição:** o buraco fica no ponto em que **o eixo** passou. Projetar a posição do GNSS para trás, pela distância antena→eixo, ao longo do rumo.

## Campos que isso acrescenta em `eventos_sinal`
`eixo` (dianteiro/traseiro) · `lado` (esquerdo/direito/ambos) · `pico_z_g` · `primeiro_pico_sentido` (baixo/cima) · `atraso_eixos_s` · `par_eixos_indicador` · `velocidade_can_kmh` · `freio_indicador` · `rpm` · `modelo_veiculo` · `versao_firmware`
(nomes no padrão de colunas do Data Lake da Prefeitura, ver [[Sistemas da Prefeitura (stack)]])

## Para a demo de hoje
- **Celular** no assoalho da cabine (ou de um carro), perto do eixo dianteiro, preso com firmeza, lendo o acelerômetro via DeviceMotion. Mostra o sinal de **uma roda**.
- No **simulador**, gerar os três canais (dianteiro E/D e traseiro) com o atraso `5,95/v`. Os filtros 1 a 3 funcionam e são explicáveis ao jurado.
- **Frase para o pitch:** *"Um buraco de verdade bate duas vezes: primeiro no eixo da frente e, 0,7 s depois, no de trás. Freada e porta batendo não fazem isso."*

> [!warning] Valores a validar
> Frequências de suspensão (carroceria ~1–3 Hz, roda ~10–15 Hz) e faixas de g são **típicas de veículo pesado com feixe de molas**, não medidas neste ônibus. Medir em campo antes de fixar limiares.

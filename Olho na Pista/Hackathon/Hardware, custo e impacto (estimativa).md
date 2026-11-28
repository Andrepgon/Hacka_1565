---
tags: [olho-na-pista, hackathon, hardware, custo, pitch, proximos-passos]
autor: Gabriel (com Claude)
data: 2026-11-28
status: estimativa (preços de varejo, não cotação)
---

# Hardware, custo e impacto (estimativa)

Voltar para [[00 - Início]]. Especificação técnica do módulo em [[Onde instalar o acelerômetro (OF 1721-59)]]. Câmeras em [[Câmeras e sensores dos ônibus]].

> [!warning] Leia antes de usar no pitch
> Os **preços** são estimativas de ordem de grandeza (varejo brasileiro), **não cotação**. Os números de frota, orçamento e indicadores vêm do cofre ([[Seconserva - Relatório de Gestão 2024]], [[Fontes de dados]]). Nada disso precisa ser comprado para o hackathon: a demo usa o simulador. Isso vai no **slide de próximos passos**.

## 1. O que comprar

**Câmera: não compra.** Os ônibus novos do Sistema RIO já têm câmera frontal Full HD **por contrato**, e a Prefeitura acessa as imagens por API: cerca de 316 na Zona Oeste até dez/2026, crescendo com a Etapa 2 até 2028. Na frota antiga a câmera fica de fora, e o acelerômetro sozinho já funciona.

**Módulo de acelerômetro: compra (um por ônibus).**

| Item | Função | Estimativa |
|---|---|---|
| ESP32 | Cérebro; descarrega por Wi-Fi na garagem | R$ 40–60 |
| 3 acelerômetros (MPU-6050 ou ADXL345, ±16 g) | 2 atrás do eixo dianteiro (E/D) + 1 no traseiro | R$ 60–120 |
| GPS próprio (u-blox, 5–10 Hz) | O GPS da frota manda posição a cada ~10 s (~110 m de erro) | R$ 80–150 |
| Leitor CAN (MCP2515), só leitura no FMS | Velocidade, freio e rpm do próprio ônibus | R$ 25–40 |
| Conversor 24 V → 5 V automotivo | Energia | R$ 40–80 |
| Cartão SD, caixas IP67, cabos, suportes | Robustez | R$ 150–300 |
| **Peças** | | **~R$ 400–750** |
| Instalação (2–3 h de mecânico) + margem | | **≈ R$ 1.500–2.500 por ônibus no piloto** |

- Em escala, como produto industrializado: **~R$ 800–1.500 por ônibus**.
- Alerta urgente por 4G é opcional (modem + chip por mês). Sem isso, os dados vão por Wi-Fi na garagem (D+1), como o DVR já faz.

## 2. Quantos ônibus

**Não precisa equipar a frota inteira.** A regra do sistema confirma com 3 ônibus diferentes, e cada linha roda o dia todo. Então **3 a 5 ônibus por linha** confirmam um buraco em menos de um dia.

| Cenário | Conta | Ônibus | Custo estimado |
|---|---|---|---|
| **Piloto** (Zona Oeste, ex.: linha 867) | 10 linhas × 4 | **~40** | **~R$ 60–100 mil** |
| **Toda a rede de ônibus** | 494 linhas (GTFS) × 3 | **~1.500** (≈ 35% dos ~4,1 mil veículos com GPS) | **~R$ 1,5–2,5 milhões** + ~10%/ano de manutenção |

- Muitas linhas compartilham corredores, então dá para cobrir a rede com menos. Calcular isso com o GTFS é um bom trabalho para o próprio sistema.
- **Comparação:** o orçamento da Seconserva em 2024 foi de **R$ 1,005 bilhão**. Cobrir toda a malha de ônibus custa **~0,2% de um ano** de orçamento.

## 3. O que economiza e o que melhora

Não temos dado para afirmar a economia em reais por buraco. Não inventar no júri.

**Com número do cofre:**
- **Indicador não batido:** meta de 90% dos buracos no prazo, realizado **86,1%** (2024). O sistema prioriza pelo prazo e pelos passageiros afetados.
- **Reparo malfeito:** o TCM já cobra a qualidade do asfalto, e as concessionárias pagaram **R$ 42,7 milhões em multas** (2022–2025), com muitas preferindo pagar a refazer. A verificação pelos ônibus gera **evidência objetiva** para cobrar o refazimento.
- **Menos gente para triar:** **83% dos servidores** podem se aposentar. O agente faz a triagem.

**Exemplo ilustrativo (dizer que é estimativa):**
- A Seconserva usa ~158 mil t de massa asfáltica por ano.
- Se a verificação evitar **5% de retrabalho**, são ~7.900 t.
- A ~R$ 500/t, isso dá **~R$ 4 milhões/ano só de material**, sem contar mão de obra e caminhão.
- Só nisso o hardware da rede inteira se pagaria em menos de um ano.

**Na vida das pessoas:**
- **Passageiro:** *"este buraco afeta 340 viagens/dia"* (GTFS real). Menos solavanco, menos atraso, menos queda de quem viaja em pé.
- **Cadeirante, idoso e ciclista:** os mais afetados por buraco, e corredor de ônibus é onde eles circulam.
- **Operadora:** menos desgaste de suspensão e pneu, um custo que acaba indo para a tarifa.
- **Equidade:** a prioridade sai da malha que o transporte público usa, não de quem reclama mais no 1746.

## Frase para o slide de próximos passos

> *"Piloto com 40 ônibus na Zona Oeste por ~R$ 100 mil. A rede inteira custa cerca de 0,2% do orçamento anual da Seconserva."*

## A validar
- [ ] Cotar o módulo com um fornecedor (ou montar um protótipo e somar a nota).
- [ ] Preço real da tonelada de massa asfáltica (CBUQ) no Rio.
- [ ] Taxa real de retrabalho de tapa-buraco (perguntar a um mentor da Prefeitura).
- [ ] Quantos ônibus por linha a SMTR opera nas linhas do piloto.

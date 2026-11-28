---
tags: [olho-na-pista, dados, regra-do-evento]
---

# O que é real e o que é simulado

Voltar para [[00 - Início]].

> [!danger] Regra do evento
> "Resultado fixo no código apresentado como se fosse ao vivo também desclassifica." Tudo o que for simulado aparece com o selo **SIMULADO** na tela e está listado no README.

## Tabela

| Peça | Real ou simulado | Como |
|---|---|---|
| Trajetos dos ônibus | **Real** | GPS histórico da SMTR, reproduzido em velocidade acelerada |
| Linhas, pontos e viagens por trecho | **Real** | GTFS da SMTR |
| Ruas, bairros, hierarquia | **Real** | Trechos de logradouros da Prefeitura |
| Trechos federais | **Real** | Camada do DNIT |
| Serviços, prazos e responsáveis do 1746 | **Real** | Catálogo e páginas oficiais |
| Foto enviada pelo cidadão | **Real** | O jurado envia a própria foto |
| Classificação da imagem | **Real** | LLM com visão, ao vivo |
| Agenda e rota | **Real** (calculadas ao vivo) | Sobre os chamados existentes na hora |
| Picos do acelerômetro | **Simulado** | Simulador (abaixo) |
| Imagem da câmera do ônibus | **Simulado** | Fotos públicas (RDD2022) ou do time, associadas a buracos escondidos |
| Equipes, bases e capacidades | **Simulado** (parâmetros) | Valores declarados na tela; referência: ~155 kg de massa por buraco no mutirão da Seconserva |
| Fila histórica de chamados | Real **se** o BigQuery abrir; senão simulada | Exportar uma área e um período do `datario` |

## Como funciona o simulador de frota

1. Escolhe linhas reais (ex.: 629, 557, 483, das pastas de exemplo do desafio) e reproduz o GPS histórico em velocidade acelerada (ex.: 1 hora em 1 minuto).
2. Espalha **buracos escondidos** ao longo dos trajetos. Se o BigQuery abrir, usa locais de chamados reais de buraco; senão, sorteia pontos sobre os traçados. Cada buraco tem uma gravidade de 1 a 5.
3. Quando um ônibus passa a menos de ~8 m de um buraco, acima de 15 km/h, gera um pico com probabilidade e intensidade proporcionais à gravidade.
4. Coloca **ruído** de propósito:
   - picos aleatórios (trepidação);
   - picos fixos em **quebra-molas e trilhos** (falsos positivos clássicos, citados pelo Pothole Patrol e por uma replicação na CMU);
   - eventos com GPS deslocado.
5. Grava cada evento com `simulated = true` e manda para `POST /api/eventos/onibus`, o mesmo caminho que um sensor de verdade usaria.

## Por que isso vale ponto em Engenharia

O simulador tem **gabarito**: sabemos onde estão os buracos escondidos. Dá para medir a Sentinela com números (buracos encontrados, alarmes falsos, tempo até abrir o chamado) e mostrar no pitch.

## Frase para o README

> Os sinais de acelerômetro e câmera dos ônibus são simulados sobre trajetos GPS reais da SMTR, porque esses sensores não têm dados públicos. Fotos de cidadãos, classificação de imagem, geocoding, regras de responsável, agenda e rota rodam ao vivo com dados reais.

Ver também: [[Fontes de dados]], [[Riscos e perguntas abertas]].

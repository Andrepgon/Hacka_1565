---
tags: [olho-na-pista, arquitetura, protocolos, regra]
atualizado: 2026-11-28 15h45 (horário do Rio)
dono: João Lavall (com Claude)
---

# Protocolos da Prefeitura (órgão, serviço e prazo)

Voltar para [[00 - Início]]. Decisão do time: **"não podemos errar o protocolo da Prefeitura"** e **"sem LLM,
protocolo é regra"** ([[Decisões de produto (telas e agentes)]]).

## Onde está

| Arquivo | O que é |
|---|---|
| `backend/data/protocolos_prefeitura.csv` | A tabela: uma linha por rótulo detectável (16), com serviço oficial, sigla e nome do órgão, prazo (valor + unidade), **URL da fonte**, data da consulta e observação (exceções) |
| `backend/app/protocolos.py` | Leitura e validação da tabela, `protocolo(rotulo_ou_subtipo)`, `prazo_final(protocolo, inicio)`, `via_especial(logradouro)`. Rótulo sem linha levanta `ProtocoloDesconhecido`: **o código nunca chuta órgão** |
| `backend/data/fontes/carta_de_servicos_2026-11-28.json` | Resposta bruta da consulta (candidatos por rótulo), para auditoria |
| `backend/tests/test_protocolos.py` | Cobertura dos 16 rótulos, valores oficiais, cálculo de prazo por unidade, vias concedidas |

**Quem usa:** a ferramenta `verificar_jurisdicao` do pós-dado (`app/pos_dado/ferramentas.py`) e a abertura do
chamado (prazo no chamado e na linha do tempo). **O agente de rotas deve usar a mesma função**
(`from app.protocolos import protocolo, prazo_final`) para saber a equipe de qual órgão vai a cada ponto.

## Fonte

- **Carta de Serviços** pela API pública da Prefeitura: `https://services.pref.rio/catalogo/api/public/services/{slug}`
  (campos `responsibleOrgUnitShortName`, `responsibleOrgUnit`, `info.serviceDeadline`), documentada em
  `docs.dados.rio`. Consultada em 28/11/2026.
- **1746** (artigo do serviço) quando a Carta não traz o serviço: só **Retirada de árvore caída** (o COR mobiliza
  os órgãos; sem prazo fixo).

## A tabela (resumo)

| Rótulo | Serviço oficial | Órgão | Prazo |
|---|---|---|---|
| buraco | Reparo de buraco, deformação ou afundamento na pista | SECONSERVA | 6 dias úteis |
| obra_concessionaria_mal_fechada | Fiscalização de obras de concessionárias | SECONSERVA | 15 dias úteis |
| tampao_bueiro | Reposição de grelha ou tampão | SECONSERVA | 15 dias úteis |
| lixo_na_via | Remoção de resíduos em vias públicas | COMLURB | 24 horas |
| entulho | Remoção de entulho | COMLURB | 10 dias úteis |
| animal_morto | Remoção de animais mortos em via pública | COMLURB | 24 horas |
| mato_alto | Capina em vias públicas | COMLURB | 20 dias corridos |
| alagamento | Manutenção/Desobstrução de ramais de águas pluviais e ralos | SECONSERVA | 7 dias úteis |
| arvore_caida | Retirada de árvore caída | **COR** | sem prazo (emergência) |
| poste_danificado | Reparo de poste caído ou em risco de queda | RIOLUZ | 10 dias corridos |
| fio_caido | Reparo de cabo de iluminação pública | RIOLUZ | 4 dias corridos |
| luminaria_apagada | Reparo de luminária | RIOLUZ | 3 dias corridos |
| semaforo_apagado | Reparo de sinal de trânsito apagado | CET-RIO | **24 horas** |
| faixa_pedestre_apagada | Manutenção de sinalização gráfica horizontal viária | CET-RIO | 14 dias corridos |
| veiculo_abandonado | Remoção de veículo abandonado em via pública | SEOP | 15 dias corridos |
| ponto_onibus_danificado | Instalação, manutenção ou remoção de abrigo de ônibus | SMDE | 15 dias úteis |

Exceções importantes (na coluna `observacao`): árvore sobre fiação energizada → a Light desliga primeiro; vítima ou
risco de vida → Bombeiros (193); fio da rede de energia → Light (fora da Prefeitura); tampão de concessionária →
dono do equipamento; Linha Amarela → Lamsa executa, SMCG fiscaliza; Dutra → RioSP (ANTT).

## O que estava errado antes (catálogo aproximado do pré-dado)

O `backend/data/subtipos_catalogo.csv` (usado pelo pré-dado para `orgao_sugerido`) diverge da fonte oficial em
**órgão** em 5 rótulos e em **prazo** em quase todos. O pós-dado já usa a tabela oficial (o código decide);
**o pré-dado ainda grava o órgão do catálogo antigo**. Corrigir lá é tarefa do dono do pré-dado.

| Rótulo | Catálogo antigo | Oficial |
|---|---|---|
| tampao_bueiro | RIO-AGUAS, 3 dias | **SECONSERVA**, 15 dias úteis |
| alagamento | RIO-AGUAS, 1 dia | **SECONSERVA**, 7 dias úteis |
| arvore_caida | COMLURB, 1 dia | **COR**, sem prazo |
| fio_caido | LIGHT, 1 dia | **RIOLUZ** (cabo de iluminação), 4 dias corridos |
| ponto_onibus_danificado | SMTR, 20 dias | **SMDE**, 15 dias úteis |
| semaforo_apagado | CET-RIO, 1 dia | CET-RIO, **24 horas** |
| buraco | SECONSERVA, 7 dias | SECONSERVA, **6 dias úteis** |

## Limites declarados
- Dias e horas úteis não descontam feriados; horas úteis contam horas cheias em dias úteis, sem janela de expediente.
- Prazos podem mudar na Carta: reconsultar pela API antes de usar fora do evento.

---
tags: [olho-na-pista, pesquisa, decisao, pos-dado]
pesquisado_em: 2026-11-28
autor: João e Gabriel (frente pós-dado)
---

# Decisão: o dado do acelerômetro vai para o 1746 ou direto para a Conservação?

Voltar para [[00 - Início]]. Contexto em [[Contexto do Rio]] e [[Agente 1 - Sentinela]].

> [!success] Decisão
> **Os dois, com papéis diferentes.** Cada buraco **confirmado** vira chamado no 1746 (simulado na demo). O **painel agregado** vai direto para a Conservação.

## Por que o 1746 para o buraco confirmado
- A Seconserva já trabalha a partir dele: "na maioria das vezes, o serviço atende a chamados abertos pela Central 1746" ([prefeitura.rio](https://prefeitura.rio/cidade/prefeitura-do-rio-faz-primeiro-mutirao-de-tapa-buraco-nas-ruas-da-cidade/)).
- O chamado vira ordem de serviço com **prazo de 6 dias úteis**, protocolo e rastreio.
- **É indispensável para o pós-dado:** sem o número do chamado, não há o que fechar ou reabrir quando os ônibus confirmarem (ou não) o conserto.

## Por que o painel direto para a Conservação
- Mapa de severidade e reincidência por via, para planejar **mutirões** e recapeamento ([prefeitura.rio](https://prefeitura.rio/cidade/prefeitura-do-rio-realiza-nova-edicao-do-mutirao-de-tapa-buracos-nas-ruas-da-cidade/)). Isso é decisão de gestão, não de chamado individual.

## O que não fazer
- **Não mandar a detecção bruta para o 1746.** Seriam milhares de eventos com falsos positivos (quebra-molas, bueiros, juntas, trilhos), e o SAC ficaria inundado.
- Só abrir chamado depois que **N passagens de ônibus diferentes** confirmarem o mesmo ponto.
- **Nunca abrir chamado no 1746 real** durante o hackathon. É uso indevido de sistema de terceiros (regra do evento).

## Fluxo
```
acelerômetro → classificador → agrupamento por local (N passagens)
  → já existe chamado? → anexa : abre no 1746 (SIMULADO)
  → passado o prazo, o sensor ainda detecta? → reabre com evidência : fecha
  → painel agregado → Conservação (mutirões)
```

## Insights para o pitch
- **Não achamos programa da Prefeitura do Rio com sensor em ônibus para buraco.** As câmeras com IA do COR são de trânsito e segurança ([COR](https://cor.rio/cor-rio-inicia-a-utilizacao-de-inteligencia-artifical-ia-em-cameras-da-cidade-para-aprimorar-a-operacao/)). Volta Redonda usa um carro com câmera e IA ([PMVR](https://www.voltaredonda.rj.gov.br/servicos/9-noticias/5452-carro-inteligente-percorre-ruas-de-volta-redonda-em-parceria-com-a-prefeitura/)). O nosso diferencial é a frota que **já roda**, com custo marginal quase zero.
- **Risco de originalidade:** "acelerômetro detecta buraco" já existe (Street Bump, Boston, ~2012, e vários artigos). Não vender o sensor. **Vender o ciclo fechado**: detecção → chamado → prazo → **verificação do reparo** → reabertura com evidência. Isso é auditoria objetiva do serviço que a Prefeitura paga.
- **Demo sem hardware no ônibus:** usar o **celular como sensor** (DeviceMotion no navegador, funciona em iOS e Android) para a demo ao vivo, mais um replay com trajetos reais de GPS da SMTR e impactos simulados. O Arduino fica como caminho de produção.

## Pendente
- [ ] Consultar `datario.adm_central_atendimento_1746.chamado` (precisa de conta Google no BigQuery). Tentamos daqui e falhou por falta de credencial.

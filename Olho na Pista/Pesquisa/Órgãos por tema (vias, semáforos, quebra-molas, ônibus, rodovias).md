---
tags: [olho-na-pista, pesquisa, orgaos, jurisdicao]
pesquisado_em: 2026-11-28
---

# Órgãos por tema: vias, semáforos, quebra-molas, ônibus e rodovias

Voltar para [[00 - Início]]. Complementa [[Serviços e órgãos do 1746]], [[Contexto do Rio]] e [[Seconserva - Relatório de Gestão 2024]].

## Quadro geral

| Tema | Quem decide / regula | Quem executa | Como chega | Dado aberto útil |
|---|---|---|---|---|
| **Buraco em via municipal** | Seconserva (23 Gerências de Conservação) | Seconserva (equipes + Asfalto Liso) | 1746 → SGRC, 6 dias úteis | Chamados no BigQuery (`datario`) |
| **Buraco de obra de concessionária** | Seconserva + Comissão Coordenadora de Obras e Reparos em Vias Públicas (~8 mil licenças/ano, GEOVIAS, RECAD) | A concessionária (CEDAE/Águas do Rio, Light, Naturgy, telecom) | 1746, 15 dias úteis | — |
| **Tampão/bueiro desnivelado** | Dono do equipamento (concessionária); o município responde junto por omissão | Concessionária. Ex.: Maracanã → V-tal, segundo a Seconserva ([Diário do Rio](https://diariodorio.com/video-mulher-cai-em-bueiro-apos-tampa-ceder/)) | 1746 | — |
| **Quebra-molas** | **CET-Rio** avalia (parecer em até 30 dias), com base na Resolução SMTR nº 3.635/2023: abaixo-assinado de 2/3 dos moradores, via Subprefeitura | **Seconserva** constrói depois do parecer favorável | 1746: instalação; "Avaliação para remoção ou adequação de quebra-molas existente" | ~5.800 lombadas mapeadas na cidade (OSM, via [pardal](https://github.com/murkiriel/pardal), ODbL) |
| **Semáforo** | **CET-Rio** (central **Ecotrafix**, software Kapsch) | Contrato de manutenção (PE 90404/2026, ≥253 controladores); chamamento "Smart City" para parceria privada da rede semafórica (jun/2026) | 1746, 3 dias | Radares: [lista da CET-Rio](https://cetrio.prefeitura.rio/fiscalizacao-eletronica/) |
| **Fiscalização de faixa de ônibus/BRT** | CET-Rio | Consilux, 120 pontos, R$ 17 mi (set/2026) | — | — |
| **Ônibus e BRT** | **SMTR** (regula; Sistema Rio; COM Rio, inaugurado em out/2026) | **Mobi-Rio** (BRT) + operadoras; transição das concessões até 2028 | — | GPS + GTFS (desafio) |
| **Linha Amarela** | Prefeitura (concedente) | **Lamsa** (acordo de 17/06/2025 homologado no STF; participação vendida à Mubadala) | Serviço próprio no 1746 | — |
| **Dutra (BR-116) e Rio-Santos (BR-101)** | ANTT | **RioSP (Motiva)** | Concessionária / 0800 | — |
| **Av. Brasil** | Trechos federais sobrepostos (BR-101, 040, 116, 465). Na prática, quem conserva é a Prefeitura | Seconserva / Prefeitura | 1746 | SNV do DNIT |
| **Rodovias federais (DNIT)** | DNIT | DNIT | — | **ICM mensal**: trechos com panela ruim ou péssima. Out/2026: **nenhum trecho dentro da cidade** |
| Linha Vermelha / Transolímpica | **A confirmar.** O SNV rotula a Linha Vermelha como estadual. A Transolímpica é da ViaRio, segundo a nota do time | — | — | — |

## Insights para o produto

1. **Filtro de falso positivo pronto.** São ~5.800 lombadas na cidade (3.627 longas, 1.965 quebra-molas, 203 faixas elevadas), tiradas do OSM `traffic_calming`. Isso semeia o `known_false_positives` da Sentinela. Precisamos citar a licença ODbL no README.
2. **Detecção nova: quebra-molas irregular.** Um pico com padrão de lombada **fora** da base conhecida pode ser quebra-molas sem autorização. Vai para o serviço "Avaliação para remoção ou adequação" da **CET-Rio**. É mais um órgão, com o mesmo sensor.
3. **Velocidade regulamentada por trecho.** A camada oficial *Trechos de Logradouros* (IPP, CC-BY 4.0) tem `velocidade_regulamentada` em ~85% dos 132 mil trechos. Serve para normalizar a intensidade do pico pela velocidade esperada e para filtrar a frenagem.
4. **Momento certo para os ônibus.** A **SMTR está licitando o Sistema Rio agora** (2026, lotes, transição até 2028). **Pitch:** "incluir acelerômetro e câmera frontal como requisito dos novos contratos". O sensor sai quase de graça.
5. **Semáforos estão em reestruturação** (chamamento "Smart City" e nova manutenção). A câmera do ônibus detectando semáforo apagado alimenta isso. O prazo de 3 dias é curto, então há valor em detectar rápido.
6. **Rodovias federais na cidade não aparecem no ICM do DNIT** (out/2026). O sensor dos ônibus cobre esse vazio na malha urbana.

## Fontes
- [1746: avaliação de quebra-molas existente](https://www.1746.rio/hc/pt-br/articles/10873444241435-Avalia%C3%A7%C3%A3o-para-remo%C3%A7%C3%A3o-ou-adequa%C3%A7%C3%A3o-de-quebra-molas-existente) · [1746: instalação de quebra-molas](https://www.1746.rio/hc/pt-br/articles/10275770025755-Informa%C3%A7%C3%B5es-sobre-a-instala%C3%A7%C3%A3o-de-quebra-molas-ap%C3%B3s-avalia%C3%A7%C3%A3o-favor%C3%A1vel-da-CET-RIO) · [Carioca: retirada ou adequação](https://carioca.rio/servicos/retirada-ou-readequacao-de-um-quebra-molas/)
- [CET-Rio: PE 90404/2026, esclarecimentos](https://cetrio.prefeitura.rio/wp-content/uploads/sites/36/2026/07/PE-90404-2026-Esclarecimentos.pdf) · [Chamamento Público 001/2026](https://cetrio.prefeitura.rio/wp-content/uploads/sites/36/2026/06/Edital-Chamamento-Publico-no-001-2026-Acordo-de-Cooperacao-Tecnica.pdf) · [Relatório de Gestão 2025 da CET-Rio](https://cetrio.prefeitura.rio/wp-content/uploads/sites/36/2026/03/Relatorio-Anual-da-Gestao-2025.pdf) (não lido ainda) · [Diário do Transporte: 120 pontos de fiscalização](https://diariodotransporte.com.br/2026/09/23/cet-rio-contrata-por-r-17-milhoes-sistema-com-120-pontos-para-fiscalizar-transito-e-invasao-de-faixas-de-onibus-e-corredor-brt/)
- [Diário do Transporte: Sistema Rio e transição até 2028](https://diariodotransporte.com.br/2026/09/02/prefeitura-do-rio-de-janeiro-aprova-novo-plano-operacional-dos-onibus-em-meio-a-implantacao-do-sistema-rio-e-transicao-das-concessoes-ate-2028/) · [Jornal O Casarão (UFF)](https://jornalocasarao.uff.br/2026/01/06/reducao-da-frota-de-onibus-afeta-populacao-e-escancara-embate-politico-entre-prefeitura-e-consorcios/)
- [RioSP (Motiva)](https://rodovias.motiva.com.br/riosp/sobre/sobre-riosp/) · [Correio da Manhã: acordo da Linha Amarela](https://www.correiodamanha.com.br/especiais/2025/06/204721-prefeitura-do-rio-e-concessionaria-entram-em-acordo-sobre-a-linha-amarela.html)
- [pardal: lombadas (OSM) e ICM do DNIT](https://github.com/murkiriel/pardal), [fonte Rio no pardal](https://github.com/murkiriel/pardal/blob/main/gerador/datakit/sources/rio.py)

---
tags: [olho-na-pista, pesquisa]
pesquisado_em: 2026-11-28
---

# Casos de referência

Voltar para [[00 - Início]].

Números marcados como "da empresa" ou "da cidade" não têm avaliação independente.

## Detectar o buraco

| Caso | O que faz | Resultado | Lição para nós |
|---|---|---|---|
| **Memphis (EUA)** | Câmeras já instaladas em ônibus e veículos da prefeitura; IA analisa o vídeo; buraco confirmado vira chamado no 311, que gera ordem de serviço | Em operação; no começo o vídeo era tirado dos ônibus à mão | Ônibus como sensor já funciona; o chamado precisa cair no sistema que gera o trabalho |
| **San José (EUA)** | Câmeras em varredeiras de rua | Acertou 97% dos buracos (equipe da cidade); detectar estacionamento proibido de 72 h não foi confiável | Buraco é um bom alvo para visão; outros alvos são mais difíceis |
| **Pothole Patrol (MIT, Boston)** | Acelerômetro + GPS em táxis | Detectou 75% das falhas apontadas por observador humano, com menos de 5% de falso positivo (página do projeto) | Falsos positivos vêm de tampões, drenos e paralelepípedo; uma replicação na CMU cita lombadas, trilhos e curvas |
| **My City Report (Japão, Univ. de Tóquio)** | IA em fotos de smartphone para inspeção de vias, com prefeituras como Chiba | Precisão 0,85 e recall 0,89 num dos locais avaliados | Celular comum basta; o mesmo grupo publicou o conjunto RDD2022 |
| **Samsara (EUA)** | Prefeituras usam vídeo de câmeras de frotas comerciais para confirmar relatos | Chicago citada como cliente | Frota que já circula vira inspeção sem custo de rota |

## Rotear e não duplicar

| Caso | O que faz | Resultado | Lição |
|---|---|---|---|
| **FixMyStreet (Reino Unido)** | Envia o relato ao órgão responsável pela localização (prefeitura ou National Highways); a versão Pro sugere duplicados com raio por categoria | Antes, o relato dependia da prefeitura repassar | Responsável decidido pela geometria; raio de duplicado por tipo |
| **OneService (Singapura)** | Chatbot prevê o tipo do caso pelo texto; roteamento automático por texto, geolocalização e imagem | Casos com mais de um órgão: 90% fechados em 10,2 dias úteis, contra 19,2 em 2015 (governo) | O cidadão não precisa saber quem é o responsável |
| **Kyle, Texas (EUA)** | 311 com agente: recebe, dá prazo, acompanha e avisa quando a via é estadual | Mais de 12 mil pedidos; média abaixo de 2,5 dias (cidade) | Avisar a jurisdição na hora evita frustração |

## Priorizar e agendar

| Caso | O que faz | Lição |
|---|---|---|
| **Seattle (EUA)** | Dá prioridade a reparos em rotas de ônibus, "o resto sendo igual" | Impacto no ônibus como critério explícito |
| **Houston (EUA)** | Reservou US$ 40 milhões para reparar vias em rotas de ônibus | O tema tem orçamento próprio em algumas cidades |
| **San Diego (EUA)** | Auditoria (2024): reparo guiado por reclamação gera iniquidade. Programa de 2026 manda equipes a bairros que reclamam menos quando o acúmulo cai abaixo de 100 pedidos | Mais de 1.100 buracos não reportados consertados em 3 meses (cidade). É o argumento para o sensor de ônibus |

## Agentes de IA na operação (contexto)

- **JR East + Hitachi (Japão):** agente que localiza a falha e propõe a resposta ao despachante. Lição: LLM treinado só com manuais não bastou; precisou do raciocínio dos especialistas.
- **SMRT Bus 4.0 (Singapura):** IA alerta comboio e sugere a intervenção; o controlador decide. São 10 a 20 alertas por dia.
- **Optibus Agent (2026):** "a IA é copiloto, não comandante".

## Fontes

- [Route Fifty: Memphis](https://route-fifty.com/management/2020/10/memphis-enlists-ai-for-pothole-repairs/315787)
- [US DOT ITS: piloto de San José](https://www.itskrs.its.dot.gov/2025-b02015)
- [Pothole Patrol, artigo (MobiSys 2008)](https://people.cs.rutgers.edu/~badri/553dir/papers/sensor/mobisys08.pdf)
- [Pothole Patrol, página do projeto](https://people.csail.mit.edu/hari/nmsweb/projects.ia/cartel/doku.php@id=p2_pothole_patrol.html)
- [Replicação na CMU](https://riss.ri.cmu.edu/education/RISS/2014/Biesan-Deanna.pdf)
- [My City Report (Univ. de Tóquio)](https://www.u-tokyo.ac.jp/adm/fsi/en/projects/cyber/project_00025.html)
- [RDD2022 (arXiv)](https://arxiv.org/abs/2209.08538)
- [RDD2022, repositório](https://github.com/sekilab/RoadDamageDetector)
- [TechCrunch: Samsara e buracos](https://techcrunch.com/2026/05/12/potholes-cost-cities-millions-samsara-using-ai-trucks-fix/)
- [mySociety: FixMyStreet e as rodovias](https://www.mysociety.org/2018/11/07/hit-the-highway-with-fixmystreet/)
- [FixMyStreet Pro](https://www.societyworks.org/services/fixmystreet-pro/)
- [GovTech Singapura: chatbot do OneService](https://www.tech.gov.sg/media/technews/developing-the-one-service-chatbot)
- [MND Singapura: OneService](https://mnd.gov.sg/mso/oneservice)
- [Salesforce: Kyle, Texas](https://www.salesforce.com/news/stories/kyle-texas-agentforce-city-government/)
- [SDOT: reparos em rotas de ônibus](https://sdotblog.seattle.gov/2017/06/27/keeping-the-ride-smooth-for-transit/)
- [San Diego: buracos em bairros que reclamam menos](https://www.sandiego.gov/sites/default/files/2026-08/2026-8-21-city-of-san-diego-uses-new-approach-to-fill-potholes-in-neighborhoods-with-fewer-service-requests-ahead-of-rainy-season.pdf)
- [San Diego: auditoria de 2024](https://www.sandiego.gov/sites/default/files/2024-04/24-11-2024-high-risk-re-review-performance-audit-of-the-citys-pothole-repair-operations.pdf)
- [Hitachi: agentes de IA no controle de tráfego da JR East](https://www.hitachi.com/ja-jp/products/digital/highlights/usecases/ai-frontrunner/17782563/)
- [SMRT: Bus 4.0](https://www.smrt.com.sg/news-publications/newsroom/media-releases/smrt-buses-launches-new-mobility-command-and-control-centre-at-gali-batu-depot-under-bus-4-0-initiat/)
- [Optibus Agent](https://optibus.com/product/agent/)

---
tags: [olho-na-pista, pesquisa, rio]
pesquisado_em: 2026-11-28
---

# Contexto do Rio

Voltar para [[00 - Início]].

## 1746 e o serviço de buraco

- O 1746 recebe pedidos por site, app "1746 Rio", telefone 1746 / (21) 3460-1746, WhatsApp e agência na Cidade Nova.
- O catálogo público tem **907 serviços**. Cerca de 160 estão ligados a mobilidade (contagem aproximada, por palavras-chave). Temas, órgãos e o que o ônibus pode ver em [[Serviços e órgãos do 1746]].
- **"Reparo de buraco, deformação ou afundamento na pista"** é da Seconserva, com prazo esperado de **6 dias úteis**. Cobre ciclovias, a pista da Transoeste, túneis, viadutos e o renivelamento de tampões e grelhas.
- **Exclusões:** buraco de obra de concessionária vai para "Fiscalização de obras de concessionárias de serviços públicos" (15 dias úteis; o 1746 pede o nome da empresa no uniforme e as placas da obra). Buraco na calçada tem serviço próprio.
- Existe um serviço específico: "Fiscalização da manutenção da pavimentação da Linha Amarela".
- **Não há API pública para abrir chamado.** A documentação de dados da Prefeitura só lista consultas autenticadas (por CPF ou protocolo).
- A tabela de chamados está no BigQuery (`datario.adm_central_atendimento_1746.chamado`), com tipo, subtipo, coordenadas, órgão, status, prazo e "dentro do prazo".

## Concessionárias e remendos

- Uma lei municipal de 2022 obriga as concessionárias a reparar danos de obras, com multa de R$ 2 mil por dia.
- De 2022 ao fim de 2025, a Seconserva aplicou **23.828 autos**, somando mais de **R$ 42,7 milhões**.
- O secretário Diego Vaz disse que muitas concessionárias acham mais vantajoso pagar a multa. Um projeto de lei propõe subir a multa para até R$ 22 mil por dia.
- As licenças de obra em via pública passam pela comissão COR-VIAS (Decreto 43.600/2017). Não achamos esses dados abertos.

## Vias concedidas

- **Linha Amarela:** segue com a Lamsa depois do acordo de 13/06/2025.
- **Transolímpica:** ViaRio (66,66% da Motiva).
- **Trechos federais** (BR-101, BR-116, BR-040) aparecem na camada do DNIT, alguns por convênio com o município.

## O que a Prefeitura já opera ou contrata

| Iniciativa | O que é | O que não cobre (nosso espaço) |
|---|---|---|
| **Edital IplanRio 03/2025** (processo IPL-PRO-2025/00296) | Parceria para "zeladoria urbana por software de videomonitoramento com IA", com câmeras em veículos da administração e câmeras fixas. Deve detectar no mínimo buracos, bueiros e tampões, sinal de trânsito, luminária, lixo, entulho, mato e estacionamento irregular com placa. Pede APIs abertas, backoffice para validação manual, acurácia mínima, taxas de falso positivo e negativo e logs auditáveis | Cita "otimização de rotas" só como benefício. Não traz agenda por prazo, priorização por impacto nem roteirização das equipes. Usa veículos da administração, não a frota de ônibus |
| **Edital IplanRio 04/2025** (processo IPL-PRO-2025/00363) | Plataforma de atendimento (CRM): abertura automática de chamados, WhatsApp com imagem e localização, agentes de IA com RAG, APIs, reclamação após chamado fechado, roteamento de demanda para equipes | É atendimento e despacho. Não otimiza agenda nem rota de reparo |
| **COM Rio** (inaugurado em 01/10/2026) | Centro de Operações da Mobilidade dentro do COR: GPS, bilhetagem Jaé, câmeras de segurança dos coletivos e sensores embarcados; avisa motoristas e passageiros; acompanha os indicadores dos contratos | Não fala em pavimento. Não sabemos se as câmeras são frontais |
| **"E aí?"** (IplanRio, Gemini) | Assistente de IA no WhatsApp, em beta em jan/2026, com integração ao 1746 anunciada. Em set/2026 saiu um assistente municipal no WhatsApp para o Rock in Rio | Atendimento ao cidadão, não a gestão do reparo |
| **Civitas** | Câmeras com IA para segurança: meta de 15 mil "supercâmeras" e 20 mil câmeras até 2028 | Foco em segurança pública |

> [!tip] Como usar no pitch
> A Prefeitura já pediu, no edital 03/2025, IA que detecta buraco e backoffice com validação humana. O Olho na Pista entrega o que vem depois da detecção, que nenhum dos dois editais cobre: **agenda com prazo e rota da equipe**. E usa um sensor que a cidade já tem rodando: a frota de ônibus.

## Fontes

- [Carioca Digital: reparo de buraco na pista](https://carioca.rio/servicos/reparo-de-asfalto-com-deformacao-e-afundamento)
- [Carioca Digital: fiscalização de obras de concessionárias](https://carioca.rio/servicos/fiscalizacao-de-obras-de-concessionarias-de-servicos-publicos/)
- [Catálogo de serviços do 1746](https://www.1746.rio/api/v2/help_center/pt-br/articles.json?per_page=100)
- [Esquema da tabela do 1746 (queries-datario)](https://raw.githubusercontent.com/prefeitura-rio/queries-datario/master/models/adm_central_atendimento_1746/schema.yml)
- [Diário do Rio: remendos mal feitos e multas](https://diariodorio.com/remendos-mal-feitos-camara-do-rio-discute-aumento-de-multa-para-concessionarias/)
- [Diário do Rio: acordo da Linha Amarela](https://diariodorio.com/prefeitura-do-rio-e-lamsa-fecham-acordo-pedagio-da-linha-amarela-cai-para-r-380/)
- [IplanRio: edital 03/2025, zeladoria por câmeras com IA](https://iplanrio.prefeitura.rio/wp-content/uploads/sites/43/2024/12/Anexo-I-Especificacao-do-Objeto-e-Qualificacao-Propostas-1.pdf)
- [IplanRio: edital 04/2025, plataforma de atendimento](https://iplanrio.prefeitura.rio/wp-content/uploads/sites/43/2024/12/Anexo-I-Especificacao-do-Objeto-e-Qualificacao-Propostas-04_25-CRM.pdf)
- [Diário do Rio: COM Rio](https://diariodorio.com/rio-de-janeiro/2026/10/01/prefeitura-do-rio-cria-central-para-monitorar-onibus-em-tempo-real-e-fiscalizar-empresas.html)
- [Mobile Time: "E aí?"](https://www.mobiletime.com.br/noticias/21/01/2026/prefeitura-do-rio-bot/)
- [Mobile Time: assistente do Rock in Rio](https://www.mobiletime.com.br/noticias/04/09/2026/rio-rock-in-rio-whatsapp/)
- [Governo Digital Rio: câmeras inteligentes](https://governodigital.prefeitura.rio/?p=1221)
- [Carioca Digital: licenciamento de obra em via pública](https://carioca.rio/servicos/licenciamento-de-obra-para-atendimento-ao-consumidor-em-vias-publicas/)

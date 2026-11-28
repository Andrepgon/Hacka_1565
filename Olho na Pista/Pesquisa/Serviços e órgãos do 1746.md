---
tags: [olho-na-pista, pesquisa, 1746]
verificado_em: 2026-11-28
---

# Serviços e órgãos do 1746

Voltar para [[00 - Início]]. Contexto geral em [[Contexto do Rio]].

## O tamanho do catálogo

O catálogo público do 1746 tem **907 serviços** (965 artigos), organizados em cerca de 37 temas. Os maiores:

| Tema | Serviços |
|---|---|
| Transporte | 96 |
| Servidor Público | 89 |
| IPTU, Dívida Ativa e Nota Carioca | 72 |
| Saúde e Vigilância Sanitária | 71 |
| Meio Ambiente | 62 |
| Obras e Imóveis | 58 |
| Trânsito | 54 |
| Trabalho e Emprego | 47 |
| Ordem Pública | 44 |
| Conservação | 40 |
| Limpeza Urbana | 39 |
| Animais | 38 |
| Defesa Civil | 22 |
| Iluminação Pública | 13 |

Nem todo item é um chamado de rua. Muitos são informação, certidão, licença ou cadastro.

## Quais órgãos atende

O catálogo **não tem um campo de órgão**. O órgão aparece na página de cada serviço (carioca.rio) e na coluna `nome_unidade_organizacional` da tabela de chamados no BigQuery, que não consultamos.

Pelos textos dos serviços e pelas páginas que abrimos, os órgãos ligados à rua são:

| Órgão | O que atende na rua | Como sabemos |
|---|---|---|
| **Seconserva** (Conservação) | Buraco na pista, calçada, obras de concessionárias, mobiliário e vias públicas | Página do serviço ✅ |
| **CET-Rio** | Semáforos (prazo de 3 dias), sinalização, engenharia de tráfego | Página do serviço ✅ (semáforo) |
| **Rioluz** | Iluminação pública (luminária, poste, cabo) | Página do serviço ✅ |
| **SMTR** (Transportes) | Ônibus, BRT, ponto de ônibus, táxi, transporte complementar | Citada em 74 serviços |
| **Comlurb** | Limpeza, resíduos e entulho | Citada em 43 serviços |
| **Rio-Águas** | Drenagem, ralos, valas | Citada nos textos; seção "Drenagem e Saneamento" |
| **Fundação Parques e Jardins** | Poda e remoção de árvore, praças | Citada nos textos |
| **Seop / Guarda Municipal** | Estacionamento irregular, veículo abandonado, ocupação de área pública | Citadas nos textos |
| **Defesa Civil** | Vistoria de viaduto, passarela, encosta e imóvel | Citada em 32 serviços |

Fora da rua aparecem também Saúde e Vigilância Sanitária (IVISA), Meio Ambiente (SMAC), Fazenda, Urbanismo (SMDU), Educação, Assistência Social e Procon, entre outros.

## O que o ônibus pode ver e em qual serviço cai

| O que a câmera ou o sensor vê | Serviço do 1746 | Seção | Órgão | Prazo |
|---|---|---|---|---|
| **Buraco ou afundamento na pista** | Reparo de buraco, deformação ou afundamento na pista | Conservação > Pavimentação | Seconserva ✅ | 6 dias úteis ✅ |
| Buraco de obra de concessionária | Fiscalização de obras de concessionárias de serviços públicos | Conservação > Vias Públicas | Seconserva ✅ | 15 dias úteis ✅ |
| Tampão ou grelha | Reposição de Grelha ou Tampão (o renivelamento entra no reparo de buraco) | Conservação > Drenagem e Saneamento | a confirmar | a confirmar |
| Buraco na calçada | Reparo de buraco na calçada | Conservação > Pavimentação | Seconserva | a confirmar |
| **Sinal de trânsito apagado, piscando ou virado** | Reparo de sinal de trânsito apagado / em amarelo piscante / amassado, ausente ou virado | Trânsito > Semáforo | CET-Rio ✅ | 3 dias ✅ |
| Faixa ou placa apagada | Manutenção de sinalização gráfica horizontal / vertical viária | Trânsito > Sinalização Gráfica | CET-Rio (provável) | a confirmar |
| **Luminária apagada** (câmera noturna) | Reparo de luminária | Iluminação Pública | Rioluz ✅ | a confirmar |
| Poste caído | Reparo de poste caído ou em risco de queda | Iluminação Pública | Rioluz | a confirmar |
| Árvore caída ou galho na via | Retirada de árvore caída / Poda de árvore em vias públicas | Limpeza Urbana / Manejo Arbóreo | Comlurb ou Parques e Jardins (a confirmar) | a confirmar |
| Entulho ou resíduo na via | Remoção de resíduos em vias públicas / Remoção de entulho | Limpeza Urbana | Comlurb (provável) | a confirmar |
| Ralo entupido, água parada | Manutenção/Desobstrução de ramais de águas pluviais e ralos / Limpeza de ralos | Conservação > Drenagem; Limpeza | Rio-Águas ou Comlurb | a confirmar |
| Abrigo de ônibus quebrado | Instalação, manutenção ou remoção de abrigo de ônibus | Conservação > Mobiliário Urbano | concessão (Eletromídia a partir de 15/12/2026) | 15 dias úteis |
| Gradil de viaduto quebrado | Reparo em gradis e guarda-corpo de viadutos e pontes | Conservação > Vias Públicas | a confirmar | a confirmar |
| Carro parado no ponto ou na faixa de ônibus | Fiscalização de estacionamento irregular de veículo | Trânsito / Ordem Pública | Seop | — |

## Recomendação para o MVP

- **Núcleo:** buraco na pista (vibração + câmera frontal). É onde o acelerômetro ajuda e onde o prazo de 6 dias úteis faz o Planejador ter sentido.
- **Mostrar que generaliza:** sinal de trânsito apagado e luminária apagada, só pela câmera. São fáceis de ver numa foto e caem em outro órgão (CET-Rio e Rioluz), o que exercita a regra de responsável.
- **Fora:** estacionamento irregular. Exige ler placa (LGPD), o carro sai em minutos e já está no edital IplanRio 03/2025.

## Fontes

- [Catálogo de serviços do 1746](https://www.1746.rio/api/v2/help_center/pt-br/articles.json?per_page=100)
- [Seções do catálogo do 1746](https://www.1746.rio/api/v2/help_center/pt-br/sections.json?per_page=100)
- [Carioca Digital: reparo de buraco na pista](https://carioca.rio/servicos/reparo-de-asfalto-com-deformacao-e-afundamento)
- [Carioca Digital: fiscalização de obras de concessionárias](https://carioca.rio/servicos/fiscalizacao-de-obras-de-concessionarias-de-servicos-publicos/)
- [Carioca Digital: abrigo de ônibus](https://carioca.rio/servicos/manutencao-e-remocao-de-abrigo-de-onibus-com-ou-sem-publicidade/)
- [Esquema da tabela do 1746](https://raw.githubusercontent.com/prefeitura-rio/queries-datario/master/models/adm_central_atendimento_1746/schema.yml)

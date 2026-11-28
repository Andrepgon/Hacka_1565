---
tags: [olho-na-pista, problema]
---

# Problema e usuário

Voltar para [[00 - Início]].

## Quem usa

| Papel | Quem é | O que faz no produto |
|---|---|---|
| **Gestor de conservação** (usuário principal) | Servidor da Seconserva que distribui o trabalho das equipes de tapa-buraco | Aprova a agenda da semana, ajusta prioridades, vê os atrasos |
| **Operador de triagem** | Servidor que confere chamados | Revisa as evidências duvidosas da [[Agente 1 - Sentinela\|Sentinela]] |
| **Encarregado de equipe** | Chefe da turma de tapa-buraco | Recebe a rota do dia, dá baixa com foto |
| Cidadão (fonte) | Qualquer pessoa | Manda foto e localização de um buraco |
| Ônibus (fonte) | Frota municipal | Manda pico de vibração e, quando houver, imagem da câmera |

> [!todo] Usuário com nome
> A regra da trilha Aberta pede alguém real: quem tem a dor, como resolve hoje e quanto custa. Falta entrevistar uma pessoa da Seconserva, da SMTR ou um mentor da Prefeitura no evento. Perguntas no fim desta nota.

## Como funciona hoje (fatos verificados)

- O cidadão pede o serviço **"Reparo de buraco, deformação ou afundamento na pista"** pelo 1746: site, app, telefone, WhatsApp ou agência. Responsável: **Seconserva**. **Prazo esperado: 6 dias úteis.** Página atualizada em 17/12/2025.
- O serviço cobre a pista de rolamento, ciclovias, a pista da Transoeste, túneis e viadutos, e o renivelamento de tampões e grelhas.
- **Não cobre:** buraco causado por obra de concessionária (CEDAE, CEG, Light etc.), que vai para "Fiscalização de obras de concessionárias de serviços públicos" (15 dias úteis), nem buraco na calçada, que tem serviço próprio.
- O 1746 pede "endereço completo com ponto de referência" e "se há risco de acidente". Ou seja, a localização depende do que o cidadão escreve.
- Não existe API pública para abrir chamado no 1746. Detalhes em [[Contexto do Rio]].

## As dores

1. **Só entra o que alguém reclama.** Buraco em rua onde ninguém liga para o 1746 não existe para a Prefeitura. San Diego mediu isso numa auditoria e passou a buscar buracos nos bairros que reclamam menos ([[Casos de referência]]).
2. **Chamado repetido e mal localizado.** Vários cidadãos reclamam do mesmo buraco, cada um com um endereço escrito de um jeito.
3. **Prazo curto com equipe limitada.** São 6 dias úteis por chamado. Quando a fila cresce, alguém decide na mão o que fazer primeiro, sem critério visível.
4. **Deslocamento.** A equipe atravessa a região sem uma ordem otimizada de visitas.
5. **Buraco de concessionária no serviço errado.** De 2022 ao fim de 2025, a Seconserva aplicou 23.828 autos de infração em concessionárias, somando mais de R$ 42,7 milhões. O secretário diz que muitas preferem pagar a multa a refazer o remendo.

## Quanto custa (a preencher)

| Medida | Valor | Fonte |
|---|---|---|
| Chamados de buraco por mês | ? | BigQuery `datario.adm_central_atendimento_1746.chamado` (não consultado) |
| % de chamados fora do prazo | ? | mesma tabela: `dentro_prazo` |
| Massa asfáltica por buraco | ~155 kg | Mutirão da Seconserva: 1.683 buracos com 260,44 t (data da reportagem não confirmada) |
| Km rodados por equipe por dia | ? | entrevista |

## Perguntas para a entrevista
1. Como vocês decidem hoje o que cada equipe faz amanhã?
2. Quantas equipes, de onde saem, quantos buracos uma equipe fecha por dia?
3. O prazo de 6 dias úteis é cobrado? O que acontece quando estoura?
4. Como chegam os chamados duplicados? Quanto tempo se perde com isso?
5. Quantas vezes a equipe chega e descobre que é obra de concessionária?
6. Vocês confiariam num chamado aberto por sensor de ônibus? O que precisaria para confiar?

Ver também: [[02 - Visão do produto]], [[Riscos e perguntas abertas]].

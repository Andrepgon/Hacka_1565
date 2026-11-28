---
tags: [olho-na-pista, pesquisa, arquitetura, stack]
pesquisado_em: 2026-11-28
---

# Sistemas da Prefeitura: como construir para encaixar

Voltar para [[00 - Início]]. Impacta [[Arquitetura técnica]] e [[Tabela ocorrencias (contrato pré → pós)]].

> [!success] Resumo
> A Prefeitura já usa **Python (dados), React/TypeScript (front), Keycloak (login), um barramento de APIs com JWT e MCP para agentes de IA**. Se o Olho na Pista seguir esses padrões, o pitch passa a ser "pluga no que vocês já têm".

## O que a Prefeitura usa

| Camada | O que usam | Fonte |
|---|---|---|
| Dados | **Python + Prefect 3 + dbt + BigQuery** (camadas bronze → marts); alertas no Discord | [docs.dados.rio: infraestrutura](https://docs.dados.rio/data-lake/infraestrutura.md), [pipelines](https://github.com/prefeitura-rio/pipelines) |
| APIs | **Barramento de APIs**: Istio + GKE + Cloud Armor. APIs expõem `health`, `liveness`, `readiness` | [barramento](https://docs.dados.rio/barramento/overview.md) |
| Login | **Identidade Carioca = Keycloak** (realm `prefeitura-rio`). Sistema↔sistema: *client credentials*. Servidor: *Authorization Code + PKCE*. **Escopo `smtr:read` já existe** | [auth](https://docs.dados.rio/barramento/auth.md), [IplanRio Docs](https://iplanrio-docs.apps.rio.gov.br/docs/produtos/identidadecarioca/) |
| Permissões | **Cerberus**: perfis × recursos (telas, endpoints); servidor entra pela matrícula | [Cerberus](https://iplanrio-docs.apps.rio.gov.br/docs/produtos/cerberus/) |
| IA | **MCP** é o padrão da Prefeitura para ligar LLM a sistemas municipais. O agente **eAí** tem gateway com histórico em *checkpoints* (mesmo padrão do LangGraph) | [MCP](https://docs.dados.rio/barramento/mcp.md), [llms.txt](https://docs.dados.rio/llms.txt) |
| Front | Apps novos: **Next.js 15 + React 19 + TypeScript + Tailwind + Radix**, Keycloak, Docker/K8s. O portal de APIs usa **React + Vite + Tailwind** | [superapp](https://github.com/prefeitura-rio/superapp), [civitas-app](https://github.com/prefeitura-rio/civitas-app), [apis_portal](https://github.com/prefeitura-rio/apis_portal), [template TS](https://github.com/prefeitura-rio/typescript-projects-template) |
| Padrão visual | Guia da IplanRio: **responsividade + acessibilidade** (eMAG) | [Padrão de interface](https://iplanrio-docs.apps.rio.gov.br/docs/produtos/padraodeinterface/intro/) |
| Seconserva | **23 gerências de conservação** sob a Coordenadoria Geral de Conservação (pavimento e microdrenagem). Não achamos o sistema de OS que eles usam | [Conservação](https://conservacao.prefeitura.rio/subsecretaria-de-engenharia-e-conservacao/coordenadoria-geral-de-conservacao/) |

## Decisões para o nosso código

**Backend (FastAPI, Python)**
1. **Colunas em português, no padrão do Data Lake** (encerra a discussão PT × EN): `[id_][entidade_]dimensao[_unidade]`, minúsculas, sem acento. Sufixos: `_datahora`, `_data`, `_quantidade`, `_indicador`, `_tipo`, `_nome`, `_proporcao`. Exemplos: `passagens_quantidade`, `primeira_vez_datahora`, `simulado_indicador`. Fonte: [convenções de colunas](https://docs.dados.rio/data-lake/guia-de-estilo/convencoes-colunas.md). Exceção permitida: campos de padrão externo (GTFS) mantêm o nome original.
2. **OpenAPI limpo + `/health`, `/health/live`, `/health/ready`**, como as APIs do barramento.
3. **Autenticação pronta para Keycloak:** middleware JWT com perfis `operador`, `gestor`, `equipe` (como o Cerberus). Na demo, login fake. Em produção, Identidade Carioca.
4. **Expor as ferramentas dos agentes também como servidor MCP** (`consultar_ocorrencias`, `abrir_chamado`, `verificar_reparo`). O eAí e outros agentes da Prefeitura passam a poder usar o Olho na Pista.
5. **Caminho para produção:** as tabelas `ocorrencias` e `ocorrencias_historico` exportáveis para o BigQuery (pipeline Prefect + modelos dbt). Isso conta no critério Engenharia.

**Front (React + Vite + TypeScript)**
6. Manter **React + Vite**, que é o que o portal de APIs usa, e adicionar **Tailwind + Radix/shadcn** para ficar com cara de app da Prefeitura. Next.js não compensa hoje.
7. **Responsivo e acessível** (contraste, teclado, `aria`), conforme o padrão da IplanRio.

## Pitch
"Construímos no padrão da IplanRio: Python no dado, React no front, JWT do Identidade Carioca e MCP para o eAí. Para ir para produção, é deploy no barramento, não reescrita."

## Adendo: Carta de Serviços da Casa Civil
- **A Casa Civil é a dona da Central 1746.** Ela cuida das reclamações sobre o atendimento, do suporte ao app e ao portal e das gravações. É o patrocinador institucional de um "chamado aberto por máquina".
- **O cidadão entra com Gov.br** (pref.rio, Oportunidades Cariocas; o SEI exige nível Prata ou Ouro). Identidade Carioca/Keycloak é o login de sistemas e servidores. Na nossa demo: cidadão = Gov.br (futuro), operador = Keycloak.
- **Chamado anônimo existe no 1746.** O chamado aberto pelo ônibus entra como solicitante "sistema/anônimo", sem dado pessoal.
- **Processos formais** ficam no processo.rio (`SMF-PRO-2023/00001`) e no SEI.rio (`000100.000001/2026-00`). Reparo reprovado pelo pós-dado pode virar **evidência num processo de fiscalização do contrato**.
- **Push Processo** (e-mail a cada movimentação). Ideia: avisar quem reclamou quando o buraco for **confirmado consertado pelos ônibus**.
- **Participa.Rio roda em ArcGIS Hub**, e os logradouros também estão no ArcGIS. Ideia: publicar as ocorrências como **GeoJSON / camada ArcGIS**.

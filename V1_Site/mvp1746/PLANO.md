# Plano de ação — 1746 WhatsApp (Builders Day)

## Estado atual (MVP v0 — pronto, 19 testes passando)
- Foto/texto/pin → subtipo + órgão + urgência → protocolo + resposta → painel (mapa, gráficos, ao vivo)
- Base: 250 mil chamados SINTÉTICOS (rotulados), 106 subtipos, 117 bairros, 31 órgãos
- Agente: emergência por regra → Claude com visão (catálogo fechado) → fallback offline

## Riscos críticos vs. rubrica
- 🔴 **Deploy público é obrigatório** (localhost = desclassificado) → deploy hoje (Railway/Render/Fly), com URL no README
- 🔴 **Resultado fixo como "ao vivo" desclassifica** → tudo que é histórico fica rotulado SINTÉTICO; o fluxo do simulador/WhatsApp é real
- 🟠 Fluxo Agêntico (peso 20): hoje é ~nível 3 (1 agente + regras) → ver "Upgrades"
- 🟠 Impacto Real (peso 30): base sintética enfraquece → trocar por dados reais do Data.Rio (`carregar_dados_reais.py`)
- 🟡 Prazos/órgãos são aproximações → validar contra o dicionário oficial

## Upgrades priorizados (maior ganho de nota por hora)
1. **Deploy + WhatsApp real** (Meta Cloud API + número de teste) — 1–2 h
2. **Dados reais do Data.Rio** (chamados 1746 + limites de bairros) — 1–2 h
3. **Agente revisor (Fluxo Agêntico → nível 4–5)**:
   - Agente 2 confere a triagem (foto × texto × catálogo) e discorda → pergunta ao cidadão
   - Ferramentas reais: consultar base (duplicados 60 m/7 dias), geocodificar, histórico do bairro
   - **Humano no circuito**: fila "revisão do operador 1746" para baixa confiança, urgência ≥4 e crimes; decisão registrada
   - Trilha de decisão por chamado (o que o agente viu, por que escolheu, o que verificou)
4. **Medição**: conjunto de ~100 frases/fotos reais rotuladas → acurácia por subtipo e por órgão exibida no painel
5. **Inteligência territorial** (diferencial p/ Prefeitura): reincidência por rua, ranking de órgãos por tempo de resposta, alerta de surto (ex.: alagamento + bueiro)

## Roteiro de demo (6 min)
- 0:00 Dor: cidadão não sabe qual órgão/serviço pedir; 1.000+ tipos no 1746
- 0:45 Demo ao vivo: foto de buraco → resposta com protocolo, órgão, prazo (WhatsApp real)
- 2:00 Casos difíceis: foto ambígua → agente pergunta; "estão assaltando" → 190 sem prometer prazo
- 3:00 Painel: mapa de calor, duplicados agrupados, fila do operador
- 4:30 Honestidade: o que é real, o que é sintético, acurácia medida, próximos passos
- 5:30 Impacto: menos erro de roteamento, dado territorial para a gestão

## Posicionamento
- A Prefeitura já desenvolve o assistente "E aí?" (IA no WhatsApp integrada ao 1746) → nosso foco: **foto → classificação → roteamento correto + inteligência territorial**, com auditoria
- Usuários nomeados: **cidadão carioca** (reporta) e **operador/gestor do 1746** (revisa e prioriza)

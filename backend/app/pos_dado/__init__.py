"""Pós-dado: julga cada ocorrência do pré-dado e cuida do chamado até o fim.

Lê as linhas de `ocorrencias` que o pré-dado grava e julga cada uma com o agente de julgamento
(LLM, modelo de linguagem, com ferramentas de consulta e travas no código). Abre chamados no 1746
SIMULADO, manda as ocorrências de evidência intermediária para o operador confirmar e fecha ou
reabre o chamado pelo que os ônibus veem depois do reparo.

Nas linhas do pré-dado, escreve só `chamado_id`, `protocolo_1746` e `status = em_verificacao`
(cofre: "Tabela ocorrencias (contrato pré → pós)").

Módulos:
    models: chamado, decisão e linha do tempo.
    ferramentas: consultas que o agente faz antes de decidir (nenhuma escreve).
    agente: o julgamento, as travas e a abertura do chamado.
    servico: o ciclo do chamado (rodada, operador, baixa da equipe, verificação pelos ônibus).
    store: onde ficam chamados e decisões (memória ou Postgres).
"""

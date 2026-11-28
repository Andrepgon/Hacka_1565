"""Pós-dado: reads the `ocorrencias` the pre-dado writes, judges each one with an agent
(LLM with tools + code guardrails), opens tickets in a SIMULATED 1746, sends the doubtful
ones to a human operator and closes or reopens tickets when the buses check the repair.

Writes only `chamado_id`, `protocolo_1746` and `status = em_verificacao` on the pre-dado
rows (vault: "Tabela ocorrencias (contrato pré → pós)").
"""

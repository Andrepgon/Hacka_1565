"""Pre-dado: from bus sensors to one `ocorrencias` row per urban problem.

    sim/     simulated world (ground truth) and bus trips: accelerometer, GPS, camera frames
    sinal/   signal detector: compares each pass with the normal of the stretch (no LLM)
    visao/   vision detector: classifies camera frames into a closed list of subtypes
    agente/  perception agent: asks for frames, groups by place and subtype, scores, writes rows
    db/      stores for ocorrencias, capturas and eventos_sinal (memory or Postgres + PostGIS)

The contract of the `ocorrencias` row lives in the vault note
"Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md".
The pos-dado (LLM judgment, tickets) only reads what this package writes.
"""

"""Pré-dado: dos sensores do ônibus até uma linha em `ocorrencias` por problema da rua.

    sim/         mundo simulado (gabarito) e viagens de ônibus: acelerômetro, GPS e quadros da câmera
    sinal/       detector de sinal: compara cada passagem com o normal do trecho (sem LLM, o modelo de linguagem)
    visao/       detector de visão: classifica os quadros da câmera numa lista fechada de rótulos
    agente/      agente de percepção: pede quadros, agrupa por lugar e subtipo, dá nota e grava as linhas
    db/          stores de ocorrencias, capturas e eventos_sinal (em memória ou Postgres com PostGIS,
                 a extensão geográfica do Postgres)
    catalogo.py  lista fechada dos 16 rótulos, raio de agrupamento e que evento de sinal serve de evidência
    geo.py       distância em metros e posição ao longo do trajeto (também usado pelo pós-dado e por rotas/)
    models.py    formatos de dado: o que o ônibus envia, as tabelas de evidência e a linha `ocorrencias`
    pipeline.py  um dia simulado de ponta a ponta e o placar contra o gabarito
    revisao.py   conferência humana da tela "Na rua" (confirma ou descarta uma ocorrência)
    cli.py       roda dias simulados no terminal

O contrato da linha `ocorrencias` está na nota do cofre
"Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md".
O pós-dado (julgamento com LLM e chamados) lê o que este pacote grava; nele escreve só
`chamado_id`, `protocolo_1746` e `status = em_verificacao`.
"""

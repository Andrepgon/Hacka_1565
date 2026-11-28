# backend/app/pre_dado/db/ — armazenamento de `ocorrencias` e das evidências

É a fronteira entre as duas frentes: o pré-dado grava aqui uma linha por problema em `ocorrencias` (mais
o histórico diário e as evidências `capturas` e `eventos_sinal`), e o pós-dado lê daqui. Há uma interface
e duas implementações.

| Arquivo | O que faz |
|---|---|
| `store.py` | `PreDadoStore` (Protocol, o contrato comum) e `MemoryPreDadoStore`, usado nos testes, sem `DATABASE_URL`, nas salas por visitante e quando o Postgres falha no boot. |
| `postgres.py` | `PostgresPreDadoStore`: Postgres + PostGIS, compatível com o pooler do Supabase. Aplica `schema.sql` a cada boot, fixa a sessão em UTC, faz upsert de `ocorrencias` sem sobrescrever `chamado_id` e `protocolo_1746`, e `limpar` apaga só o que este pipeline simulou. |
| `schema.sql` | Tabelas `ocorrencias`, `ocorrencias_historico`, `capturas` e `eventos_sinal`, enums `status_ocorrencia` (nova, persistente, em_verificacao, sumiu, descartada) e `evento_sinal_tipo`, índices GiST. Idempotente. |
| `__init__.py` | Marcador vazio do pacote. |

Quem escreve: o agente de percepção (tudo), a revisão humana da tela Na rua (`revisao.py`, regrava a
linha) e o pós-dado, que grava `chamado_id` e `protocolo_1746` por `vincular_chamado` e muda o status
para `em_verificacao` por `salvar_ocorrencia`.

Quem escolhe: `api/pre_dado.py` usa `PostgresPreDadoStore` quando há `DATABASE_URL` (caso do Railway) e
cai para memória se o `init` falhar. As salas por visitante (`app/salas.py`) usam sempre memória.

Regra 6 do `AGENTS.md`: mudou uma coluna do contrato, altere `pre_dado/models.py`, `postgres.py` e
`schema.sql` juntos. Os testes não sobem banco (regra de testes sem rede): `tests/test_pre_dado.py`
exercita a memória e só a conversão de data do Postgres. Colunas e significado:
`Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md` e `Olho na Pista/Pré-dado/Tabelas
de evidência (capturas e eventos_sinal).md`.

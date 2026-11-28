# Olho na Pista

Glossário do produto. O Olho na Pista transforma o que os ônibus percebem na rua em problemas urbanos que a Prefeitura pode tratar. Tem duas frentes, com uma fronteira entre elas.

## Frentes

**Pré-dado**:
A frente que gera o dado: dos sensores do ônibus até uma linha no Postgres que descreve um possível problema num lugar da cidade. Não decide o que a Prefeitura faz.
_Evitar_: coleta, ingestão

**Pós-dado**:
A frente que usa o dado: lê as linhas do pré-dado, julga, pede evidências se precisar e decide o que vai para a Prefeitura.
_Evitar_: tratamento, back-end

## Pós-dado

**Chamado**:
Pedido aberto para um órgão da Prefeitura a partir de um problema confirmado. Só existe no pós-dado.
_Evitar_: chamada, ticket, protocolo

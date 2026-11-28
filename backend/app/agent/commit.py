"""O que a ação `confirm` do chat do template executa.

Regra da base: o agente de chat só grava fora da conversa depois de um `confirm`, e este módulo
é o único lugar que faz essa gravação (docs/CONTRATO.md). Cada proposta tem um `kind`, e cada
`kind` tem um tratador em `COMMIT_HANDLERS`.

Hoje só existe o tipo `request`: ele grava um registro na tabela `app_records` do ChatStore e
devolve o id desse registro. Nada vai para `ocorrencias` nem para o 1746 SIMULADO. O cofre listava
outros tratadores (abrir chamado, aprovar agenda e rota, em `Olho na Pista/Arquitetura/Arquitetura
técnica.md`); eles não existem no código.
"""

from typing import Awaitable, Callable

from app.store import ChatStore

CommitHandler = Callable[[dict, str, ChatStore], Awaitable[str]]


async def save_request(proposal: dict, chat_id: str, store: ChatStore) -> str:
    """Grava a proposta como registro em `app_records` e devolve o id do registro (32 caracteres hexadecimais).

    Args:
        proposal: Proposta pendente, como `graph.propose` a monta. Usa `kind`, `summary` e,
            se houver, `details` (o texto da mensagem que gerou a proposta).
        chat_id: Chat dono da proposta.
        store: Onde o registro é gravado.
    """
    return await store.add_record(chat_id, proposal["kind"], {
        "summary": proposal["summary"],
        "details": proposal.get("details", ""),
    })


COMMIT_HANDLERS: dict[str, CommitHandler] = {
    "request": save_request,
}


async def commit_proposal(proposal: dict, chat_id: str, store: ChatStore) -> str:
    """Executa a proposta confirmada com o tratador do seu `kind` e devolve o id que ele gerou.

    Um `kind` sem tratador em `COMMIT_HANDLERS` também cai em `save_request`.

    Args:
        proposal: Proposta pendente do chat; precisa ter `kind` e `summary`.
        chat_id: Chat dono da proposta.
        store: Armazém dos chats.

    Returns:
        O id do registro gravado. `graph.confirm` mostra os 8 primeiros caracteres como "Protocolo";
        esse número não é um protocolo do 1746.
    """
    handler = COMMIT_HANDLERS.get(proposal["kind"], save_request)
    return await handler(proposal, chat_id, store)

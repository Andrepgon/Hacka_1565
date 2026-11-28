"""In-memory store for tickets and decisions. The deploy runs in memory anyway (demo mode)."""

from app.pos_dado.models import Chamado, Decisao


class MemoryPosDadoStore:
    def __init__(self) -> None:
        self.limpar()

    def limpar(self) -> None:
        self.chamados: dict[str, Chamado] = {}
        self.decisoes: dict[str, Decisao] = {}
        self._n_chamado = 0
        self._n_decisao = 0

    def proximo_chamado(self) -> tuple[str, str]:
        self._n_chamado += 1
        return f"CH-{self._n_chamado:04d}", f"SIM-1746-{self._n_chamado:06d}"

    def proxima_decisao(self) -> str:
        self._n_decisao += 1
        return f"DEC-{self._n_decisao:04d}"

    def salvar_chamado(self, ch: Chamado) -> None:
        self.chamados[ch.id] = ch

    def salvar_decisao(self, d: Decisao) -> None:
        self.decisoes[d.id] = d

    def decisoes_da_ocorrencia(self, ocorrencia_id: str) -> list[Decisao]:
        return [d for d in self.decisoes.values() if d.ocorrencia_id == ocorrencia_id]

    def chamado_da_ocorrencia(self, ocorrencia_id: str) -> Chamado | None:
        return next((c for c in self.chamados.values() if c.ocorrencia_id == ocorrencia_id), None)

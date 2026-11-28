"""Contabilidade de custo em micro-USD inteiros (1 USD = 1.000.000 micros).

- `Prices` lê prices.yaml (USD por 1 milhão de tokens; assim, preço x tokens = micros).
  `app.llm` calcula com ela o preço de toda chamada a LLM (modelo de linguagem). O cabeçalho
  do prices.yaml marca os preços como provisórios, a conferir na página do provedor.
- `CostLedger` registra as chamadas de um turno do chat do template e barra a próxima
  (BudgetExceeded) se a estimativa dela passar do orçamento. No app, só `agent/turn.py` cria
  um ledger; os agentes do produto chamam `call_model` sem ledger.
"""

import logging
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

PRICES_FILE = Path(__file__).with_name("prices.yaml")
MICROS_PER_USD = Decimal(1_000_000)


class BudgetExceeded(Exception):
    """Levantada antes de uma chamada que faria o turno passar do orçamento.

    No chat do template, vira o evento `refusal` com `reason="budget"`.

    Attributes:
        spent: Já gasto no turno, em micro-USD.
        estimate: Custo estimado da chamada recusada, em micro-USD.
        budget: Orçamento do turno, em micro-USD.
    """

    def __init__(self, spent: int, estimate: int, budget: int):
        """Guarda os três valores (em micro-USD) e os põe na mensagem da exceção."""
        super().__init__(f"turn budget exceeded: spent={spent} estimate={estimate} budget={budget}")
        self.spent, self.estimate, self.budget = spent, estimate, budget


class Prices:
    """Tabela de preços por modelo e de taxa por ferramenta, lida de prices.yaml."""

    def __init__(self, table: dict):
        """Converte a tabela em Decimal para as contas não perderem precisão.

        Args:
            table: Conteúdo do prices.yaml. `models` mapeia o nome do modelo para
                `{"input", "cached_input"?, "output"}` em USD por 1 milhão de tokens (a entrada
                `default` vale para modelo desconhecido). `tool_fees` mapeia o nome da
                ferramenta para USD por chamada.
        """
        models = table.get("models", {})
        self._models = {
            name: {k: Decimal(str(v)) for k, v in p.items()} for name, p in models.items()
        }
        self._fees = {k: Decimal(str(v)) for k, v in (table.get("tool_fees") or {}).items()}
        self._warned: set[str] = set()

    @classmethod
    def load(cls, path: Path = PRICES_FILE) -> "Prices":
        """Lê o arquivo YAML de preços (por padrão, prices.yaml ao lado deste módulo); arquivo vazio dá tabela vazia."""
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")) or {})

    def has(self, model: str) -> bool:
        """Diz se o modelo tem preço próprio na tabela (sem contar a entrada `default`).

        Nenhum código de `app/` nem de `tests/` chama este método.
        """
        return self._lookup(model) is not None

    def _lookup(self, model: str) -> dict | None:
        """Acha o preço do modelo: primeiro pelo nome exato, depois pelo prefixo mais longo.

        Exemplo: "gpt-5.5-2026-10-01" usa o preço de "gpt-5.5". A entrada `default` não conta
        como prefixo.

        Returns:
            O dicionário de preços, ou None se nenhum nome bater.
        """
        name = model.split(":", 1)[-1]  # tira o prefixo "openai:", se houver
        if name in self._models:
            return self._models[name]
        prefixes = [k for k in self._models if k != "default" and name.startswith(k)]
        return self._models[max(prefixes, key=len)] if prefixes else None

    def _price(self, model: str) -> dict:
        """Devolve o preço do modelo ou, sem preço próprio, o `default` (ou zero se nem ele existir).

        Registra um aviso na primeira vez que cada modelo sem preço aparece.
        """
        p = self._lookup(model)
        if p is not None:
            return p
        if model not in self._warned:
            self._warned.add(model)
            log.warning("no price for model %r in prices.yaml; using 'default'", model)
        return self._models.get("default", {"input": Decimal(0), "output": Decimal(0)})

    def cost(self, model: str, tokens_in: int, tokens_out: int, cached_in: int = 0) -> int:
        """Calcula o custo de uma chamada, em micro-USD inteiros (arredondado meio para cima).

        Os tokens de entrada servidos do cache pagam `cached_input`; sem esse preço, pagam o
        `input` cheio.

        Args:
            model: Nome do modelo, com ou sem o prefixo `openai:`.
            tokens_in: Tokens de entrada.
            tokens_out: Tokens de saída.
            cached_in: Tokens de entrada que vieram do cache; o valor é limitado a
                0..`tokens_in`.

        Returns:
            O custo em micro-USD.
        """
        p = self._price(model)
        full_rate = p["input"]
        hit_rate = p.get("cached_input", full_rate)
        hits = max(0, min(cached_in, tokens_in))
        # Cobra todo token de entrada pelo preço cheio e devolve o desconto do cache.
        micros = tokens_in * full_rate - hits * (full_rate - hit_rate) + tokens_out * p.get("output", Decimal(0))
        return _to_micros(micros)

    def estimate(self, models: list[str], tokens_in: int, max_out: int) -> int:
        """Estima o custo de uma chamada pelo lado pessimista, em micro-USD.

        Usa o modelo mais caro entre os que podem responder e não dá desconto de cache.

        Args:
            models: Nomes dos modelos da cascata.
            tokens_in: Tokens de entrada estimados.
            max_out: Tokens de saída supostos.

        Returns:
            O maior custo entre os modelos, ou 0 se a lista estiver vazia.
        """
        costs = [self.cost(m, tokens_in, max_out) for m in models]
        return max(costs) if costs else 0

    def tool_fee(self, tool: str, calls: int = 1) -> int:
        """Devolve a taxa de `calls` usos da ferramenta (`tool_fees` do prices.yaml), em micro-USD.

        Ferramenta sem taxa na tabela custa 0.
        """
        usd_per_call = self._fees.get(tool, Decimal(0))
        return _to_micros(usd_per_call * calls * MICROS_PER_USD)


def _to_micros(value: Decimal) -> int:
    """Arredonda para o inteiro mais próximo, com meio para cima."""
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


@dataclass
class CallRecord:
    """Registro de uma chamada a LLM dentro de um CostLedger.

    Attributes:
        role: Papel da chamada (`router`, `answer`, `embeddings`...).
        model: Modelo que respondeu.
        tokens_in: Tokens de entrada.
        tokens_out: Tokens de saída.
        usd_micros: Custo em micro-USD.
        ms: Duração em milissegundos.
        failed_models: Modelos da cascata que falharam antes, como `"<nome>: <tipo do erro>"`.
    """

    role: str
    model: str
    tokens_in: int
    tokens_out: int
    usd_micros: int
    ms: int
    failed_models: list[str] = field(default_factory=list)


@dataclass
class CostLedger:
    """Livro de custo de um turno: uma instância por turno do chat do template.

    Attributes:
        budget_micros: Orçamento do turno, em micro-USD (no chat, vem de TURN_BUDGET_USD).
        records: Chamadas a LLM registradas, na ordem.
        fees_micros: Soma das taxas por uso de ferramenta, em micro-USD.
    """

    budget_micros: int
    records: list[CallRecord] = field(default_factory=list)
    fees_micros: int = 0

    @property
    def spent_micros(self) -> int:
        """Total gasto no turno, em micro-USD: chamadas mais taxas de ferramenta."""
        return sum(r.usd_micros for r in self.records) + self.fees_micros

    @property
    def tokens_in(self) -> int:
        """Soma dos tokens de entrada das chamadas registradas."""
        return sum(r.tokens_in for r in self.records)

    @property
    def tokens_out(self) -> int:
        """Soma dos tokens de saída das chamadas registradas."""
        return sum(r.tokens_out for r in self.records)

    def ensure_room(self, estimate_micros: int) -> None:
        """Confere se cabe mais uma chamada com o custo estimado; não devolve nada se couber.

        Args:
            estimate_micros: Custo estimado da próxima chamada, em micro-USD.

        Raises:
            BudgetExceeded: O gasto atual mais a estimativa passa do orçamento.
        """
        if self.spent_micros + estimate_micros > self.budget_micros:
            raise BudgetExceeded(self.spent_micros, estimate_micros, self.budget_micros)

    def add(self, record: CallRecord) -> None:
        """Guarda a chamada e registra no log papel, modelo, tokens, custo, duração e falhas."""
        self.records.append(record)
        log.info(
            "llm call role=%s model=%s in=%d out=%d cost_micros=%d ms=%d failed=%s",
            record.role, record.model, record.tokens_in, record.tokens_out,
            record.usd_micros, record.ms, record.failed_models,
        )

    def add_fee(self, micros: int) -> None:
        """Soma uma taxa de ferramenta (em micro-USD) ao gasto do turno."""
        self.fees_micros += micros

    def summary(self) -> dict:
        """Devolve os campos do evento SSE (Server-Sent Events) `cost`: `usd_micros`, `tokens_in` e `tokens_out`."""
        return {
            "usd_micros": self.spent_micros,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
        }

"""Cost accounting in integer micro-USD (1 USD = 1_000_000 micros).

- `Prices` reads prices.yaml (USD per 1M tokens, so price * tokens = micros).
- `CostLedger` records every LLM call of one turn and enforces the turn budget.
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
    """Raised before a call that would push the turn over its budget."""

    def __init__(self, spent: int, estimate: int, budget: int):
        super().__init__(f"turn budget exceeded: spent={spent} estimate={estimate} budget={budget}")
        self.spent, self.estimate, self.budget = spent, estimate, budget


class Prices:
    def __init__(self, table: dict):
        models = table.get("models", {})
        self._models = {
            name: {k: Decimal(str(v)) for k, v in p.items()} for name, p in models.items()
        }
        self._fees = {k: Decimal(str(v)) for k, v in (table.get("tool_fees") or {}).items()}
        self._warned: set[str] = set()

    @classmethod
    def load(cls, path: Path = PRICES_FILE) -> "Prices":
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")) or {})

    def has(self, model: str) -> bool:
        return self._lookup(model) is not None

    def _lookup(self, model: str) -> dict | None:
        name = model.split(":", 1)[-1]  # drop "openai:" prefix if present
        if name in self._models:
            return self._models[name]
        prefixes = [k for k in self._models if k != "default" and name.startswith(k)]
        return self._models[max(prefixes, key=len)] if prefixes else None

    def _price(self, model: str) -> dict:
        p = self._lookup(model)
        if p is not None:
            return p
        if model not in self._warned:
            self._warned.add(model)
            log.warning("no price for model %r in prices.yaml; using 'default'", model)
        return self._models.get("default", {"input": Decimal(0), "output": Decimal(0)})

    def cost(self, model: str, tokens_in: int, tokens_out: int, cached_in: int = 0) -> int:
        """Micro-USD for one call. Cached prompt tokens get the cheaper rate."""
        p = self._price(model)
        full_rate = p["input"]
        hit_rate = p.get("cached_input", full_rate)
        hits = max(0, min(cached_in, tokens_in))
        # Bill every prompt token at full rate, then refund the cache discount.
        micros = tokens_in * full_rate - hits * (full_rate - hit_rate) + tokens_out * p.get("output", Decimal(0))
        return _to_micros(micros)

    def estimate(self, models: list[str], tokens_in: int, max_out: int) -> int:
        """Pessimistic: the priciest model that might answer, no cache discount."""
        costs = [self.cost(m, tokens_in, max_out) for m in models]
        return max(costs) if costs else 0

    def tool_fee(self, tool: str, calls: int = 1) -> int:
        usd_per_call = self._fees.get(tool, Decimal(0))
        return _to_micros(usd_per_call * calls * MICROS_PER_USD)


def _to_micros(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


@dataclass
class CallRecord:
    role: str
    model: str
    tokens_in: int
    tokens_out: int
    usd_micros: int
    ms: int
    failed_models: list[str] = field(default_factory=list)


@dataclass
class CostLedger:
    """Per-turn ledger. One instance per chat turn."""

    budget_micros: int
    records: list[CallRecord] = field(default_factory=list)
    fees_micros: int = 0

    @property
    def spent_micros(self) -> int:
        return sum(r.usd_micros for r in self.records) + self.fees_micros

    @property
    def tokens_in(self) -> int:
        return sum(r.tokens_in for r in self.records)

    @property
    def tokens_out(self) -> int:
        return sum(r.tokens_out for r in self.records)

    def ensure_room(self, estimate_micros: int) -> None:
        if self.spent_micros + estimate_micros > self.budget_micros:
            raise BudgetExceeded(self.spent_micros, estimate_micros, self.budget_micros)

    def add(self, record: CallRecord) -> None:
        self.records.append(record)
        log.info(
            "llm call role=%s model=%s in=%d out=%d cost_micros=%d ms=%d failed=%s",
            record.role, record.model, record.tokens_in, record.tokens_out,
            record.usd_micros, record.ms, record.failed_models,
        )

    def add_fee(self, micros: int) -> None:
        self.fees_micros += micros

    def summary(self) -> dict:
        """Fields of the `cost` SSE event."""
        return {
            "usd_micros": self.spent_micros,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
        }

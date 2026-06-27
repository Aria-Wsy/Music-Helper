from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class ProviderConfigurationError(RuntimeError):
    pass


@dataclass
class ProviderResult:
    provider: str
    endpoint: str
    status: str
    payload: dict[str, Any] = field(default_factory=dict)
    cost_units: float = 0.0
    estimated_cost_usd: float = 0.0


def configured(value: str | None) -> bool:
    return bool(value and value.strip())

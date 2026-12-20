---
allureid: 898e07bf-e7e0-4a54-9679-c04840121792
task: codex/type-policy-check
type: automated
---

# DTO и именованный предметный контейнер в сигнатурах

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_concrete_dtos](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pydantic import BaseModel, TypeAdapter

class StockRow(BaseModel):
    amount: int

@dataclass
class StockIndex:
    rows: Mapping[str, StockRow]
    pending: MutableMapping[str, StockRow | None]

def collect(rows: list[StockRow], index: StockIndex) -> list[StockRow]: return rows
def keep(row: StockRow, index: StockIndex) -> StockIndex: return index

index_adapter = TypeAdapter(dict[str, StockRow])
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Пустой список диагностик, включая `TypeAdapter(dict[str, StockRow])` и аннотации полей.

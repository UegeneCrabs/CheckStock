---
allureid: 2668153b-4782-4381-9d91-d26eb1df65c4
task: codex/type-policy-check
type: automated
---

# Объявления и цепочки локальных псевдонимов JSON

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_declared_aliases](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping
from pydantic import JsonValue
from typing import TypeAlias

Base = Mapping[str, JsonValue]
Intermediate = Base
Legacy: TypeAlias = Intermediate
type Modern = Base

class Report:
    rows: list[Legacy]

def f(row: Modern) -> Intermediate: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Четыре TP002, по одной для `Mapping` и `JsonValue` на аннотацию параметра и результата.

```text
(13, 11, "TP002 forbidden type 'JsonValue'")
(13, 11, "TP002 forbidden type 'Mapping'")
(13, 22, "TP002 forbidden type 'JsonValue'")
(13, 22, "TP002 forbidden type 'Mapping'")
```

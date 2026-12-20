---
allureid: d2969808-f259-41b6-acfa-86297f5f9057
task: codex/type-policy-check
type: automated
---

# object в сигнатуре валидатора

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_object_values](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
import builtins
from collections.abc import Mapping
from pydantic import BaseModel, field_validator

class Query(BaseModel):
    value: int

    @field_validator("value", mode="before")
    @classmethod
    def parse(cls, raw: object) -> builtins.object: return raw

def f(data: Mapping[int, object]) -> int: return len(data)
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

По одной TP002 для `object` у параметра и результата валидатора. У второго параметра по одной TP002 для `Mapping` и `object`.

```text
(10, 24, "TP002 forbidden type 'object'")
(10, 35, "TP002 forbidden type 'object'")
(12, 12, "TP002 forbidden type 'Mapping'")
(12, 12, "TP002 forbidden type 'object'")
```

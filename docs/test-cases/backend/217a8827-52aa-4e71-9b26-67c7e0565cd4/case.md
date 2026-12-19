---
allureid: 217a8827-52aa-4e71-9b26-67c7e0565cd4
task: codex/type-policy-check
type: automated
---

# Поле DTO и локальная переменная

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_fields_and_locals](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping, MutableMapping
from pydantic import BaseModel, JsonValue
from typing import Any

class Payload(BaseModel):
    raw: tuple[dict[str, int], Mapping[str, int], MutableMapping[str, int], Any, object, JsonValue]

    def read(self) -> None:
        local: tuple[dict[str, int], Mapping[str, int], MutableMapping[str, int], Any, object, JsonValue]
        index: dict[str, int] = dict()
        snapshot = self.model_dump()
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Пустой список диагностик.

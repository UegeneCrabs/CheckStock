---
allureid: c5fbba1a-7040-4d09-86de-9fb0d0b61b8d
task: codex/type-policy-check
type: automated
---

# Типы в аргументах Pydantic TypeAdapter

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_adapter_arguments](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
import pydantic
from collections.abc import Mapping, MutableMapping
from pydantic import JsonValue, TypeAdapter as Adapter
from typing import Any

Argument = tuple[Mapping[str, JsonValue], MutableMapping[str, object], Any]
direct = pydantic.TypeAdapter(dict[str, pydantic.JsonValue])

def make() -> None:
    nested = Adapter(Argument)
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Пустой список диагностик.

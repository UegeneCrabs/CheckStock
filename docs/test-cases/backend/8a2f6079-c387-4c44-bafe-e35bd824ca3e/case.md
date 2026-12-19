---
allureid: 8a2f6079-c387-4c44-bafe-e35bd824ca3e
task: codex/type-policy-check
type: automated
---

# Запрещённые имена как данные и обычные выражения

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_non_type_expressions](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Annotated, Literal
from pydantic import JsonValue

def show(
    x: Literal["Mapping[str, JsonValue]", "dict[str, object]"],
    y: Annotated[str, "Mapping[str, JsonValue]", dict[str, object]],
) -> str:
    return y

text = {"example": "dict[str, JsonValue]"}
runtime = show("Mapping[str, JsonValue]", str(dict[str, JsonValue]))
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Пустой список диагностик.

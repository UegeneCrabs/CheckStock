---
allureid: 95e6482e-08e1-4838-a2d0-bc4653b06768
task: codex/type-policy-check
type: automated
---

# TP002 для вложенного dict и JsonValue

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_json_dict](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from pydantic import JsonValue
from typing import Any

def f(
    rows: list[dict[str, int]],
    mixed: tuple[dict[str, JsonValue], dict[str, JsonValue], Any],
) -> list[dict[str, int]]: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

По одной TP002 для `dict` в параметре и результате с `list[dict[str, int]]`. В составном параметре по одной TP002 для `Any`, `JsonValue` и `dict`.

```text
(5, 10, "TP002 forbidden type 'dict'")
(6, 11, "TP002 forbidden type 'Any'")
(6, 11, "TP002 forbidden type 'JsonValue'")
(6, 11, "TP002 forbidden type 'dict'")
(7, 5, "TP002 forbidden type 'dict'")
```

---
allureid: 3ace7d1a-04d5-4348-9dd9-3b61c7d17fe2
task: codex/type-policy-check
type: automated
---

# Отображения в ограничении и значении по умолчанию параметра типа

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_mapping_type_parameter](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping, MutableMapping
from pydantic import JsonValue

def f[T: Mapping[str, JsonValue] = MutableMapping[str, object]](value: list[T]) -> None: ...
def g[T: Mapping[str, JsonValue] = MutableMapping[str, object]](value: int) -> int: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Четыре TP002 на начале аннотации `list[T]`. Вторая функция проходит.

```text
(4, 71, "TP002 forbidden type 'JsonValue'")
(4, 71, "TP002 forbidden type 'Mapping'")
(4, 71, "TP002 forbidden type 'MutableMapping'")
(4, 71, "TP002 forbidden type 'object'")
```

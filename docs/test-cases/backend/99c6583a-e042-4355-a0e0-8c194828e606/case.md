---
allureid: 99c6583a-e042-4355-a0e0-8c194828e606
task: codex/type-policy-check
type: automated
---

# Вложенная async def со строковой аннотацией и обёртками

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_wrapped_values](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping
from pydantic import JsonValue
from typing import Annotated, Optional, Union

def outer() -> None:
    async def inner(
        q: "list[Optional[Mapping[str, JsonValue]]]",
        u: tuple[Union[Mapping[str, JsonValue], None]],
        a: Annotated[Mapping[str, JsonValue | None] | None, "meta"],
    ) -> JsonValue | None: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

В каждой помеченной позиции по одной TP002 на вид запрещённого типа. Внешняя функция проходит.

```text
(7, 11, "TP002 forbidden type 'JsonValue'")
(7, 11, "TP002 forbidden type 'Mapping'")
(8, 11, "TP002 forbidden type 'JsonValue'")
(8, 11, "TP002 forbidden type 'Mapping'")
(9, 11, "TP002 forbidden type 'JsonValue'")
(9, 11, "TP002 forbidden type 'Mapping'")
(10, 9, "TP002 forbidden type 'JsonValue'")
```

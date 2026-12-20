---
allureid: 30e19e08-c9db-4042-937f-c6d2dbedc176
task: codex/type-policy-check
type: automated
---

# Квалифицированные и импортированные имена в сигнатуре

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_qualified_mappings](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
import collections.abc as abc
import pydantic
import typing
from pydantic import JsonValue as J
from typing import Dict as D

class StockRow:
    count: int

def typed(data: D[str, int]) -> D[str, int]: ...
def read(data: typing.Mapping[str, StockRow]) -> typing.Mapping[str, StockRow]: ...
def write(data: list[abc.MutableMapping[str, str]]) -> list[abc.MutableMapping[str, str]]: ...
def payload(data: typing.Mapping[str, J]) -> abc.MutableMapping[str, pydantic.JsonValue]: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

По одной TP002 на вид типа в каждой аннотации. Все три вида отображений проверены в параметре и результате.

```text
(10, 16, "TP002 forbidden type 'dict'")
(10, 32, "TP002 forbidden type 'dict'")
(11, 15, "TP002 forbidden type 'Mapping'")
(11, 49, "TP002 forbidden type 'Mapping'")
(12, 16, "TP002 forbidden type 'MutableMapping'")
(12, 55, "TP002 forbidden type 'MutableMapping'")
(13, 18, "TP002 forbidden type 'JsonValue'")
(13, 18, "TP002 forbidden type 'Mapping'")
(13, 45, "TP002 forbidden type 'JsonValue'")
(13, 45, "TP002 forbidden type 'MutableMapping'")
```

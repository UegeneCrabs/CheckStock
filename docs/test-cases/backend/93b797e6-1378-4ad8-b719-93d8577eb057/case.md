---
allureid: 93b797e6-1378-4ad8-b719-93d8577eb057
task: codex/type-policy-check
type: automated
---

# Вложенные типы и повторы

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_nested_duplicates](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Текст `sample.py` начинается с первой строки блока. Передать его как `source` в UTF-8 без начального перевода строки.

```python
import typing as t
from typing_extensions import Any as A
def f(x: "list[t.Dict[str, A]]") -> tuple[dict, A, dict, A]: pass
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

В каждой аннотации по одной TP002 для Any и dict. Координаты указывают на начало всей аннотации.

```text
(3, 9, "TP002 forbidden type 'Any'")
(3, 9, "TP002 forbidden type 'dict'")
(3, 36, "TP002 forbidden type 'Any'")
(3, 36, "TP002 forbidden type 'dict'")
```

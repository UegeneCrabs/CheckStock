---
allureid: f129af25-421e-4069-b4a5-e5832e743788
task: codex/type-policy-check
type: automated
---

# Ограничение и значение по умолчанию параметра типа

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_type_parameter](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Any, TypeVar

Legacy = TypeVar('Legacy', bound=dict, default=Any)

def f[T: dict = Any](x: T) -> T: ...
def g(x: Legacy) -> Legacy: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

По одной TP002 для `dict` и `Any` на каждой ссылке на `T` или `Legacy`. Объявления параметров типа проходят без самостоятельных диагностик.

```text
(5, 24, "TP002 forbidden type 'Any'")
(5, 24, "TP002 forbidden type 'dict'")
(5, 30, "TP002 forbidden type 'Any'")
(5, 30, "TP002 forbidden type 'dict'")
(6, 9, "TP002 forbidden type 'Any'")
(6, 9, "TP002 forbidden type 'dict'")
(6, 20, "TP002 forbidden type 'Any'")
(6, 20, "TP002 forbidden type 'dict'")
```

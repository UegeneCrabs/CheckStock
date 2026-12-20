---
allureid: 8b9e5958-e23a-4363-9320-12d17fbf3c53
task: codex/type-policy-check
type: automated
---

# Неиспользуемые объявления псевдонимов

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_type_alias_declarations](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Any, TypeAlias

Old: TypeAlias = dict[str, int]
type New = list[Any]

def f(value: int) -> int: return value
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Пустой список диагностик.

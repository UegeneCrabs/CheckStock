---
allureid: 05b06588-dd6e-44dc-a801-7e753fb45105
task: codex/type-policy-check
type: automated
---

# Циклический псевдоним в сигнатуре

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_cyclic_alias](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Any

A = B
B = A | Any

def f(x: A) -> None: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP002 для `Any`, проверка завершается без ошибки рекурсии.

```text
(6, 9, "TP002 forbidden type 'Any'")
```

---
allureid: 343e5eb2-e99b-4db9-9e7a-834f3eaf4ccc
task: codex/type-policy-check
type: automated
---

# Неразбираемая строка внутри аннотации

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_invalid_forward_reference](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Any

def f(x: "list[", y: Any) -> None: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP002 для `Any`. Неразбираемая строка не прерывает аудит.

```text
(3, 21, "TP002 forbidden type 'Any'")
```

---
allureid: 0f0532c2-b441-4285-8916-0a65c58f6c08
task: codex/type-policy-check
type: automated
---

# Значения Literal и метаданные Annotated

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_literal_metadata](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from typing import Annotated, Literal

def f(x: Literal["Any", "dict"], y: Annotated[str, "dict"], z: Annotated[dict, "Any"]) -> None: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP002 для `dict` на начале аннотации `z`.

```text
(3, 63, "TP002 forbidden type 'dict'")
```

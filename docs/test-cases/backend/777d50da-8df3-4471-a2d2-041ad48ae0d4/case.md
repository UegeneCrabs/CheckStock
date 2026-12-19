---
allureid: 777d50da-8df3-4471-a2d2-041ad48ae0d4
task: codex/type-policy-check
type: automated
---

# Рекурсивный псевдоним открытого JSON

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

Автотест [.githooks/test_check_type_policy.py · test_recursive_json](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Использовать Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
from collections.abc import Mapping
from dataclasses import dataclass

Recursive = None | bool | int | float | str | list["Recursive"] | Mapping[str, "Recursive"]

@dataclass
class ConcreteDto:
    name: str

Finite = str | int | ConcreteDto

def f(bad: Recursive, good: Finite) -> Finite: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP002 для `Mapping` у рекурсивного псевдонима. Конечное объединение проходит.

```text
(12, 11, "TP002 forbidden type 'Mapping'")
```

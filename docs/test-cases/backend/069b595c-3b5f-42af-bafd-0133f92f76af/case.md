---
allureid: 069b595c-3b5f-42af-bafd-0133f92f76af
task: codex/type-policy-check
type: automated
---

# Тип результата при полностью аннотированных параметрах

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_valid_parameters](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
class StockRow:
    count: int

def copy(src: list[StockRow], limit: int | None = None):
    return src[:limit]
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP001 на объявлении `copy`.

```text
(4, 0, "TP001 missing return type for function 'copy'")
```

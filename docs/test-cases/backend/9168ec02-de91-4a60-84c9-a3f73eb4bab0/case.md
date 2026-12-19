---
allureid: 9168ec02-de91-4a60-84c9-a3f73eb4bab0
task: codex/type-policy-check
type: automated
---

# Граница исключения для методов

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_method_receivers](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Текст `sample.py` начинается с первой строки блока. Передать его как `source` в UTF-8 без начального перевода строки.

```python
class C:
    @classmethod
    def load(cls, key): pass
    @staticmethod
    def parse(cls, key: str): pass
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

TP001 результатов `load` и `parse` стоят на строках объявлений. Для `key` в `load` и `cls` в `parse` сохраняются TP001 параметров. У `cls` в `load` замечаний нет.

```text
(3, 4, "TP001 missing return type for function 'load'")
(3, 18, "TP001 missing type for parameter 'key'")
(5, 4, "TP001 missing return type for function 'parse'")
(5, 14, "TP001 missing type for parameter 'cls'")
```

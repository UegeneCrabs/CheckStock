---
allureid: 3a144533-20f2-4341-935c-9dd6d9bbfe3b
task: codex/type-policy-check
type: automated
---

# Пропуски в сигнатуре функции

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_missing_parameters](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Текст `sample.py` начинается с первой строки блока. Передать его как `source` в UTF-8 без начального перевода строки.

```python
def f(a, /, b=1, *args, ok: int, flag=False, **kwargs): pass
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

По одной TP001 для результата `f` и параметров `a`, `b`, `args`, `flag` и `kwargs`. Значения по умолчанию исключения не дают.

```text
(1, 0, "TP001 missing return type for function 'f'")
(1, 6, "TP001 missing type for parameter 'a'")
(1, 12, "TP001 missing type for parameter 'b'")
(1, 18, "TP001 missing type for parameter 'args'")
(1, 33, "TP001 missing type for parameter 'flag'")
(1, 47, "TP001 missing type for parameter 'kwargs'")
```

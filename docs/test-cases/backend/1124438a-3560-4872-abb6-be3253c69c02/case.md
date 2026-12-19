---
allureid: 1124438a-3560-4872-abb6-be3253c69c02
task: codex/type-policy-check
type: automated
---

# Вложенная асинхронная функция

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_nested_async](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Текст `sample.py` начинается с первой строки блока. Передать его как `source` в UTF-8 без начального перевода строки.

```python
class C:
    def outer(receiver, /, n: int) -> None:
        async def inner(self): pass
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Две TP001 во вложенной `async def`: для её результата и параметра `self`. Первый позиционный параметр метода `outer` освобождён независимо от имени.

```text
(3, 8, "TP001 missing return type for function 'inner'")
(3, 24, "TP001 missing type for parameter 'self'")
```

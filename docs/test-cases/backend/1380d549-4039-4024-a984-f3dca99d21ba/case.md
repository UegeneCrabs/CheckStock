---
allureid: 1380d549-4039-4024-a984-f3dca99d21ba
task: codex/type-policy-check
type: automated
---

# Явный тип None для функций без результата

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_explicit_none_return` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock. Подготовить файл во временном каталоге и использовать абсолютный путь к `.githooks/check_type_policy.py`.

## Входные данные

Три объявления в `app/sample.py`:

~~~python
def falls_through() -> None:
    pass

def bare_return() -> None:
    return

async def returns_none() -> None:
    return None
~~~

## Шаги

1. Из каталога фикстуры выполнить `python "<абсолютный путь к .githooks/check_type_policy.py>" app/sample.py`.
2. Убрать `-> None` из всех трёх объявлений, сохранив тела и номера строк. Повторить запуск.
3. Записать код, stdout и stderr обоих запусков.

## Ожидаемый результат

Первый запуск завершается кодом 0. В stdout только сводка о нуле нарушений в одном файле. Второй запуск завершается кодом 1 и выводит три диагностики в stdout.

~~~text
app/sample.py:1:1: TP001 missing return type for function 'falls_through'
app/sample.py:4:1: TP001 missing return type for function 'bare_return'
app/sample.py:7:1: TP001 missing return type for function 'returns_none'
~~~

Stderr пуст в обоих запусках.

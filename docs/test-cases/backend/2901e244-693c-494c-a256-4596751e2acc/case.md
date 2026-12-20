---
allureid: 2901e244-693c-494c-a256-4596751e2acc
task: codex/type-policy-check
type: automated
---

# Изменение только вложенной асинхронной функции

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_nested_function_only` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

`app/sample.py` в HEAD:

~~~python
def outer(value: int):
    async def inner():
        return 1
    return value
~~~

В индексе заменить только `return 1` на `return 2` в `inner`.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 1. Единственная диагностика в stdout — `app/sample.py:2:5: TP001 missing return type for function 'inner'`. У `outer` диагностик нет. Stderr пуст.

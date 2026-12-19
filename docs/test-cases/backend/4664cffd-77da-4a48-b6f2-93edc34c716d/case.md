---
allureid: 4664cffd-77da-4a48-b6f2-93edc34c716d
task: codex/type-policy-check
type: automated
---

# Полное удаление функции

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_skip_deleted_definition` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

`app/sample.py` в HEAD:

~~~python
def removed():
    pass

def kept():
    return 1
~~~

В индексе оставить точный текст объявления и тела `kept`, удалив `removed` и пустую строку между функциями.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 0. В stdout нет диагностик для `removed` и `kept`. Stderr пуст.

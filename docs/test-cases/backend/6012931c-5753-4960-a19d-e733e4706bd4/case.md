---
allureid: 6012931c-5753-4960-a19d-e733e4706bd4
task: codex/type-policy-check
type: automated
---

# Первый коммит без HEAD

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_before_first_commit` для этапа реализации.

## Предусловия

Git, Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге вне CheckStock.

## Входные данные

Инициализировать репозиторий без коммитов и убедиться, что `HEAD` ещё не разрешается в коммит. Добавить в индекс `app/first.py`:

~~~python
def missing():
    pass

def valid() -> None:
    return None
~~~

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions` из репозитория, где ещё нет HEAD.

## Ожидаемый результат

Код 1. Единственная диагностика в stdout — `app/first.py:1:1: TP001 missing return type for function 'missing'`. Stderr пуст.

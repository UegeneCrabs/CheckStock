---
allureid: 1e69df5d-cfc5-422e-b8df-fd9e17f45b72
task: codex/type-policy-check
type: automated
---

# Изменение только сигнатуры

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_signature` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

В HEAD записать `app/sample.py`:

~~~python
def load(key: str) -> str:
    return key
~~~

Добавить в индекс файл с `def load(key: str):` на первой строке. Строку тела оставить прежней.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 1. Единственная диагностика в stdout — `app/sample.py:1:1: TP001 missing return type for function 'load'`. Stderr пуст.

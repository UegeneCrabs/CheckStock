---
allureid: 418f7ec1-afce-440b-9367-3ed8b6981e5d
task: codex/type-policy-check
type: automated
---

# Удаление строки собственного тела

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_own_deleted_line` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

`app/sample.py` в HEAD:

~~~python
def trimmed():
    value = 1
    print(value)

def neighbor():
    pass
~~~

В индекс добавить файл без строки `    print(value)`. Остальные строки сохранить.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`. Проверить, что staged diff содержит удалённую строку без добавленных строк.

## Ожидаемый результат

Код 1. Единственная диагностика в stdout — `app/sample.py:1:1: TP001 missing return type for function 'trimmed'`. Сдвинутый `neighbor` диагностик не даёт. Stderr пуст.

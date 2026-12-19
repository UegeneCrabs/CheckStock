---
allureid: 6a8fb2fc-ac99-423c-ab03-7ddf9c5887fd
task: codex/type-policy-check
type: automated
---

# Пустая выборка при совпадении индекса с HEAD

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_empty_selection` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

В HEAD и индексе `app/sample.py` содержит `def valid() -> int: return 1`. На диске переписать его как `def valid(): return 2` и создать `app/local.py` со строкой `def local(): pass`. Ничего не добавлять в индекс. Убедиться, что staged diff пуст.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 0, диагностик в stdout нет, stderr пуст.

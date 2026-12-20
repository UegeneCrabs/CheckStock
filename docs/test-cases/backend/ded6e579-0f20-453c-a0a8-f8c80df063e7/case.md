---
allureid: ded6e579-0f20-453c-a0a8-f8c80df063e7
task: codex/type-policy-check
type: automated
---

# Переименование Python-файла с тем же содержимым

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_skip_unchanged_rename` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

В HEAD сохранить `app/old.py` со строкой `def legacy(): pass`. Выполнить `git mv app/old.py app/new.py`. Убедиться, что staged diff распознаёт переименование с совпадением 100%.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 0. В stdout нет диагностик по прежнему или новому пути. Stderr пуст.

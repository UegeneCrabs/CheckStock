---
allureid: 9417b269-c5db-41eb-92ed-e87a1cc8400a
task: codex/type-policy-check
type: automated
---

# Правка уровня модуля и сдвиг объявления

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_skip_module_only_edit` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

В HEAD `app/sample.py` содержит только `def legacy(): pass`. В индекс добавить тот же файл со строкой `row: dict` и пустой строкой перед объявлением.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 0. Аннотация `row: dict` находится вне области TP002. `legacy` не попадает в выборку из-за сдвига объявления. Диагностик в stdout нет. Stderr пуст.

---
allureid: 2f03234e-e303-4605-909d-3cf26c0f57f5
task: codex/feature-toggles
type: automated
---

# BI3 · Назначение неактивному (AC3)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_feature_toggles_repository.py)

## Предусловия

Backend repository integration. Используются настоящие транзакции и отдельные подключения к изолированным SQLite и PostgreSQL. Сценарий выполнить для обеих СУБД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Сохранить `alpha=[4]`, у пользователя 4 `is_active=false`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Выполнить операцию над учётной записью или назначениями и сверить оба состояния.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Назначение сохранено, учётная запись остаётся неактивной.

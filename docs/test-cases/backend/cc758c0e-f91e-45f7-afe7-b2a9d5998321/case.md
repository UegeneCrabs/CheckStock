---
allureid: cc758c0e-f91e-45f7-afe7-b2a9d5998321
task: codex/feature-toggles
type: automated
---

# BI3 · Каскад удаления (AC3)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_feature_toggles_repository.py)

## Предусловия

Backend repository integration. Используются настоящие транзакции и отдельные подключения к изолированным SQLite и PostgreSQL. Сценарий выполнить для обеих СУБД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Identity удаляет A с назначениями `alpha` и `beta`, `alpha` также назначен B.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Выполнить операцию над учётной записью или назначениями и сверить оба состояния.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Строки A удалены в обоих флагах, назначение B осталось.

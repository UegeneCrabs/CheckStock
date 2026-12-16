---
allureid: 4bc86995-fa7c-4750-8847-1c059c666219
task: codex/feature-toggles
type: automated
---

# BI1 · Заменить целиком (AC2, AC3)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_feature_toggles_repository.py)

## Предусловия

Backend repository integration. Используются настоящие транзакции и отдельные подключения к изолированным SQLite и PostgreSQL. Сценарий выполнить для обеих СУБД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Заменить `alpha=[2]` на `alpha=[3]`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Выполнить операцию с репозиторием и прочитать назначения из БД.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Список ровно `[3]`.

---
allureid: a89d1c00-b2bb-41da-938c-fce09320f836
task: codex/feature-toggles
type: automated
---

# BI1 · Снять одно назначение (AC2)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_feature_toggles_repository.py)

## Предусловия

Backend repository integration. Используются настоящие транзакции и отдельные подключения к изолированным SQLite и PostgreSQL. Сценарий выполнить для обеих СУБД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Заменить `alpha=[2,3]` на `alpha=[3]`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Выполнить операцию с репозиторием и прочитать назначения из БД.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Список содержит только B, флаг A выключен.

---
allureid: d35029fa-4ac8-40f0-bec8-1a76d08d9dd3
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S02. Строковый запрос через адаптер совместимости

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП10.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий с подготовленным `HEAD`. Валидатор анализирует исходники без выполнения запроса.

## Входные данные

В новом `app/repositories/probe.py` добавить функцию с `with open_db() as conn` после `from app.db import get_connection as open_db` и функцию с параметром `db: LegacyConnection` после импорта `DatabaseConnection as LegacyConnection` из `app.infrastructure.database`. Выполнить `execute` со строкой `"SELECT 1"` в первой и со строковой переменной `statement` во второй.

## Шаги

1. Поместить файл в индекс и запустить SQLAlchemy-валидатор в режиме индекса.
2. Сверить диагностику с позициями обоих вызовов.

## Ожидаемый результат

Код 1. Обе позиции указаны с причиной, связанной со строковым SQL через адаптер совместимости.

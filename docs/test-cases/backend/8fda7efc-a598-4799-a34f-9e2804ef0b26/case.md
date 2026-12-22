---
allureid: 8fda7efc-a598-4799-a34f-9e2804ef0b26
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S01. Прямой вызов драйвера через псевдонимы

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП10.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий с подготовленным `HEAD`. Образцы передаются валидатору как Python-исходники. Соединения с БД для этой проверки не открываются.

## Входные данные

В `app/repositories/probe.py` импортировать `sqlite3 as lite` и `Connection as PgConnection` из `asyncpg`. В новых `def` и `async def` выполнить `conn.execute("SELECT 1")` с параметром `conn: lite.Connection` и `await conn.fetch("SELECT 1")` с параметром `conn: PgConnection`. Добавить в синхронную функцию прямой вызов `lite.connect(":memory:")`. Все возвращаемые типы указать.

## Шаги

1. Добавить файл в индекс временного репозитория.
2. Запустить SQLAlchemy-валидатор в режиме индекса и записать код выхода и позиции диагностик.

## Ожидаемый результат

Код 1. В выводе для `app/repositories/probe.py` указаны строка, столбец и причина для вызовов драйвера. Типы получателей и `connect` распознаются через псевдонимы.

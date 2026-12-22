---
allureid: c1a9b13f-1aee-41c5-810d-33d35b202d08
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S03. Обход Core и ORM через `exec_driver_sql()`

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП10.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий с подготовленным `HEAD`.

## Входные данные

Добавить в `app/repositories/probe.py` функцию `read(conn: SAConnection) -> None` с `conn.exec_driver_sql("SELECT 1")`. Импортировать `Connection as SAConnection` из SQLAlchemy.

## Шаги

1. Поместить файл в индекс и запустить SQLAlchemy-валидатор.
2. Сверить позицию диагностики с вызовом и проверить код выхода.

## Ожидаемый результат

Код 1. Диагностика указывает файл, позицию вызова и прямое выполнение SQL на драйвере.

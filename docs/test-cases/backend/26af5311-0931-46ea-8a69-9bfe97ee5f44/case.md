---
allureid: 26af5311-0931-46ea-8a69-9bfe97ee5f44
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S08. Новые объявления относительно `HEAD`

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП11.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий. В `HEAD` есть `app/repositories/probe.py` с `legacy_read()` и прямым вызовом драйвера, а также `run.py` с существующим классом.

## Входные данные

В `app/repositories/probe.py` оставить старый вызов, изменить соседнюю строку тела `legacy_read()` и добавить новый `def` с таким же нарушением. В `scripts/probe.py` добавить новый `async def` с вызовом async-драйвера. В существующий класс `run.py` добавить новый метод с `exec_driver_sql()`. В `tests/probe.py` добавить контрольное новое нарушение.

## Шаги

1. Добавить изменённые файлы в индекс. Запустить SQLAlchemy-валидатор относительно `HEAD`.
2. Сопоставить строки диагностики с новыми объявлениями, старой функцией и контрольным путём.

## Ожидаемый результат

Код 1. По одной ожидаемой диагностике в новых `def`, `async def` и методе из `app/`, `scripts/` и `run.py` соответственно. У существующей `legacy_read()` и `tests/probe.py` диагностик SQLAlchemy нет.

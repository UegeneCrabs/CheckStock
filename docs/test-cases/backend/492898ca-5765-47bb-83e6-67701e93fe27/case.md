---
allureid: 492898ca-5765-47bb-83e6-67701e93fe27
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S07. Обычный `execute()` приложения

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП10.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий с подготовленным `HEAD`.

## Входные данные

В новом `app/application/probe.py` определить локальный класс `Job` с методом `execute(self, value: str) -> str`, который возвращает входную строку. В другой новой функции вызвать `job.execute("SELECT 1")` с параметром `job: Job`.

## Шаги

1. Поместить файл в индекс и запустить SQLAlchemy-валидатор.
2. Проверить диагностику и код выхода.

## Ожидаемый результат

Код 0. Диагностика для обычного метода `Job.execute` отсутствует.

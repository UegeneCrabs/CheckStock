---
allureid: 28d67e90-0c55-40cb-bdd7-9bc57d218cb8
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S06. `text()` вне перечня инфраструктурных операций

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП10.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий с подготовленным `HEAD`. Для образца взять тот же SQL и bind-параметры, что в сценарии P-S05.

## Входные данные

В `app/repositories/probe.py` добавить новую функцию с `Connection` и тем же параметризованным `text()` за пределами явно перечисленной инфраструктурной операции.

## Шаги

1. Поместить файл в индекс и запустить SQLAlchemy-валидатор.
2. Сверить позицию диагностики с вызовом `execute`.

## Ожидаемый результат

Код 1. Диагностика указывает файл, позицию и использование `text()` вне явно разрешённой операции.

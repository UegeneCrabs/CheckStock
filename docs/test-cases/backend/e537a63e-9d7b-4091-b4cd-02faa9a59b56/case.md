---
allureid: e537a63e-9d7b-4091-b4cd-02faa9a59b56
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-S10. Корректный Core с отсутствующей аннотацией

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП12.

[Автотест](../../../../.githooks/test_check_sqlalchemy_policy.py).

## Предусловия

Временный Git-репозиторий со штатным pre-commit. Остальные проверки используют исправную фикстуру. Все зависимости и имя получателя SQLAlchemy разрешаются.

## Входные данные

В новый метод добавить допустимый Core-запрос с `conn: Connection` и `day: date`, конкретный тип результата, а для фильтра записать `article=None` без аннотации. Добавить файл целиком в индекс и оставить рабочую копию в том же состоянии.

## Шаги

1. Запустить SQLAlchemy-валидатор отдельно и зафиксировать проход.
2. Выполнить `git hook run pre-commit` и проверить диагностическое сообщение и ненулевой код выхода.

## Ожидаемый результат

SQLAlchemy-валидатор возвращает 0. Хук завершается с ошибкой. Диагностика TP001 указывает на отсутствующую аннотацию `article`.

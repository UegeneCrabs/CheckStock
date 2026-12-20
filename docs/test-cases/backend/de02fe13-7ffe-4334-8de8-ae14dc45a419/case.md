---
allureid: de02fe13-7ffe-4334-8de8-ae14dc45a419
task: codex/http-type-policy
type: automated
---

# Вложенное объединение в контейнере

[Критерий 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp005--объединение-возвратов-через-оператор-type) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp005--объединение-возвратов)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
@router.get("/items")
def load() -> list[Product | None]:
    return [Product(article="A"), None]
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

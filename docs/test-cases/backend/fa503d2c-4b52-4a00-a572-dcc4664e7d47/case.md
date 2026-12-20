---
allureid: fa503d2c-4b52-4a00-a572-dcc4664e7d47
task: codex/http-type-policy
type: automated
---

# Получение пользователя и заголовка через Request

[Критерий 2 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
@router.get("/me")
def profile(request: Request) -> Product:
    user = request.state.user
    trace_id = request.headers.get("x-trace-id")
    return Product(article=trace_id or user.name)
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

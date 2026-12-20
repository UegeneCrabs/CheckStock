---
allureid: cdd777ea-a01f-4cac-86f7-e792cd05150c
task: codex/http-type-policy
type: automated
---

# Чтение query_params во вложенной функции

[Критерии 2, 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
@router.get("/item")
def load(request: Request) -> Product:
    def read_article(request: Request) -> str:
        return request.query_params.get("article", "")
    return Product(article=read_article(request))
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет ни у маршрута, ни у вложенной функции. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

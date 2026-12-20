---
allureid: 94b2d994-cf86-4a93-8e16-bcb96a0a21eb
task: codex/http-type-policy
type: automated
---

# HTTP-декоратор FastAPI.api_route

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import FastAPI as WebApp, Response

api = WebApp()

@api.api_route("/item", methods=["GET", "POST"])
async def load() -> Response:
    return JSONResponse({})
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP003 у `load`. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

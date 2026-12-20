---
allureid: f7e1eec8-c401-40c6-8b55-c409a4bb653e
task: codex/http-type-policy
type: automated
---

# Middleware FastAPI с прежней проверкой сигнатур

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Any
from fastapi import FastAPI, Response

api = FastAPI()

@api.middleware("http")
async def middleware(request: Request, call_next: Any) -> Response | JSONResponse:
    request.query_params.get("article")
    return await call_next(request)
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP002 для `Any` у `call_next`. HTTP-диагностик нет. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

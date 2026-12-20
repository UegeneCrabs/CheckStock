---
allureid: 8e856b45-fcd4-45ed-90ef-3a142e0f6ef9
task: codex/http-type-policy
type: automated
---

# HTTP-декоратор импортированного APIRouter

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

В `app/routes_registry.py` записать:

~~~python
from fastapi import APIRouter as Router

stock_router = Router(prefix="/stock")
~~~

Фрагмент для `app/routes.py`.

~~~python
from app.routes_registry import stock_router as http_router

@http_router.post("/item", response_model=None)
def create() -> Product | JSONResponse:
    return Product(article="A")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP005 у `create`. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

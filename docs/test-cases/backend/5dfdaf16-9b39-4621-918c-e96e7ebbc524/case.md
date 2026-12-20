---
allureid: 5dfdaf16-9b39-4621-918c-e96e7ebbc524
task: codex/http-type-policy
type: automated
---

# Зависимость, подключённая через Depends

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Annotated
from fastapi import Depends, Response

def dependency(request: Request, marker) -> Product | Response:
    request.query_params.get("article")
    return Response(content="ok")

@router.get("/item")
def load(product: Annotated[Product, Depends(dependency)]) -> Product:
    return product
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP001 у `marker` в зависимости. HTTP-диагностик нет. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

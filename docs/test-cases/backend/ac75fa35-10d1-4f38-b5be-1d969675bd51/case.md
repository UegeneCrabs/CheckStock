---
allureid: ac75fa35-10d1-4f38-b5be-1d969675bd51
task: codex/http-type-policy
type: automated
---

# Метаданные с одноимённой функцией Query

[Критерий 2 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

В `app/metadata.py` записать `def Query() -> str: return "marker"`. Этот импорт перекрывает `fastapi.Query` в общей заготовке.

Фрагмент для `app/routes.py`.

~~~python
from typing import Annotated
from app.metadata import Query

@router.get("/item")
def load(request: Request, filters: Annotated[ProductQuery, Query()]) -> Product:
    return Product(article=request.query_params.get("article") or filters.article)
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP004 у `load`. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

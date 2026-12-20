---
allureid: ca42e2d6-a86d-4dd8-b8ca-3fbbb55a01a7
task: codex/http-type-policy
type: automated
---

# Импорт Request, Annotated и Query под псевдонимами

[Критерий 2 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import Query as UrlQuery, Request as WebRequest
from typing import Annotated as WithMetadata

@router.get("/item")
def load(
    request: WebRequest,
    filters: WithMetadata[ProductQuery, UrlQuery(description="Фильтры")],
    article: str = UrlQuery(...),
) -> Product:
    return Product(article=article or filters.article)
~~~

## Шаги

1. Проверить файл из примера и записать код, stdout и stderr.
2. Удалить параметр `filters` и заменить выражение `article or filters.article` на `article`. Параметры `request` и `article` сохранить. Повторить проверку.

## Ожидаемый результат

С моделью код 0. При удалении модели с сохранением отдельного `UrlQuery(...)` появляется TP004.

Вторая проверка возвращает код 1 с единственной TP004. Stderr пуст в обоих запусках. Так отдельно подтверждается распознавание алиасов в условии запуска правила.

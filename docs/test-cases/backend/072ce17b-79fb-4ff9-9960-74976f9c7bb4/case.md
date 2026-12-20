---
allureid: 072ce17b-79fb-4ff9-9960-74976f9c7bb4
task: codex/http-type-policy
type: automated
---

# Именованная модель query в Annotated

[Критерий 2 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Annotated

@router.get("/item")
def load(request: Request, filters: Annotated[ProductQuery, Query()]) -> Product:
    article = request.query_params.get("article") or filters.article
    return Product(article=article)
~~~

## Шаги

1. В исходной версии убрать параметр `filters` и заменить `filters.article` на `""`. Запустить CLI для `app/routes.py` и записать код, stdout и stderr.
2. Сохранить файл как в примере. Повторить запуск с тем же путём.

## Ожидаемый результат

До добавления модели одна TP004, после добавления код 0 и диагностик нет.

Для исходной версии код 1. В обоих запусках сводка соответствует одному проверенному файлу, stderr пуст.

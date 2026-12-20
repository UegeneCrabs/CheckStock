---
allureid: e3a0c644-6f13-46a7-978b-0fb5e1bd4370
task: codex/http-type-policy
type: automated
---

# Скалярный Annotated с Query

[Критерий 2 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp004--модель-query-параметров) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp004--модель-query-параметров)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Annotated

@router.get("/item")
def load(request: Request, article: Annotated[int, Query()]) -> Product:
    return Product(article=str(article))
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP004 у `load`. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

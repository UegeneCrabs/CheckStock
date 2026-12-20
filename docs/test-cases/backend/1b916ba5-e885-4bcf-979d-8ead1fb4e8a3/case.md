---
allureid: 1b916ba5-e885-4bcf-979d-8ead1fb4e8a3
task: codex/http-type-policy
type: automated
---

# Базовый Response в прямом объединении

[Критерии 1, 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp003--конкретный-тип-результата) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp003--тип-результата)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import Response

@router.get("/item", response_model=None)
def load() -> Product | Response:
    return Product(article="A")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

TP003 и TP005 у аннотации возврата. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

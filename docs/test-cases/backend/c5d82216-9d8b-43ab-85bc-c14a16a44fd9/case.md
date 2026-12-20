---
allureid: c5d82216-9d8b-43ab-85bc-c14a16a44fd9
task: codex/http-type-policy
type: automated
---

# Базовый Response в межмодульном псевдониме

[Критерии 1, 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp003--конкретный-тип-результата) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp003--тип-результата)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

В `app/outputs.py` записать:

~~~python
import starlette.responses as transport

from pydantic import BaseModel

class Product(BaseModel):
    article: str

type Result = Product | transport.Response
~~~

Фрагмент для `app/routes.py`.

~~~python
from app.outputs import Product, Result as RouteResult

@router.get("/item", response_model=None)
def load() -> RouteResult:
    return Product(article="A")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP003 в `app/routes.py` у `RouteResult`. TP005 отсутствует. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

В статической фикстуре источник условия — импортированный тип. Содержимое модуля `app/outputs.py` используется для разрешения имени, даже когда CLI явно проверяет только файл маршрута.

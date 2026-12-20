---
allureid: ae40c8d3-9c99-4392-a5d7-88cd8c21fcb9
task: codex/http-type-policy
type: automated
---

# Именованный результат с DTO, HTML и редиректом

[Критерии 1, 2, 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp005--объединение-возвратов-через-оператор-type) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp005--объединение-возвратов)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Annotated

class YandexQuery(BaseModel):
    data: str = ""
    article: str = ""
    store: str = ""

class YandexProductsResponse(BaseModel):
    products: list[Product]

class YandexProductResponse(BaseModel):
    product: Product

class YandexEconomicsError(BaseModel):
    error: str

type YandexEconomicsResult = (
    YandexProductsResponse | YandexProductResponse | YandexEconomicsError
    | HTMLResponse | RedirectResponse
)

@router.get("/sales/unit-economics-1c/yandex-market", response_model=None)
async def yandex(
    request: Request,
    query: Annotated[YandexQuery, Query()],
) -> YandexEconomicsResult:
    if request.url.path.endswith("/"):
        return RedirectResponse("/sales/unit-economics-1c/yandex-market")
    if query.data != "1":
        return HTMLResponse("<main>Юнит-экономика</main>")
    if query.article and not query.store:
        return YandexEconomicsError(error="Укажите магазин")
    if query.article:
        return YandexProductResponse(product=Product(article=query.article))
    return YandexProductsResponse(products=[])
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

Проверяется статический контракт синтетического маршрута. Текущие HTTP-ответы маршрута Яндекса в приложении остаются за пределами этого сценария.

---
allureid: b171bea3-0908-44e3-b917-5cdbb853b77f
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B01 · Шесть типизированных GET в OpenAPI

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Полное HTTP-приложение с middleware и штатной сессией основного хоста.

## Вход и шаги

1. Выполнить `GET /openapi.json`. Для каждого `marketplace` из `yandex-market`, `ozon`, `wb` найти `/api/v2/marketplaces/{marketplace}/products` и `/api/v2/marketplaces/{marketplace}/turnover`.
2. Для каждой операции проверить тег группы v2, метод, схему query и разрешить ссылки `$ref` на модели ответов, включая вложенные записи.
3. Сверить общие поля и их типы между тремя площадками. Для Яндекса проверить публикацию значения `scope=unit_economics` у `turnover`.

## Ожидаемый результат

- Опубликованы все шесть GET. `store` необязателен. У ТО описаны `period_days`, `date_from` и `date_to`. Запрос каталога обходится без параметров периода.
- В `200` описаны `ok`, `marketplace` и соответствующая коллекция. Запись каталога содержит `store_slug`, `article`, строковый `product_key`, `name`, `image_url`, `barcode`, `mp_sku`, `mp_product_id`. Схема допускает `null` для неизвестных необязательных полей.
- У ТО описаны пять полей периода из плана, запись имеет `store_slug`, строковый `product_key`, числовое или `null` значение `turnover` и типизированный `turnover_coverage` с числом известных и ожидаемых дней и признаком полноты. В схемах площадок представлены применимые даты и признаки покрытия.

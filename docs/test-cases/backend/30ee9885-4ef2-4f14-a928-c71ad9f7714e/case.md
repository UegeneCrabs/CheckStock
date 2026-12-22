---
allureid: 30ee9885-4ef2-4f14-a928-c71ad9f7714e
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D07 · Расчёт сценария с тарифом сохраняет приоритет ручных значений и нуля

[КП19 и КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Активный `alpha/SKU`, доступ на чтение, ручная комиссия `7`, сохранённые категория и габариты. Ответ Маркета подготовлен локально. Зафиксировать ранее сохранённый тариф и параметры товара.

## Входные данные

Для кампании `17` тестовый ответ повторяет параметры запроса в `offers[0].offer` (`categoryId`, `price`, `quantity`, `length`, `width`, `height`, `weight`). При цене `1100` тариф содержит `FEE` на `110` и `DELIVERY_TO_CUSTOMER` на `25`. Сценарий FBY в режиме `calculator` задаёт `seller_price: 1100`, `delivery_customer: 0`, `refresh_tariffs: true`.

## Шаги

1. Вызвать штатное [чтение предложения тарифа](../../../../app/yandex/economics_api.py) без сохранения. Сверить атрибуты предложения, услуги, кампанию и компоненты.
2. Выполнить `POST /api/unit-economics-1c/yandex-market/calculate/alpha/SKU` с указанным сценарием. Сравнить ответ с исходным снимком на том же ответе API. Перечитать сохранённый тариф и настройки.

## Ожидаемый результат

Предложение содержит именованные данные услуг и расчётных компонент, кампания `17`. POST возвращает `200`. В `economics.calculator_values` комиссия `7` с происхождением «Изменено на сайте», доставка `0` с происхождением «Сценарий». Состав `tariff.services`, значения `calculator_result` и прочие вложенные поля совпадают с эталоном. Сохранённые тариф и настройки совпадают с данными до сценария.

Автотест — [`test_tariff_scenario`](../../../../tests/web/routers/test_yandex_economics_dto.py).

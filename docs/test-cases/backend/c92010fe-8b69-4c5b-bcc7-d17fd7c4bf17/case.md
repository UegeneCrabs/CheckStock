---
allureid: c92010fe-8b69-4c5b-bcc7-d17fd7c4bf17
task: codex/yandex-unit-economics-toggle
type: automated
---

# B20 · API цен ЯМ продолжает формировать предварительный расчёт (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). A имеет право менять цену SKU. Источник данных для расчёта цены подменён контролируемой фикстурой с известной прежней ценой. Проверка выполняется в изолированном приложении.

## Данные

A назначен. `POST M/prices/preview` для `S`, `SKU`, цены `1100`.

## Шаги

1. Отправить `POST M/prices/preview` на FastAPI от A с JSON `{"store_slug":"S","article":"SKU","seller_price":1100}`, подставив реальные значения S и SKU.
2. Проверить первый ответ и идентификаторы в `plan`.

## Ожидаемый результат

Ответ `200` с `application/json`, `ok: true`, непустым `preview_id` и `plan` с `store_slug` S, `article` SKU и `price.value`, равным `1100`. Заголовок `Location` отсутствует.

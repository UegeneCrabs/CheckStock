---
allureid: 12eed2a7-ed5b-4e63-884b-581ba09da6b7
task: codex/yandex-unit-economics-toggle
type: automated
---

# B17 · API калькулятора ЯМ возвращает результат сценария (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Подготовить товар SKU с параметрами FBY, пригодными для локального расчёта. A имеет доступ к товару; запросы к Маркету для этого сценария не нужны.

## Данные

A назначен. `POST M/calculate/S/SKU` со сценарием цены `1100`.

## Шаги

1. От имени A послать `POST M/calculate/S/SKU` с JSON `{"scheme":"FBY","mode":"calculator","values":{"seller_price":1100},"refresh_tariffs":false}`.
2. Проверить статус и результат сценария.

## Ожидаемый результат

Ответ `200` с `application/json`, `ok: true` и `economics.calculator_values.seller_price`, равной `1100`. Заголовок `Location` отсутствует.

---
allureid: 06a59e8c-3799-4dd9-9321-c94d9268779e
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-B15. Выкуп по умолчанию при отсутствующем наблюдении сохраняет состояние окна

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#удаление-calculationsources) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#удаление-calculationsources).

Автотест `test_calculation_buyout_without_observation` находится в [сценариях расчётов API v2](../../../../tests/web/api/yandex_unit_economics_data_cases.py).

## Предусловия

Авторизованный `alpha`, активный `SKU`, время `2026-10-04 12:00` МСК. Настройки выкупа кабинета — 14 дней и `40%` по умолчанию. Снимка выкупа пока нет. Для товара задать положительную цену, пять подтверждённых чистых заказов сегодня и подтверждённую рекламу. Сумма заказов, относящаяся к расчёту буста показов в выбранном периоде, равна `200 ₽`. Сохранённого дневного снимка с подменой входов и ручных корректировок нет.

## Входные данные

Пакетный `/api/v2/sales/unit-economics-1c/yandex-market/calculations?store=alpha&period_days=7` и тот же GET с `article=SKU`. Между повторами записать успешный снимок выкупа за `2026-09-20`…`2026-10-03`, в котором нет наблюдения для `SKU`.

## Шаги

1. Получить пакет и карточку до сохранения снимка. Сравнить рекламный и текущий выкуп, его границы и диагностику.
2. Сохранить снимок без `SKU`. Повторить пакет и карточку с тем же периодом и сравнить те же поля.

## Ожидаемый результат

- До сохранения снимка `advertising.raw_buyout_percent`, `buyout_period_from` и `buyout_period_to` в рекламном блоке равны `null`. В `data_errors` есть «Не загружен процент выкупа ЯМ за выбранный период».
- После сохранения снимка исходный выкуп в рекламе равен `0`, даты окна равны `2026-09-20` и `2026-10-03`. Сообщение об отсутствии выкупа за период исчезает.
- В обоих состояниях пакет и карточка выдают `advertising.buyout_percent: 40`, `buyout_default_applied: true`, `impressions_order_basis: 80` и `current_economics.buyout_percent: 40`, `expected_buyouts: 2`. В карточке `ym_economics.values.buyout_percent` и `calculator_values.buyout_percent` равны `40`.

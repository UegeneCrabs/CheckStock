---
allureid: c54bc2d6-1d74-4ee2-b277-90bf21ab546a
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-B14. Расчёт различает нулевые значения 1С, NULL и отсутствие записи

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#удаление-calculationsources) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#удаление-calculationsources).

Автотест `test_calculation_distinguishes_zero_and_missing_source_values` находится в [сценариях расчётов API v2](../../../../tests/web/api/yandex_unit_economics_data_cases.py).

## Предусловия

Авторизованный `alpha` с тремя активными товарами. Зафиксировать московскую дату. Для каждого товара задать положительную цену продавца, одинаковые настройки и тарифы, два чистых заказа сегодня, подтверждённый расход рекламы и действующий выкуп `50%`. Сохранённых корректировок и дневных снимков, заменяющих текущие входы, нет.

## Входные данные

| Артикул | Запись 1С | `purchase_price` | `fulfillment_cost` |
| --- | --- | ---: | ---: |
| `ZERO` | Есть | `0` | `0` |
| `NULL` | Есть | SQL `NULL` | SQL `NULL` |
| `NO-1C` | Отсутствует | — | — |

## Шаги

1. Выполнить пакетный `/api/v2/sales/unit-economics-1c/yandex-market/calculations?store=alpha` и по одному адресному запросу на артикул с теми же параметрами периода.
2. Сравнить `current_economics` и `data_errors` по артикулу. В карточках проверить `ym_economics.values` и `ym_economics.calculator_values`.

## Ожидаемый результат

- Для всех трёх записей `current_economics.expected_buyouts` равно `1`. У `ZERO` оба поля 1С в параметрах карточки и `current_economics.purchase_value` и `day_purchase_value` равны `0`. В `current_economics.missing` нет `purchase_price` и `fulfillment_cost`. `roi` равен `null`, в причинах ROI указана нулевая закупочная стоимость.
- У `NULL` и `NO-1C` перечисленные значения 1С и закупочной базы равны `null`. `current_economics.missing` содержит `purchase_price` и `fulfillment_cost`, ROI равен `null`. Диагностика «Не загружены данные 1С для товара ЯМ» появляется у `NO-1C`; у `NULL` диагностика описывает неизвестные параметры сохранённой записи.
- Общие поля и причины по одному артикулу совпадают в пакете и карточке.

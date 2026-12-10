# Калькуляторы, категории, Related и акции

Полный префикс — `/api/unit-economics-1c/ozon`. Черновой расчёт возвращает значения DTO и сохраняет текущее состояние кабинета. Операция изменения цены имеет отдельный контракт. [Операции цены](09-price-change-workflow.md)

| POST | Вход | Результат и исходные данные |
|---|---|---|
| `/calculator/calculate` | `OzonCalculatorRequest`: обязательный `values` и необязательные `edits[]` с `field`, `value` | `OzonCalculatorValues`. Базовые данные из `product.calculator`: закупка, расходы, цены, выкуп, реклама и настройки. Пользователь передаёт изменения, ответ содержит `result`, расчёт и недостающие данные |
| `/calculator/roi` | `values`, `prices`, `roi`, опционально `edits` | `OzonCalculatorRoiResult.values` и `prices`. Для подбора нужны положительная закупка, скидки СПП и кошелька и достаточный состав расходов |
| `/calculator/target` | Те же вложения, `target=roi\|margin\|margin_percent`, `value` | `OzonCalculatorPriceResult`. Комбинация входов может не давать достижимой цели |
| `/logistics/calculate` | `LogisticsScenario`: ввод компонентов прямой/обратной логистики, обработки, «последней мили», дополнительных расходов, надбавки, выкупа, объёма | `LogisticsCalculation` с нормализованным сценарием и итогом. Используйте варианты `/logistics/tariffs` и доступный `product.new_product_costs` |
| `/commission/calculate` | `OzonCommissionRequest`, цена и одна сторона расчёта — процент или сумма с `source` по модели | `OzonCommissionCalculation` по цене. Исходную ставку берите из карточки/тарифа |
| `/prices/calculate` | `OzonPriceCalculationRequest`: `values`, `initialize`, необязательные `tariff_id`, `product_tariff_id`, `edits` | `OzonPriceCalculation` с базовой, seller, СПП и wallet-ценами, скидками, режимом и суммой комиссии. Это вычисление без записи операции |
| `/promotions/calculate` | `product`, `currency`, `values`, `prices`, опциональная цена | `OzonPromotionCalculation`, вычисленные margin/ROI, участие и буст. Правила общих настроек буста применяются на Backend |
| `/promotions/table` | `items[]` с `action_id`, `product` и необязательной ручной ценой `price`, общие `currency`, `values`, `prices` | `result` содержит расчёт по цене строки или по `limit` при пустом поле. Столбец ROI берёт `roi_at_limit` — ROI при максимальной цене входа. Условия и бустинг передаются в `eligible` и `boost_percent` |

Валидные диапазоны и точность каждого входа находятся в [справочнике DTO](11-dto-field-dictionary.md). Сценарные деньги конечны, для обыкновенных расходов неотрицательны, у ряда расходов допустима отрицательная корректировка. Проценты ограничиваются по семантике поля, например выкуп 0–100, некоторые целевые показатели имеют больший диапазон или допускают знак. У корректного `{"values":{}}` для `/calculator/calculate` возможен `200` с неизвестными составляющими. Отсутствие обязательного `values` даёт `422`. Неудачный подбор даёт `422 invalid_calculator_scenario`; UI может показать, какие входы пользователь должен уточнить. [Валидные и неполные запросы](examples/README.md)

Применяйте возвращённые `prices` и `values.result` как одну версию сценария. Ручки калькулятора не подтверждают изменение цены и не получают скрытое согласие на отправку в Seller API.

## Справочники

| GET | Идентификаторы | Наблюдаемые данные и ошибки |
|---|---|---|
| `/category` | `store`, `article` | `OzonCategorySelection`: `category_id/name`, `type_id/name`, `tariff_id`, `received_at`. Источник Seller API и справочное дерево. Ошибка доступа/недоступность — `502` с кодом. Неразрешённая категория также может дать `502 ozon_category_unavailable` |
| `/related` | `store`, `article` | `OzonRelatedProducts.items` и `complete`. Локальный каталог и данные модели товара, полученные у Seller API. Пустой полный список означает отсутствие связей для этого товара в данном результате |
| `/promotions` | `store`, `article` | `OzonPromotions.product_id`, `items`, `complete`, `checked_at`. Полный пустой массив — проверенное отсутствие подходящих действий. `complete=false`, `items[].issue` и `status=unknown` означают частичную проверку |
| `/promotions/settings` | Сессионный доступ | Общий `OzonBoostRecord`; PUT принимает `OzonBoostUpdate` с `values` и `revision`. После записи меняются будущие расчёты буста. Отдельной пользовательской области у этой ручки нет |

Ранний сбой Seller API даёт `502` и не равен пустой выдаче. Категории и Related используют свои TTL, новые категории могут стать доступны после опроса справочника. Акции хранят только полные ответы. Цена preview и confirm используют свежую проверку действий для продукта независимо от кешированного списка акций. Секреты остаются на сервере. [Сроки и ошибки](13-errors-and-freshness.md)

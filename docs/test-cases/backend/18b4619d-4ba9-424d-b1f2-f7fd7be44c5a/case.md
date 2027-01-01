---
allureid: 18b4619d-4ba9-424d-b1f2-f7fd7be44c5a
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К4 · Дни с разной полнотой

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Экономика и история»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#экономика-и-история)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

D−2 с U, D−1 без цены, D с устаревшей рекламой. Каждый день повторяет A. Оставить U только на D−2, у D−1 убрать `seller_price`, у D поверх исходного CPC записана ошибка обновления.

## Шаги

1. Получить полный ответ E для A с границами D−2…D.
2. Сверить дневные результаты, `roi_purchase_value` и обе группы дат покрытия.

## Ожидаемый результат

В `margin_coverage` и `roi_coverage` доступны D−2 и D, только D частичен, только D−1 пропущен. Число дней 2 из 3, `complete=false`. Использованы две прибыли по 4 547,12 ₽, база пропущенного дня исключена. У D−2 нет рекламной причины.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `18b4619d-4ba9-424d-b1f2-f7fd7be44c5a`

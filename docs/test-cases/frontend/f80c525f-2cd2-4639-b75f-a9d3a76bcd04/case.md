---
allureid: f80c525f-2cd2-4639-b75f-a9d3a76bcd04
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Расходы в подробном режиме

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 1

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

В calculator_values задать commission_percent 12, company_commission_percent 3, payment_acceptance 5, acquiring_percent 2, vat_percent 20, usn_percent 6, loss_percent 1, disposal_cost 9. В calculator_result.costs передать commission 120, company_commission 30, acquiring 20, vat 150, usn 60. Цены 1000/870/820 ₽. Нет данных хранения и разбивки рекламы.

## Шаги

Записать базовые значения. Включить «Подробный расчёт», просмотреть группы сверху вниз, выключить и включить повторно.

## Ожидаемый результат

Сохранены сводка и все базовые значения. Видны скидки СПП и Пэй, реклама по каналам ЯМ с ДРР, расходом на единицу, общей суммой и пояснениями. При отсутствии данных стоят прочерки. Рядом подписаны ставки и суммы ЯМ 12 % и 120 ₽, компании 3 % и 30 ₽, перевода платежа 2 % и 20 ₽, НДС 20 % и 150 ₽, УСН 6 % и 60 ₽. Приём платежа 5 ₽, хранение «—», прочие расходы включают потери 1 % и утилизацию 9 ₽. Группы не дублируются.

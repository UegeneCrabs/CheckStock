---
allureid: efc44a5d-4138-44c4-9f02-8ac492f7150c
task: codex/ozon-price-recovery
type: automated
---

# P12 · Карантин товара (К5)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[План изменений цен](../../../tasks/codex/ozon-price-seller-locks/plan.md#что-проверим) · [Проверки акций](../../../tasks/codex/ozon-price-seller-locks/test-cases.md#проверки-акций-с-прежними-id)

[Автотест](../../../../tests/application/test_ozon_price_changes.py) · `tests/application/test_ozon_price_changes.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

Если не оговорено иное, рабочий товар `TRIS / A-17` имеет `product_id=701`, цену 1000 ₽, минимум 500 ₽ и зачёркнутую цену 1600 ₽. Цель — 1100 ₽. Для положительной квитанции нужна одна строка того же товара с `updated=true` и пустым `errors`.

## Данные

Данные товара полны, `price=1000`, `marketing_seller_price=900`. Оба признака архива ложны. Только у товара 701 в актуальных сведениях акции №31 указано `is_quarantined=true`.

## Шаги

1. Запросить `preview` с `target_field=seller_price`, `target_price=990` (расчётная предельная цена 1100 ₽). Проверить состояние и причину в ответе.
2. Попробовать подтвердить полученный UUID, затем снова прочитать журнал.
3. Сверить сохранённую операцию, владельца резерва и историю HTTP-запросов после завершения действий.

## Ожидаемый результат

Уже в preview blocked / quarantined. Подтверждение заблокированного UUID не допускает отправки, резерв не возникает, запросов импорта нет.

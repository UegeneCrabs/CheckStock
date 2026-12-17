---
allureid: 8bf61d5b-f700-408a-8068-8b133dcfa04d
task: codex/ozon-price-recovery
type: automated
---

# V19 · Только минимум (К4, К5)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/application/test_ozon_price_changes.py) · `tests/application/test_ozon_price_changes.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

Если не оговорено иное, рабочий товар `TRIS / A-17` имеет `product_id=701`, цену 1000 ₽, минимум 500 ₽ и зачёркнутую цену 1600 ₽. Цель — 1100 ₽. Для положительной квитанции нужна одна строка того же товара с `updated=true` и пустым `errors`.

## Данные

Цена сейчас 1000.37 ₽. Передать minimum_only=true, new_min_price=600, target_field=base_price, target_price=1000.37.

## Шаги

1. Получить и подтвердить план, сверить тело первой попытки. Вернуть положительную квитанцию.
2. Для проверки минимума дать price=1000.37, old_price=1600, min_price=600, currency_code=RUB. Выполнить check.
3. Сверить сохранённую операцию, владельца резерва и историю HTTP-запросов после завершения действий.

## Ожидаемый результат

Ровно один импорт с теми же тремя суммами. Нет округления цены и второго шага. Состояние succeeded, minimum_verified_at заполнено, price_sent_at пусто, резерв снят.

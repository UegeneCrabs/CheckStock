---
allureid: 2ed05c72-d45a-45fd-b818-7293dc5c8e54
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D03 · Именованные настройки кабинета и товара читаются по составному ключу

[КП19 и КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Изолированная БД на SQLite и выделенная тестовая PostgreSQL при доступности. Настройки внесены в прежнем формате `payload_json`. Зафиксировать SQL и значения ответов на исходном снимке.

## Входные данные

В `alpha` сохранить настройки кабинета с пустым артикулом, для `SKU` более раннюю FBY-запись с `commission_percent: 5` и более позднюю FBS-запись с `commission_percent: 7`, `loss_percent: 0`, `purchase_price: null`. Сохранить отличимые значения для `alpha/OTHER` и `beta/SKU`. На втором снимке той же фикстуры добавить для `alpha/SKU` `COMMON` с комиссией `8`.

## Шаги

1. Прочитать [настройки для расчёта](../../../../app/repositories/yandex_economics.py) для `alpha/SKU` и `beta/SKU`. Сопоставить предметный ключ и поля каждой возвращённой записи.
2. Сравнить результат расчёта и `GET M/settings/alpha?article=SKU` на обоих снимках фикстуры с эталоном. Здесь `M` — `/api/unit-economics-1c/yandex-market`.
3. Сверить SQL, параметры и сохранённый JSON до и после чтения.

## Ожидаемый результат

Выборка `alpha/SKU` содержит только настройки кабинета и этого артикула. Выборка `beta/SKU` содержит свои данные. Записи дают типизированные значения через атрибуты, ноль и `null` различимы. В первом снимке применена комиссия `7` из более поздней legacy-записи, во втором — `8` из `COMMON`. Количество запросов и сохранённые значения совпадают с эталоном.

Автотест — [`test_calculation_settings`](../../../../tests/repositories/test_yandex_economics.py).

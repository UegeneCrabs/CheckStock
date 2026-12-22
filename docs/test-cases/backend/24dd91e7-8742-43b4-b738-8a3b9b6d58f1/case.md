---
allureid: 24dd91e7-8742-43b4-b738-8a3b9b6d58f1
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D04 · Частичное сохранение настроек различает отсутствие, null и ноль

[КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Редактор имеет доступ к `alpha/SKU`. Запись `COMMON` ревизии 3 содержит `commission_percent: 7`, `loss_percent: 2`, `disposal_cost: 4`. Источник для базовой утилизации отсутствует.

## Входные данные

`PUT /api/unit-economics-1c/yandex-market/settings/alpha?article=SKU` с `{"scheme":"FBY","revision":3,"values":{"loss_percent":0,"disposal_cost":null}}`.

## Шаги

1. Выполнить PUT, затем перечитать настройки и экономику того же товара.
2. Проверить запись `COMMON` и её аудит в тестовой БД.

## Ожидаемый результат

Ответ `200`, ревизия 4. Комиссия `7` сохранилась, потери равны числовому `0`, ключ `disposal_cost` удалён из `overrides` и из сохранённых ручных значений. Для комиссии и потерь поля результата отражают происхождение «Изменено на сайте». В аудите отражены исходные и новые значения.

Автотест — [`test_partial_settings`](../../../../tests/web/routers/test_yandex_economics_dto.py).

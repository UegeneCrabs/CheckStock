---
allureid: 412ec2c3-4fc1-4bc3-a49f-469eeecedc8c
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D18 · Калькулятор агента сохраняет поля вложенных записей и свой контекст

[КП19 и КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Тестовый доступ агента к `alpha/SKU`. Сохранены входы калькулятора, ручные переопределения, реклама и тариф с услугами. Один известный расход равен нулю, другой необязательный расход неизвестен.

## Входные данные

`GET /api/agent/v1/profit-calculator?marketplace=YANDEX%20MARKET&store=alpha&article=SKU` с принятыми параметрами периода из фиксированной фикстуры.

## Шаги

Получить отчёт на исходном снимке и кандидате. Сравнить одну строку по `article` и контекст отчёта. Сопоставить результаты с обычным сохранённым состоянием калькулятора того же товара.

## Ожидаемый результат

Ответ содержит одну строку и `context` с `mode: saved_calculator`, `basis: one_unit` и площадкой Яндекс Маркет. Ключи и значения `inputs`, `results`, `origins`, `pricing`, `tariff`, `advertising` совпадают с исходным отчётом и сохраняют различие нуля, отсутствия и `null`.

Автотест — [`test_calculator`](../../../../tests/web/routers/test_yandex_reports.py).

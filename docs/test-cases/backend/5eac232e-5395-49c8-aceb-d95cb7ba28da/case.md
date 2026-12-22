---
allureid: 5eac232e-5395-49c8-aceb-d95cb7ba28da
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-B12. Репозиторий валидирует вложенные поля JSON

[План задачи](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#критерии-приёмки-правила-sqlalchemy) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#sqlalchemy-и-типизация-методов-доступа-к-бд) · КП12, КП13.

[Автотест](../../../../tests/repositories/test_unit_economics_yandex.py).

## Предусловия

Изолированная БД с текущей схемой, кабинет и артикул `SKU`. Вставлять данные напрямую в таблицу дневных метрик с помощью [существующей ORM-модели](../../../../app/infrastructure/orm.py).

## Входные данные

Типизированные параметры `get_calculation_history` задают кабинет, `article="SKU"` и период, включающий `2026-10-02`. За этот день есть рекламный факт с синтаксически корректным JSON. Задать для числового поля `sales_boost.attributed_amount` JSON-массив `[1, 2]`, остальные данные взять из корректной [рекламной фикстуры](../../../../tests/web/api/yandex_unit_economics_data_cases.py).

## Шаги

1. Вызвать `get_calculation_history` напрямую, до вызова потребителей истории.
2. Проверить результат на границе репозитория.

## Ожидаемый результат

Репозиторий сигнализирует об ошибке валидации при преобразовании рекламной строки. Невалидное значение не передаётся потребителю внутри `CalculationHistory`.

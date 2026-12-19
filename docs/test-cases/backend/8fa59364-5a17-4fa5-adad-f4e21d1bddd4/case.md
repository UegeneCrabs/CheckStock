---
allureid: 8fa59364-5a17-4fa5-adad-f4e21d1bddd4
task: codex/type-policy-check
type: automated
---

# Детализация дней хранения Ozon

[План, дополнительные критерии 3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Контракт отчётов Ozon](../../../../docs/agent-ozon-reports.md)

Автотест [tests/web/routers/test_agent_full.py · test_storage_details](../../../../tests/web/routers/test_agent_full.py).

## Предусловия

Локальные данные одного магазина и право чтения хранения Ozon.

## Входные данные

Артикул с непустым снимком хранения за два дня. Дневные значения различаются, одно из них ноль. Зафиксировать исходные поля периода, суммы и null.

## Шаги

1. Запросить `GET /api/agent/v1/ozon-storage` с одинаковыми магазином и артикулом, отдельно с `details=false` и `details=true`.
2. Сравнить сырой JSON `rows[0].snapshot` обоих режимов с исходной версией.

## Ожидаемый результат

Оба ответа 200. При `details=false` ключ `snapshot.days` отсутствует. При `details=true` присутствуют обе дневные записи с прежним порядком, датами и типами значений, включая числовой 0. Прочие поля снимка совпадают.

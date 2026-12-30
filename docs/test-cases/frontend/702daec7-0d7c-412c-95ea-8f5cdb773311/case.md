---
allureid: 702daec7-0d7c-412c-95ea-8f5cdb773311
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Выбор модели в макете ЯМ

[План · R3](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Открыть макет ЯМ с тестовым каталогом, записывать запросы. Для изолированной проверки использовать тот же пример калькулятора.

## Входные данные

VITE_YANDEX_CALCULATOR_LIVE выключен. В каталоге есть товар A.

## Шаги

Открыть A, выбрать FBS, затем FBY, перейти к параметрам и обратно. Следить за запросами после загрузки таблицы.

## Ожидаемый результат

Выбор сразу показывает соответствующую модель. Карточка остаётся демонстрационной, нет адресного GET /calculations, пересчёта и записи.

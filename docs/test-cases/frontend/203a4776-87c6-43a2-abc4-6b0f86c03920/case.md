---
allureid: 203a4776-87c6-43a2-abc4-6b0f86c03920
task: codex/unit-economics-toolbar
type: automated
---

# Ozon · История и параметры

[План панели](../../../tasks/codex/unit-economics-toolbar/plan.md) · [Сценарии панели](../../../tasks/codex/unit-economics-toolbar/test-cases.md) · К3, К6

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

React `/sales/unit-economics-1c/ozon`. Записывать URL и GET `/static/checkstock-ui/api/unit-economics-1c/ozon/metrics`. Использовать тестовую сессию с флагом площадки, если сценарий не задаёт иной доступ.

## Входные данные

?period_days=14&tag=a%2Bb&tag=, статус «Все».

Базовый ответ для SKU-1 магазина A при отсутствии иных условий — 7 дней с 11 по 17 декабря 2026 года, оборот 700 ₽, last_complete_day=2026-12-17. Для обычного успешного ответа отдавать period_from и period_to выбранного интервала, оборот по 100 ₽ за день.

## Шаги

1. Применить 01–03.12.2026, дождаться 300 ₽. Выбрать 30 дней и дождаться 3000 ₽.
2. Нажать Назад, затем Вперёд. Сверить поля и каждый GET metrics.

## Ожидаемый результат

Назад и Вперёд восстанавливают диапазон и пресет без смешивания параметров. Сначала возвращаются 01–03 декабря и 300 ₽, затем 18 ноября – 17 декабря и 3000 ₽. В URL сохраняются оба tag с исходными значениями. В URL и metrics либо пара ISO без period_days, либо только period_days=30 среди полей периода. В metrics сохраняется stock=all.

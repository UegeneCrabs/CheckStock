---
allureid: c24afce4-1a45-4f22-9d4e-717645ca6e35
task: codex/unit-economics-toolbar
type: automated
---

# Ozon · Календарь и Enter

[План панели](../../../tasks/codex/unit-economics-toolbar/plan.md) · [Сценарии панели](../../../tasks/codex/unit-economics-toolbar/test-cases.md) · К2, К3

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

React `/sales/unit-economics-1c/ozon`. Записывать URL и GET `/static/checkstock-ui/api/unit-economics-1c/ozon/metrics`. Использовать тестовую сессию с флагом площадки, если сценарий не задаёт иной доступ.

## Входные данные

На 7 днях выбрать конец 15.12.2026.

Базовый ответ для SKU-1 магазина A при отсутствии иных условий — 7 дней с 11 по 17 декабря 2026 года, оборот 700 ₽, last_complete_day=2026-12-17. Для обычного успешного ответа отдавать period_from и period_to выбранного интервала, оборот по 100 ₽ за день.

## Шаги

1. Клавишей Tab перейти к «Конец периода», открыть календарь, выбрать 15 декабря. Сверить режим и сеть.
2. Вернуть фокус в поле и нажать Enter. Ответить оборотом 500 ₽.

## Ожидаемый результат

Начало 11.12.2026 сохранено, Enter применяет 11–15 декабря. Фокус виден, выбор включает «Свои даты». До Enter URL, выдача и число GET неизменны. После Enter один GET расчёта и URL с date_from=2026-12-11 и date_to=2026-12-15 без period_days, видны 500 ₽.

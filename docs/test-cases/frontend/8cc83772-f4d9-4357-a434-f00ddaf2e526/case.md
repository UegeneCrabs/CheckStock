---
allureid: 8cc83772-f4d9-4357-a434-f00ddaf2e526
task: codex/unit-economics-toolbar
type: automated
---

# ЯМ · 366 дней с 29 февраля

[План панели](../../../tasks/codex/unit-economics-toolbar/plan.md) · [Сценарии панели](../../../tasks/codex/unit-economics-toolbar/test-cases.md) · К4

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx)

## Предусловия

React `/sales/unit-economics-1c/yandex-market`. Записывать URL и GET `/static/checkstock-ui/api/v2/sales/unit-economics-1c/yandex-market/calculations`. Использовать тестовую сессию с флагом площадки, если сценарий не задаёт иной доступ.

## Входные данные

01.01.2024 – 31.12.2024.

Базовый ответ для SKU-1 магазина A при отсутствии иных условий — 7 дней с 11 по 17 декабря 2026 года, оборот 700 ₽, last_complete_day=2026-12-17. Для обычного успешного ответа отдавать period_from и period_to выбранного интервала, оборот по 100 ₽ за день.

## Шаги

1. Задать обе границы вручную. Нажать «Применить».
2. Вернуть расчёт с оборотом 36600 ₽ и проверить состояние после ответа.

## Ожидаемый результат

Високосный год принимается целиком. Ровно 366 календарных дней включительно. В адресе и GET только date_from=2024-01-01 и date_to=2024-12-31 из полей периода. Ошибки нет, видны 36 600 ₽ и обе границы.

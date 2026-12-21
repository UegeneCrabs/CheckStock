---
allureid: 7baff9be-fd79-4f1a-974c-e1d3a4282c8e
task: codex/yandex-unit-economics-toggle
type: automated
---

# F24 · Меню React открывает данные ЯМ с одной React-сессией (КП7)

[План v2 и критерии](../../../tasks/codex/yandex-unit-economics-api-v2/plan.md#критерии-приёмки) · [Краткие сценарии v2](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Текущий план](../../../tasks/codex/yandex-unit-economics-react-layout/plan.md#критерии-приёмки) · [Текущие сценарии](../../../tasks/codex/yandex-unit-economics-react-layout/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Аккаунт A имеет флаг, FastAPI-cookie отсутствует. Запустить существующее Playwright-окружение с Vite-прокси и локальной SQLite.

## Данные

[Общие тестовые данные](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md#тестовые-данные). Существующий `ym-e2e-sku` с сохранённым FBY-остатком 5 и штрихкодом 46010001 из E2E-фикстуры, кабинет A есть в `/api/ui/context`.

## Шаги

1. Открыть Яндекс Маркет из меню React и проверить итоговый адрес. Дождаться строки SKU, открыть карточку и проверить тот же артикул и сохранённые значения.

## Ожидаемый результат

Три GET через прокси завершаются `200`. Видна строка из локальной БД с реальным складом. Открытие строки получает адресный расчёт `200` и показывает значения текущего товара, известные в фикстуре, и пропуски для отсутствующих параметров. FastAPI-вход для чтения не нужен.

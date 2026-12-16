---
allureid: daa51974-7b8b-4362-b9fa-1ee85247d8ee
task: codex/feature-toggle-redirect
type: automated
---

# BA16 · Коэффициенты сохраняются через прокси с общей revision кабинета (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A имеет доступ к `test-ozon`. Известны revision и значения других секций кабинета.

## Данные

GET и PUT `X/settings/test-ozon`. Тело PUT содержит 24 уникальных часа `0`–`23`, включая `null`, `0` и `1.5`, и текущую `revision`.

## Шаги

1. Снять исходный снимок настроек анализатора и кабинета через `GET /api/unit-economics-1c/ozon/cabinets/test-ozon` с legacy-сессией.
2. Сохранить коэффициенты с `Origin: U`, прочитать оба представления повторно.

## Ожидаемый результат

GET и PUT дают `200` JSON. Повторное чтение возвращает сохранённые 24 значения с новой общей `revision`. Остальные секции кабинета совпадают с исходными.

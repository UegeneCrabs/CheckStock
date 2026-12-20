---
allureid: 3e8e53fe-f692-486d-b858-e9fa84015656
task: codex/yandex-unit-economics-toggle
type: automated
---

# E06 · Меню React без назначения ведёт в FastAPI с рабочей кнопкой «Назад» (AC3, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). У B нет назначения, но есть доступ к SKU. Исходная страница в React — `/stock`.

## Данные

B вошёл на оба сайта. Выбрать «Яндекс Маркет» из меню React, затем нажать «Назад».

## Шаги

1. Открыть `React + /stock` под B.
2. В меню юнит-экономики нажать «Яндекс Маркет» и проверить конечный URL и содержимое FastAPI.
3. Нажать «Назад» один раз.

## Ожидаемый результат

Переход приводит на `FastAPI + P?ui=legacy`, где загружается шаблон ЯМ и SKU. «Назад» возвращает на `React + /stock` без захода на промежуточный адрес P в React.

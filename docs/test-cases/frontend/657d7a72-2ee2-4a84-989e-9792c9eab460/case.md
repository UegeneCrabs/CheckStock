---
allureid: 657d7a72-2ee2-4a84-989e-9792c9eab460
task: codex/yandex-unit-economics-toggle
type: automated
---

# E03 · Меню FastAPI оставляет пользователя без назначения в шаблонной версии (AC1, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). У B есть доступ к разделу и данным SKU. React-origin настроен.

## Данные

У B действующая FastAPI-сессия, флаг включён только у A. Выбрать «Яндекс Маркет» из меню FastAPI.

## Шаги

1. Открыть FastAPI `/stock` под B.
2. Через меню юнит-экономики выбрать «Яндекс Маркет» и дождаться готовности таблицы.

## Ожидаемый результат

Адрес `FastAPI + P`. Загружается шаблон Яндекс Маркета и доступный SKU. На React перехода нет.

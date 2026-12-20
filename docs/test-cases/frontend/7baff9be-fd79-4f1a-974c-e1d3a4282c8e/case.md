---
allureid: 7baff9be-fd79-4f1a-974c-e1d3a4282c8e
task: codex/yandex-unit-economics-toggle
type: automated
---

# E05 · Меню React открывает заглушку ЯМ при включённом флаге (AC3, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). У A есть назначение и доступ к исходной странице `/stock` в React.

## Данные

В React вошёл A, FastAPI-сессии нет. Нажать пункт «Яндекс Маркет» в меню юнит-экономики.

## Шаги

1. Открыть начальную страницу React под A.
2. В меню юнит-экономики нажать «Яндекс Маркет». Проверить итоговый адрес и содержимое заглушки.

## Ожидаемый результат

На `React + P` видны заголовок «Яндекс Маркет» и текст «Эта страница появится в будущем».

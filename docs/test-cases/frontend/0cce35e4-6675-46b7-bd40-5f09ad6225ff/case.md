---
allureid: 0cce35e4-6675-46b7-bd40-5f09ad6225ff
task: codex/yandex-unit-economics-toggle
type: automated
---

# E02 · Меню FastAPI открывает React при включённом флаге и сохраняет историю

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Текущий план](../../../tasks/codex/yandex-unit-economics-react-layout/plan.md#критерии-приёмки) · [Текущие сценарии](../../../tasks/codex/yandex-unit-economics-react-layout/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

[План v2 и критерии](../../../tasks/codex/yandex-unit-economics-api-v2/plan.md#критерии-приёмки) · [Краткие сценарии v2](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md)

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). У A есть назначение и доступ к исходной странице `/stock`.

## Данные

Данные для API v2 заданы в [Общие тестовые данные](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md#тестовые-данные).

Обе сессии A действуют. С `/stock` нажать пункт «Яндекс Маркет» в меню юнит-экономики, затем «Назад» и «Вперёд».

## Шаги

1. Открыть `FastAPI + /stock`. Через меню юнит-экономики выбрать «Яндекс Маркет».
2. Проверить итоговый адрес и видимую таблицу React с `ym-e2e-sku`.
3. Нажать «Назад» один раз и дождаться исходной страницы.
4. Нажать «Вперёд» один раз и снова проверить адрес и таблицу.

## Ожидаемый результат

После выбора на `React + P` видны шапка Яндекс Маркета и таблица с `ym-e2e-sku`. Одно действие «Назад» возвращает на `FastAPI + /stock`. Одно действие «Вперёд» снова открывает `React + P` с таблицей с `ym-e2e-sku`.

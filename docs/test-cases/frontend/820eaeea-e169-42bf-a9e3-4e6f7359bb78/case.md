---
allureid: 820eaeea-e169-42bf-a9e3-4e6f7359bb78
task: codex/yandex-unit-economics-toggle
type: automated
---

# E07 · Возврат с React завершается при разных аккаунтах на двух сайтах (AC3, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). В одном браузерном контексте одновременно действуют разные сессии. A может просматривать данные в FastAPI. Перед открытием включить запись переходов верхнего уровня по P.

## Данные

В FastAPI вошёл A с флагом, в React — B без флага. Прямой `React + P?Q&ui=react&ui=old#details`.

## Шаги

1. Открыть прямой адрес на React.
2. Дождаться HTML FastAPI, загрузки SKU и проверить адрес и отображаемый период.
3. По ответам основных документов проверить, что после возврата FastAPI завершает запрос HTML `200` без перенаправления на React.

## Ожидаемый результат

Итоговый адрес указывает на `FastAPI + P`, все пары Q и `#details` сохранены, из всех параметров `ui` остался `ui=legacy`. Показаны период с `2026-10-01` по `2026-10-03` и SKU. FastAPI завершает переход с первого запроса P.

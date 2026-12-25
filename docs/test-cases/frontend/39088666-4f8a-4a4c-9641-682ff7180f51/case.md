---
allureid: 39088666-4f8a-4a4c-9641-682ff7180f51
task: codex/yandex-unit-economics-toggle
type: automated
---

# E10 · При отзыве общей сессии возврат открывает штатный вход FastAPI (AC3, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Подготовить аккаунт A с доступом к штатной стартовой странице FastAPI.

## Данные

B вошёл в React и получил общую сессию. Флаг B выключен. Открыть `React + P?Q#details`, затем войти на FastAPI после отзыва сессии.

## Шаги

1. Открыть `React + P?Q#details` под B.
2. Перехватить переход на `FastAPI + P`, отозвать общую сессию и проверить параметры возврата. Дождаться формы `/login` на FastAPI.
3. Ввести действующие данные A и проверить путь страницы после входа.

## Ожидаемый результат

В запросе возврата сохраняется Q и добавляется один `ui=legacy`. FastAPI отвечает `303` на `/login`, показывает свою форму входа и после входа возвращает пользователя на штатный `/stock` основного сайта.

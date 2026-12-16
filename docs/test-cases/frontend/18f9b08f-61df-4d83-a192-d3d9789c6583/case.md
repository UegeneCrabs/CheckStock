---
allureid: 18f9b08f-61df-4d83-a192-d3d9789c6583
task: codex/feature-toggles
type: automated
---

# E2 · Прямое открытие страницы и загрузка каталога (AC1, AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/e2e/feature-toggles.spec.ts)

## Предусловия

Browser E2E. Страница использует штатную точку входа React, Vite-прокси и FastAPI с изолированной SQLite. Браузерный контекст без сессии. Флаг `alpha` (`Alpha`) и администратор соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

В новом контексте открыть `/admin/feature-toggles?source=test#toggles` и войти как ID 1.

## Шаги

1. Открыть указанный URL и дождаться перехода на `/login`.
2. Войти как пользователь с ID 1. Проверить возврат на исходный URL, заголовок «Управление фичами» и успешный ответ API каталога.
3. Перезагрузить страницу. Проверить адрес, заголовок, ответ `GET /static/checkstock-ui/api/admin/feature-toggles` и появление группы `Alpha`.

## Ожидаемый результат

После входа и после перезагрузки открыта страница «Управление фичами» по исходному URL с query и hash, FastAPI возвращает `200`. После перезагрузки в каталоге отображается `Alpha`.

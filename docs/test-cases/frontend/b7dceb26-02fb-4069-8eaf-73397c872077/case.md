---
allureid: b7dceb26-02fb-4069-8eaf-73397c872077
task: codex/react-shared-session-startup
type: automated
---

# F02. Из React в FastAPI с возвратом к исходному URL

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#react-и-браузер). Критерии К2, К4.

[Автотест](../../../../frontend/tests/e2e/react-shared-session.spec.ts).

## Предусловия

Настроить два браузерных HTTPS-origin одного сайта на изолированном стенде. Начать в чистом контексте. Авторизацию выполняет реальный FastAPI.

## Данные

Прямой React URL `/stock/total?view=short#details`. Активный пользователь A с доступом к `/profile` на FastAPI.

## Шаги

1. Открыть прямой URL и сопоставить появление формы с ответом `GET /api/auth/session` на основном хосте. Не продвигать время к 30 секундам после появления ответа.
2. Заполнить форму React и нажать «Войти». Зафиксировать один успешный `POST /api/auth/login` на основном хосте и его `Set-Cookie`.
3. Проверить URL и раздел React после входа. Затем открыть профиль через аватар и сверить имя A в HTML FastAPI.

## Ожидаемый результат

После `401` JSON с `{"detail":"auth_required"}` сразу видна форма React. Успешный вход выдаёт `paketa_session` для основного хоста, возвращает в «Остатки Тотал» на точный `/stock/total?view=short#details` и показывает имя A. Профиль FastAPI доступен в той же сессии без второй формы и повторной выдачи cookie.

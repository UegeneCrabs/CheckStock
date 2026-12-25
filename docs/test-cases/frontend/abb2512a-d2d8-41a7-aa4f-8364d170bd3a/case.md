---
allureid: abb2512a-d2d8-41a7-aa4f-8364d170bd3a
task: codex/react-shared-session-startup
type: manual
---

# F21. Локальный dev и preview

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#react-и-браузер). Критерии К8.

## Предусловия

Подготовить локальную тестовую БД, активного сотрудника, свободные порты 8000 и 5189. Настроить пару браузерных origin и внутренний адрес FastAPI по [инструкции локального запуска](../../../../frontend/README.md#локальный-запуск) в редакции для этой задачи.

## Данные

FastAPI в браузере `http://localhost:8000`, React `http://localhost:5189`, внутреннее назначение `http://127.0.0.1:8000`. Для сборки preview передать явный `VITE_CHECKSTOCK_LEGACY_ORIGIN=http://localhost:8000`.

## Шаги

1. Запустить FastAPI и `npm run dev` в каталоге frontend. В одном браузерном контексте войти в FastAPI, открыть прямой адрес React и перейти обратно по ссылке профиля.
2. Проверить адреса страниц, назначения запросов, профиль и cookie. Завершить dev, собрать React командой `npm run build` и запустить `npm run preview`.
3. В чистом контексте сначала войти через форму React на preview. По ссылке профиля перейти в FastAPI и вернуться на прямой адрес React.

## Ожидаемый результат

В dev и preview обе страницы открываются на hostname `localhost` с указанными портами. Реальные защищённые запросы React направлены на браузерный API origin `http://localhost:8000`. Общая `paketa_session` работает в обоих направлениях и повторный вход не запрашивается. Внутренний адрес `127.0.0.1` не появляется в браузерных переходах или запросах сессии.

---
allureid: 9160e06d-aa0b-45d1-8284-1298bc0fcb73
task: codex/feature-toggle-redirect
type: automated
---

# BA01 · FastAPI перенаправляет назначенного пользователя на React, сохраняя query (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A назначен, B не назначен. React-origin настроен. У обоих есть отдельные legacy-сессии.

## Данные

GET `S?week=2026-12-09&view=%D1%82%D0%B5%D1%81%D1%82&tag=a&tag=b`, `Accept: text/html`.

## Шаги

1. Отправить один и тот же запрос с cookie A и B без следования редиректам.
2. Сравнить статусы, `Location`, кеширование и разметку.

## Ожидаемый результат

A получает `302` с точным `Location` на `U` и исходной строкой query без потери повторов и кодирования, `Cache-Control: private, no-store`. B получает `200` с анализатором FastAPI.

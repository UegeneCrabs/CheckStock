---
allureid: a3a3596b-0375-49ef-9450-a93c549bd5c8
task: codex/react-shared-session-startup
type: automated
---

# B07. CORS и приватность разрешённых чтений

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Настроить канонический HTTPS-хост, точный Origin React и общую сессию A. Подготовить разрешённые магазины Яндекс Маркета и Ozon, доступ A к анализатору и опубликованный тестовый снимок метрик Ozon. Имена путей ниже обозначают предметные маршруты. В запросах использовать их фактические адреса из итогового контракта React API на основном хосте.

## Данные

Профиль A, магазины Ozon и Яндекса, активный флаг A, период 7 дней с тестовыми данными, неделя W анализатора и версия V со временем публикации P.

## Шаги

1. С точным Origin React, `Accept: application/json` и общей cookie запросить `/api/auth/session`, `/api/ui/context`, `/api/ui/feature-toggles`, `/api/unit-economics-1c/ozon/catalog`, `/api/unit-economics-1c/ozon/metrics` за подготовленный период, `/api/v2/sales/unit-economics-1c/yandex-market`, `/api/v2/marketplaces/yandex-market/products`, `/api/v2/marketplaces/yandex-market/turnover` с `scope=unit_economics` и `/api/analytics/ozon/analyzer?week=W`. Сверить поля профиля, кабинетов, назначений, отчётов и анализатора с фикстурой.
2. Для `/metrics` с `X-Ozon-Report-Version: V` проверить успешный OPTIONS с `Access-Control-Request-Method: GET` и `Access-Control-Request-Headers: x-ozon-report-version`, затем фактический GET с этим заголовком. Проверить значения и видимость обоих заголовков публикации для JavaScript.
3. Убрать cookie и снова запросить с тем же Origin профиль и одно защищённое чтение. Сравнить статусы, формат тела и политику кеширования с исходным контрактом. Для ответа, у которого уже есть `Vary: Accept-Encoding`, проверить сохранение значения вместе с `Origin`.

## Ожидаемый результат

Разрешённые чтения с сессией дают `200` и данные A согласно предметным контрактам. Фактические ответы из React получают его точный `Access-Control-Allow-Origin`, `Access-Control-Allow-Credentials: true`; `Vary` включает `Origin` и сохраняет действующие значения. Анонимные ответы читаются React как JSON `401`, профиль содержит `{"detail":"auth_required"}`. Для auth сохраняется `no-store`, для приватных чтений сохраняется политика `private, no-store` там, где она действовала. OPTIONS разрешает чтение с `X-Ozon-Report-Version`. У метрик `X-Ozon-Report-Version` равен V, `X-Ozon-Report-Published-At` представляет момент P с учётом часового пояса. Оба заголовка перечислены в `Access-Control-Expose-Headers` и видны через `Response.headers`.

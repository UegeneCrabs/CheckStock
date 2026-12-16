---
allureid: 21873279-fc6b-4bc7-bcd8-ea9132cc0bc8
task: codex/feature-toggle-redirect
type: automated
---

# BE12 · JSON API выдаёт данные разрешённого кабинета при включённом флаге (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A, React-origin настроен. Сессия A действительна на React, тестовый кабинет и товар доступны A.

## Данные

GET `/api/unit-economics-1c/ozon?store=test-ozon&period_days=14` в сессии React A.

## Шаги

1. Отправить запрос к API со штатным контекстом сессии React.
2. Проверить тип ответа и наличие ожидаемого товара.

## Ожидаемый результат

Статус `200`, ответ соответствует `OzonProducts` и содержит тестовый товар. Заголовка `Location` нет.

---
allureid: f2337c61-aedd-43da-ba6a-0f684e87d6a6
task: codex/yandex-unit-economics-toggle
type: automated
---

# B04 · При отсутствии React-origin доступен FastAPI (AC2)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). При старте тестового приложения убрать значение React-origin из его конфигурации, включая возможное значение из локального `.env`.

## Данные

A назначен, `CHECKSTOCK_UI_ORIGIN` отсутствует. `GET P?Q`.

## Шаги

1. От имени A открыть `P?Q` на FastAPI.
2. Проверить первый HTTP-ответ.

## Ожидаемый результат

Ответ `200` с `text/html` и заголовком юнит-экономики Яндекс Маркета. Заголовок `Location` отсутствует.

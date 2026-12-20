---
allureid: 071ddcb1-b7d1-46e9-97e8-905ea85e090d
task: codex/yandex-unit-economics-toggle
type: automated
---

# B15 · Отчёт ЯМ о целевой цене сохраняет свой HTML (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Есть действующая FastAPI-сессия A с правом просмотра отчёта. React-origin настроен.

## Данные

A назначен. `GET P/reports/target-price`.

## Шаги

1. Открыть на FastAPI `P/reports/target-price` с действующей сессией A.
2. Проверить первый статус, тип ответа, заголовок `Location` и название отчёта в документе.

## Ожидаемый результат

Ответ `200` с `text/html` и названием «Целевая цена · Яндекс Маркет». Заголовок `Location` отсутствует.

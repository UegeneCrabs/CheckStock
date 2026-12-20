---
allureid: f8e0758c-c096-49e2-bd42-620f8645c663
task: codex/yandex-unit-economics-toggle
type: automated
---

# B16 · Отчёт ЯМ по СПП сохраняет свой HTML (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Есть действующая FastAPI-сессия A с правом просмотра отчёта. React-origin настроен.

## Данные

A назначен. `GET P/reports/spp`.

## Шаги

1. Открыть на FastAPI `P/reports/spp` с действующей сессией A.
2. Проверить первый статус, тип ответа, заголовок `Location` и название отчёта в документе.

## Ожидаемый результат

Ответ `200` с `text/html` и названием «Отчёт по СПП». Заголовок `Location` отсутствует.

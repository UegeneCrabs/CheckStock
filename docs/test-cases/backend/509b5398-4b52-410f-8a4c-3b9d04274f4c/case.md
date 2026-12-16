---
allureid: 509b5398-4b52-410f-8a4c-3b9d04274f4c
task: codex/feature-toggle-redirect
type: automated
---

# BA14 · Конфликт редактирования оставляет победивший текст заметки (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

Заметка на сегодня уже изменена из другого клиента с начального текста `v1` на `v2`.

## Данные

PUT `X/analyzer/notes/{id}` с `note=v3`, `previous_note=v1`, активной сессией и `Origin: U`.

## Шаги

1. Отправить PUT, затем перечитать недельный анализатор.

## Ожидаемый результат

`409` JSON с `detail: conflict`. Сохранилась единственная заметка `v2` с исходным ID.

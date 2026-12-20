---
allureid: a2e21c72-c44e-4050-ac39-4471ce35ca47
task: codex/type-policy-check
type: automated
---

# История комментариев и заметок Ozon

[План, дополнительные критерии 3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Контракт отчётов Ozon](../../../../docs/agent-ozon-reports.md)

Автотест [tests/web/routers/test_agent_full.py · test_comment_history](../../../../tests/web/routers/test_agent_full.py).

## Предусловия

Локальные данные комментариев Ozon, доступ к выбранному магазину и разделу.

## Входные данные

Один недельный комментарий с текущим текстом и ревизией с предыдущим текстом, версией и временем. Одна датированная заметка. В исходных служебных данных заданы авторы и их ID. Использовать одну неделю и задать `week` её понедельником.

## Шаги

1. Вызвать `GET /api/agent/v1/ozon-analytics-comments` с `include_history=false`, затем с `true`.
2. Найти записи по `record_type=comment` и `record_type=note`. Проверить наличие ключей и значения, включая вложенные поля, и сравнить оба JSON до и после.

## Ожидаемый результат

При false в контексте `history_included=false`, ключ `history` отсутствует в обеих записях. При true контекст содержит `history_included=true`. В истории комментария сохранены только публичные поля `text`, `previous_text`, `version`, `updated_at`; у заметки `history=[]`. Ключей `author` и `author_id` в публичных строках и ревизиях нет.

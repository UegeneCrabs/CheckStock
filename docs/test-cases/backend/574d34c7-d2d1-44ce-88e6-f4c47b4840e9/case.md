---
allureid: 574d34c7-d2d1-44ce-88e6-f4c47b4840e9
task: codex/6523-wb-analyzer-product-card
type: automated
---

# К7. Ограничение страницы, backend

[План](../../../tasks/codex/6523-wb-analyzer-product-card/plan.md) · [Сценарии](../../../tasks/codex/6523-wb-analyzer-product-card/test-cases.md) · [Автотест](../../../../tests/web/routers/test_analyzer.py)

## Предусловия и вход

Тестовый клиент FastAPI с подменённой сессией. Неактивный пользователь запрашивает страницу Анализатора WB.

## Шаги

1. Выполнить GET с неактивной сессией.
2. Проверить статус и отсутствие разметки с персональными настройками.

## Ожидаемый результат

Отказ 403 до выдачи настроек и содержимого карточки.

---
allureid: 031724e4-9db7-4163-86dc-1512b6310733
task: codex/feature-toggle-redirect
type: automated
---

# BA10 · Прокси аналитики отклоняет записи без допустимого Origin (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A вошёл в React. Известны товар, текущий текст заметки и revision коэффициентов.

## Данные

POST `X/analyzer/notes`, PUT `X/analyzer/notes/{id}` и PUT `X/settings/test-ozon` с корректными телами. Проверить отсутствующий и отличный от `U` Origin.

## Шаги

1. Снять исходный снимок через GET.
2. Для каждой из трёх операций проверить ответы на оба заголовка. Перечитать сохранённые данные легитимным запросом.

## Ожидаемый результат

`403` JSON с `detail: invalid_origin`. Заметки и настройки совпадают с исходным снимком.

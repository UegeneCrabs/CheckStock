---
allureid: a6f1fc45-56a5-4784-9526-82dc306c127d
task: codex/7866-stock-export-key
type: automated
---

# Один артикул в двух проектах

[Задача №7866](https://raketabitrix.ru/company/personal/user/47/tasks/task/view/7866/) · Локальные документы — [план](../../../tasks/codex/7866-stock-export-key/plan.md) и [краткие проверки](../../../tasks/codex/7866-stock-export-key/test-cases.md).

Автотест [tests/exports/test_project_sheet.py](../../../../tests/exports/test_project_sheet.py) — `test_identical_articles_in_different_projects_keep_distinct_keys`.

## Предусловия

Снимки двух проектов переданы в порядке RIMILI, TRIS.

## Входные данные

В обоих проектах артикул `Ab 7-X` и один и тот же штрихкод `4600000000001`.

## Шаги

1. Сформировать общую таблицу остатков.
2. Считать колонку A у всех товарных строк в порядке выгрузки.

## Ожидаемый результат

Возвращены ровно два ключа в заданном порядке — `RIMILI Ab 7-X` и `TRIS Ab 7-X`. Регистр, внутренний пробел и дефис сохранены.

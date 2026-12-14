---
allureid: dfeff5b1-020a-4343-8f63-191c08ada1f7
task: codex/7866-stock-export-key
type: automated
---

# Проект и артикул в первой колонке остатков ФФ + FBS

[Задача №7866](https://raketabitrix.ru/company/personal/user/47/tasks/task/view/7866/) · Локальные документы — [план](../../../tasks/codex/7866-stock-export-key/plan.md) и [краткие проверки](../../../tasks/codex/7866-stock-export-key/test-cases.md).

Автотест [tests/exports/test_project_sheet.py](../../../../tests/exports/test_project_sheet.py) — `test_stock_export_uses_article_and_preserves_other_columns`.

## Предусловия

Для WB настроен лист «Товары на ФФ + FBS». Google Sheets заменён локальным двойником с пустым листом.

## Входные данные

Проект RIMILI, артикул `AA-007`, штрихкод `4600000000001`, название «Кружка». На ФФ 2 шт., FBS 3 шт., остальные количества нулевые.

## Шаги

1. Подготовить снимок каталога и количеств для проекта.
2. Выполнить стандартную запись остатков для WB через двойник Google Sheets.
3. Проверить диапазон и значения в исходящем запросе записи.

## Ожидаемый результат

Запись RAW начинается с A2. В A2 — «КЛЮЧ». В A3 записана строка `RIMILI AA-007`. В B3:E3 остаются RIMILI, AA-007, 4600000000001 и Кружка, в F3:K3 — числа 5, 2, 3, 0, 0, 0 в этом порядке.

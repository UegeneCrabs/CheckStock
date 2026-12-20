---
allureid: 7de3b9c3-b4da-4377-8059-139cc0e34afa
task: codex/type-policy-check
type: automated
---

# Чтение ячеек Google и пропуск формул при фиксации

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Фиксация формул Google](../../../../docs/google-week-update.md#фиксация-формул)

Автотест [tests/integrations/test_google_week_plans.py · test_freeze_formulas](../../../../tests/integrations/test_google_week_plans.py).

## Предусловия

Подменить транспорт `GoogleWeekClient.request`. Использовать GRID-лист 7 с названием `O'Brien`, без защит и объединений, и профиль, чьи служебные ячейки вне области фиксации.

## Входные данные

В строке 1 задать `ARTICLE` в A1, `BARCODE` в B1, `W48 2026` в I1, `W49 2026` в J1. Все проверяемые ячейки I2:I10 имеют `userEnteredValue.formulaValue`. У I2 вычисленное число 0, I3 без `effectiveValue`, I4 с пустым `effectiveValue={}`, I5 с непустым `errorValue` (тип `DIVIDE_BY_ZERO`). У I6–I10 есть вычисленное число, и соответственно `errorValue={}`, `errorValue=null`, `pivotTable={}`, `dataSourceTable={}`, `dataSourceFormula=null`. У остальных формул признаки таблиц отсутствуют.

## Шаги

1. Прочитать документ через `GoogleWeekClient.read` и проверить параметры запроса, включая `includeGridData=true` и `ranges='O''Brien'`.
2. Подготовить план `freeze_plan` для `W49 2026`, передать `freeze_values(plan)` в `GoogleWeekClient.freeze`. Записать пропуски и JSON заглушки.
3. Запустить фиксацию через `GoogleWeeks.run` с тем же профилем и замороженным временем недели W49. В повторном чтении изменить формулу I2, оставив вычисленное значение прежним. Перехватить запись и создание резервной копии.
4. Сравнить план и пакеты до и после.

## Ожидаемый результат

Фиксируются I2, I6, I7 и I10, ноль в I2 выходит числом. I3–I5, I8 и I9 получают причину `formula` и отсутствуют в записи. Пакеты `values:batchUpdate` сохраняют `valueInputOption="RAW"`, экранированное имя листа и исходный порядок диапазонов. При повторном чтении с изменившейся формулой отчёт по единственному листу содержит `changed`, число формул равно нулю, записи и резервного копирования нет.

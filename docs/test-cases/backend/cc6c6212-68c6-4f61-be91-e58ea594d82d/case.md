---
allureid: cc6c6212-68c6-4f61-be91-e58ea594d82d
task: codex/7866-stock-export-key
type: automated
---

# Пустой артикул перед товаром с заполненным артикулом

[Задача №7866](https://raketabitrix.ru/company/personal/user/47/tasks/task/view/7866/) · Локальные документы — [план](../../../tasks/codex/7866-stock-export-key/plan.md) и [краткие проверки](../../../tasks/codex/7866-stock-export-key/test-cases.md).

Автотест [tests/exports/test_project_sheet.py](../../../../tests/exports/test_project_sheet.py) — `test_blank_article_does_not_shift_the_next_product`.

## Предусловия

Снимок RIMILI содержит две последовательные строки каталога.

## Входные данные

Первая строка содержит артикул из пробелов и штрихкод `111`. Во второй строке артикул `Z-9`, штрихкод `222` и название «Чехол».

## Шаги

1. Сформировать таблицу остатков из снимка.
2. Проверить число товарных строк и поля A:E единственной строки.

## Ожидаемый результат

Осталась одна товарная строка. В A:E — `RIMILI Z-9`, `RIMILI`, `Z-9`, 222, «Чехол». Пустой артикул не создаёт строку и не смещает данные следующего товара.

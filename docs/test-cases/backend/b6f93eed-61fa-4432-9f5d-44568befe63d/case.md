---
allureid: b6f93eed-61fa-4432-9f5d-44568befe63d
task: codex/type-policy-check
type: automated
---

# Пустая выборка индекса

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_empty_index_selection](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

Во временном Git-репозитории добавить только `src/info.txt` в индекс. Создать на диске `src/a.py` с `x: Any` без добавления.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>" --index src` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 0. Перехода к файлам с диска нет.

В stdout ожидается

```text
0 type policy violations in 0 Python files.
```

Поток stderr пуст.

---
allureid: 18fc82ba-b498-4b6a-98cd-4abb2a50b65d
task: codex/type-policy-check
type: automated
---

# Разные версии файла на диске и в индексе

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_staged_version](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

В отдельном временном Git-репозитории добавить `src/a.py` со строкой `x: Any` в индекс. На диске заменить её на `x: int` без повторного добавления. Оставить `src/new.py` с `x: dict` неотслеживаемым. Добавить в индекс `src/info.txt` и `other.py` с `x: dict`.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>" --index src` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 1. В отчёт попадает только индексированная версия выбранного Python-файла.

В stdout ожидается

```text
src/a.py:1:4: TP002 forbidden type 'Any'
1 type policy violations in 1 Python files.
```

Поток stderr пуст.

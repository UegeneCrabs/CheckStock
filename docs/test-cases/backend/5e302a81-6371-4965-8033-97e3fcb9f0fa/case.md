---
allureid: 5e302a81-6371-4965-8033-97e3fcb9f0fa
task: codex/type-policy-check
type: automated
---

# Пересекающиеся явные пути

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_overlapping_paths](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

В `src/a.py` записать `x: dict`, в `src/b.py` — `x: int`, в `run.py` — `x: Any`.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>" src/a.py src` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 1. Файл a.py учтён один раз. Стандартный run.py за пределами выборки.

В stdout ожидается

```text
src/a.py:1:4: TP002 forbidden type 'dict'
1 type policy violations in 2 Python files.
```

Поток stderr пуст.

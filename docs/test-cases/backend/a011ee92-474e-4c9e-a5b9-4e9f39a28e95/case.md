---
allureid: a011ee92-474e-4c9e-a5b9-4e9f39a28e95
task: codex/type-policy-check
type: automated
---

# Стандартные пути

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_default_paths](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

Создать `app/sub/a.py`, `scripts/b.py`, `run.py`, `.githooks/check_type_policy.py`, `.githooks/helper.py`, `tests/t.py` и `app/x.txt` с одинаковой строкой `def f(x) -> None: pass`. Файл диагностики из фикстуры используется только как вход. Запускается скрипт из CheckStock по абсолютному пути.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>"` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 1. В stdout по одной TP001 параметра в четырёх целевых файлах. Диагностик из `.githooks/helper.py`, `tests/t.py` и `app/x.txt` нет.

В stdout ожидается

```text
.githooks/check_type_policy.py:1:7: TP001 missing type for parameter 'x'
app/sub/a.py:1:7: TP001 missing type for parameter 'x'
run.py:1:7: TP001 missing type for parameter 'x'
scripts/b.py:1:7: TP001 missing type for parameter 'x'
4 type policy violations in 4 Python files.
```

Поток stderr пуст.

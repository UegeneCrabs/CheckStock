---
allureid: fee970fd-6c48-4712-9c76-01b5ddb455ef
task: codex/type-policy-check
type: automated
---

# Синтаксическая ошибка среди нарушений

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_syntax_error](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

В `a.py` записать `def broken(`, в `b.py` — `def f(x) -> None: pass`.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>" a.py b.py` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 2. Обход продолжается. Код 2 имеет приоритет над кодом 1.

В stdout ожидается

```text
b.py:1:7: TP001 missing type for parameter 'x'
1 type policy violations in 2 Python files.
```

В stderr ожидается следующее сообщение.

Строка с префиксом `a.py:` и описанием синтаксической ошибки.

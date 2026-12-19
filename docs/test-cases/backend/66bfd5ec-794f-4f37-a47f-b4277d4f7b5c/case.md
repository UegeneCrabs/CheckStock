---
allureid: 66bfd5ec-794f-4f37-a47f-b4277d4f7b5c
task: codex/type-policy-check
type: automated
---

# Отсутствующий файл

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_missing_file](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

Убедиться, что `missing.py` отсутствует.

## Шаги

1. Подготовить входные данные. Выполнить `python "<путь к скрипту>" missing.py` из указанного каталога.
2. Зафиксировать код завершения, stdout и stderr раздельно. Сравнить все строки вывода.

## Ожидаемый результат

Код 2. Нулевое число нарушений не означает успех при ошибке чтения.

В stdout ожидается

```text
0 type policy violations in 1 Python files.
```

В stderr ожидается следующее сообщение.

Строка с префиксом `missing.py:` и причиной отсутствия файла.

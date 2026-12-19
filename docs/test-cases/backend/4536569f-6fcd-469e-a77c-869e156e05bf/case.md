---
allureid: 4536569f-6fcd-469e-a77c-869e156e05bf
task: codex/type-policy-check
type: automated
---

# Полный аудит изолированного индекса

[План, критерий 4](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_complete_index](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Создать отдельный временный Git-репозиторий вне CheckStock.

## Входные данные

Добавить в индекс `app/a.py` и `run.py` со строкой `def clean(value: int) -> int: return value`. Затем убрать `-> int` у `app/a.py` на диске и создать незастейдженный `scripts/local.py` со строкой `def local(): pass`. Записать хеш индекса фикстуры.

## Шаги

1. Из корня фикстуры выполнить `python "<абсолютный путь к скрипту>" --index` без явных путей.
2. Зафиксировать код завершения, stdout и stderr. Повторно вычислить хеш индекса фикстуры.

## Ожидаемый результат

Код 0. В stdout только строка `0 type policy violations in 2 Python files.`. Stderr пуст. Хеш индекса фикстуры совпадает с исходным.

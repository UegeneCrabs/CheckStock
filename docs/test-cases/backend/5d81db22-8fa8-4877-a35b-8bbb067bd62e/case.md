---
allureid: 5d81db22-8fa8-4877-a35b-8bbb067bd62e
task: codex/type-policy-check
type: automated
---

# Полный аудит изолированного рабочего дерева

[План, критерий 4](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_working_tree](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Создать отдельный временный каталог.

## Входные данные

Создать `app/a.py`, `scripts/b.py`, `run.py` и `.githooks/check_type_policy.py` со строкой `def clean(value: int) -> int: return value`. Файл проверки в фикстуре служит только входом. Добавить посторонний файл `tests/ignored.py` со строкой `def ignored(): pass`.

## Шаги

1. Из корня фикстуры выполнить `python "<абсолютный путь к скрипту>"` без флагов и явных путей.
2. Зафиксировать код завершения, stdout и stderr.

## Ожидаемый результат

Код 0. В stdout только строка `0 type policy violations in 4 Python files.`. Stderr пуст.

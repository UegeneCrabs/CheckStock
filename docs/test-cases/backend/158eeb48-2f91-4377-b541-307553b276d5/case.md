---
allureid: 158eeb48-2f91-4377-b541-307553b276d5
task: codex/type-policy-check
type: manual
---

# Ручной запуск проверки через Makefile

[План, критерий 4](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

## Предусловия

GNU Make доступен. Выполнять команды из корня CheckStock.

## Входные данные

Текущий `Makefile` со стандартным значением переменной `PYTHON`.

## Шаги

Выполнить `make -n type-policy` и прочитать выведенную команду.

## Ожидаемый результат

Код 0. Команда Python указывает на `.githooks/check_type_policy.py` и запускает ручной аудит рабочего дерева без `--index` и `--changed-functions`.

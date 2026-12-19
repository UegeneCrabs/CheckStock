---
allureid: 1b9a7c3e-4a94-4116-816c-0c44dc9c538d
task: codex/type-policy-check
type: automated
---

# Хук останавливается при нарушении в изменённой функции

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../tests/test_pre_commit_hook.py), сценарий `test_type_policy_violation_blocks_commit` для этапа реализации.

## Предусловия

Git, Node.js и Python 3.13 доступны. В изолированном репозитории есть рабочие копии `pre-commit` и перенесённого скрипта. Записывать вызовы интерпретатора из хука. Запускать настоящую диагностику, а для `unittest` использовать контролируемый runner с отметкой в выводе.

## Входные данные

В HEAD `app/sample.py` содержит `def edited() -> int: return 1`. В индексе `def edited(): return 2`. На диске исправить тип возврата без обновления индекса.

## Шаги

Вызвать `git -c core.hooksPath=.githooks hook run pre-commit` без коммита. Сравнить аргументы интерпретатора, код и вывод хука.

## Ожидаемый результат

Код 1. Интерпретатор вызван один раз с аргументами `-B .githooks/check_type_policy.py --changed-functions`. Stdout содержит `app/sample.py:1:1: TP001 missing return type for function 'edited'`. Вызова `unittest` нет.

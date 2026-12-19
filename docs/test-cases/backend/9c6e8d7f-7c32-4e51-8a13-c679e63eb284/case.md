---
allureid: 9c6e8d7f-7c32-4e51-8a13-c679e63eb284
task: codex/agent-sdd-tdd
type: automated
---

# Git hook запускает полный unittest после успешной диагностики

[Исходный план](../../../tasks/codex/agent-sdd-tdd/plan.md) · [Уточнение, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#точки-запуска-проверки)

[Автотест test_successful_runner_allows_commit](../../../../tests/test_pre_commit_hook.py)

## Предусловия

Git, Node.js и Python 3.13 доступны. В изолированном Git-репозитории есть рабочие копии `pre-commit` и перенесённого скрипта. Вызовы интерпретатора из хука можно записать. Диагностика выполняется настоящим скриптом, а вместо полного `unittest` используется контролируемый runner, который печатает аргументы и возвращает 0.

## Входные данные

В HEAD `app/sample.py` содержит две функции:

~~~python
def edited() -> int:
    return 1

def legacy():
    return 3
~~~

В индексе изменить `return 1` на `return 2` в `edited`. Другие строки оставить прежними.

## Шаги

1. Вызвать `git -c core.hooksPath=.githooks hook run pre-commit` без создания коммита.
2. Проверить порядок вызовов и аргументы интерпретатора, stdout и код завершения.

## Ожидаемый результат

Код 0. Сначала интерпретатор получает `-B .githooks/check_type_policy.py --changed-functions`. Диагностика пропуска типа у `legacy` отсутствует. Затем интерпретатор получает `-B -m unittest discover -s .githooks -v` и `-m unittest discover -s tests -v`. Вывод контролируемого runner доступен пользователю.

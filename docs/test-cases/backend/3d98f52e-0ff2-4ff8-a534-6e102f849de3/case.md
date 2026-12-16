---
allureid: 3d98f52e-0ff2-4ff8-a534-6e102f849de3
task: codex/commit-pr-workflow
type: automated
---

# Ошибка frontend-линтера блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_frontend_lint_failure_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. npm и зависимости frontend доступны. Diff, Ruff и unittest настроены на успех.

## Входные данные

Коммит `C` поверх `B` меняет `frontend/src/example.ts`; настроенный frontend-линтер возвращает ненулевой код и сообщение о нарушении.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, вывод frontend-линтера и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом; выведена диагностика нарушения из `npm run lint`. На remote по-прежнему `B`.

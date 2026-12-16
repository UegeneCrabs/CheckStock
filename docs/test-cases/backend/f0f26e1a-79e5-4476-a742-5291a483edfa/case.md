---
allureid: f0f26e1a-79e5-4476-a742-5291a483edfa
task: codex/commit-pr-workflow
type: automated
---

# Успешные проверки разрешают push в Windows

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_successful_windows_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). Git for Windows; Python доступен в `.venv/Scripts/python.exe`; окружение содержит рабочие Node.js и npm. Контролируемые проверки ведут журнал, возвращают `0`.

## Входные данные

Удалённая `topic` на `B`; чистый коммит `C` поверх `B` меняет `scripts/example.py`.

## Шаги

1. В Windows выполнить `git push origin topic`.
2. Сверить вывод, журнал и SHA удалённой ветки.

## Ожидаемый результат

Push возвращает `0`, `topic` на remote указывает на `C`. В журнале видны успешные diff, Ruff lint и format-check, `npm run lint` и полный `unittest`. Ruff и `unittest` используют Python из Windows-окружения.

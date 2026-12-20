---
allureid: 2d362991-b0e2-40e6-ac16-0fb4d5e3cc91
task: codex/http-type-policy
type: automated
---

# Частичный индекс функции, импортов и псевдонима

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_partially_staged_route`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD записать `app/contracts.py` с `from fastapi import Response` и `Result = str | Response`. В `app/routes.py` импортировать `from app.contracts import Result`, взять `load` из заготовки Git и заменить его тип результата на `-> Result`. Индексировать только замену `"A"` на `"B"` в теле `load`. Затем на диске изменить `app/contracts.py` на `Result = str` и оставить это изменение вне индекса.

В `app/routes.py` на диске заменить импорт на `from fastapi.responses import JSONResponse as Result`, а тело на `return Result({"ok": True})`. Эти две правки также оставить вне индекса. `neighbor` не добавлять.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Сверить индексированные версии обоих файлов. Запустить `--changed-functions app/routes.py`, `--index app/routes.py` и полный аудит `app/routes.py` без флага снимка.

## Ожидаемый результат

Оба индексных запуска возвращают код 1 и по одной TP003, TP004 и TP005 в `app/routes.py`. Сводка каждого сообщает три нарушения в одном проверенном файле. На рабочем дереве код 0 и 0 нарушений в одном файле. Stderr пуст во всех вызовах.

---
allureid: bfa4f9f3-aaf3-4cd9-b5c2-7992b5fb3caa
task: codex/http-type-policy
type: automated
---

# Правка только определения псевдонима

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_alias_only`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD `app/contracts.py` содержит `from fastapi import Response` и `from fastapi.responses import HTMLResponse, JSONResponse` и строку `type Result = HTMLResponse | JSONResponse`. В `app/routes.py` импортировать `from app.contracts import Result` и объявить `@router.get("/item", response_model=None)` над `def load() -> Result: return JSONResponse({})`. Обновить в индексе только определение на `type Result = HTMLResponse | Response`.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app` и затем `--index app`. Сверить место единственной диагностики с использованием `Result` в сигнатуре.

## Ожидаемый результат

Код 0 и `0 type policy violations in 1 Python files.` для изменённых функций. Для полного индекса код 1 и одна TP003 в `app/routes.py`. Сводка сообщает одно нарушение в двух файлах. Stderr пуст во всех вызовах.

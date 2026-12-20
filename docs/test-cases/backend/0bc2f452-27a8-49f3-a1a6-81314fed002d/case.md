---
allureid: 0bc2f452-27a8-49f3-a1a6-81314fed002d
task: codex/http-type-policy
type: automated
---

# Правка только импорта результата

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_import_only`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD в `app/routes.py` добавить к общей заготовке `from fastapi.responses import JSONResponse as Result` и маршрут `@router.get("/item")` над `def load() -> Result: return JSONResponse({})`. Заменить импорт на `from fastapi import Response as Result` и добавить в индекс только это изменение. Сигнатуру и тело сохранить.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py` и затем `--index app/routes.py`. Сравнить коды и stdout.

## Ожидаемый результат

Режим изменённых функций возвращает код 0 и 0 нарушений в одном файле. Полный индекс возвращает код 1 с одной TP003 на `-> Result`. Stderr пуст во всех вызовах.

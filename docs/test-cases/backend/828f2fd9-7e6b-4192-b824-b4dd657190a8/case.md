---
allureid: 828f2fd9-7e6b-4192-b824-b4dd657190a8
task: codex/http-type-policy
type: automated
---

# Конкретный HTTP-ответ и входной Response

[Критерий 1 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp003--конкретный-тип-результата) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp003--тип-результата)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import Response

@router.get("/item")
def load(response: Response) -> JSONResponse:
    response.status_code = 201
    return JSONResponse({"ok": True}, status_code=201)
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

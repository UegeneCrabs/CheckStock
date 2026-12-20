---
allureid: 1cb16edb-1d5e-472c-af88-0206e841df56
task: codex/http-type-policy
type: automated
---

# Ограничение проверки возврата прямым вызовом

[Критерий 1 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp003--конкретный-тип-результата) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp003--тип-результата)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import Response as RawResponse

def make_result() -> RawResponse:
    return RawResponse(content="{}")

@router.get("/item")
def load() -> JSONResponse:
    return make_result()
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет ни у обработчика, ни у хелпера. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

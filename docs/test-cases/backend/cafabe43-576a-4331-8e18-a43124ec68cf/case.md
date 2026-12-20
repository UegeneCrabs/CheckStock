---
allureid: cafabe43-576a-4331-8e18-a43124ec68cf
task: codex/http-type-policy
type: automated
---

# Одноимённый декоратор get стороннего объекта

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

В `app/registry.py` записать:

~~~python
class Registry:
    def get(self, name: str):
        def register(handler):
            return handler
        return register
~~~

Проверяемый путь — только `app/routes.py`. Класс демонстрирует происхождение декоратора.

Фрагмент для `app/routes.py`.

~~~python
from app.registry import Registry
from fastapi import Response

registry = Registry()

@registry.get("/item")
def load(request: Request) -> Product | Response:
    return Response(content=request.query_params.get("article", ""))
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Код 0. Диагностик нет. Сводка сообщает `0 type policy violations in 1 Python files.`. Stderr пуст.

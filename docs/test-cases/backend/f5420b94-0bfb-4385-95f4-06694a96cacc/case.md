---
allureid: f5420b94-0bfb-4385-95f4-06694a96cacc
task: codex/http-type-policy
type: automated
---

# Обычная функция с признаками HTTP-нарушений

[Критерий 4 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#область-применения)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Any
from fastapi import Response

def helper(request: Request, value: Any, flag) -> Product | Response:
    request.query_params.get("article")
    return Response(content="ok")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

TP001 у `flag` и TP002 у `value`. HTTP-диагностик нет. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

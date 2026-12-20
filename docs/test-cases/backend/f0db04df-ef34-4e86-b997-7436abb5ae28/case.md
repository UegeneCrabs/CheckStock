---
allureid: f0db04df-ef34-4e86-b997-7436abb5ae28
task: codex/http-type-policy
type: automated
---

# Прямой возврат экземпляра базового Response

[Критерий 1 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp003--конкретный-тип-результата) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp003--тип-результата)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from fastapi import Response as RawResponse

@router.get("/item")
def load() -> JSONResponse:
    return RawResponse(content="{}")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP003 на вызове конструктора. Диагностики на аннотации нет. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

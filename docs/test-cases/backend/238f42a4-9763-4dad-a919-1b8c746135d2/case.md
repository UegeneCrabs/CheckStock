---
allureid: 238f42a4-9763-4dad-a919-1b8c746135d2
task: codex/http-type-policy
type: automated
---

# Объединение через typing.TypeAlias

[Критерий 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp005--объединение-возвратов-через-оператор-type) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp005--объединение-возвратов)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import TypeAlias as Alias, Union

Result: Alias = Union[Product, HTMLResponse]

@router.get("/item", response_model=None)
def load() -> Result:
    return Product(article="A")
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP005 у `Result` в сигнатуре. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

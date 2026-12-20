---
allureid: b510cb69-5c71-4ce9-af48-0fffd33087a9
task: codex/http-type-policy
type: automated
---

# Прямое объединение через Optional

[Критерий 3 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#tp005--объединение-возвратов-через-оператор-type) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#tp005--объединение-возвратов)

[Автотест `test_http_policy`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13 и изолированный временный каталог. В `app/routes.py` использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и добавить приведённый фрагмент после неё. CLI запускается из корня фикстуры. Приложение и внешние сервисы для статической проверки не запускаются.

## Входные данные

Фрагмент для `app/routes.py`.

~~~python
from typing import Optional

@router.get("/item")
def load() -> Optional[Product]:
    return None
~~~

## Шаги

1. Запустить `python -B <путь к скрипту> app/routes.py`.
2. Сверить код завершения, диагностические строки и сводку в stdout. Проверить stderr.

## Ожидаемый результат

Одна TP005 у аннотации возврата. Код 1. Сводка учитывает ровно перечисленные диагностики в одном файле, stderr пуст.

---
allureid: bef57f33-bb02-4d94-89c8-90b6f5e99538
task: codex/type-policy-check
type: automated
---

# Изменённая функция, нетронутый сосед и контекст модуля

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_body_resolves_module_types` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git.

## Входные данные

`app/sample.py` в HEAD.

~~~python
from pydantic import BaseModel, TypeAdapter
from typing import Any as Wide

Alias = Wide

class Payload(BaseModel):
    value: dict[str, Wide]

def untouched(value: int):
    return value

def edited(value) -> Alias:
    local_value: dict[str, Wide] = {}
    adapter = TypeAdapter(dict[str, Wide])
    return value
~~~

В индексе заменить только последнюю строку на `    return value + 1`.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 1. В stdout ровно две диагностики. Stderr пуст.

~~~text
app/sample.py:12:12: TP001 missing type for parameter 'value'
app/sample.py:12:22: TP002 forbidden type 'Any'
~~~

Поле DTO, локальная переменная и аргумент `TypeAdapter` проходят. `untouched` остаётся вне выборки.

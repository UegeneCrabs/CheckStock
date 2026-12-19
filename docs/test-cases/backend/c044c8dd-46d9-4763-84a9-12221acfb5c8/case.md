---
allureid: c044c8dd-46d9-4763-84a9-12221acfb5c8
task: codex/type-policy-check
type: automated
---

# Псевдоним из другого модуля проекта

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-запрещённых-типов-в-сигнатурах)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_project_type_alias_uses_selected_snapshot` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Создать отдельный временный Git-репозиторий. Использовать локальную тестовую идентификацию Git для создания HEAD.

## Входные данные

В HEAD и индексе `app/__init__.py` пуст, а `app/types.py` содержит следующий код.

~~~python
from collections.abc import Mapping
from typing import TypeAlias

Row: TypeAlias = Mapping[str, int]
~~~

В `app/consumer.py` сохранить пример ниже. В HEAD последняя строка использует `return row`. В индекс добавить изменение только тела функции, заменив строку на `    return None`.

~~~python
from app.types import Row as Imported

def load(row: "Imported") -> Imported | None:
    return row
~~~

На диске заменить `Row: TypeAlias = Mapping[str, int]` на `Row: TypeAlias = tuple[str, int]`, оставив в индексе исходный псевдоним.

## Шаги

Запустить скрипт без флагов, с `--index` и с `--changed-functions` из корня фикстуры. Зафиксировать коды, stdout и stderr.

## Ожидаемый результат

На рабочем дереве код 0 и диагностик нет. В обоих индексных режимах код 1 и ровно две диагностики в stdout. Stderr пуст во всех режимах.

~~~text
app/consumer.py:3:15: TP002 forbidden type 'Mapping'
app/consumer.py:3:30: TP002 forbidden type 'Mapping'
~~~

Строка объявления псевдонима не даёт TP002. Раскрытие импорта использует версию модуля из того же снимка, что и сигнатура.

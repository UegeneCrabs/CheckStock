---
allureid: 4c33f123-a785-44a3-889b-c77dca3cfee6
task: codex/type-policy-check
type: automated
---

# TP002 в сигнатуре на разных снимках одного файла

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_snapshot_mapping](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Создать отдельный временный Git-репозиторий вне CheckStock.

## Входные данные

Исходный вариант `src/a.py`.

~~~python
from pydantic import JsonValue, TypeAdapter

class Payload:
    row: dict[str, JsonValue]

adapter = TypeAdapter(dict[str, JsonValue])

def read(row: list[dict[str, JsonValue]]) -> None:
    local: dict[str, JsonValue] = {}
~~~

В допустимом варианте заменить только `read(row: list[dict[str, JsonValue]])` на `read(row: list[Payload])`.

## Шаги

1. Добавить в индекс исходный вариант. Записать допустимый на диск без повторного добавления.
2. Выполнить `python "<путь к скрипту>" src/a.py` и `python "<путь к скрипту>" --index src/a.py`. Зафиксировать коды, stdout и stderr.
3. Добавить допустимый вариант в индекс, восстановить исходный только на диске и повторить оба вызова.

## Ожидаемый результат

В первом прогоне диск возвращает 0, индекс 1. Во втором диск возвращает 1, индекс 0. Для допустимого снимка stdout содержит только `0 type policy violations in 1 Python files.`. Для исходного снимка stdout содержит ровно две диагностики `TP002 forbidden type 'JsonValue'` и `TP002 forbidden type 'dict'`, обе на `src/a.py:8:15`, и сводку о двух нарушениях в одном файле. Поле `Payload.row`, локальный словарь и аргумент `TypeAdapter` проходят в обоих снимках. Stderr пуст во всех вызовах.

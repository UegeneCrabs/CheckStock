---
allureid: 1ad27411-99f4-4e67-8db9-0e441b77a9a1
task: codex/type-policy-check
type: automated
---

# Цепочка псевдонимов в сигнатуре

[Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_aliases](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Передать текст `sample.py` как байты UTF-8 без начального перевода строки.

```python
Raw = dict[str, int]
Alias = Raw
field: Alias

def load(data: Alias) -> None: ...
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

Одна TP002 для `dict` на начале аннотации `data`.

```text
(5, 15, "TP002 forbidden type 'dict'")
```

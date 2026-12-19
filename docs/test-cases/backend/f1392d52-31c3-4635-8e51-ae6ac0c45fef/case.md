---
allureid: f1392d52-31c3-4635-8e51-ae6ac0c45fef
task: codex/type-policy-check
type: automated
---

# Запрещённая аннотация получателя

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_annotated_receiver](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Из корня CheckStock открыть Python 3.13 из `.venv`. Импортировать `Path` из `pathlib` и загрузить `.githooks/check_type_policy.py` по пути файла, чтобы вызвать `type_diagnostics`.

## Входные данные

Текст `sample.py` начинается с первой строки блока. Передать его как `source` в UTF-8 без начального перевода строки.

```python
class C:
    def read(self: Any) -> None: pass
```

## Шаги

1. Вычислить `sorted(type_diagnostics(Path("sample.py"), source))` без исполнения примера.
2. Сравнить весь список троек. Номер строки начинается с единицы, смещение в байтах с нуля.

## Ожидаемый результат

TP002 у Any. Исключение для первого параметра касается только TP001.

```text
(2, 19, "TP002 forbidden type 'Any'")
```

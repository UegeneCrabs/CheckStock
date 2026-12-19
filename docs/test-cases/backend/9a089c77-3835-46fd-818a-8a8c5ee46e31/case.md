---
allureid: 9a089c77-3835-46fd-818a-8a8c5ee46e31
task: codex/type-policy-check
type: automated
---

# Изменение только декоратора

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_decorator` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

`app/sample.py` в HEAD:

~~~python
class Example:
    @registry.register("before")
    def load(self, key: str):
        return key
~~~

В индексе заменить `"before"` на `"after"` только в декораторе.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions`.

## Ожидаемый результат

Код 1. Единственная диагностика в stdout — `app/sample.py:3:5: TP001 missing return type for function 'load'`. Stderr пуст.

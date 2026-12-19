---
allureid: b11aff09-56b0-46f7-a23e-4244cb7e8013
task: codex/type-policy-check
type: automated
---

# Частичный индекс и три режима аудита

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_use_partial_index` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

`app/sample.py` в HEAD содержит:

~~~python
def edited() -> int:
    return 1

def legacy():
    return 3
~~~

На первом шаге в индексированной версии `edited` теряет `-> int` и возвращает 2, а `legacy` совпадает с HEAD. На диске `edited` возвращает 2 с `-> int`, а `legacy` также получает `-> int`.

## Шаги

1. Из корня фикстуры выполнить `python "<абсолютный путь к скрипту>" --changed-functions`.
2. Добавить в индекс версию файла, в которой `edited` сохраняет `-> int` и возвращает 2, а `legacy` совпадает с HEAD. Вернуть исправленный вариант `legacy` на диск без повторного добавления.
3. Из корня фикстуры повторить `--changed-functions`. Отдельно выполнить `python "<абсолютный путь к скрипту>" --index app/sample.py` и `python "<абсолютный путь к скрипту>" app/sample.py`.

## Ожидаемый результат

В первом запуске код 1 и единственная диагностика `app/sample.py:1:1: TP001 missing return type for function 'edited'` в stdout. Со второго снимка код 0 в `--changed-functions`, код 1 в `--index` с единственной TP001 для `legacy` на строке 4 и код 0 при аудите рабочего дерева. В успешных запусках диагностик нет. Stderr пуст во всех запусках.

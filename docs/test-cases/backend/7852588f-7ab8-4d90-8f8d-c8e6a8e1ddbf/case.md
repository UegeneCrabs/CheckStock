---
allureid: 7852588f-7ab8-4d90-8f8d-c8e6a8e1ddbf
task: codex/type-policy-check
type: automated
---

# Синтаксическая ошибка среди отобранных файлов

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_functions_syntax_error_takes_priority` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

В HEAD сохранить `app/a.py` и `app/b.py`, в обоих строку `def valid() -> int: return 1`. Добавить в индекс `app/a.py` со строкой `def broken(` и `app/b.py` со строкой `def valid(): return 2`. В рабочей копии вернуть обе корректные версии из HEAD без обновления индекса.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions` и записать stdout, stderr и код завершения.

## Ожидаемый результат

Код 2. Stderr указывает на ошибку разбора `app/a.py`. В stdout есть `app/b.py:1:1: TP001 missing return type for function 'valid'`.

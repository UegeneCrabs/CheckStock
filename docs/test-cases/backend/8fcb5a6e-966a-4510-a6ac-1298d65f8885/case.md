---
allureid: 8fcb5a6e-966a-4510-a6ac-1298d65f8885
task: codex/type-policy-check
type: automated
---

# Новые файлы в стандартной области

[План, критерий 2](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../.githooks/test_check_type_policy.py), сценарий `test_changed_new_files_and_default_paths` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном Git-репозитории вне CheckStock. Для создания HEAD использовать локальную для этого репозитория тестовую идентификацию Git. Все правки в индексе относятся только к фикстуре.

## Входные данные

Создать HEAD с одним `README.md`. Добавить в индекс файлы `app/sub/new.py`, `scripts/new.py`, `run.py`, `.githooks/check_type_policy.py`, `.githooks/helper.py`, `tests/new.py` и `app/notes.txt`. В каждом записать

~~~python
def first():
    pass

async def second():
    pass
~~~

Проверяемый скрипт запустить по абсолютному пути из CheckStock. Одноимённый файл в фикстуре служит только входом проверки.

## Шаги

Запустить `python "<абсолютный путь к .githooks/check_type_policy.py>" --changed-functions` со стандартной областью.

## Ожидаемый результат

Код 1. В stdout восемь TP001: по одной для `first` на строке 1, столбце 1 и `second` на строке 4, столбце 1 в каждом из четырёх целевых Python-файлов. Диагностик из `.githooks/helper.py`, `tests/new.py` и `app/notes.txt` нет. Stderr пуст.

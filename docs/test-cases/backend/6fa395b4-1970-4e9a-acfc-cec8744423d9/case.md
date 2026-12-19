---
allureid: 6fa395b4-1970-4e9a-acfc-cec8744423d9
task: codex/type-policy-check
type: automated
---

# Неразрешённый конфликт Python-файла

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_unmerged_file](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

В отдельном временном Git-репозитории подготовить конфликт двух версий `app/a.py` в разных ветках. Перед запуском подтвердить стадии 2 и 3 через `git ls-files -u`.

## Шаги

1. С подготовленным конфликтом выполнить `python "<путь к скрипту>" --index app`.
2. Из того же репозитория запустить `python "<путь к скрипту>" --changed-functions`.
3. Зафиксировать код завершения, stdout и stderr обоих вызовов.

## Ожидаемый результат

Оба вызова завершаются кодом 2. В `--changed-functions` stderr указывает на конфликт `app/a.py` и успешной сводки нет. В полном индексном аудите сводка и частичные результаты отсутствуют.

Для `--index` поток stdout пуст.

Для `--index` в stderr ожидается следующее сообщение.

`Cannot check the Git index: Unmerged Python file in the Git index: app/a.py`

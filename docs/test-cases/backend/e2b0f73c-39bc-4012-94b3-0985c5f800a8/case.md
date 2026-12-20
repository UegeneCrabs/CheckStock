---
allureid: e2b0f73c-39bc-4012-94b3-0985c5f800a8
task: codex/type-policy-check
type: automated
---

# Индекс недоступен

[План, критерий 1](../../../tasks/codex/type-policy-check/plan.md) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md)

[Автотест test_unavailable_index](../../../../.githooks/test_check_type_policy.py)

## Предусловия

Использовать Python 3.13 из `.venv` и абсолютный путь к `.githooks/check_type_policy.py`. Работать в отдельном временном каталоге за пределами проекта. Все пути данных отсчитывать от него.

## Входные данные

Выбрать каталог вне любого Git-репозитория, без переменных Git, указывающих на чужую рабочую копию. Git установлен. Создать `app/a.py` с `x: int`.

## Шаги

1. Из указанного каталога выполнить `python "<путь к скрипту>" --index app`.
2. Из него же запустить `python "<путь к скрипту>" --changed-functions`.
3. Зафиксировать код завершения, stdout и stderr обоих вызовов.

## Ожидаемый результат

Оба запуска завершаются кодом 2 без успешной сводки по файлам на диске. В `--changed-functions` stderr сообщает о сбое Git.

Для `--index` поток stdout пуст.

Для `--index` в stderr ожидается следующее сообщение.

Содержит `Cannot check the Git index:` и причину сбоя Git. Допустимо собственное сообщение Git.

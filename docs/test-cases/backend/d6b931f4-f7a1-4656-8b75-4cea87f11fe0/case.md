---
allureid: d6b931f4-f7a1-4656-8b75-4cea87f11fe0
task: codex/http-type-policy
type: automated
---

# Перенос Python-файла без правок

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_renamed_route_file`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD сохранить `app/routes.py` с одним `load` из заготовки Git. Переместить файл командой `git mv app/routes.py app/moved.py` в изолированном Git-репозитории, сохранив байты.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app`. Для контроля запустить `--index app`.

## Ожидаемый результат

Код 0 в изменённых функциях. В режиме изменённых функций `0 type policy violations in 0 Python files.`. В полном индексе код 1, TP003, TP004 и TP005 в `app/moved.py`, сводка сообщает три нарушения в одном файле. Stderr пуст во всех вызовах.

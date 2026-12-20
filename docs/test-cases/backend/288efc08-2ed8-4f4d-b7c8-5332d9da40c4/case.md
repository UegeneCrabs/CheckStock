---
allureid: 288efc08-2ed8-4f4d-b7c8-5332d9da40c4
task: codex/http-type-policy
type: automated
---

# Неразбираемый файл в индексе при наличии HTTP-нарушений

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_syntax_error_with_http_violations`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD зафиксировать `app/broken.py` со строкой `def valid() -> None: pass` и `app/routes.py` с одним `load` из заготовки Git. В индекс добавить `def broken(` в первом файле и замену `"A"` на `"B"` в теле `load` во втором файле. На диске восстановить корректный `app/broken.py` без обновления индекса.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app`. Записать код, stdout и stderr.

## Ожидаемый результат

Код 2. Stderr сообщает об ошибке разбора `app/broken.py`. Stdout сохраняет TP003, TP004 и TP005 для `load` и сводку из трёх нарушений в двух файлах. Ошибка разбора имеет приоритет в коде завершения.

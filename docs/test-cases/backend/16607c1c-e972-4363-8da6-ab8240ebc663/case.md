---
allureid: 16607c1c-e972-4363-8da6-ab8240ebc663
task: codex/type-policy-check
type: manual
---

# Диагностика сигнатур enrich и add

[План, критерий 3](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Контракт TP002](../../../tasks/codex/type-policy-check/plan.md#контракт-tp002) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-запрещённых-типов-в-сигнатурах)

## Предусловия

Python 3.13 из `.venv` CheckStock и перенесённый диагностический скрипт.

## Входные данные

Сохранить копию `app/agents/catalog_fields.py` из рабочей копии до изменения `enrich` и её вложенной `add`. Тип результата отсутствует у обеих функций. Исходная аннотация `fields` имеет вид `list[MutableMapping[str, str]]`. Записать номера строк `def enrich` и `def add` в сохранённой копии.

## Шаги

1. Выполнить `python .githooks/check_type_policy.py "<путь сохранённой копии>"` из корня CheckStock. Записать потоки вывода и код.
2. После исправления повторить команду для `app/agents/catalog_fields.py` и сверить сигнатуры `enrich` и `add`.

## Ожидаемый результат

На исходном файле код 1. В stdout ровно три диагностики.

- `TP001 missing return type for function 'enrich'` на объявлении `enrich`, столбец 1.
- `TP002 forbidden type 'MutableMapping'` на той же строке, столбец 31, где начинается аннотация `list[MutableMapping[str, str]]`.
- `TP001 missing return type for function 'add'` на объявлении `add`, столбец 5.

На исправленном файле код 0. У `add` указан `-> None`, а у параметра `fields` и результата `enrich` указан `list[GuideField]`. Stderr пуст в обоих запусках.

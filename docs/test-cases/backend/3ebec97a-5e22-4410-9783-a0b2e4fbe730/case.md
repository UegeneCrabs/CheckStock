---
allureid: 3ebec97a-5e22-4410-9783-a0b2e4fbe730
task: codex/yandex-unit-economics-toggle
type: automated
---

# B19 · API настроек ЯМ возвращает сохранённые параметры кабинета (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Подготовить кабинет S с сохранённым `company_commission_percent: 3` и доступным товаром SKU. Использовать активный аккаунт A с доступом к настройкам S.

## Данные

A назначен. `GET M/settings/S?scheme=FBY` при сохранённой комиссии `3`.

## Шаги

1. От имени A выполнить `GET M/settings/S?scheme=FBY` на FastAPI.
2. Проверить поля ответа и сохранённое значение.

## Ожидаемый результат

Ответ `200` с `application/json`, `ok: true`, `article: ""`, `scheme: "FBY"`, полями `revision`, `overrides`, `values`, `origins` и `articles`. В `values.company_commission_percent` и `overrides.company_commission_percent` возвращается `3`. Заголовок `Location` отсутствует.

---
allureid: 091de6ce-99f5-451c-91b6-941b9b11b689
task: codex/yandex-unit-economics-toggle
type: automated
---

# B18 · API истории ЯМ возвращает данные товара (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Зафиксировать дату приложения в Москве `2026-10-04`. Подготовить сохранённую запись экономики FBY для SKU за `2026-10-02` с известной ценой. Использовать сессию A с доступом к SKU.

## Данные

A назначен. `GET M/economics-history/S/SKU?scheme=FBY`.

## Шаги

1. Выполнить `GET M/economics-history/S/SKU?scheme=FBY` на FastAPI.
2. Сравнить даты и значения истории с тестовой записью.

## Ожидаемый результат

Ответ `200` с `application/json`, `ok: true`, `scheme: "FBY"`, полями `history`, `chart`, `today` и `audit`. История содержит подготовленный снимок SKU за заданную дату. Заголовок `Location` отсутствует.

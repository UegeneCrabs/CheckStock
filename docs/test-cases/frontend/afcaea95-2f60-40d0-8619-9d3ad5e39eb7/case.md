---
allureid: afcaea95-2f60-40d0-8619-9d3ad5e39eb7
task: codex/feature-toggle-redirect
type: automated
---

# FE03 · Шапка React открывает юнит-экономику Ozon напрямую на FastAPI (КП2, КП3, Р4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-economics-redirect.spec.ts).

## Предусловия

A назначен на флаг, B не назначен. Оба вошли на обоих доменах в независимых контекстах. Начальная страница каждого — React `/stock`.

## Данные

Ссылка «Юнит-экономика 1С» → «Ozon», абсолютный адрес `L/sales/unit-economics-1c/ozon?ui=legacy`.

## Шаги

1. У A и B проверить `href` пункта Ozon, нажать на него и проследить первую навигацию документа.
2. У каждого нажать «Назад» и «Вперёд», затем обновить страницу FastAPI.

## Ожидаемый результат

Оба пользователя переходят сразу на FastAPI `P?ui=legacy`, где доступен рабочий шаблон юнит-экономики Ozon. Для A назначение не вызывает переход на React. «Назад» возвращает на React `/stock`, «Вперёд» и обновление снова показывают FastAPI.

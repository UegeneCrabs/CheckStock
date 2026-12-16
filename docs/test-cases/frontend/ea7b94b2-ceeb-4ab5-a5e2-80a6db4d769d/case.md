---
allureid: ea7b94b2-ceeb-4ab5-a5e2-80a6db4d769d
task: codex/feature-toggle-redirect
type: automated
---

# FI02 · Выключенный флаг отправляет прямую ссылку React на FastAPI (КП2, КП3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../frontend/tests/integration/ozon-economics-redirect.test.tsx).

## Предусловия

Фикстура подтверждает сессию B в React и возвращает `false` для флага. Адрес FastAPI настроен.

## Данные

Прямой URL React `P?Q#details`.

## Шаги

1. Открыть прямой URL и дождаться ответа флагов.
2. Проверить запрошенный адрес междоменного перехода.

## Ожидаемый результат

Запрошен адрес `https://legacy.example.test` + `P` с исходными параметрами `Q`, дополнительным `ui=legacy` и фрагментом `#details`. Страница Ozon в React не появляется.

---
allureid: 322169f6-8647-4171-bff5-d61f6a3a8f2d
task: codex/yandex-unit-economics-toggle
type: automated
---

# V02 · Выключенный флаг вызывает замену адреса с одним ui=legacy (AC3)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-redirect.test.tsx).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Задать нестандартный `VITE_CHECKSTOCK_LEGACY_ORIGIN`. Контролировать браузерную границу внешней навигации средствами теста.

## Данные

Сессия B подтверждена, флаг `false`. Прямой `P?Q&ui=react&ui=old#details`.

## Шаги

1. Открыть на React `P?Q&ui=react&ui=old#details`.
2. Вернуть `200` персонального API с `enabled: false` для ключа ЯМ.
3. Зафиксировать тип навигации и разобрать её целевой URL.

## Ожидаемый результат

Происходит одна замена адреса через `location.replace` на настроенный FastAPI-origin и точный путь P. Сохраняются фрагмент `#details` и все пары Q, включая оба значения `tag` в исходном порядке и пустое значение. Среди параметров `ui` остаётся только `ui=legacy`.

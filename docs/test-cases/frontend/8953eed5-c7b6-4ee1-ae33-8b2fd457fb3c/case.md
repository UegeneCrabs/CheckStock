---
allureid: 8953eed5-c7b6-4ee1-ae33-8b2fd457fb3c
task: codex/yandex-unit-economics-toggle
type: automated
---

# V03 · Отсутствие ключа ЯМ возвращает пользователя на FastAPI (AC3)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-redirect.test.tsx).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Использовать валидный ответ API без ключа ЯМ. Включить ключ Ozon или контрольный флаг в ответе, чтобы проверить отсутствие влияния соседнего ключа.

## Данные

Сессия B подтверждена. Персональный API даёт `200` с чужим ключом `true`, без ключа ЯМ.

## Шаги

1. Открыть `React + P?Q#details` как B.
2. Завершить чтение персональных флагов подготовленным ответом.
3. Зафиксировать внешнюю навигацию и конечный адрес.

## Ожидаемый результат

React заменяет текущий адрес на `FastAPI + P` с теми же парами Q, фрагментом `#details` и одним `ui=legacy`. Заглушка ЯМ не появляется.

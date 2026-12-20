---
allureid: 96ae676a-cc9a-429f-b224-05726c86489a
task: codex/feature-toggle-redirect
type: automated
---

# BE07 · Режим data=1 сохраняет валидацию периода (КП1, КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

A авторизован и имеет доступ к Ozon. Флаг назначен A, React-origin настроен.

## Данные

GET `P?data=1&period_days=bad`.

## Шаги

1. Выполнить запрос с недопустимым периодом, отключив автопереход.
2. Проверить статус, формат и код ошибки.

## Ожидаемый результат

Статус `422`, ответ JSON с `detail: "invalid_period"`, заголовка `Location` нет.

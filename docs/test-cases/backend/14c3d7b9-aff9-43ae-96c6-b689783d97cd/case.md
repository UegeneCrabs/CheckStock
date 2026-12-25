---
allureid: 14c3d7b9-aff9-43ae-96c6-b689783d97cd
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B06 · Ограничение `economics_preview` для Ozon

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Активный пользователь имеет доступ к кабинету с данными Ozon. Имеются обе штатные сессии. Состояние персональной настройки проверяется действующим механизмом флагов.

## Вход и шаги

1. Выключить `economics_preview`, включить персональный флаг React-юнитки. Вызвать новые `products` и `turnover` прямым путём и через React-прокси.
2. Включить `economics_preview`, выключить персональный флаг. Повторить вызовы с теми же сессиями и параметрами.

## Ожидаемый результат

- При выключенном preview все четыре вызова дают JSON-ошибку `404` с `Cache-Control: private, no-store`. Данные Ozon отсутствуют.
- При включённом preview все четыре вызова дают `200` и содержат данные доступного кабинета. Персональный выбор версии React-страницы не требуется для использования общих GET.

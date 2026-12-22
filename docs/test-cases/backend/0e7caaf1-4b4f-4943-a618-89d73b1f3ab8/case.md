---
allureid: 0e7caaf1-4b4f-4943-a618-89d73b1f3ab8
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D05 · Устаревшая ревизия не перезаписывает настройки

[КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Редактор имеет доступ к `alpha/SKU`. В БД уже сохранена ревизия 4 с `commission_percent: 7`, `loss_percent: 0`. Записать контрольные `payload_json` и число записей аудита.

## Входные данные

`PUT /api/unit-economics-1c/yandex-market/settings/alpha?article=SKU` с `{"scheme":"FBY","revision":3,"values":{"loss_percent":15}}`.

## Шаги

Выполнить запрос с устаревшей ревизией. Получить актуальные настройки и сверить значения и аудит с контролем.

## Ожидаемый результат

PUT возвращает `409` с действующим сообщением о конфликте. Повторный GET показывает ревизию 4 и потери `0`. Содержимое `payload_json` и число записей аудита совпадают с контрольным снимком.

Автотест — [`test_settings_conflict`](../../../../tests/web/routers/test_yandex_economics_dto.py).

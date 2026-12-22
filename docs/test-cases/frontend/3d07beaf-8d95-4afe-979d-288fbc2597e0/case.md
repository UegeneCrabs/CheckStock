---
allureid: 3d07beaf-8d95-4afe-979d-288fbc2597e0
task: codex/ozon-new-product-storage-margin
type: automated
---

# К6, К9 · React · ответ без новых полей

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../frontend/tests/integration/ozon-storage.test.tsx#L159)

## Предусловия

Открыта React-карточка активного X. В «Параметрах» включить «Прибыль», «Факт. маржа» и заказы. Доступны мышь и клавиатура. Подготовить локальный ответ истории с неделей сравнения.

## Входные данные

У X `storage.snapshot.per_unit=6`, отсутствуют `storage.fbs_only_zero` и `storage_fbs_only_zero`. В истории за 7 дней опущен `storage_estimated`, при `logistics_estimated=true` известны 648 ₽ и 32,4%.

## Шаги

1. Открыть подробный расчёт, изменить цену и дождаться ответа без нового флага.
2. Открыть график, навести указатель и клавишей Tab перевести фокус на область нужной даты.

## Ожидаемый результат

Карточка и график открываются. В Юните остаётся 6 ₽ без пометки средней. Видны 648 ₽ и 32,4%, пометка относится только к логистике. Нет ошибки загрузки или подмены на ноль.

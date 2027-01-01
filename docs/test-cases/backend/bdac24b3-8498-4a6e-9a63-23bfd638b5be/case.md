---
allureid: bdac24b3-8498-4a6e-9a63-23bfd638b5be
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · Недоступен cpo_all

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

Снимок `all_products` принят с `cpo_all` в `unavailable_kinds`, собственная сумма и U есть. Поместить U только в `cpo_all`. Остальные обязательные виды доступны, `over_expenses=0`. Использовать вход нормализатора до отбора пригодных данных.

## Шаги

1. Сначала рассчитать A за D при доступных видах и U того же вида.
2. Указать недоступность одного вида, сохранив факты. Проверить расчёт напрямую и с `defaults`.

## Ожидаемый результат

В контроле прибыль 4 547,12 ₽. В обоих вариантах рекламы вид имеет `partial` с известной частью. Только после отметки недоступности у A в расчёте `advertising_spend=null`, `advertising_partial` в `issues`, пропуск рекламного расхода в `missing`. Прибыль, маржа и ROI отсутствуют, дата не включена в прибыль.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `bdac24b3-8498-4a6e-9a63-23bfd638b5be`

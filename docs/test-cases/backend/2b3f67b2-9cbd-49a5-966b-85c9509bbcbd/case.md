---
allureid: 2b3f67b2-9cbd-49a5-966b-85c9509bbcbd
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К5 · Перерасход CPO

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

В `selected` есть `overExpenses=10`, собственные строки A и U в CPC. Остальные отчёты полны. Все строки расходов A в отчёте сохранены, запасного итога нет.

## Шаги

1. Принять отчёт выбранных товаров с перерасходом за D…D.
2. Запросить полный ответ за D и сопоставить дневную диагностику с корректировками кабинета.

## Ожидаемый результат

`cpo_selected` и `cpo_combo` недоступны для полного расчёта. Нет маржи, прибыли и ROI, есть пропуск рекламы. В `adjustments` исходного окна отражены 10 ₽ `over_expenses`. Они не прибавлены к расходу A и к 59,94 ₽ без артикула.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `2b3f67b2-9cbd-49a5-966b-85c9509bbcbd`

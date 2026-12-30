---
allureid: 6adf69be-89dc-47cf-af37-250899d9a4d3
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Временное ограничение окном

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4, 5

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Начать с ширины области более 1220 px, сохранено 800, подробности включены. Измерять реальную ширину W при каждом переходе.

## Шаги

Изменять только ширину окна в указанном порядке. Проверять ключ, границы, положение карточки и ручку на каждом шаге.

## Ожидаемый результат

Сначала 800 px, при 1051 справа W − 420 с ручкой. При 1050 карточка под панелью над таблицей на всю область, без ручки и правого резерва. При возврате 800 px с ручкой. Ключ всегда 800, товар и подробности прежние.

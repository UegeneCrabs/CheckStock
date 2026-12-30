---
allureid: 9c263378-80a1-4796-a23c-45a1b72c7271
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Исходная ширина без настройки

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4, 5

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Ключ отсутствует. Область позволяет оставить 420 px рядом с каждой ожидаемой шириной.

## Шаги

Открыть карточку при 1051 px и последовательно расширять окно без ручного выбора. Сравнить ширину и отступ.

## Ожидаемый результат

Ширина и резерв составляют 520, 526,5 и 550 CSS px соответственно с учётом округления браузера. Изменение окна не создаёт пользовательское предпочтение.

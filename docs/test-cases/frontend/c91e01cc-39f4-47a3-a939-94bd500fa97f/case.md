---
allureid: c91e01cc-39f4-47a3-a939-94bd500fa97f
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Хранилище недоступно при чтении

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Окно 1440 px. В стенде запретить чтение настройки до открытия страницы.

## Шаги

Открыть товар, перетащить до 610 px и нажать ArrowRight на ручке. Закрыть карточку.

## Ожидаемый результат

Начало 550 px, затем 610 и 594 px с соответствующим резервом. Карточка открывается и закрывается без сбоя. Восстановление после перезагрузки не требуется.

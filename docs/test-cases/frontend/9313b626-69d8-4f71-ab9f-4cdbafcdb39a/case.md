---
allureid: 9313b626-69d8-4f71-ab9f-4cdbafcdb39a
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Два независимых экземпляра и очистка

[План · R5](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/integration/drawer-resize.test.tsx)

## Предусловия

Использовать тестовый стенд ЯМ с измеримой .ue1c-page и журналом записей localStorage. Штатный ключ — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Входные данные

Стенд с двумя .ue1c-page по 1200 px, разные ключи A и B со значениями 560 и 620. Учёт активных ResizeObserver и обработчиков resize.

## Шаги

На A нажать ArrowLeft. Сузить только контейнер B до 980 px без window.resize. Снять A, изменить размеры окна и вернуть B к 1200 px. Снять B.

## Ожидаемый результат

Сначала A=576, B=620. Затем B=560 при сохранённых 620. У снятой A удалён --economics-panel, наблюдение и слушатель прекращены, новых записей нет. B возвращается к 620. После снятия B число подписок исходное, оба ключа независимы.

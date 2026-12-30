---
allureid: 0e7e2e2f-e9e1-47d6-83d2-0cb8078dffca
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Одна история на двух вкладках Ozon

[План · R2](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

## Предусловия

Открыть React Ozon без флага макета. Все ответы API подменить, записывать запросы, исключить реальные операции.

## Входные данные

GOGOL/A-17, пустые настройки графика. За 14 дней вернуть две точки в разные даты, за 7 — одну.

## Шаги

Открыть «Экономика», затем «История». Изменить период на 7 дней, раскрыть «Данные по дням» и вернуться.

## Ожидаемый результат

GET /history для store=GOGOL и article=A-17 выполняется с days=14, затем days=7. Смена вкладки не дублирует чтение. Видны один график и соответствующая выбранному периоду строка. Выбор сохраняется при возврате.

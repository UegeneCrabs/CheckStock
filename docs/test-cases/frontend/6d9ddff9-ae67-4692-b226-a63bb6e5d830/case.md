---
allureid: 6d9ddff9-ae67-4692-b226-a63bb6e5d830
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Нулевой минимум Ozon

[План Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#компактный-react-калькулятор-ozon) · [Сценарии Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#компактный-react-калькулятор-ozon) · [Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

Критерии приёмки — OZ-C4.

## Предусловия

Тестовая сессия с включённым React-интерфейсом Ozon и доступом к магазину GOGOL. Артикул A-17, при отсутствии других данных в кейсе. Подменить ответы API и записывать запросы. Суффиксы маршрутов ниже относятся к префиксу /static/checkstock-ui/api/unit-economics-1c/ozon. Использовать только тестовые ответы для записи цены.

## Входные данные

`GET /prices/limits` отвечает `price=1000, min_price=0, currency='RUB'`.

## Шаги

1. Раскрыть блок минимальной цены и дождаться ответа.
2. Проверить подпись, начальное значение и фокусируемость нового минимума. Ввести `500`, затем закрыть раскрываемый блок.

## Ожидаемый результат

- Подпись минимума — «Не задан». Поле «Новый минимум, ₽» пустое, доступно для редактирования и принимает 500. Сам ввод и сворачивание не вызывают предпросмотр или подтверждение.

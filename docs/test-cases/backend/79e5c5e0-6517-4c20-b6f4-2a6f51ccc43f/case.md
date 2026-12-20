---
allureid: 79e5c5e0-6517-4c20-b6f4-2a6f51ccc43f
task: codex/yandex-unit-economics-toggle
type: automated
---

# B22 · Юнит-экономика Ozon сохраняет свой маршрут и назначение (AC1, AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). React-origin настроен. A и B имеют доступ к обеим площадкам и независимые FastAPI-сессии. Если сборка содержит `redirect_ozon_economics_to_react`, через действующий API назначить его только B и проверить персональные значения обоих ключей. Иначе пропустить условную часть и записать причину.

## Данные

У A включён только ЯМ. При наличии флага Ozon у B включён только Ozon. Прямые HTML-адреса площадок.

## Шаги

1. От имени A открыть `P`, затем `/sales/unit-economics-1c/ozon` без параметров.
2. При наличии переключения Ozon повторить оба запроса от имени B.
3. Отключить следование за редиректом и сравнить статусы, формат и `Location` для каждой пары.

## Ожидаемый результат

Для A маршрут ЯМ даёт `302` на React, а Ozon — `200` с HTML юнит-экономики Ozon без `Location`. При наличии переключения Ozon для B маршрут ЯМ даёт `200` с HTML Яндекс Маркета без `Location`, а прямой адрес Ozon возвращает штатный `302` на React с путём `/sales/unit-economics-1c/ozon`.

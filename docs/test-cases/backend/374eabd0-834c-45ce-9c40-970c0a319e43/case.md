---
allureid: 374eabd0-834c-45ce-9c40-970c0a319e43
task: codex/yandex-unit-economics-comments
type: automated
---

# B02 · PUT заменяет текущую запись только для точного ключа (КП3, КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

В Яндексе существуют A, B и `north` / `SKU-01 / XL`, а в Ozon есть A. У каждой записи свой начальный текст.

## Шаги

1. Выполнить два последовательных PUT для A Яндекса со значениями `Первый` и `  Второй\r\nПлан  `.
2. После каждого успешного ответа прочитать записи Яндекса, в конце проверить контрольную запись Ozon через действующий API с доступом preview.

## Ожидаемый результат

Каждый PUT возвращает 200 и `{store_slug, article, text}` с ключом A и текущим текстом. После второго PUT значение A равно `Второй\nПлан` с LF. В GET одна запись для A. B, соседний артикул и запись Ozon сохраняют исходные значения.

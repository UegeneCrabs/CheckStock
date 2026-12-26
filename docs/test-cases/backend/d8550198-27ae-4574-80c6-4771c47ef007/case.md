---
allureid: d8550198-27ae-4574-80c6-4771c47ef007
task: codex/yandex-unit-economics-comments
type: automated
---

# B11 · Пустая запись переживает чтение и старый импорт (КП2, КП3, КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

У A `План`. Есть рабочая шаблонная сессия с доступом к A.

## Шаги

1. Сохранить `text: ""` через PUT React-прокси и прочитать GET.
2. Через штатный шаблонный POST `/import` вне префикса прокси отправить старый текст `Старый план` для A.
3. Повторить GET.

## Ожидаемый результат

Успешный PUT возвращает пустой `text`. Оба GET содержат A с пустым `text`. Штатный импорт не принимает старую запись для заполненного ключа.

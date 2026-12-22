---
allureid: 9cd98da9-eb46-4a02-a535-6f2b830b8dfa
task: codex/yandex-unit-economics-api-v2
type: automated
---

# HTML сохраняет прежний productsEndpoint

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md)

Критерии приёмки — КП6.

[Автотест](../../../../tests/web/api/test_yandex_unit_economics_v2.py).

## Предусловия

У A настроен и включён флаг, есть FastAPI-сессия. Сохранён `SKU` в `alpha`. Все значения синтетические. Для HTTP-проверок использовать изолированное приложение, отключить автоматическое следование за редиректами.

## Входные данные

`GET P?ui=legacy&period_days=14`, где `P` — `/sales/unit-economics-1c/yandex-market`.

## Шаги

1. Подготовить указанные сессию и данные в изолированном окружении, если они нужны сценарию.
2. Извлечь `productsEndpoint` из HTML-конфигурации и вызвать его с той же сессией.

## Ожидаемый результат

Страница отвечает HTML `200` без редиректа. Значение `productsEndpoint` равно `/sales/unit-economics-1c/yandex-market?data=1`, а вызов этого адреса возвращает прежний `products` JSON.

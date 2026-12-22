---
allureid: 4c1423af-34e4-4aa1-b0a6-ef0bb2a3d4e8
task: codex/ozon-price-seller-locks
type: automated
---

# D14 · Подмена товара

[План](../../../tasks/codex/ozon-price-seller-locks/plan.md#что-проверим) · [Краткие сценарии](../../../tasks/codex/ozon-price-seller-locks/test-cases.md#отправка-и-восстановление)

[Автотест](../../../../tests/application/test_ozon_price_direct.py) · `tests/application/test_ozon_price_direct.py`

## Предусловия

Изолированная БД, активный автор с доступом к экономике и кабинету `TRIS`. Рабочий артикул `A-17`, товар 701. Seller API заменён имитацией. Вести запись всех обращений, включая запросы акций и каждую попытку `/v1/product/import/prices`.

Если далее не указано иное, оба признака архива ложны, цена без акций 1000 ₽, с акцией 900 ₽, минимум 500 ₽, зачёркнутая цена 1600 ₽, валюта RUB. Резерв свободен, часовой лимит не исчерпан.

## Данные

`base_price=1100`. В `/v3/product/info/list` для A-17 указан 701. В `/v5/product/info/prices` тот же артикул и ожидаемые суммы относятся к `product_id=702`.

Пути относительно `/api/unit-economics-1c/ozon/prices`. В `POST /preview` передать `store=TRIS`, `article=A-17` и указанную цель. По умолчанию `minimum_only=false`. `POST /{id}/confirm?store=TRIS` получает только `{"confirmed":true}`. История доступна по `GET ?store=TRIS&article=A-17`.

## Шаги

1. Выполнить `POST /preview` с указанными данными. Зафиксировать состояние и причину.
2. Вызвать `confirm` по полученному UUID и заново прочитать личную историю. Проверить резерв и записи на стороне имитации Ozon.

## Ожидаемый результат

- HTTP 200, `state=blocked`, `issue=unavailable`. Сервер не принимает совпадение артикула за подтверждение товара. Данные 702 не подменяют данные 701.
- В истории сохранена исходная цель и причина. Нет `sent_at`, резервов, запросов акций и импорта. Цена и минимум не меняются.

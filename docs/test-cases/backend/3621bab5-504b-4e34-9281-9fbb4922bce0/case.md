---
allureid: 3621bab5-504b-4e34-9281-9fbb4922bce0
task: codex/ozon-price-seller-locks
type: automated
---

# D04 · Сбой получения акций

[План](../../../tasks/codex/ozon-price-seller-locks/plan.md#что-проверим) · [Краткие сценарии](../../../tasks/codex/ozon-price-seller-locks/test-cases.md#отправка-и-восстановление)

[Автотест](../../../../tests/application/test_ozon_price_direct.py) · `tests/application/test_ozon_price_direct.py`

## Предусловия

Изолированная БД, активный автор с доступом к экономике и кабинету `TRIS`. Рабочий артикул `A-17`, товар 701. Seller API заменён имитацией. Вести запись всех обращений, включая запросы акций и каждую попытку `/v1/product/import/prices`.

Если далее не указано иное, оба признака архива ложны, цена без акций 1000 ₽, с акцией 900 ₽, минимум 500 ₽, зачёркнутая цена 1600 ₽, валюта RUB. Резерв свободен, часовой лимит не исчерпан.

## Данные

Цель `seller_price=990`. Получение `/v1/actions` заканчивается HTTP 503 на всех разрешённых попытках до таймаута общей проверки. Товар и цены читаются успешно.

Пути относительно `/api/unit-economics-1c/ozon/prices`. В `POST /preview` передать `store=TRIS`, `article=A-17` и указанную цель. По умолчанию `minimum_only=false`. `POST /{id}/confirm?store=TRIS` получает только `{"confirmed":true}`. История доступна по `GET ?store=TRIS&article=A-17`.

## Шаги

1. Отправить `POST /preview` и проверить попытки получения списка акций.
2. Восстановить доступ к акциям и вызвать `confirm` для полученного UUID. Прочитать личный журнал.

## Ожидаемый результат

- HTTP 200 с `state=blocked`, `issue=unavailable`, `target_field=seller_price`, `target_price=990`. Недоступность не интерпретируется как пустой список.
- Состояние записи сохранено, нового плана с `base_price` нет. Отсутствуют резерв, `sent_at` и попытки импорта.

# Операции изменения цены

Префикс — `/api/unit-economics-1c/ozon/prices`. Здесь действуют границы кабинета и владельца операции. UUID возвращает Backend. Действия ниже отмечены отдельно в [коллекции запросов](ozon.postman_collection.json) и проверялись только на MockTransport.

| HTTP | Вход | Результат |
|---|---|---|
| `GET /prices` | Query `store`, `article` | `OzonPriceChangeHistory.items`, операции текущего пользователя по товару |
| `POST /prices/preview` | `OzonPriceChangeRequest`: `store`, `article`, `target_field` (`base_price`, `seller_price`, `black_price`, `green_price`), положительная десятичная `target_price` с не более чем 2 знаками | `OzonPriceChangeView` с новым `id`, планом, результатом проверок и сроком. Сохраняет операцию даже при состоянии `blocked`, площадке новую цену не отправляет |
| `POST /prices/{operation_id}/confirm` | UUID в path, `store` в query, JSON `{"confirmed":true}` | Тот же DTO. Для пригодной `prepared` записи резервирует товар и запускает проверку и отправку в фоне. Успех HTTP 200 не означает применения цены |
| `POST /prices/{operation_id}/check` | UUID и `store`, тело не требуется | Актуализирует сохранённую операцию. Для отправленного запроса сверяет данные Seller API и возвращает новое состояние. Дополнительной отправки цены нет |

```mermaid
flowchart TD
    Start["Ввод цены и вида отображаемой цены"] --> Preview["POST preview сохраняет операцию"]
    Preview --> Ready{"Состояние prepared?"}
    Ready -- Да --> Review["Показать план и последствия. Запросить согласие"]
    Ready -- Нет --> End["Показать blocked, unchanged или причину"]
    Review --> Confirm["POST confirm для того же UUID"]
    Confirm --> Tracking["checking → sending → verifying"]
    Tracking --> Check["POST check. Чтение подтверждения"]
    Check --> Done["succeeded, failed, rejected, changed, expired либо uncertain"]
```

`plan` содержит цену к отправке, текущую и прежнюю цены, валюту, расчётное влияние и `impacts[]` для акций. Положительная цена из ввода и фактическая цена отправки могут различаться после нормализации Backend. Проверяйте `state`, `issue`, `errors[]`, `sent_at`, `expires_at`, `observed` и `refreshed`. Подготовленный план по умолчанию годен 180 секунд. В браузере отображайте полученную отметку `expires_at`.

- `prepared` — допускает явное подтверждение. `blocked` — исходные данные или условия не позволяют подтвердить. `unchanged` — план совпал с текущей ценой.
- `checking`, `sending`, `verifying` — стадии фоновой операции. `uncertain` обозначает неопределённый исход, например после сетевой ошибки на отправке или проверке.
- `succeeded` — результат сверён; `changed` — снимок товара изменился перед отправкой; `expired` — закончился срок плана. `rejected` и `failed` сохраняют причину обработки. Возможные причины перечислены в `OzonPriceChangeIssue` в [словаре DTO](11-dto-field-dictionary.md#ozonpricechangeissue).

Повтор `preview` создаёт другой UUID. У `confirm` повтор того же UUID после перехода из `prepared` не запускает вторую отправку. Конкурентный запрос по товару может дать `409 settings_conflict`. Тест отправил два подтверждения одного UUID и зарегистрировал ровно один вызов Seller write. Это свойство записи и резервирования не распространяется на разные UUID. При сетевом таймауте перечитайте состояние через `check` или историю, прежде чем предлагать менеджеру новое действие. Коллекция не запускает подтверждение автоматически.

`404 not_found` — неизвестная операция, другой магазин или другой владелец, `403 forbidden` — недоступная область, `422` — неверный UUID или body, `406` — неприемлемое HTTP-представление до побочного действия, `502 access_denied` — недоступный credential в ветви, которая его требует. Сбои upstream могут быть отражены и в DTO при `200`. После подтверждённого `succeeded` перечитать карточку, цену, акции и зависящие финансовые блоки. [Матрица обновлений](14-request-flow-and-refresh.md)

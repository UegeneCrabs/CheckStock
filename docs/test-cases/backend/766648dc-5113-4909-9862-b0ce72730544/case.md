---
allureid: 766648dc-5113-4909-9862-b0ce72730544
task: codex/yandex-agent-typed-report-load
type: automated
---

# Видимость, поиск и фильтры товарных отчётов

[План](../../../tasks/codex/yandex-agent-typed-report-load/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-agent-typed-report-load/test-cases.md).

## Предусловия и входные данные

В доступном магазине `alpha` создать активные товары `SKU-A` и `SKU-B` для Ирины, `SKU-C` для Олега и неактивный `SKU-D`. Добавить товар в недоступном `beta`. У `SKU-A` указать название `Кружка`, штрихкод `4600000000001`, `is_new=true`, `goal_week=0`, `status=В Пути`, `rating=null`, `reviews_count=0`. У `SKU-B` задать `is_new=false`, `goal_week=10`, `status=В наличии`. У `SKU-C` задать `goal_week=null`. Для `SKU-A` задать маржу 0, ROI 0 и цены продавца, покупателя и Пэй 100, 80 и 72. Для `SKU-B` задать неизвестную маржу, нулевую цену продавца и ошибку источника.

## Шаги и ожидаемый результат

1. Запросить `GET /api/agent/v1/product-newness` с `marketplace=YANDEX MARKET`, `store=alpha`, `manager=иРиНа` и `is_new=true`, затем с `is_new=false`. Ответы 200 содержат соответственно `SKU-A` и `SKU-B`, у обеих строк `sales_days=null` и `age_known=false`.
2. В том же магазине запросить `product-reputation` с `search=РУЖ`, `search=000000001` и `search=sku-a`. При уникальности фрагментов каждый запрос возвращает 200 и `SKU-A` с `rating=null` и `reviews_count=0`. Для `article=SKU-A` результат тот же. `article=SKU`, `article=SKU-D` и `article=SKU-C&manager=Ирина` дают 404 с `Товар не найден или недоступен`. Запрос с `store=beta` даёт 403 с `Нет доступа к разделу, магазину или площадке`.
3. Для `product-tags` проверить `goal_week gte 10`, `goal_week lte 0`, `goal_week eq 0` и `status eq в пути`. Ответы 200 содержат соответственно `SKU-B`, `SKU-A`, `SKU-A`, `SKU-A`. Товар с неизвестным `goal_week` отсутствует в числовых совпадениях. Передавать сравнения как `tag_column`, `tag_operator` и `tag_value`.
4. Для того же отчёта передать только `tag_column`, текстовое `status gte в пути`, числовое `goal_week eq NaN` и `goal_week eq abc`. Каждый запрос даёт 422 с `Некорректные параметры отчёта`.
5. Для `current-economics` запросить обоих товаров Ирины. У `SKU-A` маржа и ROI равны 0, СПП равен 20, `calculation_available=true`. У `SKU-B` маржа и СПП равны `null`, `calculation_available=false`, `has_source_errors=true`.

Если при реализации изменится общий помощник поиска или тегов, на той же группе проверок прогнать эти операции через действующего вызывающего WB с его локальной фикстурой. Ожидаются прежние совпадения и те же правила ошибок.

Автотест — [`test_agent_catalog_filters`](../../../../tests/web/routers/test_yandex_reports.py).


# Этап 19. Документация Backend API Ozon

Подготовлен [комплект для React-разработчика](../frontend/ozon/README.md) в рабочем дереве `CheckStock-ozon-calculator`, ветка `codex/ozon-calculator`, HEAD `a6987f14`. Патч принятого этапа 18 перед работой прошёл обратную проверку. Поскольку этапы и текущие файлы могут быть без коммита, срез фиксирует SHA-256 `758e1d1fe59a0d1251c1a879d26b64a5814b0d6fc7f06ec0b81b7f6e62a6c38b` перечня 865 исходных файлов с контрольными суммами. [Манифест и правила воспроизведения](../frontend/ozon/source-tree.sha256)

## Комплект и подтверждение

| Артефакт | Результат |
|---|---|
| [OpenAPI всего приложения](../frontend/ozon/openapi-full.json) | 286 путей, 311 операций, 415 схем. Канонический SHA-256 `8d533a0895b169ff4d0c9346087335487cca57c11072093be1e66c75f77028d0` |
| [OpenAPI Ozon](../frontend/ozon/openapi-ozon.json) и [справочник ручек](../frontend/ozon/17-route-reference.md) | 58 путей, 67 операций. Все необходимые локальные ссылки и схемы сохранены |
| [Словарь DTO](../frontend/ozon/11-dto-field-dictionary.md) и [финансовые поля](../frontend/ozon/12-financial-semantics.md) | 247 схем, в том числе 208 объектных DTO, 1 513 описаний свойств |
| [Карта страниц и действий](../frontend/ozon/03-pages-and-api-map.md) и [обновление после записи](../frontend/ozon/14-request-flow-and-refresh.md) | Действующие экраны, действия в открывшихся блоках, зависимости и освежение данных |
| [Postman](../frontend/ozon/ozon.postman_collection.json) и [HTTP-примеры](../frontend/ozon/examples/README.md) | Коллекция прошла проверку официальной схемой Postman v2.1, формы запросов и JSON получены через Uvicorn |
| [Протоколы проверок](ozon-stage19-contract-checks.json) | 115 контрольных запросов, вызваны все 67 документированных операций. Статусы соответствовали ожидаемым, включая 401, 403, 404, 406, 409, 422, 502 и 503 |
| [Чек-лист](../frontend/ozon/15-integration-checklist.md) и [план испытаний этапа 20](../frontend/ozon/16-known-limitations.md) | Критерии переноса, production-ограничения и обязательные следующие испытания |
| [Архив](ozon-api-stage19-docs.zip) и [полный diff](ozon-api-stage19.patch) | Полный каталог документации в ZIP, локальные изменения относительно среза этапа 18 |

Обе спецификации валидны по OpenAPI 3.1 с `openapi-spec-validator 0.7.2`, ссылки разрешаются внутри файлов. OpenAPI, полученный в прогоне Uvicorn, совпал с выгруженным полным документом. JSON-валидация нашла различия в ключах складских словарей и форме бизнес-ошибки ROI. Фактические media type XLSX и legacy HTML расходятся с декларируемым JSON, а коды middleware и бизнес-ошибки часто не перечислены. [Таблица расхождений и примеры](../frontend/ozon/13-errors-and-freshness.md)

Авторизация проверена двумя разными сессиями. JSON UI-auth без cookie формы даёт 401 на Ozon. Вход формой позволяет получить список. Проверены неверный origin, истёкшая сессия, выход, запрет неизвестного магазина и 404 для чужого UUID операции. Все активные пользователи текущего приложения видят настроенные магазины; отдельной магазинной роли на этом срезе нет. Настройки графика персональны, настройки буста общие.

Обе выгрузки содержат рабочий Excel-контейнер. Оба подтверждения одного UUID в сценарии цены с подставным Seller API дали одну тестовую отправку и проверенное итоговое состояние. Результаты SQLite с MockTransport и предыдущие замеры этапа 18 не заменяют эксплуатационные испытания на Linux/nginx, PostgreSQL и реальном трафике.

## Файлы

- `docs/frontend/ozon/` — главы 01–17, README, две спецификации, коллекция Postman, манифест исходников и каталог примеров.
- `docs/README.md`, `docs/llm-wiki.md` — ссылки на стабильную точку входа.
- `docs/task-results/ozon-api-stage19.md`, `ozon-api-stage19.patch`, `ozon-stage19-contract-checks.json`, `ozon-api-stage19-docs.zip` — отчёт, diff, протокол и пакет передачи.

Работа ограничена документацией и её воспроизводимыми примерами. Переход к этапу 20 требует проверки координатором.

## Точный перечень файлов

- `docs/README.md`
- `docs/frontend/ozon/01-integration-overview.md`
- `docs/frontend/ozon/02-auth-and-access.md`
- `docs/frontend/ozon/03-pages-and-api-map.md`
- `docs/frontend/ozon/04-products-and-detail.md`
- `docs/frontend/ozon/05-warehouses-and-history.md`
- `docs/frontend/ozon/06-target-price-and-unit-profit.md`
- `docs/frontend/ozon/07-settings-and-tariffs.md`
- `docs/frontend/ozon/08-calculators-and-promotions.md`
- `docs/frontend/ozon/09-price-change-workflow.md`
- `docs/frontend/ozon/10-analytics-and-exports.md`
- `docs/frontend/ozon/11-dto-field-dictionary.md`
- `docs/frontend/ozon/12-financial-semantics.md`
- `docs/frontend/ozon/13-errors-and-freshness.md`
- `docs/frontend/ozon/14-request-flow-and-refresh.md`
- `docs/frontend/ozon/15-integration-checklist.md`
- `docs/frontend/ozon/16-known-limitations.md`
- `docs/frontend/ozon/17-route-reference.md`
- `docs/frontend/ozon/README.md`
- `docs/frontend/ozon/examples/README.md`
- `docs/frontend/ozon/examples/capture_fixture.py`
- `docs/frontend/ozon/examples/category-upstream-denied.json`
- `docs/frontend/ozon/examples/history.json`
- `docs/frontend/ozon/examples/price-check-mock.json`
- `docs/frontend/ozon/examples/price-preview.json`
- `docs/frontend/ozon/examples/product-detail.json`
- `docs/frontend/ozon/examples/product-list-filtered.json`
- `docs/frontend/ozon/examples/profit-partial-category.json`
- `docs/frontend/ozon/examples/public-no-session.json`
- `docs/frontend/ozon/examples/request-results.json`
- `docs/frontend/ozon/examples/requests.http`
- `docs/frontend/ozon/examples/responses.json`
- `docs/frontend/ozon/examples/warehouses-complete.json`
- `docs/frontend/ozon/examples/warehouses-inactive.json`
- `docs/frontend/ozon/examples/warehouses-stale.json`
- `docs/frontend/ozon/examples/warehouses.json`
- `docs/frontend/ozon/examples/writes-test-only.http`
- `docs/frontend/ozon/openapi-full.json`
- `docs/frontend/ozon/openapi-ozon.json`
- `docs/frontend/ozon/ozon.postman_collection.json`
- `docs/frontend/ozon/source-tree.sha256`
- `docs/llm-wiki.md`
- `docs/task-results/ozon-api-stage19-docs.zip`
- `docs/task-results/ozon-api-stage19.md`
- `docs/task-results/ozon-api-stage19.patch`
- `docs/task-results/ozon-stage19-contract-checks.json`

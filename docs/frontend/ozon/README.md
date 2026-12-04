
# Ozon Backend API для React-разработчика

Этот комплект описывает принятый Backend этапа 18. Ветка `codex/ozon-calculator`, HEAD `a6987f14`. Отпечаток исходников `758e1d1fe59a0d1251c1a879d26b64a5814b0d6fc7f06ec0b81b7f6e62a6c38b`, 865 файлов. [Манифест SHA-256](source-tree.sha256)

В браузере API экономики использует сессию формы `/login` на origin CheckStock. Отдельная сессия `/api/auth/login` сама по себе не открывает Ozon API. Начальный список берите из `GET /api/unit-economics-1c/ozon/products`. Карточка, склады, History, Target Price и справочные блоки могут использовать магазин и артикул независимо.

## Порядок изучения

| Шаг | Главы |
|---|---|
| 1. Подключение | [HTTP и типы данных](01-integration-overview.md), [авторизация и доступ](02-auth-and-access.md) |
| 2. Действующие страницы | [Карта экранов, действий и API](03-pages-and-api-map.md), [полный справочник операций](17-route-reference.md) |
| 3. Список и карточка | [Начальный список, полный отчёт и детализация](04-products-and-detail.md), [склады, история и график](05-warehouses-and-history.md) |
| 4. Финансы и настройки | [Target Price и Unit Profit](06-target-price-and-unit-profit.md), [настройки и тарифы](07-settings-and-tariffs.md), [калькуляторы и акции](08-calculators-and-promotions.md) |
| 5. Операции | [Изменение цены](09-price-change-workflow.md), [аналитика, заметки и XLSX](10-analytics-and-exports.md) |
| 6. Форматы | [Словарь DTO](11-dto-field-dictionary.md), [финансовая семантика](12-financial-semantics.md), [ошибки, актуальность и сжатие](13-errors-and-freshness.md) |
| 7. Реализация и приёмка | [Зависимости и обновление после записи](14-request-flow-and-refresh.md), [интеграционный чек-лист](15-integration-checklist.md), [ограничения и план этапа 20](16-known-limitations.md) |

## Спецификации и примеры

- [OpenAPI приложения](openapi-full.json) — 311 операций, 286 путей. Канонический SHA-256 `8d533a0895b169ff4d0c9346087335487cca57c11072093be1e66c75f77028d0`.
- [Самостоятельный OpenAPI Ozon](openapi-ozon.json) — 67 операций на 58 путях, 247 схем, из них 208 объектных DTO и 1 513 свойств. Содержит зависимые схемы и необходимые методы входа и оболочки.
- [Импорт коллекции Postman](ozon.postman_collection.json) — чтения, сценарии, расчёты и отдельно операции записи на тестовом стенде.
- [HTTP-примеры и локальный стенд](examples/README.md) — 115 запросов к 67 описанным операциям, JSON, заголовки, типы XLSX, механизмы отказа и расхождения по схеме.
- [Переносимый запуск синтетической проверки](examples/capture_fixture.py) — Uvicorn, изолированная SQLite и MockTransport. Подтверждение цены обрабатывается только подставным Seller API.

# Проверенные HTTP-примеры и локальный стенд

Эти снимки и сценарий воспроизведения относятся к прежнему контракту входа. Для их запуска используйте версию до общей сессии, например `a89dc0f7`. Для текущих интеграций применяйте [общую сессию FastAPI и React](../../../authentication.md#сессия-react).

Проверено 115 вызовов для 67 документированных операций. Дата стенда — 2026-12-03, диапазон большинства отчётов — 2026-11-26…2026-12-02. Два синтетических аккаунта, SQLite и Uvicorn на loopback. Seller API заменён MockTransport.

- [Запросы чтения, входа и расчётов](requests.http)
- [Запросы записи только для стенда](writes-test-only.http)
- [Postman Collection](../ozon.postman_collection.json)
- [Полные JSON-тела наблюдаемых случаев](responses.json), ключ соответствует ID запроса.
- [Статусы, заголовки и проверка формата каждого случая](request-results.json). Значения cookie не сохраняются. Для большого тарифного каталога, HTML, ZIP и пустых ответов приведены статус и заголовки вместо текста.

Некоторые ошибки зависят от сценария стенда. Удержание слота, снятие доступности Seller, истечение сессии, изменение актуальности поставки и отдельная учётная запись воспроизводятся автоматическим прогоном ниже; ручной HTTP-запрос сам по себе этих условий не создаёт.

## Воспроизведение

Из корня документируемого checkout используйте его Python-окружение. Автоматический сбор примеров запускает отдельный Uvicorn, создаёт синтетическую SQLite, выполняет запросы и завершает сервер. Укажите новую папку в TEMP.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$capture = Join-Path $env:TEMP ("checkstock-ozon19-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -B docs/frontend/ozon/examples/capture_fixture.py --output $capture
```

Для ручной работы выберите ещё одну новую папку. Введите тестовый пароль через переменную среды своего процесса, запустите тот же сценарий с `--serve --port 8000`. Укажите напечатанные даты и логин в коллекции. Используйте `http://localhost:8000` для `base_url` и только на этом изолированном сервере задайте тот же адрес в `write_base_url`. Получайте ревизии из последнего GET, ID заметки из create, UUID цены из preview. Запускайте подтверждение отдельно после просмотра операции. Для UI-auth пример передаёт локальные Host и Origin, а основной контракт Ozon проверяется после входа формы.

```bash
curl -sS -c /tmp/checkstock-ozon-test.cookies -X POST "$base_url/login" --data-urlencode "login=$test_username" --data-urlencode "password=$test_password"
curl -sS -b /tmp/checkstock-ozon-test.cookies -H "Accept: application/json" "$base_url/api/unit-economics-1c/ozon/products?store=trusthome"
curl -sS -b /tmp/checkstock-ozon-test.cookies -H "Accept: application/json" "$base_url/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx?store=trusthome&date_from=$date_from&date_to=$date_to" -o sample-unit-profit.xlsx
```

## Избранные тела

| Случай | Образец |
|---|---|
| Отсутствует legacy-сессия | [public-no-session.json](public-no-session.json) |
| JSON UI-вход ещё не даёт доступа к экономике | `ui-cookie-only-ozon` в [ответах](responses.json) |
| Временно удержан тяжёлый слот на стенде | `full-overloaded` в [ответах](responses.json) |
| Моделируемый отказ Seller API | [category-upstream-denied.json](category-upstream-denied.json) |
| Нет видимых складских строк у существующего товара | [warehouses-inactive.json](warehouses-inactive.json) |
| Штатный подтверждённый снимок | [warehouses-complete.json](warehouses-complete.json) |
| Старая отметка последней удачной поставки | [warehouses-stale.json](warehouses-stale.json) |
| Второй магазин без категории при успешном HTTP | [profit-partial-category.json](profit-partial-category.json) |
| Сохранённый план, запись цены не выполнялась | [price-preview.json](price-preview.json) |
| Сверка после одной тестовой отправки | [price-check-mock.json](price-check-mock.json) |

Словарь и границы сокращений — [DTO](../11-dto-field-dictionary.md), [ошибки и свежесть](../13-errors-and-freshness.md).

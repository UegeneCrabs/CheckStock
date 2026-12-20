---
allureid: fe84774d-f6df-4edf-bc55-609071ddd350
task: codex/type-policy-check
type: automated
---

# Пересчёт и фото из старого архива WB

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Недельные расходы WB](../../../../docs/wb-standard-costs.md)

Автотест [tests/repositories/test_wb_standard_costs.py · test_old_snapshot_and_photos](../../../../tests/repositories/test_wb_standard_costs.py).

## Предусловия

Локальная временная SQLite с двумя таблицами снимка WB. Сетевой транспорт заглушён с ошибкой при обращении. Исходный архив задан JSON прежнего формата независимо от новой реализации.

## Входные данные

В `wb_standard_costs_snapshots` сохранить `{"version":5}`, в `wb_standard_costs_sources` — `SourceBundle` за 12–18.10.2026 с фиксированными `updated_at`, `commission_date` и `sources`. Строка реализации для `nmId=42`: `rrdId="1"`, `rrDate="2026-10-12"`, `sellerOperName="Продажа"`, `officeName="Склад WB"`, `quantity="2"`, `retailPriceWithDisc="100"`, `currency="RUB"`. Карточка `nmID=42`, `subjectID=7`, габариты 20×10×10 см, `photos=[{"tm":null,"big":"https://example.test/42.jpg"},{"tm":"ignored"}]`. У другой карточки `photos=null`, у третьей ключ отсутствует. Добавить неизвестное вложенное поле с null в исходную карточку. Для каждого дня задать тариф `boxDeliveryBase="50"`, `boxDeliveryLiter="10"` по складу «Склад WB РФ», комиссию `paidStorageKgvp="10"` по группе 7 и строку хранения от 12.10 с `barcodesCount="4"`, `volume="2"`, `warehousePrice="12"` и `calcType="Короба: товары свыше базы"`.

## Шаги

1. Получить снимок и список фото через `app.repositories.wb_standard_costs.load(store)` и `photos(store)`.
2. Сравнить полный снимок с исходным, включая версию, числовые поля и полноту. Сравнить ключи и значения сырого JSON с архивом до вызовов.

## Ожидаемый результат

Снимок пересчитан в версию 6. Для товара 42 сохраняются 2 продажи, оборот 200, логистика 60, комиссия 10 и дневное хранение 3 на единицу. Список фото содержит URL `https://example.test/42.jpg` для артикула `"42"`. Для остальных карточек URL отсутствуют. Исходные JSON, числовые строки, неизвестное вложенное поле и различие между null и отсутствием ключа в архиве сохранены. Сети и записей в БД нет.

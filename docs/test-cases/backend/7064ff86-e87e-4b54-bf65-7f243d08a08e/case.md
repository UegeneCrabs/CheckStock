---
allureid: 7064ff86-e87e-4b54-bf65-7f243d08a08e
task: codex/type-policy-check
type: automated
---

# DTO и мутация списка в enrich

[План, критерий 3](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../tests/web/routers/test_agent_full.py), сценарий `test_enrich_mutates_guide_fields` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock с локальными зависимостями приложения.

## Входные данные

Создать список `fields` с одним `GuideField(name="mp_product_id", path="mp_product_id", description="Идентификатор площадки, руб.", type="str|null")`. Рядом сохранить ссылку на исходный список.

## Шаги

Вызвать `enrich('products', fields)`. Проверить идентичность результата и исходного списка, типы элементов и значения в порядке списка.

## Ожидаемый результат

Результат — тот же список. Три элемента типа `GuideField` идут в порядке `mp_product_id`, `image_url`, `mp_updated_at`. Исходная подпись `Идентификатор площадки, руб.` сохранена. У остальных двух описания `Ссылка на изображение` и `Обновление каталога`. Пути равны `rows[].mp_product_id`, `rows[].image_url` и `rows[].mp_updated_at`. Типы по порядку `str|null`, `str|null` и `datetime|null`. У первого `unit="₽"`, у остальных `unit="—"`. У всех `notes="null — данных недостаточно; не заменять нулём."`.

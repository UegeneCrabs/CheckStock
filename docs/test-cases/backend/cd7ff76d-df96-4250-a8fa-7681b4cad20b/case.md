---
allureid: cd7ff76d-df96-4250-a8fa-7681b4cad20b
task: codex/type-policy-check
type: automated
---

# Публичный JSON справочника полей Agent

[План, критерий 3](../../../tasks/codex/type-policy-check/plan.md#контракт-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-обязательного-типа-возврата)

[Связанный автотест](../../../../tests/web/routers/test_agent_full.py), сценарий `test_catalog_field_guide_json` для этапа реализации.

## Предусловия

Python 3.13 из `.venv` CheckStock с локальными зависимостями приложения.

## Входные данные

На исходной рабочей копии задачи сохранить `documentation(name).model_dump(mode="json", exclude_unset=True)` для `stocks` и `stores` из `app.agents.catalog`. Использовать одинаковую локальную конфигурацию площадок при обоих запусках.

## Шаги

Повторить вызовы после изменения `enrich` и сборки `Guide`. Сравнить значения JSON и порядок массивов полей. Проверить заполнение `path` во всех полях, включая `marketplace_guides` при наличии.

## Ожидаемый результат

Документы строятся без ошибок валидации. Полный JSON совпадает с исходным, включая порядок и состав полей, подписи и представление опциональных полей. У `stocks` путь артикула `rows[].article`, путь подписи колонок `context.labels`, у `stores` путь поля `marketplace` равен `[].marketplace`. Видны прежние значения `unit` и `notes` для полей остатков, включая метки `view=summary.` и `view=details.`.

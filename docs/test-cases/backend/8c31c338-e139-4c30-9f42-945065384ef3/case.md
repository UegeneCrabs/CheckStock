---
allureid: 8c31c338-e139-4c30-9f42-945065384ef3
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# Запрещённые типы в полях класса

[КП16](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#отдельная-проверка-типов-полей-и-наследования-классов) · [Сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#отдельная-проверка-классов) · [Автотест](../../../../.githooks/test_check_type_policy.py)

Подготовить Python 3.13 и исходник с полями `dict[str, JsonValue]`, `dict[str, int]`, полем через алиас `list[Mapping[str, Any | object]]` и полем именованного DTO. В методе объявить локальный `dict[str, JsonValue]`.

Проверить исходник валидатором классов в режиме полного аудита. Ожидаются три TP010. В диагностике первого поля есть `JsonValue` и `dict`, второго — `dict`, третьего — `Any`, `Mapping` и `object`. Именованный DTO и локальная аннотация проходят.

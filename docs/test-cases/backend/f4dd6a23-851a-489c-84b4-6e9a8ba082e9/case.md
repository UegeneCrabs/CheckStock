---
allureid: f4dd6a23-851a-489c-84b4-6e9a8ba082e9
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# Наследование от запрещённых контейнеров

[КП17](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#отдельная-проверка-типов-полей-и-наследования-классов) · [Сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#отдельная-проверка-классов) · [Автотест](../../../../.githooks/test_check_type_policy.py)

Подготовить Python 3.13 и исходник с прямыми и косвенными наследниками `dict`, импортированного `Mapping`, `MutableMapping` и параметризованного кортежа через алиас. Добавить обычный класс с именованным полем, `NamedTuple` и наследника локального одноимённого `dict`.

Запустить аудит исходника. Ожидается один TP007 на каждый заголовок с запрещённой базой. Именованные записи и наследник локального `dict` проходят.

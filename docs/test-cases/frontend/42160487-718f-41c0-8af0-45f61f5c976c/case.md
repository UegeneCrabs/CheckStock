---
allureid: 42160487-718f-41c0-8af0-45f61f5c976c
task: codex/yandex-unit-economics-toggle
type: automated
---

# E04 · Прямой переход FastAPI → React сохраняет период, query и фрагмент после обновления

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Текущий план](../../../tasks/codex/yandex-unit-economics-react-layout/plan.md#критерии-приёмки) · [Текущие сценарии](../../../tasks/codex/yandex-unit-economics-react-layout/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). A назначен и уже вошёл на оба сайта.

## Данные

Обе сессии A действуют. Открыть `FastAPI + P?Q#details` и обновить конечную страницу.

## Шаги

1. Из адресной строки открыть `FastAPI + P?Q#details`.
2. Проверить итоговый origin, путь, параметры периода, повторяющиеся параметры, фрагмент, содержимое демонстрационных строк и итогов.
3. Обновить конечную страницу React и повторить проверки.
4. В отдельной вкладке открыть `React + P` без query и фрагмента под тем же пользователем. Сравнить демонстрационные строки и итоги.

## Ожидаемый результат

После перехода и после обновления адрес равен `React + P?Q#details`. В query сохранены `period_days=14`, `date_from=2026-10-01`, `date_to=2026-10-03` и `tag=a%2Bb&tag=&tag=c` в исходном порядке. Фрагмент равен `#details`. В обеих загрузках видны шапка Яндекс Маркета и демонстрационная таблица. Её строки и итоги совпадают с результатом открытия `React + P` без Q.

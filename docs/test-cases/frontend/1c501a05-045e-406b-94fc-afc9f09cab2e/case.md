---
allureid: 1c501a05-045e-406b-94fc-afc9f09cab2e
task: codex/feature-toggle-redirect
type: automated
---

# AR02 · Прямой адрес React анализатора возвращается на FastAPI при выключенном флаге (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/integration/ozon-analyzer-redirect.test.tsx).

## Предусловия

React-сессия B подтверждена, актуальный флаг `false`. `L` явно настроен.

## Данные

`U` + `S?tag=a&tag=b&ui=preview#row-16`.

## Шаги

1. Открыть прямой адрес и проверить абсолютный адрес перехода, параметры как список значений и фрагмент.

## Ожидаемый результат

Переход ведёт на `L` + `S`. Оба `tag` сохраняются, значение `ui` заменяется единственным `legacy`, фрагмент `#row-16` сохраняется.

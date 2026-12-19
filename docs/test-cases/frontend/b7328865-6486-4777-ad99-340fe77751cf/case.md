---
allureid: b7328865-6486-4777-ad99-340fe77751cf
task: codex/feature-toggle-redirect
type: automated
---

# AR03 · Ошибка чтения флагов возвращает анализатор на FastAPI (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/integration/ozon-analyzer-redirect.test.tsx).

## Предусловия

React-сессия A подтверждена. Запрос флагов завершится `500`. Ранее у A был включённый флаг.

## Данные

`U` + `S?tag=a#details`.

## Шаги

1. Войти на маршрут, задержать и затем завершить ответ флагов ошибкой.
2. Проверить результат на границе браузерной навигации.

## Ожидаемый результат

После ошибки выполняется переход на `L` + `S?tag=a&ui=legacy#details`. Таблица React от устаревшего значения не появляется.

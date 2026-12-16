---
allureid: 4ac6cfce-c6ae-49e7-ad54-4806d45eeeff
task: codex/feature-toggles
type: automated
---

# FI1 · Возврат после входа (AC1)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/integration/feature-toggles.test.tsx)

## Предусловия

Frontend DOM integration. Настоящие App, маршруты, шапка, страница, сессия и флаги. Сетевые ответы задаёт фикстура fetch. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Открыть анонимно `/admin/feature-toggles?source=test#toggles` и войти как ID 1.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Открыть админский URL или перейти по ссылке, подготовить состояние сессии и проверить DOM и обращения к API.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

После входа восстановлены путь, query и hash, видна страница управления.

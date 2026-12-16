---
allureid: 7025b45e-4c8f-4f8f-900a-2e94c6a39584
task: codex/feature-toggles
type: automated
---

# FI1 · Доступ обычного пользователя (AC1)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/integration/feature-toggles.test.tsx)

## Предусловия

Frontend DOM integration. Настоящие App, маршруты, шапка, страница, сессия и флаги. Сетевые ответы задаёт фикстура fetch. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

A открывает `/admin/feature-toggles` напрямую.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Открыть админский URL или перейти по ссылке, подготовить состояние сессии и проверить DOM и обращения к API.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

«Фичи» отсутствуют в шапке, страница показывает «Нет доступа», admin GET не отправлен.

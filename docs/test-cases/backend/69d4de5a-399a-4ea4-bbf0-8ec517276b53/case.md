---
allureid: 69d4de5a-399a-4ea4-bbf0-8ec517276b53
task: codex/react-shared-session-startup
type: automated
---

# B06. Смена пароля

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К3.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Активный A имеет действующую общую сессию. Подготовить разрешённую операцию смены пароля A через текущий сервис, не использовать пароль реальной учётной записи.

## Данные

`paketa_session=T` A, старый и новый тестовые пароли, точный Origin React.

## Шаги

1. До смены пароля подтвердить доступ A к `/stock` и JSON-сессии. Сменить пароль A через действующую операцию. Проверить отзыв T в `sessions`.
2. Повторить `GET /stock` с `Accept: text/html` и `GET /api/auth/session` с Origin React, явно передав T.

## Ожидаемый результат

После смены пароля A остаётся активным. Сессия T отозвана. HTML перенаправляет на `/login` с `303`, API отвечает `401` с `{"detail":"auth_required"}`. Ни одна проверка не создаёт новую сессию.

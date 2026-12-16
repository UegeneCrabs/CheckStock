# Персональные фичи React

1. Добавьте `FeatureToggleDefinition` в `FEATURE_TOGGLES.definitions` и укажите `key`, `name`, `description` и `page`. Ключ должен быть уникальным и соответствовать `^[a-z][a-z0-9_]{0,63}$`. [Реестр](../app/core/constants.py)
2. В React-компоненте показывайте фичу, когда `useFeatureToggle('new_report')` возвращает `true`. [Хук](../frontend/src/feature-toggles/useFeatureToggle.ts)
3. Под активной учётной записью с ID `1` откройте «Фичи» (`/admin/feature-toggles`), отметьте пользователей и сохраните назначения.

[Контракт API](tasks/codex/feature-toggles/plan.md#http-контракты-и-доступ) · [Команды проверок](tasks/codex/feature-toggles/plan.md#проверки-готовности-задачи-и-команды)

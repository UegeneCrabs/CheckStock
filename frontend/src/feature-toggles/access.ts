export function canManageFeatureToggles(userId: number) {
  // TODO: проверять роль администратора после добавления ролей.
  return userId === 1
}

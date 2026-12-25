export const yandexProductFilter = {
  kind: 'segments', label: 'Фильтр состояния',
  options: [
    { value: 'all', label: 'Все' },
    { value: 'negative', label: 'Товары в минус' },
    { value: 'new', label: 'Новинки' },
  ],
} as const

export const ozonProductFilter = {
  kind: 'select', label: 'Фильтр товаров',
  options: [
    { value: 'in_stock', label: 'С остатками', stock: 'in_stock' },
    { value: 'all', label: 'Все', stock: 'all' },
    { value: 'out_of_stock', label: 'Без остатков', stock: 'out_of_stock' },
    { value: 'incomplete', label: 'С неполными данными для расчёта юнитки', stock: 'working' },
    { value: 'new', label: 'Новинки', stock: 'working' },
    { value: 'negative', label: 'Товары в минус', stock: 'working' },
  ],
} as const

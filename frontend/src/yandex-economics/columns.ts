type ColumnGroup = {
  key: string
  label: string
  columns: { label: string; width: number; text?: boolean; help?: string }[]
}

export const columnGroups: readonly ColumnGroup[] = [
  { key: 'product', label: 'Товар', columns: [{ label: 'Товар', width: 260 }] },
  { key: 'newness', label: 'Новинка', columns: [{ label: 'Новинка', width: 90 }] },
  { key: 'comments', label: 'Комментарии', columns: [{ label: 'Комментарии', width: 260 }] },
  { key: 'current', label: 'Текущая экономика', columns: [
    { label: 'Маржа на шт., ₽', width: 112, help: 'Потенциальная чистая прибыль с одной выкупленной единицы по текущим ценам, комиссиям, налогам и расходам за сегодняшний день.' },
    { label: 'ROI, %', width: 85 },
  ] },
  { key: 'actual', label: 'Экономика за период', columns: [
    { label: 'ТО, ₽', width: 105 }, { label: 'Маржа, ₽', width: 105 }, { label: 'ROI, %', width: 85 },
    { label: 'Доставлено, шт.', width: 104, help: 'Количество доставленных товаров по датам доставки из отчёта Яндекс Маркета.' },
  ] },
  { key: 'advertising', label: 'Реклама за период', columns: [
    { label: 'Общий ДРР, %', width: 115 }, { label: 'Затраты, ₽', width: 100 }, { label: 'CTR, %', width: 78 }, { label: 'CPC, ₽', width: 78 },
  ] },
  { key: 'tag', label: 'Тег', columns: [
    { label: 'Цель неделя', width: 90 }, { label: 'Цель день', width: 80 }, { label: 'Статус стока', width: 100, text: true },
    { label: 'Сток закончится', width: 105, text: true }, { label: 'Код товара', width: 85, text: true },
    { label: 'Факт прош. недели', width: 105 }, { label: 'План прош. недели', width: 105 },
  ] },
  { key: 'stock', label: 'Остатки', columns: [
    { label: 'Всего', width: 75 }, { label: 'FBS', width: 65 }, { label: 'FBO', width: 65 }, { label: 'ФФ', width: 65 },
    { label: 'Хватит, дней', width: 90 },
    { label: 'В пути на склады FBO', width: 125, help: 'Знак ≥ означает, что часть количеств пока неизвестна.' },
    { label: 'Доступно к продаже', width: 112, help: 'Доступный остаток FBS и FBY по данным Яндекс Маркета. Без резерва, ФФ и поставок в пути.' },
  ] },
]

export const metricGroups = columnGroups.slice(3)



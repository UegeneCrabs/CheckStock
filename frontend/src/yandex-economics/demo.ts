export const stores = ['Демонстрационный кабинет ЯМ А', 'Демонстрационный кабинет ЯМ Б'] as const

type Metrics = readonly (string | null)[]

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
  { key: 'actual', label: 'Экономика за 7 дней', columns: [
    { label: 'ТО, ₽', width: 105 }, { label: 'Маржа, ₽', width: 105 }, { label: 'ROI, %', width: 85 },
    { label: 'Доставлено, шт.', width: 104, help: 'Количество доставленных товаров по датам доставки из отчёта Яндекс Маркета.' },
  ] },
  { key: 'advertising', label: 'Реклама за 7 дней', columns: [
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

export type Product = {
  article: string
  title: string
  store: typeof stores[number]
  thumbnail: string
  barcode: string
  rating: string
  reviews: string
  isNew: boolean | null
  metrics: Record<string, Metrics>
}

export const detailProduct: Product = {
    article: 'DEMO-YM-01',
    title: 'Демонстрационный товар ЯМ с длинным названием для проверки переноса текста в закреплённой ячейке',
    store: stores[0], thumbnail: 'Д', barcode: '2000000000001', rating: '4.8', reviews: '28', isNew: true,
    metrics: {
      current: ['-125,50 ₽', '-25,1%'], actual: ['10 000,00 ₽', '1 200,00 ₽', '24%', '18 шт.'],
      advertising: ['10%', '1 000,00 ₽', '2,51%', '8,40 ₽'],
      stock: ['36', '8', '20', '8', '21', '0', '28'],
    },
}

export const products: readonly Product[] = [
  detailProduct,
  {
    article: 'DEMO-YM-02', title: 'Демонстрационный товар ЯМ с нулевым остатком',
    store: stores[1], thumbnail: 'Д', barcode: '2000000000002', rating: '4.5', reviews: '12', isNew: false,
    metrics: {
      current: ['210,00 ₽', '42%'], actual: ['5 500,00 ₽', '900,00 ₽', '36%', '9 шт.'],
      advertising: ['8%', '440,00 ₽', '2,33%', '7,25 ₽'],
      stock: ['0', '0', '0', '0', '0', '0', '0'],
    },
  },
  {
    article: 'DEMO-YM-03', title: 'Демонстрационный товар ЯМ с неполными данными',
    store: stores[1], thumbnail: 'Д', barcode: '2000000000003', rating: '—', reviews: '—', isNew: null,
    metrics: { actual: ['3 000,00 ₽'], stock: [null, null, null, null, null, '≥ 5', null] },
  },
]

export const totals: Record<string, Metrics> = {
  current: ['-34,00 ₽', '-6,8%'], actual: ['18 500,00 ₽', '2 100,00 ₽', '28%', '27'],
  advertising: ['9,32%', '1 440,00 ₽', null, null], tag: [],
  stock: [null, '8', '20', '8', null, '≥ 5', '28'],
}

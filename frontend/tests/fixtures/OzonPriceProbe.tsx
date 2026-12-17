import { createRoot } from 'react-dom/client'
import { Calculator } from '../../src/ozon/Calculator'
import type { Detail } from '../../src/ozon/api'

const product = {
  store_slug: 'GOGOL', article: 'A-17', name: 'Товар',
  price: {base_price: {amount: 1000.25}, seller_price: {amount: 900}, black_price: {amount: 810}, green_price: {amount: 729}},
  details: {}, commission: {}, logistics: {snapshot: null}, storage: {snapshot: null},
} as Detail

createRoot(document.getElementById('root')!).render(
  <Calculator product={product} calculation={null} setCalculation={() => {}} onApplied={() => {}} />,
)

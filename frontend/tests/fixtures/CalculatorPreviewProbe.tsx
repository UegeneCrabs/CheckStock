import { createRoot } from 'react-dom/client'
import '../../src/index.css'
import { EconomicsLayout, EconomicsPage } from '../../src/unit-economics/EconomicsLayout'
import { calculatorPreview } from '../../src/yandex-economics/calculatorPreview'
import { EconomicsBlocks } from '../../src/yandex-economics/EconomicsBlocks'

const sample = calculatorPreview({store_slug: 'demo', article: 'A-17'})

createRoot(document.getElementById('root')!).render(
  <EconomicsLayout marketplace="Яндекс Маркет" className="yandex-economics" styles={['yandex/calculator.css']}>
    <EconomicsPage label="Юнит-экономика" className="is-yandex-economics" hasDetail>
      <aside className="ue1c-drawer is-open">
        <div className="ue1c-drawer-body" style={{height: '100vh'}}>
          <EconomicsBlocks calculation={sample.calculations[0]} period={sample} preview />
        </div>
      </aside>
    </EconomicsPage>
  </EconomicsLayout>,
)

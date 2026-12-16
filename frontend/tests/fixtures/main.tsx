import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import '../../src/index.css'
import App from '../../src/App'
import { FeatureToggleProbe } from './FeatureToggleProbe'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
      <FeatureToggleProbe />
    </BrowserRouter>
  </StrictMode>,
)

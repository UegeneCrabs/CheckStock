import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link } from 'react-router'
import '../../src/index.css'
import App from '../../src/App'
import { FeatureToggleProbe } from './FeatureToggleProbe'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
      <FeatureToggleProbe />
      <Link to="/supply-schedule">Тестовый переход к расписанию</Link>
      <Link to="/stock">Тестовый переход к складу</Link>
    </BrowserRouter>
  </StrictMode>,
)

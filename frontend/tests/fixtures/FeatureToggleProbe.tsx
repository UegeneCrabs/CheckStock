import { useFeatureToggle } from '../../src/feature-toggles/useFeatureToggle'

export function FeatureToggleProbe() {
  const enabled = useFeatureToggle('alpha')
  return <output aria-label="Тестовая фича alpha">{enabled ? 'включена' : 'выключена'}</output>
}

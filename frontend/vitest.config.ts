import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    projects: [
      {
        extends: true,
        test: { name: 'unit', environment: 'jsdom', include: ['tests/unit/**/*.test.{ts,tsx}'] },
      },
      {
        extends: true,
        test: { name: 'integration', env: { VITE_YANDEX_CALCULATOR_LIVE: '1' }, environment: 'jsdom', include: ['tests/integration/**/*.test.{ts,tsx}'] },
      },
    ],
  },
})

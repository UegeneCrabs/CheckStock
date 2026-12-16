import { defineConfig, mergeConfig } from 'vite'
import base from '../../vite.config.ts'

export default mergeConfig(base, defineConfig({
  plugins: [{
    name: 'feature-toggle-test-entry',
    transformIndexHtml(html, { originalUrl }) {
      if (originalUrl?.split('?', 1)[0] === '/admin/feature-toggles') return html
      return html.replace('/src/main.tsx', '/tests/fixtures/main.tsx')
    },
  }],
}))

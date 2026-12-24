const glyphs = {
  stock: [
    'M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z',
    'm3.3 7 8.7 5 8.7-5',
    'M12 22V12',
  ],
  calendar: ['M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z', 'M16 3v4M8 3v4M3 11h18M8 15h3M8 18h6'],
  analytics: ['M4 19V5M4 19h16m-13-4 4-2 4-2'],
  economics: ['M4 5h16v14H4Z', 'M8 9h8', 'M8 13h3', 'M14 13h2', 'M8 17h3', 'M14 17h2'],
  reports: ['M4 19V5', 'M4 19h16', 'm7 15 4-4 3 2 5-6'],
  finance: ['M4 19V5M4 19h16M7 15v-3M12 15V8M17 15v-5'],
  agents: ['M7 7h10a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3Z', 'M12 3v4M8 12h1m6 0h1m-8 4h8'],
  chevron: ['m9 18 6-6-6-6'],
  admin: [
    'M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z',
    'M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.03 1.56V21h-4v-.08A1.7 1.7 0 0 0 9 19.37a1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.63 15a1.7 1.7 0 0 0-1.56-1.03H3v-4h.08A1.7 1.7 0 0 0 4.63 9a1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.63a1.7 1.7 0 0 0 1.03-1.56V3h4v.08A1.7 1.7 0 0 0 15 4.63a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.37 9a1.7 1.7 0 0 0 1.56 1.03H21v4h-.08A1.7 1.7 0 0 0 19.4 15Z',
  ],
  menu: ['M3 5h18M3 12h18M3 19h18'],
  close: ['M5 5l14 14M19 5 5 19'],
  features: ['M5 21V4m0 1c5-6 9 5 15-1v10c-6 6-10-5-15 1'],
  fullscreen: ['M9 4H4v5M15 4h5v5M20 15v5h-5M9 20H4v-5'],
  restore: ['M4 9h5V4M15 4v5h5M20 15h-5v5M9 20v-5H4'],
  integrations: ['M7 14a5 5 0 1 1 3.9 1.88l-.9 2.12H8v2H4v-3l3-3Z', 'm14 8 2 2m-4 2 2 2'],
  logout: ['M10 17l5-5-5-5', 'M15 12H3', 'M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4'],
}

export type IconName = keyof typeof glyphs

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className={name === 'chevron' ? 'nav-chevron' : 'nav-icon'} viewBox="0 0 24 24" aria-hidden="true">
      {glyphs[name].map((path) => <path key={path} d={path} />)}
    </svg>
  )
}

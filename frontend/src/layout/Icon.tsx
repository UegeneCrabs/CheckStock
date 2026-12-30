import {
  ArrowDown, ArrowUp, ArrowUpDown, Bot, Box, Calculator, CalendarDays, ChartColumn,
  ChartNoAxesCombined, ChevronRight, ChevronDown, CircleQuestionMark, Copy, Flag, Funnel, GripVertical, KeyRound, LogOut, Maximize, Menu,
  Minimize, Minus, Pause, Play, Plus, RotateCcw, RotateCw, Search, Settings, TrendingUp, X,
} from 'lucide-react'

const glyphs = {
  copy: Copy,
  expand: ChevronDown,
  filter: Funnel,
  search: Search,
  plus: Plus,
  minus: Minus,
  grip: GripVertical,
  sort: ArrowUpDown,
  sortUp: ArrowUp,
  sortDown: ArrowDown,
  stock: Box,
  calendar: CalendarDays,
  analytics: ChartNoAxesCombined,
  economics: Calculator,
  reports: TrendingUp,
  finance: ChartColumn,
  agents: Bot,
  chevron: ChevronRight,
  admin: Settings,
  menu: Menu,
  close: X,
  features: Flag,
  fullscreen: Maximize,
  restore: Minimize,
  integrations: KeyRound,
  logout: LogOut,
  pause: Pause,
  play: Play,
  retry: RotateCw,
  help: CircleQuestionMark,
  reset: RotateCcw,
}

export type IconName = keyof typeof glyphs

export function RocketGlyph() {
  return (
    <>
      <path fill="#ffca55" d="M13 24q3 13 6 0Z" />
      <path fill="#c7d9ff" d="M11 14Q5 17 6 25l6-4h8l6 4q1-8-5-11Z" />
      <path fill="white" d="M16 1Q7 9 12 23h8Q25 9 16 1Z" />
      <circle cx="16" cy="12" r="3" fill="#4665ef" />
    </>
  )
}

export function Icon({ name, className, size }: { name: IconName; className?: string; size?: number | string }) {
  const Glyph = glyphs[name]
  return <Glyph size={size} className={className ?? (name === 'chevron' ? 'nav-chevron' : 'nav-icon')} aria-hidden="true" />
}

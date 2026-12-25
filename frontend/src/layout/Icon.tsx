import {
  ArrowDown, ArrowUp, ArrowUpDown, Bot, Box, Calculator, CalendarDays, ChartColumn,
  ChartNoAxesCombined, ChevronRight, ChevronDown, Copy, Flag, Funnel, GripVertical, KeyRound, LogOut, Maximize, Menu,
  Minimize, Minus, Plus, Search, Settings, TrendingUp, X,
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
}

export type IconName = keyof typeof glyphs

export function Icon({ name, className, size }: { name: IconName; className?: string; size?: number | string }) {
  const Glyph = glyphs[name]
  return <Glyph size={size} className={className ?? (name === 'chevron' ? 'nav-chevron' : 'nav-icon')} aria-hidden="true" />
}

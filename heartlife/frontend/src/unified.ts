// Only the local course client mounts the lifestyle views inside its own shell.
export function embeddedRoute(path: string) {
  const page = path.split('/')[1]
  if (page === 'login') return 'expired'
  if (!page || page === 'ecg') return 'records'
  if (page === 'journal' || page === 'weekly-report') return 'journal'
  if (page === 'plans') return 'plans'
  if (page === 'me' || page === 'notifications') return 'account'
  return 'discover'
}

export type JournalDraft = {base:string, text:string}
export interface LocalShell {
  journalDraft?: (day:string, value?:JournalDraft|null) => Promise<JournalDraft|null>
  phone?: boolean
  request: typeof fetch
  myWeek?: (week: string, timezone?: string) => Promise<Omit<import('./types/ecg').EcgWeeklySummaryData, 'ecg_user' | 'expires_at'>>
  navigate: (tab: string, path: string, date?: string) => void
  mount?: (target: HTMLElement, ticket: string, initial: string) => Promise<{
    today: () => Promise<{items: {title:string,completed:boolean}[]}>
    exportLocal: () => Promise<unknown>
    replica: (payload: Record<string, unknown>) => Promise<unknown>
    profile: () => string | undefined
    importLocal: (item: unknown, base: string|null) => Promise<{revision:string}>
    open: (path: string) => Promise<unknown>
    destroy: () => void
  }>
}

declare global {
  interface Window { healthShell?: LocalShell }
}

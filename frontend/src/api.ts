export type Role = 'operator' | 'docs'
export type Source = 'auto' | 'erp' | 'knowledge'
export type Conversation = { id: string; title: string; updated: string }
export type DocumentHit = { document: string; source: string; passage: string }
export type Row = Record<string, string | number | null>
export type RenameSelection = { product: Row; suggestedName?: string }
export type Rename = {
  id: string
  symbol: string
  old_name: string
  new_name: string
  status: string
}
export type Evidence = {
  tool: string
  suggested_name?: string
  arguments: Row
  data: { rows?: Row[]; truncated?: boolean; results?: DocumentHit[]; scope?: string }
}
export type Turn = {
  question: string
  answer: string
  evidence: Evidence[]
  created?: string
  renames?: Rename[]
}
export type ResponseData = Turn & { conversation_id: string }
export type Audit = {
  id: number
  conversation: string
  created: string
  role: Role
  event: string
  tools: string
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message)
  }
}

async function send(path: string, token: string, options: RequestInit) {
  const response = await fetch('/api/' + path, {
    ...options,
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    cache: 'no-store',
    redirect: 'error'
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      typeof data?.detail === 'string'
        ? data.detail
        : 'Nie udało się wykonać zapytania. Spróbuj ponownie.'
    )
  }
  return response
}

export async function request<T>(
  path: string,
  token: string,
  body?: object,
  signal?: AbortSignal
): Promise<T> {
  const response = await send(path, token, {
    method: body ? 'POST' : 'GET',
    body: body && JSON.stringify(body),
    signal
  })
  return response.json()
}

export async function deleteConversation(id: string, token: string) {
  await send('conversations/' + id, token, { method: 'DELETE', signal: AbortSignal.timeout(15000) })
}

export const tools: Record<string, string> = {
  products: 'Asortyment',
  stock: 'Stany magazynowe',
  turnover: 'Obroty',
  contractors: 'Kontrahenci',
  orders: 'Zamówienia',
  sales: 'Sprzedaż',
  search_docs: 'Dokumentacja',
  rename_product: 'Zmiana nazwy produktu'
}

export const events: Record<string, string> = {
  answered: 'Odpowiedź',
  deleted: 'Usunięto rozmowę',
  failed: 'Błąd',
  preview: 'Przygotowano podgląd',
  cancelled: 'Anulowano',
  expired: 'Upłynął czas oczekiwania',
  approved: 'Zatwierdzono. Oczekiwanie na adapter',
  running: 'Adapter realizuje zlecenie',
  saved: 'Zapisano zmianę w nexo',
  conflict: 'Konflikt wersji produktu',
  rejected: 'Adapter odrzucił zmianę',
  unknown: 'Brak potwierdzenia wyniku zapisu'
}

export function localDate(date: string) {
  return new Date(date.replace(' ', 'T') + 'Z').toLocaleString('pl-PL', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit'
  })
}

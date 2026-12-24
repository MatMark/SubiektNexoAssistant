<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  CircleQuestionMark,
  Database,
  Eye,
  EyeOff,
  History,
  Layers,
  LibraryBig,
  LogOut,
  MessageSquare,
  Moon,
  PanelLeft,
  Plus,
  ScrollText,
  Search,
  ShieldCheck,
  Sun,
  Trash2,
  UserRound,
  X
} from '@lucide/vue'
import Answer from './Answer.vue'
import RenameDialog from './RenameDialog.vue'
import RenameNotice from './RenameNotice.vue'
import { prompts } from './prompts'
import {
  ApiError,
  deleteConversation,
  events,
  localDate,
  request,
  tools,
  type Audit,
  type Conversation,
  type ResponseData,
  type Role,
  type Rename,
  type RenameSelection,
  type Source,
  type Turn
} from './api'

type Modal = 'login' | 'help' | 'search' | 'library' | 'audit' | 'delete'
const titles = {
  login: 'Zaloguj się',
  help: 'Pomoc i skróty',
  search: 'Szukaj rozmowy',
  library: 'Biblioteka pytań',
  audit: 'Dziennik zdarzeń',
  delete: 'Usunąć rozmowę?'
}
const sources = { auto: 'Wszystkie źródła', erp: 'Subiekt nexo', knowledge: 'Dokumentacja' }
const role = ref<Role>()
const canRename = ref(false)
const selected = ref<RenameSelection>()
let token = ''
const online = ref<boolean>()
const dark = ref(localStorage.getItem('theme') === 'dark')
const narrow = window.matchMedia('(max-width: 820px)')
const expanded = ref(!narrow.matches)
const modal = ref<Modal>('login')
const dialog = ref<HTMLDialogElement>()
const key = ref('')
const visible = ref(false)
const modalError = ref('')
const busy = ref(false)
const search = ref('')
const draft = ref('')
const source = ref<Source>('auto')
const input = ref<HTMLTextAreaElement>()
const stream = ref<HTMLElement>()
const error = ref('')
const historyError = ref('')
const loading = ref(false)
const conversations = ref<Conversation[]>([])
const toDelete = ref<Conversation>()
const audit = ref<Audit[]>([])
const turns = ref<Turn[]>([])
const current = ref('')
const pending = ref('')
const welcome = computed(() => !turns.value.length && !pending.value && !loading.value)
const title = computed(() => turns.value[0]?.question || pending.value || 'Nowa rozmowa')
const matches = computed(() =>
  conversations.value.filter((c) =>
    c.title.toLocaleLowerCase('pl').includes(search.value.trim().toLocaleLowerCase('pl'))
  )
)
const options = computed(() =>
  prompts.filter((p) => {
    if (role.value === 'docs' || source.value === 'knowledge') return p.docs
    if (source.value === 'erp') return !p.docs
    return true
  })
)
let sendOnLogin = false
let generation = 0
let historyRequest = 0
let controller: AbortController | undefined
let timer: number

function toggleTheme() {
  dark.value = !dark.value
  localStorage.setItem('theme', dark.value ? 'dark' : 'light')
}

async function health() {
  try {
    const res = await fetch('/health', { cache: 'no-store', signal: AbortSignal.timeout(5000) })
    online.value = res.ok && (await res.json()).service === 'api'
  } catch {
    online.value = false
  }
}

function describe(e: unknown) {
  if (e instanceof ApiError) {
    if (e.status === 401 && token) {
      logout()
      return 'Sesja wygasła. Zaloguj się ponownie.'
    }
    return e.message
  }
  return 'Nie można połączyć się z API. Sprawdź połączenie i spróbuj ponownie.'
}

function closeMobile() {
  if (narrow.matches) expanded.value = false
}

async function show(which: Modal, resume = false) {
  if (which !== 'delete') closeMobile()
  modal.value = which
  sendOnLogin = resume
  modalError.value = search.value = key.value = ''
  visible.value = false
  await nextTick()
  dialog.value?.showModal()
  dialog.value?.querySelector<HTMLElement>('input, .cancel-delete')?.focus()
  if (which === 'audit') {
    const id = generation
    try {
      const result = await request<Audit[]>('audit', token)
      if (id === generation) audit.value = result
    } catch (e) {
      modalError.value = describe(e)
    }
  }
}

async function refresh() {
  const id = ++historyRequest
  historyError.value = ''
  try {
    const result = await request<Conversation[]>('conversations', token)
    if (id === historyRequest) conversations.value = result
  } catch (e) {
    if (id === historyRequest) historyError.value = describe(e)
  }
}

function clearDialog() {
  key.value = ''
  toDelete.value = undefined
}

function confirmDelete(conversation: Conversation) {
  toDelete.value = conversation
  void show('delete')
}

async function removeChat() {
  if (!toDelete.value || busy.value) return
  const { id } = toDelete.value
  busy.value = true
  modalError.value = ''
  try {
    await deleteConversation(id, token)
  } catch (e) {
    // Rozmowa mogła już zostać usunięta w innej karcie.
    if (!(e instanceof ApiError && e.status === 404)) {
      const message = describe(e)
      if (token) modalError.value = message
      else error.value = message
      return
    }
  } finally {
    busy.value = false
  }
  dialog.value?.close()
  conversations.value = conversations.value.filter((c) => c.id !== id)
  if (current.value === id) {
    turns.value = []
    current.value = error.value = ''
    closeMobile()
    input.value?.focus()
  }
  void refresh()
}

async function login() {
  if (!key.value.trim() || busy.value) return
  const candidate = key.value.trim()
  busy.value = true
  modalError.value = ''
  try {
    const data = await request<{ role: Role; can_rename: boolean }>('me', candidate)
    if (!dialog.value?.open || modal.value !== 'login' || candidate !== key.value.trim()) return
    token = candidate
    role.value = data.role
    canRename.value = data.role === 'operator' && !!data.can_rename
    generation++
    online.value = true
    dialog.value.close()
    const needsReview = role.value === 'docs' && source.value !== 'knowledge'
    if (role.value === 'docs') {
      source.value = 'knowledge'
      if (sendOnLogin && needsReview)
        error.value =
          'Ten token pozwala pytać wyłącznie o dokumentację. Sprawdź treść pytania przed wysłaniem.'
    }
    void refresh()
    if (sendOnLogin && !needsReview) void submit()
    else input.value?.focus()
  } catch (e) {
    modalError.value =
      e instanceof ApiError && e.status === 401 ? 'Nieprawidłowy token dostępu.' : describe(e)
  } finally {
    busy.value = false
  }
}

function reset() {
  controller?.abort()
  loading.value = false
  turns.value = []
  current.value = draft.value = error.value = pending.value = ''
  source.value = role.value === 'docs' ? 'knowledge' : 'auto'
  closeMobile()
}

function logout() {
  selected.value = undefined
  canRename.value = false
  generation++
  historyRequest++
  token = ''
  role.value = undefined
  conversations.value = []
  audit.value = []
  historyError.value = ''
  dialog.value?.close()
  reset()
}

function newChat() {
  reset()
  input.value?.focus()
}

async function openChat(id: string) {
  dialog.value?.close()
  reset()
  const operation = (controller = new AbortController())
  loading.value = true
  try {
    const result = await request<Turn[]>('conversations/' + id, token, undefined, operation.signal)
    if (operation.signal.aborted) return
    turns.value = result
    current.value = id
    scrollDown()
  } catch (e) {
    if (operation.signal.aborted) return
    if (e instanceof ApiError && e.status === 404) void refresh()
    error.value = describe(e)
  } finally {
    if (!operation.signal.aborted) loading.value = false
  }
}

function usePrompt(item: (typeof prompts)[number]) {
  dialog.value?.close()
  draft.value = item.question
  if (item.docs) source.value = 'knowledge'
  else if (source.value === 'knowledge') source.value = 'auto'
  error.value = ''
  input.value?.focus()
}

function scrollDown() {
  nextTick(() => {
    if (stream.value) stream.value.scrollTop = stream.value.scrollHeight
  })
}

function accepted(job: Rename) {
  selected.value = undefined
  const last = turns.value.at(-1)
  if (!last || last.renames?.some((item) => item.id === job.id)) return
  last.renames ??= []
  last.renames.push(job)
  scrollDown()
  input.value?.focus({ preventScroll: true })
}

function followStatus() {
  const el = stream.value
  if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 60) scrollDown()
}

async function submit() {
  const question = draft.value.trim()
  if (!question || pending.value || loading.value) return
  if (!token) return show('login', true)
  const operation = (controller = new AbortController())
  pending.value = question
  error.value = draft.value = ''
  scrollDown()
  try {
    const data = await request<ResponseData>(
      'chat',
      token,
      {
        question,
        source: source.value,
        conversation_id: current.value || null
      },
      operation.signal
    )
    if (operation.signal.aborted) return
    turns.value.push({ ...data, question })
    current.value = data.conversation_id
    void refresh()
  } catch (e) {
    if (operation.signal.aborted) return
    if (e instanceof ApiError && e.status === 404 && current.value) {
      reset()
      void refresh()
    }
    error.value = describe(e)
    draft.value = question
  } finally {
    if (!operation.signal.aborted) {
      pending.value = ''
      await nextTick()
      stream.value?.lastElementChild?.scrollIntoView({ block: 'start' })
      input.value?.focus({ preventScroll: true })
    }
  }
}

function shortcut(event: KeyboardEvent) {
  if (event.key === 'Escape') closeMobile()
  if (selected.value || dialog.value?.open || !(event.ctrlKey || event.metaKey)) return
  if (event.key.toLowerCase() === 'k') {
    event.preventDefault()
    show(role.value ? 'search' : 'login')
  }
}
function resize() {
  expanded.value = !narrow.matches
}
watch(draft, async () => {
  await nextTick()
  if (input.value) {
    input.value.style.height = 'auto'
    input.value.style.height = input.value.scrollHeight + 'px'
  }
})
onMounted(() => {
  void health()
  timer = window.setInterval(health, 30000)
  window.addEventListener('keydown', shortcut)
  narrow.addEventListener('change', resize)
})
onUnmounted(() => {
  controller?.abort()
  clearInterval(timer)
  window.removeEventListener('keydown', shortcut)
  narrow.removeEventListener('change', resize)
})
</script>

<template>
  <div class="shell" :class="{ dark, expanded }">
    <button
      v-if="expanded"
      class="scrim"
      aria-label="Zamknij panel"
      @click="expanded = false"
    ></button>
    <aside v-if="expanded">
      <div class="brand">
        <img src="/mark.svg" alt="" width="34" height="34" />
        <span>Asystent <b>nexo</b></span>
        <button class="icon mobile" aria-label="Zamknij menu" @click="expanded = false">
          <X />
        </button>
      </div>
      <button class="primary new-chat" @click="newChat"><Plus /> Nowa rozmowa</button>
      <button class="nav" @click="show(role ? 'search' : 'login')">
        <Search />Szukaj rozmowy<kbd>Ctrl K</kbd>
      </button>
      <button class="nav" @click="show('library')"><LibraryBig />Biblioteka pytań</button>
      <h2>Ostatnie rozmowy</h2>
      <div class="recents">
        <div
          v-for="c in conversations"
          :key="c.id"
          class="recent-row"
          :class="{ active: current === c.id }"
        >
          <button class="nav recent" :title="c.title" @click="openChat(c.id)">
            <MessageSquare /><span>{{ c.title }}</span>
          </button>
          <button
            class="icon delete-chat"
            :aria-label="'Usuń rozmowę „' + c.title + '”'"
            title="Usuń rozmowę"
            :disabled="loading || !!pending"
            @click="confirmDelete(c)"
          >
            <Trash2 />
          </button>
        </div>
        <p v-if="historyError" role="alert">{{ historyError }}</p>
        <div v-else-if="!conversations.length" class="empty">
          <History />
          <p>
            {{
              role
                ? 'Tutaj pojawią się Twoje rozmowy.'
                : 'Zaloguj się, aby zobaczyć historię rozmów.'
            }}
          </p>
        </div>
      </div>
      <button v-if="role === 'operator'" class="nav" @click="show('audit')">
        <ScrollText />Dziennik zdarzeń
      </button>
      <button class="nav" @click="show('help')"><CircleQuestionMark />Pomoc i skróty</button>
      <div class="account">
        <button v-if="!role" @click="show('login')">
          <span class="avatar"><UserRound /></span>Zaloguj się<ChevronRight />
        </button>
        <template v-else>
          <span class="avatar"><UserRound /></span>
          <span
            >{{ role === 'docs' ? 'Czytelnik' : 'Operator'
            }}<small>{{ role === 'docs' ? 'Dokumentacja' : 'ERP i dokumentacja' }}</small></span
          >
          <button class="icon" title="Wyloguj się" aria-label="Wyloguj się" @click="logout">
            <LogOut />
          </button>
        </template>
      </div>
    </aside>
    <main>
      <header>
        <button
          class="icon"
          aria-label="Przełącz panel boczny"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          <PanelLeft />
        </button>
        <span class="separator"></span><strong>{{ title }}</strong>
        <div
          class="health"
          :class="{ online, offline: online === false }"
          title="Stan połączenia z backendem"
        >
          <i></i>{{ online === undefined ? 'Łączenie' : online ? 'API online' : 'API offline' }}
        </div>
        <button
          class="icon"
          :title="dark ? 'Tryb jasny' : 'Tryb ciemny'"
          :aria-label="dark ? 'Tryb jasny' : 'Tryb ciemny'"
          @click="toggleTheme"
        >
          <Sun v-if="dark" /><Moon v-else />
        </button>
      </header>
      <div class="workspace" :class="{ welcome }">
        <section v-if="welcome" class="hero">
          <img src="/assistant.svg" alt="" width="184" height="117" />
          <h1>W czym mogę pomóc?</h1>
          <p>
            {{
              role === 'docs'
                ? 'Zapytaj o dokumentację i instrukcje Subiekta nexo.'
                : 'Zapytaj o dane z Subiekta nexo lub przeszukaj dokumentację.'
            }}
          </p>
        </section>
        <div v-else ref="stream" class="stream" aria-live="polite">
          <div v-if="loading" class="thinking">Wczytuję rozmowę…</div>
          <article v-for="(turn, i) in turns" :key="i">
            <div class="bubble">{{ turn.question }}</div>
            <Answer :turn="turn" :can-rename="canRename" @rename="selected = $event" />
            <RenameNotice
              v-for="job in turn.renames"
              :key="job.id"
              :job="job"
              :token="token"
              @updated="followStatus"
            />
          </article>
          <article v-if="pending">
            <div class="bubble">{{ pending }}</div>
            <div class="thinking" role="status">
              <img src="/mark.svg" width="25" alt="" />Przygotowuję odpowiedź<span>•••</span>
            </div>
          </article>
        </div>
        <div class="compose-area">
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <form class="composer" @submit.prevent="submit">
            <textarea
              v-model="draft"
              ref="input"
              rows="1"
              maxlength="1500"
              aria-label="Pytanie"
              placeholder="Zadaj pytanie…"
              :disabled="loading || !!pending"
              @keydown.enter.exact="
                (e) => {
                  if (!e.isComposing) {
                    e.preventDefault()
                    submit()
                  }
                }
              "
            ></textarea>
            <div class="compose-actions">
              <label class="source" :class="{ fixed: role === 'docs' }">
                <Layers v-if="source === 'auto'" /><Database
                  v-else-if="source === 'erp'"
                /><BookOpen v-else /> {{ sources[source] }}<ChevronDown v-if="role !== 'docs'" />
                <select
                  v-model="source"
                  aria-label="Źródło danych"
                  :disabled="role === 'docs' || !!pending"
                >
                  <option v-for="(name, id) in sources" :key="id" :value="id">{{ name }}</option>
                </select>
              </label>
              <small v-if="draft.length > 1300">{{ draft.length }}/1500</small>
              <button
                type="submit"
                class="primary send"
                aria-label="Wyślij pytanie"
                title="Wyślij pytanie (Enter)"
                :disabled="!draft.trim() || !!pending || loading"
              >
                <ArrowUp />
              </button>
            </div>
          </form>
        </div>
        <section v-if="welcome" class="suggestions" aria-label="Przykładowe pytania">
          <button v-for="item in options.slice(0, 4)" :key="item.caption" @click="usePrompt(item)">
            <span class="topic" :class="item.color"><component :is="item.icon" /></span
            ><ArrowUpRight /> <strong>{{ item.topic }}</strong><span>{{ item.caption }}</span>
          </button>
        </section>
      </div>
      <footer>Asystent może się mylić. Sprawdź ważne informacje w źródłach.</footer>
    </main>

    <RenameDialog
      v-if="selected && canRename"
      :token="token"
      :conversation-id="current"
      :product="selected.product"
      :suggested-name="selected.suggestedName"
      @close="selected = undefined"
      @accepted="accepted"
    />
    <dialog
      ref="dialog"
      aria-labelledby="modal-title"
      @close="clearDialog"
      @cancel="busy && $event.preventDefault()"
      @click.self="!busy && dialog?.close()"
    >
      <div class="modal-body">
        <div class="modal-head">
          <h2 id="modal-title">{{ titles[modal] }}</h2>
          <button class="icon" aria-label="Zamknij" :disabled="busy" @click="dialog?.close()">
            <X />
          </button>
        </div>
        <p v-if="modalError" role="alert" class="error">{{ modalError }}</p>
        <form v-if="modal === 'login'" @submit.prevent="login">
          <p>
            Wpisz token z lokalnego pliku <code>.env</code>. Użyj <code>API_TOKEN</code> do pracy z
            ERP lub <code>DOCS_TOKEN</code> do dokumentacji.
          </p>
          <label for="token">Token dostępu</label>
          <div class="field">
            <input
              id="token"
              v-model="key"
              :type="visible ? 'text' : 'password'"
              autocomplete="off"
              spellcheck="false"
              :disabled="busy"
              required
            />
            <button
              type="button"
              class="icon"
              :aria-label="visible ? 'Ukryj token' : 'Pokaż token'"
              @click="visible = !visible"
            >
              <EyeOff v-if="visible" /><Eye v-else />
            </button>
          </div>
          <small><ShieldCheck />Token jest przechowywany tylko w pamięci tej karty.</small>
          <button class="primary" :disabled="!key.trim() || busy">
            {{ busy ? 'Logowanie…' : 'Zaloguj się' }}
          </button>
        </form>
        <template v-else-if="modal === 'delete' && toDelete">
          <p class="delete-title">
            <strong>„{{ toDelete.title }}”</strong>
          </p>
          <p>
            Rozmowa zniknie z historii wszystkich osób korzystających z tego tokenu. Tej operacji
            nie można cofnąć.
          </p>
          <div class="delete-actions">
            <button class="cancel-delete" :disabled="busy" @click="dialog?.close()">Anuluj</button>
            <button class="confirm-delete" :disabled="busy" @click="removeChat">
              <Trash2 />{{ busy ? 'Usuwanie…' : 'Usuń rozmowę' }}
            </button>
          </div>
        </template>
        <template v-else-if="modal === 'search'">
          <div class="field">
            <Search /><input
              v-model="search"
              aria-label="Szukaj w tytułach"
              placeholder="Szukaj w tytułach rozmów"
            />
          </div>
          <button v-for="c in matches" :key="c.id" class="nav result" @click="openChat(c.id)">
            {{ c.title }}<small>{{ localDate(c.updated) }}</small>
          </button>
          <p v-if="!matches.length">Nie znaleziono rozmów.</p>
        </template>
        <template v-else-if="modal === 'library'">
          <p>Wybierz pytanie i dostosuj je przed wysłaniem.</p>
          <button
            v-for="item in options"
            :key="item.question"
            class="nav prompt"
            @click="usePrompt(item)"
          >
            <span class="topic" :class="item.color"><component :is="item.icon" /></span
            >{{ item.question }}
          </button>
        </template>
        <template v-else-if="modal === 'audit'">
          <p v-if="!audit.length">Brak zdarzeń do wyświetlenia.</p>
          <div v-for="a in audit" :key="a.id" class="audit">
            <Check v-if="['answered', 'saved'].includes(a.event)" />
            <Trash2 v-else-if="a.event === 'deleted'" />
            <History v-else-if="['approved', 'running', 'preview'].includes(a.event)" />
            <X v-else />
            <span
              >{{
                a.tools
                  ? a.tools
                      .split(',')
                      .map((t) => tools[t] ?? t)
                      .join(', ')
                  : 'Rozmowa'
              }}
              <small
                >{{ a.role === 'docs' ? 'Czytelnik' : 'Operator' }} ·
                {{ events[a.event] ?? a.event }}</small
              >
              <small v-if="a.tools === 'rename_product'">{{ a.conversation }}</small>
            </span>
            <small>{{ localDate(a.created) }}</small>
          </div>
        </template>
        <template v-else>
          <p>
            Wybierz źródło pod polem pytania. W trybie „Wszystkie źródła” asystent sam wybiera
            między ERP a dokumentacją.
          </p>
          <p>
            Rozwiń tabelę lub fragment dokumentacji pod odpowiedzią, aby sprawdzić dane. Historia
            jest wspólna dla osób korzystających z tego samego tokenu.
          </p>
          <p><kbd>Enter</kbd> Wyślij pytanie</p>
          <p><kbd>Shift + Enter</kbd> Nowy wiersz</p>
          <p><kbd>Ctrl + K</kbd> Wyszukaj rozmowę</p>
        </template>
      </div>
    </dialog>
  </div>
</template>

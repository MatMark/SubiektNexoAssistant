<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ArrowDown, ShieldCheck, X } from '@lucide/vue'
import { ApiError, events, request, type RenameSelection } from './api'

type Job = {
  id: string
  server: string
  database: string
  product_id: number
  symbol: string
  old_name: string
  new_name: string
  status: string
  expires: number
  adapter_seen: boolean
}
const props = defineProps<RenameSelection & { token: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref(props.suggestedName ?? String(props.product.name))
const job = ref<Job>()
const busy = ref(false)
const error = ref('')
const waiting = computed(() => ['approved', 'running'].includes(job.value?.status ?? ''))
let timer: number
let active = true

async function preview() {
  if (busy.value || job.value) return
  busy.value = true
  error.value = ''
  try {
    job.value = await request<Job>('renames', props.token, {
      product_id: props.product.id,
      symbol: props.product.symbol,
      old_name: props.product.name,
      new_name: name.value.trim()
    })
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Nie udało się przygotować podglądu.'
  } finally {
    busy.value = false
  }
}

async function refresh() {
  if (!job.value || !active) return
  try {
    job.value = await request<Job>('renames/' + job.value.id, props.token)
    error.value = ''
    if (waiting.value && active) timer = window.setTimeout(refresh, 2000)
  } catch {
    error.value =
      'Nie udało się sprawdzić stanu. Sprawdź operację w dzienniku i w nexo przed kolejną próbą.'
  }
}

async function checkAdapter() {
  busy.value = true
  await refresh()
  busy.value = false
}

async function decide(approve: boolean) {
  if (!job.value || busy.value || job.value.status !== 'preview') return
  busy.value = true
  try {
    job.value = await request<Job>('renames/' + job.value.id + '/decision', props.token, {
      approve
    })
    if (approve) await refresh()
    else emit('close')
  } catch {
    await refresh()
    if (job.value.status === 'preview') error.value = 'Nie udało się przekazać decyzji.'
  } finally {
    busy.value = false
  }
}

function close() {
  if (busy.value) return
  if (job.value?.status === 'preview' && !error.value) void decide(false)
  else emit('close')
}
onMounted(() => dialog.value?.showModal())
onUnmounted(() => {
  active = false
  window.clearTimeout(timer)
})
</script>
<template>
  <dialog ref="dialog" aria-labelledby="rename-title" @cancel.prevent="close">
    <div class="modal-body rename">
      <div class="modal-head">
        <h2 id="rename-title">{{ job ? 'Zmiana nazwy produktu' : 'Zmień nazwę produktu' }}</h2>
        <button class="icon" aria-label="Zamknij" :disabled="busy" @click="close"><X /></button>
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p>
        <strong>{{ product.symbol }}</strong> · ID {{ product.id }}
      </p>
      <form v-if="!job" @submit.prevent="preview">
        <label for="new-name">Nowa nazwa</label>
        <div class="field">
          <input id="new-name" v-model="name" maxlength="255" autofocus required />
        </div>
        <small>Przed zatwierdzeniem zobaczysz aktualną nazwę i bazę docelową.</small>
        <button class="primary" :disabled="busy || !name.trim() || name.trim() === product.name">
          Pokaż podgląd
        </button>
      </form>
      <template v-else>
        <small>{{ job.server }} · {{ job.database }}</small>
        <div class="diff">
          <small>Przed zmianą</small><strong>{{ job.old_name }}</strong>
          <ArrowDown />
          <small>Po zmianie</small><strong>{{ job.new_name }}</strong>
        </div>
        <p
          v-if="!job.adapter_seen && ['preview', 'approved'].includes(job.status)"
          class="error"
          role="alert"
        >
          Brak kontaktu z adapterem Sfery w ostatnich 15 sekundach. Uruchom na Windows
          <code>uv run --frozen python scripts/run_sfera.py</code>. Zatwierdzone zlecenie czeka na
          odbiór przez 60 sekund.
          <button
            v-if="job.status === 'preview'"
            class="recheck"
            :disabled="busy"
            @click="checkAdapter"
          >
            Sprawdź ponownie
          </button>
        </p>
        <template v-if="job.status === 'preview'">
          <p>
            Potwierdzenie zleci zapis przez Sferę. Podgląd jest ważny do
            {{ new Date(job.expires * 1000).toLocaleTimeString('pl-PL') }}.
          </p>
          <div class="decisions">
            <button :disabled="busy" @click="decide(false)">Anuluj</button>
            <button class="primary" :disabled="busy" @click="decide(true)">
              <ShieldCheck />Zatwierdź zapis
            </button>
          </div>
        </template>
        <template v-else>
          <p role="status">
            <strong>{{ events[job.status] }}</strong>
          </p>
          <p v-if="waiting">Możesz zamknąć okno i sprawdzić wynik w dzienniku zdarzeń.</p>
          <p v-if="job.status === 'conflict'">
            Produkt zmienił się po odczycie. Wyszukaj go ponownie.
          </p>
          <p v-if="job.status === 'unknown'">
            Sprawdź dane bezpośrednio w nexo przed kolejną próbą.
          </p>
          <p v-if="job.status === 'saved'">
            Wyszukaj produkt ponownie, aby zobaczyć bieżące dane. Historia rozmowy zachowuje
            wcześniejszy wynik.
          </p>
          <small>Identyfikator operacji {{ job.id }}</small>
        </template>
      </template>
    </div>
  </dialog>
</template>
<style scoped>
.rename {
  overflow-wrap: anywhere;
}
.recheck {
  display: block;
  margin-top: 6px;
  color: var(--accent);
  text-decoration: underline;
}
.diff {
  display: grid;
  gap: 5px;
  background: var(--side);
  border-radius: 12px;
  padding: 15px;
  margin: 14px 0;
}
.diff svg {
  color: var(--accent);
  margin: 4px 0;
}
.decisions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.decisions .primary {
  padding: 0 16px;
}
</style>

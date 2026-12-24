<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Check, CircleCheck, CircleAlert, Clock3 } from '@lucide/vue'
import { ApiError, events, request, type Rename } from './api'

const props = defineProps<{ job: Rename; token: string }>()
const emit = defineEmits<{ updated: [] }>()
const status = ref(props.job.status)
const unavailable = ref('')
const waiting = computed(() => ['approved', 'running'].includes(status.value))
const details: Record<string, string> = {
  approved: 'Czekam na odbiór przez adapter Sfery.',
  running: 'Sfera zapisuje zmianę.',
  saved: 'Sfera potwierdziła zapis. Wcześniejsza tabela pokazuje stan sprzed zmiany.',
  conflict: 'Produkt zmienił się po odczycie. Wyszukaj go ponownie.',
  rejected: 'Sprawdź dane i uprawnienia operatora w nexo.',
  expired: 'Adapter nie odebrał zlecenia na czas. Sprawdź, czy działa.',
  unknown: 'Przed kolejną próbą sprawdź nazwę bezpośrednio w nexo.'
}
let timer: number
const controller = new AbortController()

async function poll() {
  const { signal } = controller
  if (signal.aborted || !waiting.value) return
  try {
    const result = await request<Rename>(
      'renames/' + props.job.id,
      props.token,
      undefined,
      AbortSignal.any([signal, AbortSignal.timeout(10000)])
    )
    if (signal.aborted) return
    status.value = result.status
    unavailable.value = ''
    if (!waiting.value) emit('updated')
  } catch (e) {
    if (e instanceof ApiError && [401, 403, 404].includes(e.status)) {
      unavailable.value = 'Sprawdź dostęp do zlecenia i dane w nexo przed kolejną próbą.'
      return
    }
    unavailable.value = 'Ponowię sprawdzanie automatycznie. Nie wysyłaj zlecenia ponownie.'
  }
  if (waiting.value && !signal.aborted)
    timer = window.setTimeout(poll, unavailable.value ? 5000 : 2000)
}

onMounted(() => {
  if (waiting.value) timer = window.setTimeout(poll, 1500)
})
onUnmounted(() => {
  controller.abort()
  window.clearTimeout(timer)
})
</script>

<template>
  <section class="notice" role="status" aria-label="Zmiana nazwy produktu">
    <Check />
    <div>
      <strong>Przyjęto zlecenie zmiany nazwy · {{ job.symbol }}</strong>
      <p>„{{ job.old_name }}” → „{{ job.new_name }}”</p>
    </div>
    <Clock3 v-if="waiting" />
    <CircleCheck v-else-if="status === 'saved'" class="success" />
    <CircleAlert v-else class="warning" />
    <div v-if="unavailable">
      <strong>Nie udało się sprawdzić wyniku.</strong>
      <p>{{ unavailable }}</p>
    </div>
    <div v-else>
      <strong v-if="!waiting" :class="status === 'saved' ? 'success' : 'warning'">
        {{ events[status] }}
      </strong>
      <p>{{ details[status] }}</p>
    </div>
  </section>
</template>

<style scoped>
.notice {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px 10px;
  margin-top: 16px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--side);
}
svg {
  margin-top: 1px;
  color: var(--accent);
}
p {
  color: var(--soft);
}
.success {
  color: light-dark(#08774d, #69ddb1);
}
.warning {
  color: var(--error);
}
</style>

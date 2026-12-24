<script setup lang="ts">
import { ref } from 'vue'
import { BookOpen, Check, ChevronDown, Copy, Database } from '@lucide/vue'
import { localDate, tools, type RenameSelection, type Turn } from './api'

const props = defineProps<{ turn: Turn; canRename: boolean }>()
defineEmits<{ rename: [selection: RenameSelection] }>()
const copied = ref('')
async function copy() {
  try {
    await navigator.clipboard.writeText(props.turn.answer)
    copied.value = 'Skopiowano'
  } catch {
    copied.value = 'Brak dostępu do schowka'
  }
  setTimeout(() => {
    copied.value = ''
  }, 2200)
}

const labels: Record<string, string> = {
  id: 'ID',
  symbol: 'Symbol',
  name: 'Nazwa',
  warehouse: 'Magazyn',
  location: 'Lokalizacja',
  price_list: 'Cennik',
  currency: 'Waluta',
  available: 'Dostępne',
  unit: 'J.m.',
  net: 'Netto',
  gross: 'Brutto',
  number: 'Numer',
  issued: 'Wystawienie',
  due: 'Termin',
  status: 'Status',
  documents: 'Dokumenty',
  term: 'Szukana fraza',
  start: 'Od',
  end: 'Do',
  below: 'Poniżej',
  kind: 'Rodzaj',
  limit: 'Limit',
  question: 'Pytanie'
}
function format(key: string, value: string | number | null) {
  if (value == null) return '—'
  if (['issued', 'due', 'start', 'end'].includes(key))
    return String(value).slice(0, 10).split('-').reverse().join('.')
  if (['available', 'net', 'gross'].includes(key)) {
    const [whole, fraction = ''] = String(value).split('.')
    const digits = fraction.replace(/0+$/, '').padEnd(key === 'available' ? 0 : 2, '0')
    return whole.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0') + (digits ? ',' + digits : '')
  }
  return value
}
</script>

<template>
  <div class="reply">
    <div class="author">
      <img src="/mark.svg" alt="" width="24" height="24" />Asystent nexo
      <small v-if="turn.created">{{ localDate(turn.created) }}</small>
    </div>
    <div class="prose">
      <template v-for="(part, i) in turn.answer.split(/\*\*(.+?)\*\*/g)" :key="i"
        ><strong v-if="i % 2">{{ part }}</strong
        ><template v-else>{{ part }}</template></template
      >
    </div>
    <small v-if="!turn.evidence.length">Odpowiedź bez pobrania danych ze źródeł</small>
    <template v-for="(item, index) in turn.evidence" :key="index">
      <section v-if="item.data.results" class="documents">
        <h3><BookOpen /> Źródła w dokumentacji</h3>
        <details v-for="(hit, i) in item.data.results" :key="i" class="doc">
          <summary>
            <span class="rank">{{ i + 1 }}</span>{{ hit.document }}<ChevronDown />
          </summary>
          <div class="excerpt">{{ hit.passage }}</div>
          <small>{{ hit.source }}</small>
        </details>
        <small v-if="!item.data.results.length">Brak pasujących fragmentów.</small>
      </section>
      <details v-else class="table-wrap" :open="item.tool !== 'stock' && item.tool !== 'turnover'">
        <summary>
          <Database /> {{ tools[item.tool] }}
          <small>{{ item.data.rows?.length }}</small><ChevronDown />
        </summary>
        <div class="filters">
          <template v-for="(value, key) in item.arguments" :key="key">
            <span v-if="value != null"
              >{{ labels[key] ?? key }} <b>{{ format(key, value) }}</b></span
            >
          </template>
        </div>
        <div v-if="item.data.rows?.length" class="scroll-table" tabindex="0">
          <table>
            <thead>
              <tr>
                <th v-if="canRename && item.tool === 'products'">Operacje</th>
                <th v-for="key in Object.keys(item.data.rows[0])" :key="key">
                  {{ labels[key] ?? key }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in item.data.rows" :key="i">
                <td v-if="canRename && item.tool === 'products'">
                  <button
                    class="rename-action"
                    @click="$emit('rename', { product: row, suggestedName: item.suggested_name })"
                  >
                    Zmień nazwę
                  </button>
                </td>
                <td v-for="key in Object.keys(item.data.rows[0])" :key="key">
                  {{ format(key, row[key]) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else>Brak danych dla podanych parametrów.</p>
        <p v-if="item.data.truncated">Wynik częściowy. Zawęź kryteria wyszukiwania.</p>
      </details>
    </template>
    <button class="copy" @click="copy">
      <Check v-if="copied === 'Skopiowano'" /><Copy v-else />{{ copied || 'Kopiuj odpowiedź' }}
    </button>
  </div>
</template>
<style scoped>
.rename-action {
  color: var(--accent);
  font-size: 13px;
}
.rename-action:hover {
  text-decoration: underline;
}
</style>

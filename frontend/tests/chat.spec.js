import { test, expect } from '@playwright/test'

const id = '1c6b7b63-e400-4d15-8245-2cb576606689'
const token = 'temporary-test-token'

async function setup(page, role) {
  const turns = []
  await page.route('**/health', (route) => route.fulfill({ json: { service: 'api' } }))
  await page.route('**/api/**', async (route) => {
    const req = route.request()
    const path = new URL(req.url()).pathname
    if (req.headers().authorization !== 'Bearer ' + token)
      return route.fulfill({ status: 401, json: {} })
    if (path === '/api/me')
      return route.fulfill({ json: { role, can_rename: role === 'operator' } })
    if (path === '/api/conversations')
      return route.fulfill({
        json: turns.length ? [{ id, title: turns[0].question, updated: '2026-03-01 10:30:00' }] : []
      })
    if (path === '/api/conversations/' + id) {
      if (req.method() === 'DELETE') {
        turns.length = 0
        return route.fulfill({ status: 204 })
      }
      return route.fulfill({ json: turns })
    }
    if (path === '/api/chat') {
      const body = req.postDataJSON()
      const doc = { document: 'Waluty', source: 'SDK#test', passage: 'Pole Symbol ma trzy znaki.' }
      const result = {
        question: body.question,
        answer: '**Wynik** <img src=x onerror=alert(1)>',
        evidence:
          role === 'docs'
            ? [{ tool: 'search_docs', data: { results: [doc] }, arguments: {} }]
            : [
                {
                  tool: 'products',
                  arguments: { term: 'Balsam' },
                  data: {
                    rows: [
                      {
                        id: 100000,
                        symbol: 'BANAW200',
                        name: 'Balsam ' + 'N'.repeat(100),
                        net: '34.900000',
                        currency: 'PLN'
                      }
                    ]
                  }
                }
              ]
      }
      turns.push(result)
      return route.fulfill({ json: { ...result, conversation_id: id } })
    }
    await route.abort()
  })
  await page.goto('/')
}
async function login(page) {
  await page.locator('.account button').click()
  await page.locator('#token').fill(token)
  await page.locator('dialog .primary').click()
  await expect(page.locator('dialog')).not.toBeVisible()
}

test('operator widzi tabelę, kontynuuje rozmowę i odtwarza historię', async ({ page }) => {
  await setup(page, 'operator')
  await login(page)
  await page.getByLabel('Źródło danych').selectOption('erp')
  await page.locator('.suggestions button').first().click()
  const pending = page.waitForRequest('**/api/chat')
  await page.getByLabel('Pytanie', { exact: true }).press('Enter')
  expect((await pending).postDataJSON().source).toBe('erp')
  await expect(page.locator('table')).toContainText('34,90')
  await expect(page.locator('.prose img')).toHaveCount(0)
  await expect(page.locator('.prose strong')).toHaveText('Wynik')
  const followup = page.waitForRequest('**/api/chat')
  await page.locator('textarea').fill('Druga wiadomość')
  await page.locator('.send').click()
  expect((await followup).postDataJSON().conversation_id).toBe(id)
  await expect(page.locator('.reply')).toHaveCount(2)
  await page.locator('.new-chat').click()
  await page.keyboard.press('Control+k')
  await page.locator('dialog input').fill('balsam')
  await page.locator('.result').click()
  await expect(page.locator('table')).toHaveCount(2)
  await page.setViewportSize({ width: 360, height: 720 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  expect(
    await page
      .locator('.scroll-table')
      .first()
      .evaluate((e) => e.scrollWidth > e.clientWidth)
  ).toBe(true)
})

test('czytelnik ma tylko dokumentację i może wyświetlić fragment źródła', async ({ page }) => {
  await setup(page, 'docs')
  await login(page)
  await expect(page.locator('.source select')).toBeDisabled()
  await expect(page.locator('.source select')).toHaveValue('knowledge')
  await page.locator('.suggestions button').first().click()
  await page.locator('.send').click()
  await page.locator('.doc summary').click()
  await expect(page.locator('.excerpt')).toContainText('trzy znaki')
  await expect(page.locator('.doc small')).toHaveText('SDK#test')
  await page.getByRole('button', { name: 'Wyloguj się' }).click()
  await expect(page.locator('.reply')).toHaveCount(0)
  expect(
    await page.evaluate(() => [...Object.values(localStorage), ...Object.values(sessionStorage)])
  ).not.toContain(token)
})

test('na telefonie logowanie po wyborze pytania zachowuje szkic', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await setup(page, 'operator')
  await expect(page.locator('aside')).not.toBeVisible()
  await page.locator('.suggestions button').first().click()
  await page.locator('.send').click()
  await page.locator('#token').fill('invalid')
  await page.locator('dialog .primary').click()
  await expect(page.getByRole('alert')).toBeVisible()
  await page.locator('#token').fill(token)
  await page.locator('dialog .primary').click()
  await expect(page.locator('table')).toContainText('BANAW200')
  await page.getByLabel('Przełącz panel boczny').click()
  await expect(page.locator('.recent')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('aside')).not.toBeVisible()
})

test('usunięcie aktywnej rozmowy wymaga potwierdzenia i czyści wyniki wyszukiwania', async ({
  page
}) => {
  await setup(page, 'docs')
  await login(page)
  await page.locator('textarea').fill('Pytanie testowe')
  await page.locator('.send').click()
  const remove = page.getByRole('button', { name: 'Usuń rozmowę „Pytanie testowe”' })
  await remove.click()
  await expect(page.locator('dialog')).toContainText('Pytanie testowe')
  await page.getByRole('button', { name: 'Anuluj' }).click()
  await expect(page.locator('.reply')).toHaveCount(1)
  await remove.click()
  await page.locator('.confirm-delete').click()
  await expect(page.locator('.empty')).toBeVisible()
  await expect(page.locator('.reply')).toHaveCount(0)
  await expect(page.locator('.hero')).toBeVisible()
  await page.keyboard.press('Control+k')
  await expect(page.locator('dialog')).toContainText('Nie znaleziono rozmów')
})

test('błąd usuwania na telefonie pozwala spróbować ponownie bez utraty szkicu', async ({
  page
}) => {
  await setup(page, 'operator')
  await login(page)
  await page.locator('textarea').fill('Pierwsze pytanie')
  await page.locator('.send').click()
  await expect(page.locator('.recent')).toBeVisible()
  await page.locator('.new-chat').click()
  await page.locator('textarea').fill('Nowy szkic')
  await page.setViewportSize({ width: 360, height: 720 })
  await page.getByLabel('Przełącz panel boczny').click()
  await page.route(
    '**/api/conversations/' + id,
    (route) =>
      route.fulfill({
        status: 503,
        json: { detail: 'Spróbuj ponownie' }
      }),
    { times: 1 }
  )
  await page.locator('.delete-chat').click()
  await page.locator('.confirm-delete').click()
  await expect(page.getByRole('alert')).toHaveText('Spróbuj ponownie')
  await page.locator('.confirm-delete').click()
  await expect(page.locator('.empty')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('textarea')).toHaveValue('Nowy szkic')
})

test('polecenie w czacie uzupełnia nazwę, a brak adaptera jest widoczny przed decyzją', async ({
  page
}) => {
  await setup(page, 'operator')
  await login(page)
  const product = { id: 100009, symbol: 'PEFLEUR15', name: 'Fleur 15ml perfumy toalet.' }
  const proposed = 'Pefleur 15 test'
  await page.route('**/api/chat', (route) =>
    route.fulfill({
      json: {
        answer: 'Propozycja zmiany',
        conversation_id: id,
        evidence: [
          {
            tool: 'products',
            arguments: { term: product.symbol },
            data: { rows: [product] },
            suggested_name: proposed
          }
        ]
      }
    })
  )
  const calls = []
  await page.route(/\/api\/renames(?:\/|$)/, (route) => {
    const request = route.request()
    calls.push(request.postDataJSON())
    return route.fulfill({
      json: {
        ...request.postDataJSON(),
        id,
        status: request.url().endsWith('/decision') ? 'cancelled' : 'preview',
        adapter_seen: false,
        expires: Date.now() / 1000 + 300
      }
    })
  })
  await page.locator('textarea').fill('Zmień jego nazwę na "Pefleur 15 test"')
  await page.locator('.send').click()
  await page.getByRole('button', { name: 'Zmień nazwę' }).click()
  await expect(page.getByLabel('Nowa nazwa')).toHaveValue(proposed)
  expect(calls).toEqual([])
  await page.getByText('Pokaż podgląd').click()
  await expect(page.getByRole('alert')).toContainText('Brak kontaktu z adapterem')
  await expect(page.locator('.diff')).toContainText(product.name)
  await page.getByRole('button', { name: 'Anuluj' }).click()
  await expect(page.locator('.rename')).not.toBeVisible()
  await expect(page.locator('.notice')).toHaveCount(0)
  expect(calls).toEqual([
    { product_id: product.id, symbol: product.symbol, old_name: product.name, new_name: proposed },
    { approve: false }
  ])
})

test('zmiana wymaga osobnego zatwierdzenia po podglądzie', async ({ page }) => {
  await setup(page, 'operator')
  const decisions = []
  let preview
  await page.route(/\/api\/renames(?:\/|$)/, (route) => {
    const req = route.request()
    if (req.url().endsWith('/renames')) {
      preview = {
        ...req.postDataJSON(),
        server: 'test',
        database: 'Nexo_Demo',
        id,
        status: 'preview',
        expires: Date.now() / 1000 + 300
      }
      return route.fulfill({ json: preview })
    }
    if (req.url().endsWith('/decision')) {
      const decision = req.postDataJSON()
      decisions.push(decision)
      return route.fulfill({
        json: { ...preview, status: decision.approve ? 'approved' : 'cancelled' }
      })
    }
    return route.fulfill({ json: { ...preview, status: 'saved' } })
  })
  await login(page)
  await page.locator('.suggestions button').first().click()
  await page.locator('.send').click()
  for (const approve of [false, true]) {
    await page.getByRole('button', { name: 'Zmień nazwę' }).click()
    await page.getByLabel('Nowa nazwa').fill('Nazwa po zmianie')
    await page.getByText('Pokaż podgląd').click()
    await expect(page.locator('.diff')).toContainText('Nazwa po zmianie')
    await expect(page.locator('.rename')).toContainText('Nexo_Demo')
    expect(decisions).not.toContainEqual({ approve: true })
    await page.getByRole('button', { name: approve ? 'Zatwierdź zapis' : 'Anuluj' }).click()
    if (!approve) await expect(page.locator('.rename')).not.toBeVisible()
  }
  const notice = page.locator('.stream .notice')
  await expect(page.locator('.rename')).not.toBeVisible()
  await expect(notice).toContainText('Przyjęto zlecenie zmiany nazwy · BANAW200')
  await expect(notice).toContainText('Nazwa po zmianie')
  await expect(notice).toContainText('Zapisano zmianę w nexo')
  await expect(notice).toContainText('Przyjęto zlecenie')
  expect(decisions).toEqual([{ approve: false }, { approve: true, conversation_id: id }])
})

test('powrót do czatu wznawia sprawdzanie i pokazuje konflikt bez powtórnego zapisu', async ({
  page
}) => {
  await setup(page, 'operator')
  await login(page)
  await page.locator('textarea').fill('Pokaż balsam')
  await page.locator('.send').click()
  await page.locator('.new-chat').click()
  const job = {
    id,
    symbol: 'BANAW200',
    old_name: 'Balsam',
    new_name: 'Balsam test',
    status: 'running'
  }
  await page.route('**/api/conversations/' + id, (route) =>
    route.fulfill({
      json: [{ question: 'Pokaż balsam', answer: 'Balsam', evidence: [], renames: [job] }]
    })
  )
  const calls = []
  await page.route('**/api/renames/**', (route) => {
    calls.push(route.request().method())
    return route.fulfill({ json: { ...job, status: 'conflict' } })
  })
  await page.locator('.recent').first().click()
  const notice = page.locator('.notice')
  await expect(notice).toContainText('Sfera zapisuje zmianę')
  await expect(notice).toContainText('Konflikt wersji produktu')
  await expect(notice).not.toContainText('Zapisano zmianę')
  await page.setViewportSize({ width: 360, height: 720 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  expect(calls).toEqual(['GET'])
})

test('utrata odpowiedzi po zatwierdzeniu nie powoduje ponowienia zapisu', async ({ page }) => {
  await setup(page, 'operator')
  await login(page)
  let preview
  let decisions = 0
  let checked = false
  await page.route(/\/api\/renames(?:\/|$)/, (route) => {
    const req = route.request()
    if (req.url().endsWith('/renames')) {
      preview = {
        ...req.postDataJSON(),
        id,
        status: 'preview',
        adapter_seen: true,
        expires: Date.now() / 1000 + 300
      }
      return route.fulfill({ json: preview })
    }
    if (req.url().endsWith('/decision')) {
      decisions++
      return route.abort()
    }
    if (decisions === 1 && !checked) {
      checked = true
      return route.fulfill({ status: 503, json: {} })
    }
    return route.fulfill({ json: { ...preview, conversation_id: id, status: 'unknown' } })
  })
  await page.locator('textarea').fill('Pokaż balsam')
  await page.locator('.send').click()
  await page.getByRole('button', { name: 'Zmień nazwę' }).click()
  await page.getByLabel('Nowa nazwa').fill('Test')
  await page.getByText('Pokaż podgląd').click()
  await page.getByText('Zatwierdź zapis').click()
  await expect(page.getByText('Zatwierdź zapis')).not.toBeVisible()
  await page.getByText('Sprawdź stan zlecenia').click()
  await expect(page.locator('.notice')).toContainText('Brak potwierdzenia wyniku zapisu')
  await expect(page.locator('.notice')).not.toContainText('Zapisano zmianę')
  expect(decisions).toBe(1)
})

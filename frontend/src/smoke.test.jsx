// End-to-end UI smoke test: renders every page against the REAL running backend (seeded demo data).
// Start the API first (see README: "Run the tests"); the suite skips itself if the API is not reachable.
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import App from './App'
import { setToken } from './api'
import { AuthProvider } from './auth'

const base = window.__API_BASE__
let up = false
beforeAll(async () => { try { up = (await fetch(`${base}/health`)).ok } catch { up = false } })
const errors = []
const spy = vi.spyOn(console, 'error').mockImplementation((...a) => { errors.push(a.map(String).join(' ')) })
afterAll(() => spy.mockRestore())

const tokens = {}
async function login(email) {
  if (tokens[email]) return setToken(tokens[email])
  const r = await fetch(`${base}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password: 'Demo@1234' }) })
  tokens[email] = (await r.json()).access_token
  setToken(tokens[email])
}
const open = (path) => render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)

const PAGES = [['/', 'Today'], ['/tasks', 'Tasks'], ['/planner', 'Planner'], ['/time', 'Time tracker'], ['/insights', 'AI insights'], ['/reports', 'Reports'], ['/balance', 'Project balance'], ['/delivery', 'Requirements coverage'], ['/settings', 'Settings']]

describe('UI against the live API', () => {
  it('shows the login page with demo accounts when signed out', async (ctx) => {
    if (!up) return ctx.skip()
    setToken(null)
    open('/')
    expect(await screen.findByText(/Your day, planned/i)).toBeTruthy()
    expect(await screen.findByText(/arjun@timeai.dev/)).toBeTruthy()
  })
  for (const [email, extra] of [['arjun@timeai.dev', []], ['maya@timeai.dev', [['/team', 'Team']]], ['admin@timeai.dev', [['/team', 'Team'], ['/admin', 'Admin']]]]) {
    for (const [path, title] of [...PAGES, ...extra]) {
      it(`${email} can open ${path}`, async (ctx) => {
        if (!up) return ctx.skip()
        errors.length = 0
        await login(email)
        open(path)
        await screen.findByRole('heading', { level: 1, name: title }, { timeout: 30000 })
        await waitFor(() => expect(screen.queryByText('Loading...')).toBeNull(), { timeout: 30000 })
        expect(screen.queryByRole('alert')).toBeNull()
        expect(errors.filter((e) => !/act\(|not wrapped in act|width\(0\)|ResponsiveContainer/.test(e))).toEqual([])
      })
    }
  }
  it('dashboard shows the day ribbon, recommendations and wellbeing radar for Priya', async (ctx) => {
    if (!up) return ctx.skip()
    await login('priya@timeai.dev')
    open('/')
    expect(await screen.findByText('Day ribbon', {}, { timeout: 30000 })).toBeTruthy()
    expect(await screen.findByText(/Wellbeing radar/)).toBeTruthy()
    expect(await screen.findByText(/Needs attention/)).toBeTruthy()
    expect(await screen.findByText(/Protect your recovery time/)).toBeTruthy()
  })
})

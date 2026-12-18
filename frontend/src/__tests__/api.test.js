import { ApiError, api, request, tokens } from '../lib/api'

const json = (status, body) => new Response(body === undefined ? null : JSON.stringify(body), { status })

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); vi.restoreAllMocks() })

describe('api client', () => {
  it('sends the bearer token and parses JSON', async () => {
    tokens.set({ access: 'A1', refresh: 'R1' })
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(200, { ok: true }))
    await expect(request('/v1/blogs/')).resolves.toEqual({ ok: true })
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer A1')
  })

  it('refreshes an expired access token once and retries, storing the rotated refresh token', async () => {
    tokens.set({ access: 'old', refresh: 'R1' })
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(json(401, { detail: 'expired' }))
      .mockResolvedValueOnce(json(200, { access: 'new', refresh: 'R2' }))   // /api/token/refresh/
      .mockResolvedValueOnce(json(200, { id: 7 }))                          // the retry
    await expect(api.payments.get(7)).resolves.toEqual({ id: 7 })
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/token\/refresh\/$/)
    expect(fetchMock.mock.calls[2][1].headers.Authorization).toBe('Bearer new')
    expect(tokens.refresh).toBe('R2')
  })

  it('shares one refresh between simultaneous requests', async () => {
    tokens.set({ access: 'old', refresh: 'R1' })
    let refreshCalls = 0
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
      if (String(url).endsWith('/api/token/refresh/')) { refreshCalls += 1; return json(200, { access: 'new', refresh: 'R2' }) }
      return init.headers.Authorization === 'Bearer new' ? json(200, { ok: 1 }) : json(401, {})
    })
    await Promise.all([request('/a/'), request('/b/'), request('/c/')])
    expect(refreshCalls).toBe(1)
  })

  it('clears tokens and announces expiry when the refresh token is rejected', async () => {
    tokens.set({ access: 'old', refresh: 'dead' })
    const expired = vi.fn()
    window.addEventListener('auth:expired', expired)
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(401, { detail: 'nope' }))
    await expect(request('/v1/blogs/')).rejects.toBeInstanceOf(ApiError)
    expect(tokens.access).toBeNull()
    expect(expired).toHaveBeenCalled()
    window.removeEventListener('auth:expired', expired)
  })

  it('never sends a token to endpoints that opt out, and never tries to refresh for them', async () => {
    tokens.set({ access: 'A1', refresh: 'R1' })
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(401, { detail: 'Bad credentials' }))
    await expect(api.auth.login('ada', 'wrong')).rejects.toMatchObject({ status: 401, message: 'Bad credentials' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined()
  })

  it('turns DRF errors into readable messages and per-field errors', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(400, { phone: ['Enter a valid Safaricom number.'], amount: ['Too small.'] }))
    const error = await api.payments.start('1', 0).catch((e) => e)
    expect(error.message).toBe('Enter a valid Safaricom number.')
    expect(error.fields).toEqual({ phone: 'Enter a valid Safaricom number.', amount: 'Too small.' })
  })

  it('reports a network failure as status 0', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(request('/v1/blogs/', { auth: false })).rejects.toMatchObject({ status: 0, message: expect.stringMatching(/Cannot reach/) })
  })

  it('keeps tokens only for the session unless "remember me" is ticked, and refreshes stay put', () => {
    tokens.set({ access: 'A', refresh: 'R' }, false)
    expect(sessionStorage.getItem('devblogs.refresh')).toBe('R')
    expect(localStorage.getItem('devblogs.refresh')).toBeNull()
    tokens.set({ access: 'A2', refresh: 'R2' })                 // a rotation: same store as before
    expect(sessionStorage.getItem('devblogs.refresh')).toBe('R2')
    tokens.set({ access: 'A3', refresh: 'R3' }, true)           // signing in again, remembered
    expect(localStorage.getItem('devblogs.refresh')).toBe('R3')
    expect(sessionStorage.getItem('devblogs.refresh')).toBeNull()
    tokens.clear()
    expect(tokens.access).toBeNull()
  })
})

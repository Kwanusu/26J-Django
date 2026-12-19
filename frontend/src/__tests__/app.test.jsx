import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { AuthProvider } from '../lib/auth'

const json = (body, status = 200) => new Response(JSON.stringify(body), { status })

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider><App /></AuthProvider>
    </MemoryRouter>,
  )
}

const article = (id, extra = {}) => ({
  id, title: `Story ${id}`, body: 'A long enough body of text. '.repeat(20), author: 1, is_published: true,
  published_on: '2026-12-01', image_url: null, cover_url: 'http://api.test/covers/1.svg', comment_count: 0, like_count: 0, rating_count: 2, average_rating: 4.5, ...extra,
})

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    const u = String(url)
    if (u.includes('/v1/authors/')) return json({ count: 1, next: null, previous: null, results: [{ id: 1, first_name: 'Ada', last_name: 'Lovelace' }] })
    if (u.includes('/v1/blogs/1/')) return json(article(1))
    if (u.includes('/v1/blogs/')) return json({ count: 2, next: null, previous: null, results: [article(1), article(2)] })
    return json({ detail: 'Not found.' }, 404)
  })
})

describe('pages', () => {
  it('home is a landing page: hero, featured story, latest stories, writers and a call to action', async () => {
    renderAt('/')
    expect(screen.getByRole('heading', { name: /community stories/i, level: 1 })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Story 1', level: 2 })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Story 2', level: 3 })).toBeInTheDocument()
    expect(screen.getAllByText('Ada Lovelace').length).toBeGreaterThan(0)
    expect(screen.getByRole('heading', { name: /meet the writers/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /something worth saying/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /start reading/i })).toHaveAttribute('href', '/stories')
  })

  it('the stories page lists every story as a card', async () => {
    renderAt('/stories')
    expect(screen.getByRole('heading', { name: 'All stories', level: 1 })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Story 1', level: 3 })).toBeInTheDocument()
  })

  it('an article page renders the story and reader response', async () => {
    renderAt('/articles/1')
    expect(await screen.findByRole('heading', { name: 'Story 1', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('By Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByText('4.5')).toBeInTheDocument()
  })

  it('protected pages send visitors to sign in', async () => {
    renderAt('/support')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })

  it('unknown addresses show the 404 page', async () => {
    renderAt('/nowhere')
    await waitFor(() => expect(screen.getByText(/has gone missing/i)).toBeInTheDocument())
  })

  it('a failed request offers a retry instead of a blank page', async () => {
    globalThis.fetch.mockRejectedValue(new TypeError('Failed to fetch'))
    renderAt('/')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })
})

describe('edit and delete buttons', () => {
  const signIn = (me) => {
    localStorage.setItem('devblogs.access', 'a'); localStorage.setItem('devblogs.refresh', 'r'); localStorage.setItem('devblogs.username', me.username)
    const base = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation(async (url, init) => {
      const u = String(url)
      if (u.endsWith('/api/me/')) return json(me)
      if (u.includes('/v1/authors/')) return json({ count: 1, next: null, previous: null, results: [{ id: 1, first_name: 'Ada', last_name: 'Lovelace', user: 7 }] })
      return base(url, init)
    })
  }
  const buttons = async () => { await screen.findByRole('heading', { name: 'Story 1', level: 1 }); await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledWith(expect.stringContaining('/api/me/'), expect.anything())) }

  it.each([
    ['a visitor', null, false],
    ['a viewer', { id: 9, username: 'v', role: 'viewer' }, false],
    ['an author who does not own it', { id: 8, username: 'a2', role: 'author' }, false],
    ['the author who owns it', { id: 7, username: 'ada', role: 'author' }, true],
    ['an editor', { id: 2, username: 'ed', role: 'editor' }, true],
  ])('%s %s see them', async (_who, me, visible) => {
    if (me) signIn(me)
    renderAt('/articles/1')
    await screen.findByRole('heading', { name: 'Story 1', level: 1 })
    if (me) await buttons()
    await new Promise((r) => setTimeout(r, 50))
    expect(!!screen.queryByRole('link', { name: 'Edit this piece' })).toBe(visible)
    expect(!!screen.queryByRole('button', { name: 'Delete' })).toBe(visible)
  })
})

describe('my profile', () => {
  const profile = { username: 'pia', first_name: 'Pia', last_name: '', email: 'pia@example.com', bio: '', phone: '', role: 'viewer', two_factor_enabled: false, avatar_url: null, date_joined: '2026-01-02T00:00:00Z' }
  const signIn = (patch) => {
    localStorage.setItem('devblogs.access', 'a'); localStorage.setItem('devblogs.refresh', 'r'); localStorage.setItem('devblogs.username', 'pia')
    const base = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation(async (url, init) => {
      const u = String(url)
      if (u.endsWith('/api/me/')) return json({ id: 3, username: 'pia', role: 'viewer', is_admin: false })
      if (u.endsWith('/api/profile/')) return patch(init) ?? json(profile)
      return base(url, init)
    })
  }

  it('signed-out visitors are sent to sign in, never to the Django site', async () => {
    renderAt('/profile')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })

  it('shows your details and saves changes without leaving the app', async () => {
    const bodies = []
    signIn((init) => (init?.method === 'PATCH' ? (bodies.push(JSON.parse(init.body)), json({ ...profile, last_name: 'Lopez' })) : null))
    renderAt('/profile')
    expect(await screen.findByDisplayValue('Pia')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Last name'), 'Lopez')
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Profile updated')
    expect(bodies[0]).toMatchObject({ first_name: 'Pia', last_name: 'Lopez', email: 'pia@example.com' })
  })

  it('shows a server error next to the field', async () => {
    signIn((init) => (init?.method === 'PATCH' ? json({ email: ['Another account already uses this email.'] }, 400) : null))
    renderAt('/profile')
    await userEvent.click(await screen.findByRole('button', { name: 'Save changes' }))
    expect(await screen.findByText('Another account already uses this email.')).toBeInTheDocument()
  })

  it('the menu links to the in-app profile page', async () => {
    signIn(() => null)
    renderAt('/')
    await userEvent.click(await screen.findByRole('button', { name: /pia/i }))
    expect(screen.getByRole('menuitem', { name: 'My profile' })).toHaveAttribute('href', '/profile')
  })
})

describe('admin area', () => {
  const asUser = (me) => {
    localStorage.setItem('devblogs.access', 'a'); localStorage.setItem('devblogs.refresh', 'r'); localStorage.setItem('devblogs.username', me.username)
    const base = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation(async (url, init) => {
      const u = String(url)
      if (u.endsWith('/api/me/')) return json(me)
      if (u.includes('/api/console/users/')) return json({ count: 1, next: null, previous: null, results: [{ id: 5, username: 'rita', email: 'r@x.com', first_name: '', last_name: '', is_active: true, is_superuser: false, date_joined: '2026-01-02T00:00:00Z', role: 'viewer', two_factor_enabled: false, last_seen: null }] })
      return base(url, init)
    })
  }

  it('visitors are asked to sign in', async () => {
    renderAt('/admin')
    expect(await screen.findByRole('heading', { name: /admin sign-in required/i })).toBeInTheDocument()
  })

  it('signed-in non-admins see a 403 and no admin link', async () => {
    asUser({ id: 2, username: 'ed', role: 'editor', is_admin: false })
    renderAt('/admin/users')
    expect(await screen.findByRole('heading', { name: /administrators only/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument()
  })

  it('admins get the navigation, a link in the masthead and the user table', async () => {
    asUser({ id: 1, username: 'boss', role: 'admin', is_admin: true })
    renderAt('/admin/users')
    expect(await screen.findByRole('cell', { name: /rita/ })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Admin sections' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Admin' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Role for rita' })).toHaveValue('viewer')
  })
})

describe('sign in and sign up', () => {
  it('the password field can be revealed', async () => {
    renderAt('/login')
    const password = await screen.findByLabelText('Password')
    expect(password).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(password).toHaveAttribute('type', 'text')
  })

  it('register checks that the passwords match before calling the API', async () => {
    renderAt('/register')
    await userEvent.type(await screen.findByLabelText('Username'), 'wambui')
    await userEvent.type(screen.getByLabelText('Email address'), 'w@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'a-long-unusual-pass-42')
    await userEvent.type(screen.getByLabelText('Confirm password'), 'something-else')
    await userEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText('The two passwords do not match.')).toBeInTheDocument()
    expect(globalThis.fetch.mock.calls.some(([url]) => String(url).includes('/auth/register/'))).toBe(false)
  })

  it('register shows the API\'s per-field errors and signs in on success', async () => {
    const base = globalThis.fetch.getMockImplementation()
    let accepted = false
    globalThis.fetch.mockImplementation(async (url, init) => {
      if (String(url).includes('/auth/register/')) {
        return accepted
          ? json({ access: 'A', refresh: 'R', user: { id: 9, username: 'wambui', email: 'w@example.com' } }, 201)
          : json({ username: ['That username is taken.'] }, 400)
      }
      return base(url, init)
    })
    renderAt('/register')
    const fill = async () => {
      await userEvent.clear(screen.getByLabelText('Username')); await userEvent.type(screen.getByLabelText('Username'), 'wambui')
      await userEvent.clear(screen.getByLabelText('Email address')); await userEvent.type(screen.getByLabelText('Email address'), 'w@example.com')
      await userEvent.clear(screen.getByLabelText('Password')); await userEvent.type(screen.getByLabelText('Password'), 'a-long-unusual-pass-42')
      await userEvent.clear(screen.getByLabelText('Confirm password')); await userEvent.type(screen.getByLabelText('Confirm password'), 'a-long-unusual-pass-42')
    }
    await screen.findByLabelText('Username')
    await fill()
    await userEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText('That username is taken.')).toBeInTheDocument()
    accepted = true
    await userEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => expect(localStorage.getItem('devblogs.access')).toBe('A'))
  })
})

describe('cover pictures', () => {
  it('every story on the home page shows its cover, photo or generated', async () => {
    renderAt('/')
    await screen.findByRole('heading', { name: 'Story 1', level: 2 })
    const covers = document.querySelectorAll('img[src*="/covers/"]')
    expect(covers.length).toBe(2)   // the lead story and the one row
  })
})

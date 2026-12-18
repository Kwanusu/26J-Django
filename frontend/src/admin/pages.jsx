import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDate, formatDateTime, kes } from '../lib/format'
import ListPage, { confirmThen } from './ListPage'
import { Badge, RowButton, selectClass } from './ui'

const ROLES = [['admin', 'Admin'], ['editor', 'Editor'], ['author', 'Author'], ['viewer', 'Viewer']]
const when = (iso) => <span className="whitespace-nowrap text-faint">{formatDateTime(iso)}</span>

export function UsersPage() {
  const { me } = useAuth()
  return (
    <ListPage
      resource="users" kicker="People" title="Users" noun="user" searchHint="Search by username, email or name"
      filters={[
        { name: 'role', label: 'Role', options: ROLES },
        { name: 'status', label: 'Status', options: [['active', 'Active'], ['inactive', 'Inactive']] },
      ]}
      columns={[
        { label: 'User', render: (u) => (
          <>
            <span className="font-medium">{u.username}</span>
            {u.is_superuser && <span className="ml-2"><Badge>Superuser</Badge></span>}
            <div className="text-faint">{u.email || `${u.first_name} ${u.last_name}`.trim() || '–'}</div>
          </>
        ) },
        { label: 'Role', render: (u, { act, busy }) => {
          const locked = u.is_superuser || u.id === me?.id
          return (
            <select
              className={selectClass} aria-label={`Role for ${u.username}`} value={u.role ?? 'viewer'} disabled={locked || busy}
              onChange={(e) => act(() => api.admin.updateUser(u.id, { role: e.target.value }))}
            >
              {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          )
        } },
        { label: 'Status', render: (u) => <Badge kind={u.is_active ? 'good' : 'bad'}>{u.is_active ? 'Active' : 'Inactive'}</Badge> },
        { label: '2FA', render: (u) => (u.two_factor_enabled ? 'On' : <span className="text-faint">Off</span>) },
        { label: 'Last seen', render: (u) => (u.last_seen ? when(u.last_seen) : <span className="text-faint">Never</span>) },
        { label: 'Joined', render: (u) => <span className="whitespace-nowrap text-faint">{formatDate(u.date_joined.slice(0, 10))}</span> },
        { label: '', right: true, render: (u, { act, busy }) => (u.is_superuser || u.id === me?.id ? null : (
          <RowButton
            danger={u.is_active} disabled={busy}
            onClick={confirmThen(u.is_active ? `Deactivate ${u.username}? They will be signed out of the site.` : `Reactivate ${u.username}?`,
              () => act(() => api.admin.updateUser(u.id, { is_active: !u.is_active })))}
          >
            {u.is_active ? 'Deactivate' : 'Reactivate'}
          </RowButton>
        )) },
      ]}
    />
  )
}

export function ArticlesPage() {
  return (
    <ListPage
      resource="articles" kicker="Content" title="Articles" noun="article" searchHint="Search by title or author"
      filters={[{ name: 'status', label: 'Status', options: [['published', 'Published'], ['draft', 'Drafts']] }]}
      columns={[
        { label: 'Title', render: (a) => <Link className="font-medium text-ink no-underline hover:underline" to={`/articles/${a.id}`}>{a.title}</Link> },
        { label: 'Author', render: (a) => a.author_name },
        { label: 'Status', render: (a) => <Badge kind={a.is_published ? 'good' : 'quiet'}>{a.is_published ? 'Published' : 'Draft'}</Badge> },
        { label: 'Likes', right: true, render: (a) => a.like_count },
        { label: 'Comments', right: true, render: (a) => a.comment_count },
        { label: 'Rating', right: true, render: (a) => (a.rating_count ? `${a.average_rating.toFixed(1)} (${a.rating_count})` : '–') },
        { label: '', right: true, render: (a, { act, busy }) => (
          <span className="flex justify-end gap-4">
            <RowButton disabled={busy} onClick={() => act(() => api.admin.togglePublish(a.id))}>{a.is_published ? 'Unpublish' : 'Publish'}</RowButton>
            <Link className="text-accent underline underline-offset-[0.2em]" to={`/write/${a.id}`}>Edit</Link>
            <RowButton danger disabled={busy} onClick={confirmThen(`Delete "${a.title}" permanently?`, () => act(() => api.admin.remove('articles', a.id)))}>Delete</RowButton>
          </span>
        ) },
      ]}
    />
  )
}

export function CommentsPage() {
  return (
    <ListPage
      resource="comments" kicker="Moderation" title="Comments" noun="comment" searchHint="Search text, person or article"
      columns={[
        { label: 'Comment', render: (c) => <span className="block max-w-[34rem] whitespace-pre-line font-serif text-[1rem] leading-snug">{c.body}</span> },
        { label: 'By', render: (c) => c.username },
        { label: 'On', render: (c) => <Link className="text-ink underline underline-offset-[0.2em]" to={`/articles/${c.article}`}>{c.article_title}</Link> },
        { label: 'Posted', render: (c) => when(c.created_at) },
        { label: '', right: true, render: (c, { act, busy }) => (
          <RowButton danger disabled={busy} onClick={confirmThen('Delete this comment?', () => act(() => api.admin.remove('comments', c.id)))}>Delete</RowButton>
        ) },
      ]}
    />
  )
}

function download(blob, name) {
  const url = URL.createObjectURL(blob)
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.append(a); a.click(); a.remove()
  URL.revokeObjectURL(url)
}

export function SubscribersPage() {
  return (
    <ListPage
      resource="subscribers" kicker="Audience" title="Subscribers" noun="subscriber" searchHint="Search by email"
      actions={<button className="btn btn-ghost !px-4 !py-[0.55rem]" onClick={async () => download(await api.admin.exportSubscribers(), 'subscribers.csv')}>Export CSV</button>}
      columns={[
        { label: 'Email', render: (s) => <span className="font-medium">{s.email}</span> },
        { label: 'Subscribed', render: (s) => when(s.created_at) },
        { label: '', right: true, render: (s, { act, busy }) => (
          <RowButton danger disabled={busy} onClick={confirmThen(`Remove ${s.email} from the list?`, () => act(() => api.admin.remove('subscribers', s.id)))}>Remove</RowButton>
        ) },
      ]}
    />
  )
}

const payKind = { success: 'good', failed: 'bad', cancelled: 'bad', pending: 'quiet' }

export function PaymentsPage() {
  return (
    <ListPage
      resource="payments" kicker="Money" title="Payments" noun="payment" searchHint="Search phone, receipt or person"
      filters={[{ name: 'status', label: 'Status', options: [['success', 'Successful'], ['pending', 'Pending'], ['failed', 'Failed'], ['cancelled', 'Cancelled']] }]}
      columns={[
        { label: 'Receipt', render: (p) => (p.mpesa_receipt ? <span className="font-medium tracking-wide">{p.mpesa_receipt}</span> : <span className="text-faint">–</span>) },
        { label: 'Amount', right: true, render: (p) => <span className="whitespace-nowrap tabular-nums">{kes(p.amount)}</span> },
        { label: 'Status', render: (p) => <Badge kind={payKind[p.status]}>{p.status}</Badge> },
        { label: 'Phone', render: (p) => <span className="tabular-nums">{p.phone}</span> },
        { label: 'Person', render: (p) => p.username ?? <span className="text-faint">–</span> },
        { label: 'Note', render: (p) => <span className="text-faint">{p.status === 'success' ? '' : p.result_desc}</span> },
        { label: 'Started', render: (p) => when(p.created_at) },
      ]}
    />
  )
}

const EVENTS = [['login', 'Login'], ['logout', 'Logout'], ['login_failed', 'Failed login'], ['role_changed', 'Role changed'], ['account_status', 'Account status']]

export function ActivityPage() {
  return (
    <ListPage
      resource="activity" kicker="Security" title="Activity log" noun="event" searchHint="Search username or IP address"
      filters={[{ name: 'event', label: 'Event', options: EVENTS }]}
      columns={[
        { label: 'When', render: (e) => when(e.created_at) },
        { label: 'Event', render: (e) => <Badge kind={e.event === 'login_failed' ? 'bad' : 'quiet'}>{EVENTS.find(([v]) => v === e.event)?.[1] ?? e.event}</Badge> },
        { label: 'User', render: (e) => e.username || <span className="text-faint">anonymous</span> },
        { label: 'IP address', render: (e) => <span className="tabular-nums">{e.ip_address ?? '–'}</span> },
        { label: 'Detail', render: (e) => <span className="text-soft">{e.detail}</span> },
      ]}
    />
  )
}

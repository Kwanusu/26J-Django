import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import { formatDateTime, kes, plural } from '../lib/format'
import Notice from '../components/Notice'
import { Badge, PageHead, Stat } from './ui'

const eventLabel = { login: 'Login', logout: 'Logout', login_failed: 'Failed login', role_changed: 'Role changed', account_status: 'Account status' }

export default function Overview() {
  useTitle('Admin overview')
  const { data, error, loading, reload } = useAsync(() => api.admin.stats(), [])

  if (loading) return <div className="skeleton h-96" aria-hidden="true" />
  if (error) return <Notice>{error.message}</Notice>

  const { users, content, audience, payments, security, recent_activity: recent } = data
  const biggest = Math.max(1, ...users.by_role.map((r) => r.count))

  return (
    <>
      <PageHead kicker="Control room" title="Overview">
        <button className="linkish" onClick={reload}>Refresh</button>
      </PageHead>

      <dl className="grid grid-cols-2 gap-x-8 gap-y-7 md:grid-cols-4">
        <Stat label="Users" value={users.total} note={`${users.new_this_week} new this week`} />
        <Stat label="Published" value={content.published} note={plural(content.drafts, 'draft')} />
        <Stat label="Subscribers" value={audience.subscribers} note={`${audience.new_subscribers_this_week} new this week`} />
        <Stat label="Raised (KES)" value={payments.total_kes.toLocaleString('en-KE')} note={`${kes(payments.last_30_days_kes)} in 30 days`} />
        <Stat label="Comments" value={content.comments} />
        <Stat label="Likes" value={content.likes} />
        <Stat label="Average rating" value={content.average_rating ?? '–'} />
        <Stat label="Failed logins, 24h" value={security.failed_logins_24h} note={`${users.two_factor} users with 2FA`} />
      </dl>

      <div className="mt-12 grid gap-x-12 gap-y-10 xl:grid-cols-2">
        <section aria-labelledby="roles">
          <h2 id="roles" className="label mb-3 border-t border-strong pt-3 text-ink">People by role</h2>
          <ul className="space-y-3 font-sans text-[0.875rem]">
            {users.by_role.map((r) => (
              <li key={r.role}>
                <div className="mb-1 flex justify-between"><span>{r.label}</span><span className="tabular-nums text-faint">{r.count}</span></div>
                <div className="h-[6px] bg-sunk"><div className="h-full bg-accent" style={{ width: `${(100 * r.count) / biggest}%` }} /></div>
              </li>
            ))}
          </ul>
          <p className="mt-4 font-sans text-[0.8125rem]"><Link className="link" to="/admin/users">Manage users &rarr;</Link></p>
        </section>

        <section aria-labelledby="payments">
          <h2 id="payments" className="label mb-3 border-t border-strong pt-3 text-ink">M-Pesa payments</h2>
          <dl className="grid grid-cols-3 gap-4 font-sans">
            {[['Successful', payments.successful], ['Pending', payments.pending], ['Failed or cancelled', payments.failed]].map(([l, n]) => (
              <div key={l}><dt className="text-[0.7rem] uppercase tracking-[0.1em] text-faint">{l}</dt><dd className="m-0 mt-1 font-serif text-[1.6rem] font-semibold tabular-nums">{n}</dd></div>
            ))}
          </dl>
          <p className="mt-4 font-sans text-[0.8125rem]"><Link className="link" to="/admin/payments">See all payments &rarr;</Link></p>
        </section>

        <section aria-labelledby="top">
          <h2 id="top" className="label mb-1 border-t border-strong pt-3 text-ink">Most liked articles</h2>
          <ol>
            {content.top_articles.map((a, i) => (
              <li key={a.id} className="grid grid-cols-[1.7rem_1fr] border-t border-rule py-3 first:border-t-0">
                <span className="text-2xl font-semibold leading-none text-rule" aria-hidden="true">{i + 1}</span>
                <div>
                  <Link className="font-medium text-ink no-underline hover:underline" to={`/articles/${a.id}`}>{a.title}</Link>
                  <p className="font-sans text-[0.78rem] text-faint">{a.author_name} &middot; {plural(a.like_count, 'like')} &middot; {plural(a.comment_count, 'comment')}</p>
                </div>
              </li>
            ))}
            {content.top_articles.length === 0 && <li className="text-soft">No published articles yet.</li>}
          </ol>
        </section>

        <section aria-labelledby="recent">
          <h2 id="recent" className="label mb-1 border-t border-strong pt-3 text-ink">Recent activity</h2>
          <ul className="font-sans text-[0.875rem]">
            {recent.map((e) => (
              <li key={e.id} className="flex flex-wrap items-baseline gap-x-3 border-t border-rule py-[0.6rem] first:border-t-0">
                <Badge kind={e.event === 'login_failed' ? 'bad' : 'quiet'}>{eventLabel[e.event] ?? e.event}</Badge>
                <span className="font-medium">{e.username || 'anonymous'}</span>
                <span className="text-faint">{formatDateTime(e.created_at)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 font-sans text-[0.8125rem]"><Link className="link" to="/admin/activity">Full activity log &rarr;</Link></p>
        </section>
      </div>
    </>
  )
}

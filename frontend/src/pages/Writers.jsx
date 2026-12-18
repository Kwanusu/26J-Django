import { api, fetchAll } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import { authorName } from '../lib/format'
import Notice from '../components/Notice'

export default function Writers() {
  useTitle('Writers')
  const { data, error, loading } = useAsync(() => fetchAll(api.authors.list), [])

  return (
    <>
      <p className="label text-accent">The byline</p>
      <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">Our writers</h1>
      <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">The people behind the stories.</p>
      {loading && <div className="skeleton mt-8 h-32" aria-hidden="true" />}
      <Notice>{error?.message}</Notice>
      {data && (
        <ul className="mt-8 columns-[16rem] gap-12">
          {data.map((a) => <li className="break-inside-avoid border-t border-rule py-3 text-[1.4rem] font-medium" key={a.id}>{authorName(a)}</li>)}
        </ul>
      )}
    </>
  )
}

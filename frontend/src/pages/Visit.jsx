import { api } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import MapView from '../components/MapView'
import Notice from '../components/Notice'

export default function Visit() {
  useTitle('Visit')
  const { data, error, loading } = useAsync(() => api.location(), [])

  return (
    <>
      <p className="label text-accent">The newsroom</p>
      <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">Visit us</h1>
      <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">Come and say hello. We are always glad to meet our readers.</p>
      <Notice>{error?.message}</Notice>
      {loading && <div className="skeleton mt-8 h-64" aria-hidden="true" />}
      {data && (
        <div className="mt-9 grid items-start gap-x-14 gap-y-10 md:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
          <div>
            <p className="label">Address</p>
            <address className="mb-4 mt-2 text-[1.4rem] not-italic leading-[1.4]">{data.name}<br />{data.address}</address>
            <a className="btn btn-ghost" href={data.directions_url} target="_blank" rel="noopener noreferrer">Get directions</a>
          </div>
          <MapView lat={data.lat} lng={data.lng} title={data.name} />
        </div>
      )}
    </>
  )
}

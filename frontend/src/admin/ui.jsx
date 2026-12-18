/** Small building blocks shared by every admin page. */

const tone = {
  good: 'border-accent text-accent',
  bad: 'border-danger text-danger',
  quiet: 'border-rule text-faint',
}

export function Badge({ kind = 'quiet', children }) {
  return (
    <span className={`inline-block border px-[0.4rem] py-[0.05rem] font-sans text-[0.68rem] font-medium uppercase tracking-[0.1em] ${tone[kind]}`}>
      {children}
    </span>
  )
}

export function PageHead({ kicker, title, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-strong pb-4">
      <div>
        <p className="label text-accent">{kicker}</p>
        <h1 className="mt-1 text-[2rem]">{title}</h1>
      </div>
      {children}
    </div>
  )
}

export function Table({ children }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse font-sans text-[0.875rem]">{children}</table>
    </div>
  )
}

export const Th = ({ children, right }) => (
  <th scope="col" className={`whitespace-nowrap border-b border-strong px-3 py-2 text-[0.68rem] font-medium uppercase tracking-[0.12em] text-faint ${right ? 'text-right' : 'text-left'}`}>
    {children}
  </th>
)

export const Td = ({ children, right, className = '' }) => (
  <td className={`border-b border-rule px-3 py-[0.7rem] align-top ${right ? 'text-right' : ''} ${className}`}>{children}</td>
)

/** Small action button inside a table row. */
export function RowButton({ danger, children, ...props }) {
  return (
    <button
      className={`cursor-pointer whitespace-nowrap border-0 bg-transparent p-0 font-sans text-[0.8125rem] underline underline-offset-[0.2em] disabled:opacity-50 ${danger ? 'text-danger' : 'text-accent'}`}
      {...props}
    >
      {children}
    </button>
  )
}

export const selectClass =
  'rounded-lg border border-rule bg-sunk px-3 py-[0.55rem] font-sans text-[0.8125rem] focus:border-accent focus:outline-none disabled:opacity-50'

export function Stat({ label, value, note }) {
  return (
    <div className="border-t border-strong pt-3">
      <dt className="font-sans text-[0.68rem] font-medium uppercase tracking-[0.12em] text-faint">{label}</dt>
      <dd className="m-0 mt-1 text-[2.1rem] font-semibold leading-none tabular-nums">{value}</dd>
      {note && <p className="mt-2 font-sans text-[0.78rem] text-faint">{note}</p>}
    </div>
  )
}

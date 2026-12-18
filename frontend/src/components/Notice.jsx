const kinds = {
  error: 'border-l-danger text-danger',
  ok: 'border-l-accent',
  info: 'border-l-ink',
}

export default function Notice({ kind = 'error', children, className = '', ...rest }) {
  if (!children) return null
  return (
    <div className={`rounded-lg border-l-[3px] bg-sunk px-4 py-[0.7rem] font-sans text-[0.92rem] ${kinds[kind]} ${className}`} role={kind === 'error' ? 'alert' : 'status'} {...rest}>
      {children}
    </div>
  )
}

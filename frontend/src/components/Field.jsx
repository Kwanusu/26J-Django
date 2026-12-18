import { useId, useState } from 'react'
import { EyeIcon, EyeOffIcon } from './icons'

/** A labelled input with an optional leading icon, an error line, and (for passwords) a show/hide toggle. */
export default function Field({ label, icon: Icon, type = 'text', error, hint, aside, ...props }) {
  const id = useId()
  const [shown, setShown] = useState(false)
  const isPassword = type === 'password'
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined

  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between gap-4">
        <label className="field-label !mb-0 !text-[0.8125rem]" htmlFor={id}>{label}</label>
        {aside}
      </div>
      <div className="relative">
        {Icon && <Icon className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" />}
        <input
          id={id} type={isPassword && shown ? 'text' : type} aria-invalid={error ? 'true' : undefined} aria-describedby={describedBy}
          className={`field-input !py-[0.55rem] !text-[0.9375rem] ${Icon ? 'pl-10' : ''} ${isPassword ? 'pr-11' : ''}`} {...props}
        />
        {isPassword && (
          <button
            type="button" aria-label={shown ? 'Hide password' : 'Show password'} aria-pressed={shown} onClick={() => setShown((s) => !s)}
            className="absolute right-1.5 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-faint hover:text-ink"
          >
            {shown ? <EyeOffIcon className="size-[1.1rem]" /> : <EyeIcon className="size-[1.1rem]" />}
          </button>
        )}
      </div>
      {error ? <p id={`${id}-error`} className="field-error !mt-0.5 !text-[0.78rem]" role="alert">{error}</p> : hint && <p id={`${id}-hint`} className="field-hint !mt-0.5 !text-[0.75rem]">{hint}</p>}
    </div>
  )
}

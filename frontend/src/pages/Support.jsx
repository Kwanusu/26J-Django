import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useTitle } from '../lib/hooks'
import { formatDate, kes } from '../lib/format'
import Notice from '../components/Notice'

const SUGGESTED = [100, 250, 500, 1000]
const POLL_MS = 3000

/** M-Pesa STK Push: start a payment, then poll until Safaricom reports the result. */
export default function Support() {
  useTitle('Support our writers')
  const [phone, setPhone] = useState('')
  const [amount, setAmount] = useState(250)
  const [payment, setPayment] = useState(null)
  const [error, setError] = useState('')
  const [fields, setFields] = useState({})
  const [busy, setBusy] = useState(false)
  const timer = useRef(null)

  useEffect(() => () => clearTimeout(timer.current), [])     // stop polling when leaving the page

  const poll = (id) => {
    timer.current = setTimeout(async () => {
      try {
        const latest = await api.payments.get(id)
        setPayment(latest)
        if (latest.status === 'pending') poll(id)
      } catch (e) {
        setError(e.message)
      }
    }, POLL_MS)
  }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true); setError(''); setFields({})
    try {
      const started = await api.payments.start(phone, Number(amount))
      setPayment(started)
      poll(started.id)
    } catch (e) {
      setFields(e.fields)
      setError(e.status === 401 ? 'Please sign in to make a payment.' : e.message)
    } finally { setBusy(false) }
  }

  const reset = () => { clearTimeout(timer.current); setPayment(null); setError('') }

  if (payment) {
    const { status } = payment
    return (
      <div className="mx-auto max-w-md">
        <p className="label text-accent">M-Pesa</p>
        {status === 'pending' && (
          <>
            <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">Check your phone</h1>
            <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">We have sent a prompt for {kes(payment.amount)} to {payment.phone}. Enter your M-Pesa PIN to finish.</p>
            <p className="field-hint mt-6" role="status">Waiting for confirmation&hellip;</p>
          </>
        )}
        {status === 'success' && (
          <>
            <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">Thank you</h1>
            <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">Your support reaches the writers. A receipt is on its way to your inbox.</p>
            <div className="mt-8 border-y border-t-[3px] border-double border-strong py-4">
              <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-8 gap-y-2 font-sans text-[0.95rem] [&_dd]:m-0 [&_dd]:text-right [&_dd]:tabular-nums [&_dt]:text-faint">
                <dt>Amount</dt><dd>{kes(payment.amount)}</dd>
                <dt>M-Pesa code</dt><dd>{payment.mpesa_receipt}</dd>
                <dt>Phone</dt><dd>{payment.phone}</dd>
                <dt>Date</dt><dd>{payment.paid_at ? formatDate(payment.paid_at.slice(0, 10)) : ''}</dd>
              </dl>
            </div>
          </>
        )}
        {(status === 'failed' || status === 'cancelled') && (
          <>
            <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">{status === 'cancelled' ? 'Payment cancelled' : 'Payment did not go through'}</h1>
            <Notice>{payment.result_desc || 'The payment was not completed.'}</Notice>
          </>
        )}
        <Notice>{error}</Notice>
        {status !== 'pending' && <p className="mt-8"><button className="btn btn-ghost" onClick={reset}>{status === 'success' ? 'Give again' : 'Try again'}</button></p>}
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-md">
      <p className="label text-accent">Independent writing</p>
      <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">Support our writers</h1>
      <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">Every contribution goes to the people who make this publication. Pay securely with M-Pesa.</p>

      <form className="mt-8 grid gap-[1.4rem]" onSubmit={submit} noValidate>
        <Notice>{error}</Notice>
        <div>
          <label className="field-label" htmlFor="phone">M-Pesa phone number</label>
          <input className="field-input" id="phone" inputMode="tel" autoComplete="tel" placeholder="0712 345 678" value={phone} onChange={(e) => setPhone(e.target.value)} required />
          {fields.phone && <p className="field-error">{fields.phone}</p>}
        </div>
        <div>
          <label className="field-label" htmlFor="amount">Amount (KES)</label>
          <input className="field-input" id="amount" type="number" min="1" max="150000" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} required />
          <div className="mt-[0.7rem] flex flex-wrap gap-[0.6rem]" role="group" aria-label="Suggested amounts">
            {SUGGESTED.map((n) => (
              <button type="button" key={n} className="rounded-lg border border-rule px-[0.9rem] py-[0.4rem] font-sans text-[0.8125rem] aria-pressed:bg-ink aria-pressed:text-paper" aria-pressed={Number(amount) === n} onClick={() => setAmount(n)}>{n.toLocaleString('en-KE')}</button>
            ))}
          </div>
          {fields.amount && <p className="field-error">{fields.amount}</p>}
        </div>
        <button className="btn w-full" disabled={busy || !phone || !amount}>{busy ? 'Sending prompt…' : `Pay ${kes(amount || 0)}`}</button>
        <p className="field-hint">You need to be signed in. You will receive a PIN prompt on your phone; we never see your PIN.</p>
      </form>
    </div>
  )
}

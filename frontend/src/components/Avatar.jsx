const tints = ['bg-[#fde3cc] text-[#8a3d09]', 'bg-[#f3d9b5] text-[#6b3208]', 'bg-[#fbd0b8] text-[#9c3f07]', 'bg-[#ead7bd] text-[#5c290a]', 'bg-[#fcdcc0] text-[#7a3106]']

/** A round initial, tinted from the name so each person keeps their colour. */
export default function Avatar({ name = '?', size = 'sm' }) {
  const hash = [...name].reduce((n, ch) => n + ch.charCodeAt(0), 0)
  const dims = size === 'lg' ? 'size-12 text-lg' : size === 'md' ? 'size-9 text-[0.95rem]' : 'size-6 text-[0.7rem]'
  return (
    <span aria-hidden="true" className={`inline-grid shrink-0 place-items-center rounded-full font-sans font-semibold uppercase ${dims} ${tints[hash % tints.length]}`}>
      {name.trim().charAt(0) || '?'}
    </span>
  )
}

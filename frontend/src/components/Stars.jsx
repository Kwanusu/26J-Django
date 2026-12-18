/** Five small stars, filled to the rating (supports halves). Decorative: the number is always shown beside it. */
export default function Stars({ value = 0 }) {
  return (
    <span className="mr-[0.35rem] inline-flex gap-0.5 align-[-0.1em] text-accent" aria-hidden="true">
      {[1, 2, 3, 4, 5].map((i) => {
        const fill = Math.max(0, Math.min(1, value - (i - 1)))
        const gradient = `s${i}-${Math.round(fill * 100)}`
        return (
          <svg key={i} viewBox="0 0 20 20" className="size-[0.8em]">
            <defs>
              <linearGradient id={gradient}>
                <stop offset={`${fill * 100}%`} stopColor="currentColor" />
                <stop offset={`${fill * 100}%`} stopColor="transparent" />
              </linearGradient>
            </defs>
            <path
              d="M10 1.6l2.5 5.4 5.9.7-4.4 4 1.2 5.8L10 14.6l-5.2 2.9L6 11.7 1.6 7.7l5.9-.7z"
              fill={`url(#${gradient})`} stroke="currentColor" strokeWidth="1.1" strokeLinejoin="round"
            />
          </svg>
        )
      })}
    </span>
  )
}

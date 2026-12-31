/** A page with one passage picked out: what the product does, in one shape. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden>
      <path d="M4 2h11.2L20 6.8V22H4z" fill="var(--color-ink)" />
      <path d="M15.2 2 20 6.8h-4.8z" fill="var(--color-ink-3)" />
      <path d="M2.5 11h13v4.2h-13z" fill="var(--color-ember)" />
      <path d="M7 7.6h5M7 18.4h9" stroke="var(--color-paper)" strokeWidth="1.3" />
    </svg>
  )
}

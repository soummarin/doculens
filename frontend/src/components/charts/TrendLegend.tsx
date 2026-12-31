function Key({ colour, children }: { colour: string; children: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden className="size-2.5 rounded-[2px]" style={{ background: colour }} />
      {children}
    </span>
  )
}

export function TrendLegend() {
  return (
    <div className="flex gap-4 text-sm text-ink-2">
      <Key colour="var(--color-chart-processed)">Processed</Key>
      <Key colour="var(--color-chart-failed)">Failed</Key>
    </div>
  )
}

import { Button } from '@/components/ui/Button'

/** The last resort. Without it a rendering bug would leave a blank page. */
export function Crashed() {
  return (
    <div role="alert" className="mx-auto max-w-lg px-6 py-24">
      <h1 className="text-2xl font-semibold">This page stopped working</h1>
      <p className="mt-2 mb-5 text-ink-2">Your documents are safe. Reload to continue.</p>
      <Button variant="primary" onClick={() => window.location.reload()}>
        Reload
      </Button>
    </div>
  )
}

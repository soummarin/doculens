import { Page } from '@/components/layout/Page'
import { ButtonLink } from '@/components/ui/Button'

export function NotFoundPage() {
  return (
    <Page title="There is no page at this address" documentTitle="Page not found" intro="The link may be old, or the document may have been deleted.">
      <div className="flex gap-2">
        <ButtonLink to="/" variant="primary">
          Go to overview
        </ButtonLink>
        <ButtonLink to="/documents">Browse documents</ButtonLink>
      </div>
    </Page>
  )
}

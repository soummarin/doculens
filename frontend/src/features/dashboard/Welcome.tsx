import { FlaskConical, Upload } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAddSamples } from '@/api/queries'
import { Button, ButtonLink } from '@/components/ui/Button'
import { useToast } from '@/components/ui/toastContext'
import { plural } from '@/lib/format'

/** An empty workspace explains itself by showing what a finished record looks like. */
export function Welcome() {
  const samples = useAddSamples()
  const toast = useToast()
  const navigate = useNavigate()

  const add = () =>
    samples.mutate(undefined, {
      onSuccess: ({ added }) => {
        toast.success(added ? `Added ${plural(added, 'sample document', 'sample documents')}` : 'The sample documents are already here')
        navigate('/documents')
      },
      onError: toast.error,
    })

  return (
    <div className="mx-auto grid w-full max-w-[84rem] items-center gap-x-16 gap-y-12 flex-1 content-center px-4 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)] lg:pb-28">
      <div>
        <h1 className="max-w-md text-3xl font-semibold tracking-[-0.025em]">Turn documents into decisions</h1>
        <p className="mt-4 max-w-md text-lg text-ink-2">
          Add an invoice, receipt, contract or claim. DocuLens reads it on this computer, fills in the fields, and shows you the exact words each one
          came from.
        </p>
        <div className="mt-7 flex flex-wrap gap-2.5">
          <ButtonLink to="/upload" variant="primary" icon={Upload}>
            Upload documents
          </ButtonLink>
          <Button icon={FlaskConical} onClick={add} busy={samples.isPending}>
            Try eight sample documents
          </Button>
        </div>
        <p className="mt-4 max-w-md text-sm text-ink-2">The samples are fictional. You can delete them at any time from Documents.</p>
      </div>
      <Specimen />
    </div>
  )
}

const ROWS = [
  { label: 'Vendor', value: 'Larkspur Paper Co.', y: 45 },
  { label: 'Invoice number', value: 'LP-2071', y: 121 },
  { label: 'Due date', value: '14/03/2026', y: 159 },
  { label: 'Total', value: '$486.20', y: 325 },
]

/** A drawing of an invoice with its evidence marked, joined to the fields it fills. */
function Specimen() {
  return (
    <figure className="max-sm:hidden">
      <svg
        viewBox="0 0 620 400"
        role="img"
        aria-label="Drawing of an example invoice. Four highlighted passages are joined to the fields they fill: vendor, invoice number, due date and total."
        className="w-full"
      >
        <rect x="1" y="1" width="292" height="398" fill="var(--color-surface)" stroke="var(--color-rule-strong)" />
        {ROWS.map((row) => (
          <g key={row.label}>
            <path
              d={`M${row.label === 'Vendor' ? 184 : row.label === 'Total' ? 266 : 236} ${row.y - 5} H330 C350 ${row.y - 5} 344 ${rowTop(row.label)} 366 ${rowTop(row.label)}`}
              fill="none"
              stroke="var(--color-ember)"
              strokeWidth="1.25"
            />
            <circle cx="366" cy={rowTop(row.label)} r="2.75" fill="var(--color-ember)" />
          </g>
        ))}
        <g fill="var(--color-mark-soft)">
          <rect x="24" y="29" width="160" height="23" />
          <rect x="154" y="107" width="82" height="19" />
          <rect x="154" y="145" width="82" height="19" />
          <rect x="196" y="311" width="70" height="20" />
        </g>
        <g fontFamily="var(--font-source)" fill="var(--color-ink)" fontSize="14">
          <text x="29" y="45" fontSize="17" fontWeight="600">
            Larkspur Paper Co.
          </text>
          <text x="29" y="68" fill="var(--color-ink-2)" fontSize="12.5">
            18 Mill Row, Fernley
          </text>
          <text x="29" y="121">
            Invoice number
          </text>
          <text x="159" y="121">
            LP-2071
          </text>
          <text x="29" y="140">
            Invoice date
          </text>
          <text x="159" y="140">
            12/02/2026
          </text>
          <text x="29" y="159">
            Due date
          </text>
          <text x="159" y="159">
            14/03/2026
          </text>
          <path d="M29 188H264" stroke="var(--color-ink)" />
          <text x="29" y="209">
            Laid paper, 120 g
          </text>
          <text x="262" y="209" textAnchor="end">
            312.00
          </text>
          <text x="29" y="231">
            Window envelopes
          </text>
          <text x="262" y="231" textAnchor="end">
            130.00
          </text>
          <path d="M29 247H264" stroke="var(--color-rule-strong)" />
          <text x="29" y="281">
            Subtotal
          </text>
          <text x="262" y="281" textAnchor="end">
            442.00
          </text>
          <text x="29" y="302">
            Tax
          </text>
          <text x="262" y="302" textAnchor="end">
            44.20
          </text>
          <text x="29" y="326" fontWeight="600">
            Total
          </text>
          <text x="262" y="326" textAnchor="end" fontWeight="600">
            $486.20
          </text>
        </g>
        <g fontFamily="var(--font-sans)">
          {ROWS.map((row) => (
            <g key={row.label}>
              <text x="380" y={rowTop(row.label) - 6} fontSize="12.5" fill="var(--color-ink-2)">
                {row.label}
              </text>
              <text x="380" y={rowTop(row.label) + 13} fontSize="16" fontWeight="600" fill="var(--color-ink)">
                {row.value}
              </text>
              <path d={`M380 ${rowTop(row.label) + 27}H616`} stroke="var(--color-rule)" />
            </g>
          ))}
        </g>
      </svg>
      <figcaption className="mt-3 text-sm text-ink-2">An illustration. Every field keeps a link to the place it was read from.</figcaption>
    </figure>
  )
}

const rowTop = (label: string) => 78 + ROWS.findIndex((row) => row.label === label) * 70

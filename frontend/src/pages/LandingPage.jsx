import { Link } from 'react-router-dom'
import {
  ArrowRight,
  FileCheck2,
  FileDown,
  GitCompare,
  Lock,
  MessageSquareText,
  Scale,
  ShieldAlert,
} from 'lucide-react'
import { LegalDisclaimer } from '../components/StatusBanner'
import { useAuth } from '../hooks/useAuth'

const FEATURES = [
  {
    icon: MessageSquareText,
    title: 'Evidence-Grounded AI Chat',
    description:
      'Hybrid semantic + BM25 search with cross-encoder reranking returns exact page and paragraph citations.',
  },
  {
    icon: FileCheck2,
    title: '10-Category Clause Extraction',
    description:
      'Automatically structures termination, payment, liability, indemnification, confidentiality, and governing law clauses.',
  },
  {
    icon: ShieldAlert,
    title: 'Risk & Missing Clause Screening',
    description:
      'Low, Medium, and High triage flags with attorney review rationale and tailored questions for legal counsel.',
  },
  {
    icon: GitCompare,
    title: 'Side-by-Side Contract Comparison',
    description:
      'Spot added, removed, and modified terms across drafts while keeping source evidence separate from AI interpretation.',
  },
  {
    icon: FileDown,
    title: 'Downloadable PDF Reports',
    description:
      'Export clean, audit-ready PDF summaries combining clauses, risk findings, comparisons, and citations.',
  },
  {
    icon: Lock,
    title: 'User-Isolated RAG Storage',
    description:
      'JWT-authenticated workspaces isolate uploaded files, SQL records, and Qdrant vector retrieval per user.',
  },
]

export function LandingPage() {
  const { isAuthenticated } = useAuth()

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Scale className="h-5 w-5" />
            </div>
            <span className="text-base font-bold tracking-tight text-slate-900">LexGuard AI</span>
          </div>
          <div className="flex items-center gap-3">
            {isAuthenticated ? (
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                <span>Open Dashboard</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-lg px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                >
                  <span>Get Started</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
        <div className="mx-auto max-w-3xl text-center">
          <span className="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            Advanced Legal RAG • Verifiable Source Citations
          </span>
          <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl">
            Understand, analyze, and compare legal contracts with{' '}
            <span className="text-indigo-600">evidence-backed AI</span>
          </h1>
          <p className="mt-6 text-lg leading-relaxed text-slate-600">
            Upload PDF, DOCX, and TXT agreements to extract key clauses, screen potential risks,
            compare revisions side-by-side, and export cited PDF reports—without fabricated claims.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
            <Link
              to={isAuthenticated ? '/dashboard' : '/register'}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700"
            >
              <span>{isAuthenticated ? 'Go to Workspace' : 'Create Free Account'}</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center rounded-xl border border-slate-300 bg-white px-6 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Sign In to Existing Workspace
            </Link>
          </div>
        </div>

        <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, description }) => (
            <div
              key={title}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition hover:border-indigo-200 hover:shadow-sm"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-slate-900">{title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{description}</p>
            </div>
          ))}
        </div>

        <div className="mt-12">
          <LegalDisclaimer />
        </div>
      </section>
    </div>
  )
}

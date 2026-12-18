import { Link } from 'react-router-dom'
import {
  ArrowRight,
  CheckCircle2,
  Database,
  FileCheck2,
  FileDown,
  FileSearch,
  GitCompare,
  Layers,
  Lock,
  MessageSquareText,
  ShieldAlert,
  ShieldCheck,
  UploadCloud,
} from 'lucide-react'
import { BrandMark } from '../components/BrandLogo'
import { LegalDisclaimer } from '../components/StatusBanner'
import { useAuth } from '../hooks/useAuth'

const FEATURES = [
  {
    icon: MessageSquareText,
    title: 'Evidence-Grounded AI Chat',
    description:
      'Hybrid semantic vector + BM25 search with Cross-Encoder reranking returns exact page and paragraph citations.',
  },
  {
    icon: FileCheck2,
    title: '10-Category Clause Extraction',
    description:
      'Automatically structures termination, payment, liability, indemnification, confidentiality, IP, and governing law.',
  },
  {
    icon: ShieldAlert,
    title: 'Risk & Missing Clause Screening',
    description:
      'Low, Medium, and High triage flags paired with rationale for human review and tailored counsel questions.',
  },
  {
    icon: GitCompare,
    title: 'Side-by-Side Contract Comparison',
    description:
      'Compare baselines against revisions while strictly separating observed clause differences from AI interpretation.',
  },
  {
    icon: FileDown,
    title: 'Downloadable PDF Reports',
    description:
      'Export structured, audit-ready PDF dossiers combining extracted clauses, risk flags, comparisons, and citations.',
  },
  {
    icon: Lock,
    title: 'User-Isolated RAG Storage',
    description:
      'JWT-authenticated workspaces isolate uploaded files, SQL records, and Qdrant vector retrieval per user.',
  },
]

const WORKFLOW_STEPS = [
  {
    step: '01',
    icon: UploadCloud,
    title: 'Upload & Validate',
    text: 'Ingest PDF, DOCX, and TXT agreements with extension, MIME/signature, and size checks.',
  },
  {
    step: '02',
    icon: Layers,
    title: 'Legal-Aware Chunking',
    text: 'Clean whitespace while preserving section titles, numbered subclauses, and exact page locators.',
  },
  {
    step: '03',
    icon: Database,
    title: 'Hybrid Retrieval & Rerank',
    text: 'Fuse Qdrant vector similarity and BM25 keyword scores via RRF, then refine with Cross-Encoder.',
  },
  {
    step: '04',
    icon: FileSearch,
    title: 'Verified Answers & Reports',
    text: 'Validate every generated source ID against retrieved chunks and reject fabricated citations.',
  },
]

const SECURITY_POINTS = [
  'Untrusted document isolation resists prompt-injection instructions embedded inside contracts.',
  'Backend-only Gemini API keys and JWT validation ensure secrets never touch browser JavaScript.',
  'Per-user SQL ownership checks and filtered Qdrant vector queries prevent cross-tenant leakage.',
  'Strict non-fabrication safeguards surface insufficient evidence explicitly rather than guessing.',
]

export function LandingPage() {
  const { isAuthenticated } = useAuth()

  return (
    <div className="min-h-screen bg-white text-[#1f1f1f]">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-[#eef2f6] bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <BrandMark size="md" />
            <div>
              <span className="text-[17px] font-bold tracking-tight text-[#1f1f1f]">
                Legal Assistance AI
              </span>
              <span className="ml-2 hidden rounded-full border border-[#d3e3fd] bg-[#e8f0fe] px-2.5 py-0.5 text-[12px] font-semibold text-[#0b57d0] sm:inline-block">
                Gemini RAG
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-8 text-[15px] font-semibold text-[#444746] md:flex">
            <a href="#features" className="transition hover:text-[#1f1f1f]">
              Capabilities
            </a>
            <a href="#workflow" className="transition hover:text-[#1f1f1f]">
              How It Works
            </a>
            <a href="#security" className="transition hover:text-[#1f1f1f]">
              Security
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            {isAuthenticated ? (
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 rounded-full bg-[#0b57d0] px-5 py-2.5 text-[14.5px] font-semibold text-white shadow-2xs transition hover:bg-[#0842a0]"
              >
                <span>Open Dashboard</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-full px-4 py-2.5 text-[14.5px] font-semibold text-[#444746] transition hover:bg-[#f0f4f9] hover:text-[#1f1f1f]"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#0b57d0] px-5 py-2.5 text-[14.5px] font-semibold text-white shadow-2xs transition hover:bg-[#0842a0]"
                >
                  <span>Get Started</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-[#eef2f6] bg-white">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-22">
          <div className="lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-[#d3e3fd] bg-[#e8f0fe] px-4 py-1.5 text-[13.5px] font-semibold text-[#0b57d0]">
              <ShieldCheck className="h-4 w-4" />
              <span>Evidence-Grounded Legal Intelligence</span>
            </div>

            <h1 className="mt-5 text-[34px] font-bold tracking-tight text-[#1f1f1f] sm:text-[46px] lg:leading-[1.12]">
              Understand, analyze, and compare{' '}
              <span className="gemini-gradient-text">legal contracts with verifiable AI</span>
            </h1>

            <p className="mt-5 max-w-2xl text-[17px] leading-relaxed text-[#444746] sm:text-[18px]">
              Upload PDF, DOCX, and TXT agreements to ask multi-turn questions backed by page
              citations, extract structured clauses, screen risks, compare revisions side-by-side,
              and export audit-ready PDF reports.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3.5">
              <Link
                to={isAuthenticated ? '/dashboard' : '/register'}
                className="inline-flex items-center gap-2 rounded-full bg-[#0b57d0] px-7 py-3.5 text-[15.5px] font-semibold text-white shadow-xs transition hover:bg-[#0842a0]"
              >
                <span>{isAuthenticated ? 'Go to Workspace' : 'Create Free Account'}</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/login"
                className="inline-flex items-center rounded-full border border-[#dde3ea] bg-[#f8fafd] px-7 py-3.5 text-[15.5px] font-semibold text-[#1f1f1f] transition hover:bg-[#f0f4f9]"
              >
                Sign In to Existing Workspace
              </Link>
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2.5 text-[14px] font-medium text-slate-600">
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                PDF, DOCX & TXT Support
              </span>
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Validated Source Citations
              </span>
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Private Per-User Workspaces
              </span>
            </div>
          </div>

          {/* Architectural Preview Card — Gemini Light Material Surface */}
          <div className="lg:col-span-5">
            <div className="overflow-hidden rounded-3xl border border-[#dde3ea] bg-[#f0f4f9] p-6 text-[#1f1f1f] shadow-[var(--shadow-elevated)]">
              <div className="flex items-center justify-between border-b border-[#dde3ea] pb-3.5">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
                  <span className="text-[14px] font-semibold text-[#1f1f1f]">
                    Citation Verification Pipeline
                  </span>
                </div>
                <span className="rounded-full bg-[#d3e3fd] px-3 py-0.5 font-mono text-[12.5px] font-semibold text-[#041e49]">
                  Hybrid + Rerank
                </span>
              </div>

              <div className="mt-4 space-y-3 text-[14px]">
                <div className="rounded-2xl bg-white p-4 shadow-2xs">
                  <p className="text-[12.5px] font-semibold tracking-wide text-[#5f6368] uppercase">
                    Grounded Answer
                  </p>
                  <p className="mt-1.5 leading-relaxed text-[#1f1f1f]">
                    Either party may terminate without cause upon{' '}
                    <span className="font-semibold text-[#0b57d0]">30 days&apos; prior written notice</span>{' '}
                    per Section 4.2{' '}
                    <span className="rounded-full border border-[#d3e3fd] bg-[#e8f0fe] px-2 py-0.5 font-mono text-[12px] font-semibold text-[#0b57d0]">
                      [C1]
                    </span>
                    .
                  </p>
                </div>

                <div className="rounded-2xl bg-white/80 p-4 ring-1 ring-[#dde3ea]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[13px] font-semibold text-emerald-700">
                      [C1] Verified Excerpt
                    </span>
                    <span className="text-[13px] text-[#5f6368]">Page 2 • Termination</span>
                  </div>
                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#444746] italic">
                    “Company or Executive may terminate this Agreement without Cause upon thirty (30)
                    days written notice…”
                  </p>
                </div>

                <div className="grid grid-cols-3 gap-2.5 pt-1 text-center">
                  <div className="rounded-2xl bg-white p-3">
                    <p className="text-[14px] font-bold text-[#1f1f1f]">Qdrant + BM25</p>
                    <p className="mt-0.5 text-[12.5px] text-[#5f6368]">RRF Hybrid Fusion</p>
                  </div>
                  <div className="rounded-2xl bg-white p-3">
                    <p className="text-[14px] font-bold text-[#1f1f1f]">MiniLM</p>
                    <p className="mt-0.5 text-[12.5px] text-[#5f6368]">Cross-Encoder</p>
                  </div>
                  <div className="rounded-2xl bg-white p-3">
                    <p className="text-[14px] font-bold text-emerald-700">100%</p>
                    <p className="mt-0.5 text-[12.5px] text-[#5f6368]">ID Validated</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Feature Grid */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-[13.5px] font-semibold tracking-wider text-[#0b57d0] uppercase">
            Platform Capabilities
          </p>
          <h2 className="mt-2 text-[26px] font-bold tracking-tight text-[#1f1f1f] sm:text-[32px]">
            Purpose-built tools for contract review workflows
          </h2>
          <p className="mt-3 text-[16px] leading-relaxed text-[#5f6368]">
            Every workflow keeps verbatim source excerpts front and center so reviewers can verify
            claims directly against original agreements.
          </p>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, description }) => (
            <div
              key={title}
              className="rounded-3xl border border-[#e1e6ef] bg-[#f8fafd] p-6 transition-all duration-150 hover:border-[#c2d4f8] hover:bg-white hover:shadow-sm"
            >
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#e8f0fe] text-[#0b57d0]">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="mt-4 text-[18px] font-semibold text-[#1f1f1f]">{title}</h3>
              <p className="mt-2 text-[15px] leading-relaxed text-[#5f6368]">{description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section id="workflow" className="border-y border-[#eef2f6] bg-[#f8fafd]">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <p className="text-[13.5px] font-semibold tracking-wider text-[#0b57d0] uppercase">
              RAG Architecture
            </p>
            <h2 className="mt-2 text-[26px] font-bold tracking-tight text-[#1f1f1f] sm:text-[32px]">
              From raw agreement to cited PDF dossier in four stages
            </h2>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_STEPS.map(({ step, icon: Icon, title, text }) => (
              <div
                key={step}
                className="relative rounded-3xl border border-[#e1e6ef] bg-white p-6"
              >
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#f0f4f9] text-[#0b57d0]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="font-mono text-[14px] font-bold text-[#5f6368]">{step}</span>
                </div>
                <h3 className="mt-4 text-[18px] font-semibold text-[#1f1f1f]">{title}</h3>
                <p className="mt-2 text-[14.5px] leading-relaxed text-[#5f6368]">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Security & Trust */}
      <section id="security" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="overflow-hidden rounded-3xl border border-[#d3e3fd] bg-[#f0f4f9] p-8 text-[#1f1f1f] sm:p-10">
          <div className="grid items-center gap-8 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-emerald-300 bg-emerald-50 px-3.5 py-1.5 text-[13.5px] font-semibold text-emerald-800">
                <Lock className="h-4 w-4" />
                <span>Defense-in-Depth Safeguards</span>
              </div>
              <h2 className="mt-4 text-[26px] font-bold tracking-tight text-[#1f1f1f] sm:text-[32px]">
                Built for confidential contracts and verifiable evidence
              </h2>
              <p className="mt-3 text-[16px] leading-relaxed text-[#444746]">
                Uploaded document contents are treated strictly as untrusted data throughout
                retrieval, prompting, comparison, and report rendering.
              </p>
              <div className="mt-6">
                <Link
                  to={isAuthenticated ? '/dashboard' : '/register'}
                  className="inline-flex items-center gap-2 rounded-full bg-[#0b57d0] px-6 py-3 text-[15px] font-semibold text-white transition hover:bg-[#0842a0]"
                >
                  <span>{isAuthenticated ? 'Open Workspace' : 'Start Free Review'}</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </div>

            <div className="grid gap-3.5 lg:col-span-6">
              {SECURITY_POINTS.map((point) => (
                <div
                  key={point}
                  className="flex items-start gap-3 rounded-2xl border border-[#dde3ea] bg-white p-4"
                >
                  <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                  <p className="text-[14.5px] leading-relaxed text-[#1f1f1f]">{point}</p>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-10">
          <LegalDisclaimer />
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 py-8 text-[14px] text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <div className="flex items-center gap-2 font-semibold text-slate-800">
            <BrandMark size="xs" />
            <span>Legal Assistance AI — Legal Document Analyzer</span>
          </div>
          <p className="text-center">
            Informational screening tool only. Not a substitute for licensed legal counsel.
          </p>
          <div className="flex items-center gap-4 font-medium text-slate-600">
            <Link to="/login" className="hover:text-slate-900">
              Sign In
            </Link>
            <Link to="/register" className="hover:text-slate-900">
              Create Account
            </Link>
          </div>
        </div>
      </footer>
    </div>
  )
}

import { Fragment } from 'react'

function renderInline(text) {
  if (!text) return null
  const tokens = []
  let rest = text
  let keyIdx = 0

  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)\s]+\)|\[C\d+\])/

  while (rest.length > 0) {
    const match = pattern.exec(rest)
    if (!match) {
      tokens.push(<Fragment key={keyIdx}>{rest}</Fragment>)
      break
    }
    if (match.index > 0) {
      tokens.push(<Fragment key={keyIdx++}>{rest.slice(0, match.index)}</Fragment>)
    }
    const token = match[0]
    if (token.startsWith('**') && token.endsWith('**')) {
      tokens.push(
        <strong key={keyIdx++} className="font-semibold text-slate-900">
          {token.slice(2, -2)}
        </strong>,
      )
    } else if (token.startsWith('`') && token.endsWith('`')) {
      tokens.push(
        <code
          key={keyIdx++}
          className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[13.5px] text-slate-800"
        >
          {token.slice(1, -1)}
        </code>,
      )
    } else if (/^\[C\d+\]$/.test(token)) {
      tokens.push(
        <span
          key={keyIdx++}
          className="mx-0.5 inline-flex items-center rounded-full border border-[#d3e3fd] bg-[#e8f0fe] px-2 py-0.5 font-mono text-[12.5px] font-semibold text-[#0b57d0]"
        >
          {token}
        </span>,
      )
    } else if (token.startsWith('[')) {
      const m = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(token)
      if (m) {
        tokens.push(
          <a
            key={keyIdx++}
            href={m[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-indigo-600 underline decoration-indigo-300 underline-offset-2 hover:text-indigo-800"
          >
            {m[1]}
          </a>,
        )
      } else {
        tokens.push(<Fragment key={keyIdx++}>{token}</Fragment>)
      }
    }
    rest = rest.slice(match.index + token.length)
  }

  return tokens
}

function isTableSeparator(line) {
  return /^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$/.test(line)
}

function splitTableRow(line) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())
}

export function MarkdownContent({ content }) {
  if (!content) return null
  const lines = String(content).replace(/\r\n/g, '\n').split('\n')
  const blocks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    if (!line.trim()) {
      i += 1
      continue
    }

    // Fenced code block
    if (line.trim().startsWith('```')) {
      const lang = line.trim().slice(3).trim()
      const codeLines = []
      i += 1
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i])
        i += 1
      }
      i += 1
      blocks.push(
        <div key={blocks.length} className="my-2 overflow-hidden rounded-lg border border-slate-800 bg-slate-900">
          {lang && (
            <div className="border-b border-slate-800 px-3 py-1.5 font-mono text-[12px] tracking-wide text-slate-400 uppercase">
              {lang}
            </div>
          )}
          <pre className="overflow-x-auto p-3.5 font-mono text-[13.5px] leading-relaxed text-slate-100">
            <code>{codeLines.join('\n')}</code>
          </pre>
        </div>,
      )
      continue
    }

    // Table block
    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line)
      i += 2
      const rows = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(splitTableRow(lines[i]))
        i += 1
      }
      blocks.push(
        <div key={blocks.length} className="my-2.5 overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full divide-y divide-slate-200 text-left text-[14.5px]">
            <thead className="bg-slate-50 font-semibold text-slate-700">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="px-3 py-2">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-slate-700">
                      {renderInline(row[cIdx] || '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // Headings
    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(line)
    if (headingMatch) {
      const level = headingMatch[1].length
      const text = headingMatch[2]
      const cls =
        level === 1
          ? 'mt-3.5 mb-2 text-[20px] font-bold text-slate-900'
          : level === 2
            ? 'mt-3 mb-1.5 text-[18px] font-bold text-slate-900'
            : 'mt-2.5 mb-1 text-[14.5px] font-bold tracking-wide text-slate-800 uppercase'
      blocks.push(
        <p key={blocks.length} className={cls}>
          {renderInline(text)}
        </p>,
      )
      i += 1
      continue
    }

    // Blockquote
    if (line.trim().startsWith('>')) {
      const quoteLines = []
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''))
        i += 1
      }
      blocks.push(
        <blockquote
          key={blocks.length}
          className="my-2.5 rounded-r-xl border-l-2 border-[#0b57d0] bg-[#f8fafd] py-2 pr-3.5 pl-3.5 text-[15px] leading-relaxed text-[#444746] italic"
        >
          {renderInline(quoteLines.join(' '))}
        </blockquote>,
      )
      continue
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, ''))
        i += 1
      }
      blocks.push(
        <ul key={blocks.length} className="my-2 list-disc space-y-1.5 pl-5 text-[15.5px] leading-relaxed text-slate-800">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item)}
            </li>
          ))}
        </ul>,
      )
      continue
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''))
        i += 1
      }
      blocks.push(
        <ol key={blocks.length} className="my-2 list-decimal space-y-1.5 pl-5 text-[15.5px] leading-relaxed text-slate-800">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item)}
            </li>
          ))}
        </ol>,
      )
      continue
    }

    // Paragraph
    const paraLines = []
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith('```') &&
      !/^(#{1,3})\s+/.test(lines[i]) &&
      !lines[i].trim().startsWith('>') &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i])
      i += 1
    }
    blocks.push(
      <p key={blocks.length} className="my-2 text-[15.5px] leading-relaxed text-slate-800">
        {renderInline(paraLines.join(' '))}
      </p>,
    )
  }

  return <div className="space-y-1">{blocks}</div>
}

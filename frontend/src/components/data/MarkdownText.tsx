import type { ComponentProps } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { cn } from '@/lib/utils'

const COMPONENTS = {
  h2: (props: ComponentProps<'h2'>) => (
    <h3 className="font-heading text-text mt-6 text-lg font-semibold first:mt-0">
      {props.children}
    </h3>
  ),
  h3: (props: ComponentProps<'h3'>) => (
    <h4 className="text-text mt-5 text-base font-semibold first:mt-0">{props.children}</h4>
  ),
  h4: (props: ComponentProps<'h4'>) => (
    <h5 className="text-text mt-4 text-sm font-semibold first:mt-0">{props.children}</h5>
  ),
  ul: (props: ComponentProps<'ul'>) => (
    <ul className="flex list-disc flex-col gap-1.5 pl-5">{props.children}</ul>
  ),
  ol: (props: ComponentProps<'ol'>) => (
    <ol start={props.start} className="flex list-decimal flex-col gap-1.5 pl-5">
      {props.children}
    </ol>
  ),
  a: (props: ComponentProps<'a'>) => (
    <a
      href={props.href}
      target="_blank"
      rel="noreferrer"
      className="text-gold-text break-words underline underline-offset-4"
    >
      {props.children}
    </a>
  ),
  pre: (props: ComponentProps<'pre'>) => (
    <pre className="bg-field rounded-chip overflow-x-auto p-3 font-mono text-xs leading-relaxed">
      {props.children}
    </pre>
  ),
  code: (props: ComponentProps<'code'>) => (
    <code className="font-mono text-[0.92em] break-words">{props.children}</code>
  ),
  table: (props: ComponentProps<'table'>) => (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">{props.children}</table>
    </div>
  ),
  th: (props: ComponentProps<'th'>) => (
    <th className="border-edge border-b py-1.5 pr-4 font-semibold">{props.children}</th>
  ),
  td: (props: ComponentProps<'td'>) => (
    <td className="border-table-line border-b py-1.5 pr-4 align-top">{props.children}</td>
  ),
  // A picture would load from an address the agent wrote.
  img: () => null,
}

/** A text an agent wrote in markdown, for reading. Raw HTML and pictures
 * are never rendered. */
export function MarkdownText({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn('text-text flex flex-col gap-3 text-sm leading-relaxed', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
        {children}
      </ReactMarkdown>
    </div>
  )
}

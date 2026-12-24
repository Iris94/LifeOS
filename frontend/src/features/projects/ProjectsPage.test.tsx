import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ProjectsPage } from './ProjectsPage'

const PROJECT = {
  id: 'p1',
  title: 'Coffee tracker',
  description: 'Counts coffees.',
  progress_md: 'Login works.',
  progress_previous_md: '',
  progress_updated_at: null,
  status: 'active',
  color_key: 'petrol',
  target_date: '2027-03-01',
  budget_bam: '100.00',
  spent_bam: '20.00',
  goal_id: null,
  extra_domains: [],
  repo_full_name: 'me/coffee',
  repo_branch: 'main',
  nightly_enabled: false,
  last_checked_at: null,
  working: false,
  work_note: '',
  work_failed: false,
  latest_version: 2,
  waiting_document_id: null,
  items: [
    { id: 'W1', text: 'Add login', done_when: 'A user can log in', status: 'open', note: '' },
  ],
}

const VERSION = {
  id: 'd2',
  project_id: 'p1',
  version: 2,
  title: 'Login',
  mode: 'quick',
  status: 'published',
  content_md: '## Context\n\nUse sessions.',
  path: 'docs/lifeos/v002-login.md',
  created_at: '2026-12-20T00:00:00Z',
}

const REPOSITORIES = [
  {
    full_name: 'me/tetris',
    default_branch: 'main',
    private: true,
    description: 'Falling blocks',
    language: 'TypeScript',
    pushed_at: '2026-12-20T10:00:00Z',
  },
  {
    full_name: 'me/coffee',
    default_branch: 'main',
    private: false,
    description: '',
    language: null,
    pushed_at: null,
  },
]

function renderPage(project: object = {}, path = '/projects', version: object = {}) {
  const calls: { method: string; url: string; body: unknown }[] = []
  const row = { ...PROJECT, ...project }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const reply = (data: unknown) =>
        ({ ok: true, status: 200, json: async () => data }) as unknown as Response
      if (method !== 'GET') {
        calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : null })
        if (url.includes('/documents/')) return reply({ ...VERSION, ...version })
        return reply(row)
      }
      if (url === '/api/projects') return reply([row])
      if (url.endsWith('/documents/d2')) return reply(VERSION)
      if (url.includes('/documents')) return reply([{ ...VERSION, content_md: '', ...version }])
      if (url.endsWith('/github/repositories')) return reply(REPOSITORIES)
      return reply([])
    }),
  )
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <ProjectsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { calls, user: userEvent.setup() }
}

afterEach(() => vi.unstubAllGlobals())

describe('ProjectsPage', () => {
  it('adds a project with only a title', async () => {
    const { calls, user } = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Add project' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add project' }))
    await user.type(dialog.getByLabelText('Title'), 'New app')
    await user.click(dialog.getByRole('button', { name: 'Add project' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toMatchObject({
      method: 'POST',
      url: '/api/projects',
      body: { title: 'New app', status: 'idea', repo_full_name: null },
    })
  })

  it('picks a repository from tiles', async () => {
    const { calls, user } = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Add project' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Add project' }))
    await user.type(dialog.getByLabelText('Title'), 'Tetris')
    await user.click(dialog.getByRole('button', { name: 'Pine' }))
    const tile = await dialog.findByRole('button', { name: 'me/tetris' })
    expect(tile).toHaveTextContent('Falling blocks')
    // me/coffee already belongs to the existing Coffee tracker project.
    expect(
      dialog.getByRole('button', { name: /me\/coffee \(used by Coffee tracker\)/ }),
    ).toBeDisabled()
    await user.click(tile)
    expect(tile).toHaveAttribute('aria-pressed', 'true')
    await user.click(dialog.getByRole('button', { name: 'Add project' }))
    await waitFor(() =>
      expect(calls[0]?.body).toMatchObject({ color_key: 'pine', repo_full_name: 'me/tetris' }),
    )
  })

  it('opens a project in place and orders work', async () => {
    const { calls, user } = renderPage()
    await user.click(await screen.findByRole('button', { name: /Coffee tracker/ }))
    expect(await screen.findByText('Add login')).toBeInTheDocument()
    await user.type(screen.getByLabelText('What should it work out?'), 'Export')
    await user.click(screen.getByRole('button', { name: 'Work on it now' }))
    await waitFor(() =>
      expect(calls).toEqual([
        {
          method: 'POST',
          url: '/api/projects/p1/work',
          body: { request: 'Export' },
        },
      ]),
    )
  })

  it('switches night work on', async () => {
    const { calls, user } = renderPage({}, '/projects?project=p1')
    await user.click(await screen.findByRole('checkbox', { name: /Work every night/ }))
    await waitFor(() => expect(calls[0]?.body).toEqual({ nightly_enabled: true }))
  })

  it('sends only what changed, so the repository is not linked again', async () => {
    const { calls, user } = renderPage({}, '/projects?project=p1')
    await user.click(await screen.findByRole('button', { name: 'Edit Coffee tracker' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Edit project' }))
    await user.click(dialog.getByRole('button', { name: 'Paused' }))
    await user.click(dialog.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(calls[0]?.body).toEqual({ status: 'paused' }))
  })

  it('takes no new order while a version waits', async () => {
    renderPage({ waiting_document_id: 'd3' }, '/projects?project=p1')
    expect(await screen.findByText(/waits for your decision/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Work on it now' })).not.toBeInTheDocument()
  })

  it('says why the last run failed', async () => {
    renderPage({ work_failed: true, work_note: 'GitHub did not answer' }, '/projects?project=p1')
    expect(await screen.findByRole('alert')).toHaveTextContent('GitHub did not answer')
  })

  it('takes the response here while there is no repository', async () => {
    const { calls, user } = renderPage({ repo_full_name: null }, '/projects?project=p1', {
      path: null,
      content_md: '# v002: Login',
    })
    await user.type(await screen.findByLabelText('Response'), 'All done')
    expect(screen.getByRole('button', { name: 'Copy the plan' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save response' }))
    await waitFor(() =>
      expect(calls).toEqual([
        {
          method: 'PATCH',
          url: '/api/projects/documents/d2/response',
          body: { response_md: 'All done' },
        },
      ]),
    )
  })

  it('copies a task that points the agent to the newest version', async () => {
    const { user } = renderPage({}, '/projects?project=p1')
    await user.click(await screen.findByRole('button', { name: 'Copy the task for your agent' }))
    const copied = await navigator.clipboard.readText()
    expect(copied).toContain('highest-numbered file in\n`docs/lifeos/`')
    expect(copied).toContain('`## Response`')
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
  })

  it('leaves the response in the file when there is a repository', async () => {
    renderPage({}, '/projects?project=p1')
    expect(await screen.findByRole('button', { name: /v002/ })).toBeInTheDocument()
    expect(screen.queryByLabelText('Response')).not.toBeInTheDocument()
  })

  it('opens an earlier version', async () => {
    const { user } = renderPage({}, '/projects?project=p1')
    await user.click(await screen.findByRole('button', { name: /v002/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'v002: Login' }))
    expect(await dialog.findByText('Use sessions.')).toBeInTheDocument()
  })
})

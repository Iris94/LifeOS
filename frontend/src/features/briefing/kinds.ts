import type { AgentProposal } from './schemas'

export const KIND_LABELS: Record<AgentProposal['kind'], string> = {
  workout_create: 'New workout',
  workout_update: 'Edit workout',
  question: 'Question',
  finance_question: 'Question',
  playbook_amendment: 'Playbook amendment',
  goal_create: 'New goal',
  goal_extend: 'Extend goal deadline',
  goal_complete: 'Is it done',
  project_document: 'New version',
  project_question: 'Question',
  hunt_outreach: 'Outreach email',
  hunt_question: 'Question',
  schedule_event_create: 'New calendar event',
  memory_import: 'Imported memory',
}

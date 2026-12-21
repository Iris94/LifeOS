import type { AgentProposal } from './schemas'

export const KIND_LABELS: Record<AgentProposal['kind'], string> = {
  workout_create: 'New workout',
  workout_update: 'Edit workout',
  question: 'Question',
  finance_question: 'Question',
  playbook_amendment: 'Playbook amendment',
  goal_create: 'New goal',
  goal_extend: 'Extend goal deadline',
  schedule_event_create: 'New calendar event',
}

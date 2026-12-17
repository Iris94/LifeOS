import type { AgentProposal } from './schemas'

export const KIND_LABELS: Record<AgentProposal['kind'], string> = {
  workout_create: 'New workout',
  workout_update: 'Edit workout',
  question: 'Question',
  finance_question: 'Question',
}

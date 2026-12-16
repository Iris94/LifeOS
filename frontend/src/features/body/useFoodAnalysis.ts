import { useCallback, useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useUiStore } from '@/stores/ui-store'
import { useFoodEntryQuery } from './api'
import type { FoodEntry } from './schemas'

/** Call with the server's answer after a save: when an analysis has started,
 * Neuro's bubble opens with its loader and the entry is followed. */
export function useFollowFoodAnalysis() {
  const queryClient = useQueryClient()
  const beginAgentReply = useUiStore((state) => state.beginAgentReply)
  const setWatchedFoodId = useUiStore((state) => state.setWatchedFoodId)
  return useCallback(
    (entry: FoodEntry) => {
      if (entry.analysis_status !== 'pending') return
      // Replace the cached answer of an earlier analysis of the same entry,
      // or the watcher would report that one right away.
      queryClient.setQueryData(['body-food-entry', entry.id], entry)
      setWatchedFoodId(entry.id)
      beginAgentReply('Analyzing food')
    },
    [beginAgentReply, queryClient, setWatchedFoodId],
  )
}

/**
 * Asks for the followed entry every 2 s and hands the result to Neuro's
 * bubble. Lives in the AppShell, not on the Body page, so leaving the page
 * does not leave the bubble loading forever.
 */
export function useFoodAnalysisWatcher() {
  const queryClient = useQueryClient()
  const watchedId = useUiStore((state) => state.watchedFoodId)
  const setWatchedFoodId = useUiStore((state) => state.setWatchedFoodId)
  const setAgentMessage = useUiStore((state) => state.setAgentMessage)
  const { data: entry, isError } = useFoodEntryQuery(watchedId, watchedId !== null, 2000)

  useEffect(() => {
    if (watchedId === null) return
    if (isError) {
      // Deleted meanwhile, or the server is gone: stop waiting.
      setAgentMessage('The food analysis could not be followed. Check it in History.')
    } else if (!entry || entry.id !== watchedId || entry.analysis_status === 'pending') {
      return
    } else if (entry.analysis_status === 'done') {
      setAgentMessage(entry.neuro_comment ?? 'Your food analysis is ready — see it in History.')
    } else if (entry.analysis_status === 'failed') {
      setAgentMessage(
        entry.analysis_error
          ? `Food analysis could not be completed: ${entry.analysis_error}`
          : 'Food analysis could not be completed.',
      )
    } else {
      setAgentMessage(null)
    }
    setWatchedFoodId(null)
    void queryClient.invalidateQueries({ queryKey: ['body-food'] })
  }, [entry, isError, queryClient, setAgentMessage, setWatchedFoodId, watchedId])
}

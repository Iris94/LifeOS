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
      // Starting a new request bumps the generation: a late resolve from
      // an earlier follow must not overwrite this bubble or stop it.
      const generation = beginAgentReply('Analyzing food')
      setWatchedFoodId(entry.id, generation)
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
  const watchedGeneration = useUiStore((state) => state.watchedFoodGeneration)
  const setWatchedFoodId = useUiStore((state) => state.setWatchedFoodId)
  const setAgentMessage = useUiStore((state) => state.setAgentMessage)
  const { data: entry, isError } = useFoodEntryQuery(watchedId, watchedId !== null, 2000)

  useEffect(() => {
    if (watchedId === null) return
    // Superseded by a newer follow: its late resolve must neither reach
    // the bubble nor clear the watch that replaced it.
    if (watchedGeneration !== null && watchedGeneration !== useUiStore.getState().agentGeneration) {
      return
    }
    const generation = watchedGeneration ?? undefined
    if (isError) {
      // Deleted meanwhile, or the server is gone: stop waiting.
      setAgentMessage('The food analysis could not be followed. Check it in History.', generation)
    } else if (!entry || entry.id !== watchedId || entry.analysis_status === 'pending') {
      return
    } else if (entry.analysis_status === 'done') {
      setAgentMessage(
        entry.neuro_comment ?? 'Your food analysis is ready — see it in History.',
        generation,
      )
    } else if (entry.analysis_status === 'failed') {
      setAgentMessage(
        entry.analysis_error
          ? `Food analysis could not be completed: ${entry.analysis_error}`
          : 'Food analysis could not be completed.',
        generation,
      )
    } else {
      setAgentMessage(null, generation)
    }
    // Only clear the watch if it is still this generation's.
    if (useUiStore.getState().watchedFoodGeneration === watchedGeneration) {
      setWatchedFoodId(null)
    }
    void queryClient.invalidateQueries({ queryKey: ['body-food'] })
  }, [entry, isError, queryClient, setAgentMessage, setWatchedFoodId, watchedGeneration, watchedId])
}

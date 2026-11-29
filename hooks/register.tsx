// The zw mods. Today one: the context band above the prompt.
//
// After every turn of the main loop it reads the context window's fill
// ($.session.usage(), no model call) and draws it above the prompt box.
// Past the warning threshold the row turns to the warning color and a toast
// says so once; past the hand-over threshold the row gets a button that puts
// the hand-over request for the brief-sessione skill in the prompt box.
// The thresholds are the plugin's options, in thousands of tokens.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, PluginOptions, Register } from 'claude-code'

import type { ContextLevel, ContextReading } from '../types'

const reading = atom({ plugin: 'zw', key: 'context' } as const, null as ContextReading | null)
const level = atom({ plugin: 'zw', key: 'contextLevel' } as const, 0 as ContextLevel)

export const HANDOFF_PROMPT = '/zw:brief-sessione hand-over of the current task to a new session'

const DEFAULT_WARN_K = 200
const DEFAULT_HANDOFF_K = 300

export type Thresholds = { warnAt: number; handoffAt: number }

/** The thresholds in tokens, from the options in thousands of tokens. */
export function thresholds(options: PluginOptions): Thresholds {
  const k = (value: unknown, fallback: number) =>
    typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : fallback

  return {
    warnAt: k(options.context_warn_k, DEFAULT_WARN_K) * 1000,
    handoffAt: k(options.context_handoff_k, DEFAULT_HANDOFF_K) * 1000,
  }
}

export function levelOf(tokens: number, { warnAt, handoffAt }: Thresholds): ContextLevel {
  if (tokens >= handoffAt) return 2
  if (tokens >= warnAt) return 1
  return 0
}

/** 950, 143k, 1M, 1.5M */
export function formatTokens(n: number): string {
  if (n >= 1_000_000) {
    const m = n / 1_000_000
    return `${Number.isInteger(m) ? m : m.toFixed(1)}M`
  }
  if (n >= 1000) return `${Math.round(n / 1000)}k`
  return String(n)
}

/** Reads the context window's fill, stores it, and toasts once per threshold crossed. */
async function refresh($: EngineInterface, limits: Thresholds) {
  const { context } = await $.session.usage()
  const now: ContextReading | null =
    context.tokens === undefined ? null : { tokens: context.tokens, window: context.window }
  const before = await read($, level)
  const after: ContextLevel = now === null ? 0 : levelOf(now.tokens, limits)

  await update($, reading, () => now)
  await update($, level, () => after)

  if (now !== null && after > before) {
    $.ui.toast(
      after === 2
        ? `Context at ${formatTokens(now.tokens)}: time to hand over to a new session.`
        : `Context at ${formatTokens(now.tokens)}: past ${formatTokens(limits.warnAt)}.`,
    )
  }
}

/** Puts the hand-over request in the prompt box, ahead of any draft. */
async function fillHandoff($: EngineInterface) {
  const box = await $.prompt.read()
  const draft = box.text.trim()
  const text = draft === '' ? HANDOFF_PROMPT : `${HANDOFF_PROMPT}\n\n${draft}`
  const filled = await $.prompt.fill({ text, mode: 'replace' })
  if (!filled.isFilled) $.ui.toast(`Type: ${HANDOFF_PROMPT}`)
}

export const register: Register = (on, options) => {
  const limits = thresholds(options)

  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await refresh($, limits)
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined) await refresh($, limits)
    return result
  })

  // A compaction is never refused here: if reading the context fails, the
  // compaction's own result stands (next replays what it settled to).
  on('session.compact', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined) await refresh($, limits)
    return result
  }).catch(($, e, next) => next(e))

  on('session.end', async ($, e, next) => {
    const result = await next(e)
    if (e.reason === 'clear') {
      await update($, reading, () => null)
      await update($, level, (): ContextLevel => 0)
    }
    return result
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const now = await read($, reading)

    if (e.props.hasSurvey || now === null) {
      return next(e)
    }

    const { Box, Button, Text } = $.ui.resolve(e)
    const current = levelOf(now.tokens, limits)
    const figure = `Context ${formatTokens(now.tokens)} of ${formatTokens(now.window)}`

    if (current === 0) {
      return (
        <Box>
          <Text dimColor>{figure}</Text>
        </Box>
      )
    }

    const advice =
      current === 2
        ? `, past ${formatTokens(limits.handoffAt)}: hand over to a new session `
        : `, past ${formatTokens(limits.warnAt)}: plan the hand-over`

    return (
      <Box>
        <Text color="warning">
          {figure}
          {advice}
        </Text>
        {current === 2 ? (
          <Button
            key="handoff"
            label="Prepare hand-over"
            variant="primary"
            onPress={() => fillHandoff($)}
          />
        ) : null}
      </Box>
    )
  })
}

import { expect, test } from 'claude-code/testing'
import type { On } from 'claude-code'

const HANDOFF = '/zw:brief-sessione hand-over of the current task to a new session'

const BAND = {
  plugin: 'zw',
  component: 'AbovePrompt',
  requestId: 'above-prompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 6,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 6 },
    view: {},
  },
} as const

const SURFACES = ['terminal', 'desktop'] as const

/** The engine beneath the plugin: a context reading the test moves, and what the plugin asked of it. */
function engine(on: On) {
  const box = { tokens: undefined as number | undefined, draft: '' }
  const toasts: string[] = []
  const filled: string[] = []

  on('session.usage', () => ({
    value: {
      startedAt: 0,
      context: { tokens: box.tokens, window: 1_000_000 },
      rateLimits: [],
    },
  }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('turn.complete', () => ({ text: '' }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  on('ui.toast', (_, e) => {
    toasts.push(e.text)
    return { value: undefined }
  })
  on('prompt.read', () => ({ value: { text: box.draft, cursor: box.draft.length } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: e.text.length }
  })

  return { box, toasts, filled }
}

const turn = { answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' } as const

test('below the warning the band shows the context, dim, with no button', async ($, on) => {
  const { box, toasts } = engine(on)
  box.tokens = 143_200
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /Context/ }))?.text).toBe('Context 143k of 1M')
    expect(await ui.find({ type: 'Button' })).toBeUndefined()
    await ui.unmount()
  }
  expect(toasts).toEqual([])
})

test('before the first response there is no row', async ($, on) => {
  engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect(await ui.find({ type: 'Text', text: /Context/ })).toBeUndefined()
    await ui.unmount()
  }
})

test('past 200k the band warns, and the toast comes once', async ($, on) => {
  const { box, toasts } = engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  box.tokens = 210_000
  await $.turn.complete(turn)
  box.tokens = 230_000
  await $.turn.complete(turn)

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /Context/ }))?.text).toBe(
      'Context 230k of 1M, past 200k: plan the hand-over',
    )
    expect(await ui.find({ type: 'Button' })).toBeUndefined()
    await ui.unmount()
  }
  expect(toasts).toEqual(['Context at 210k: past 200k.'])
})

test('past 300k the button puts the hand-over request in the prompt box', async ($, on) => {
  const { box, toasts, filled } = engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  box.tokens = 312_000
  await $.turn.complete(turn)
  expect(toasts).toEqual(['Context at 312k: time to hand over to a new session.'])

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /Context/ }))?.text).toBe(
      'Context 312k of 1M, past 300k: hand over to a new session ',
    )
    expect((await ui.find({ type: 'Button', key: 'handoff' }))?.text).toBe('Prepare hand-over')
    await ui.press({ key: 'handoff' })
    await ui.unmount()
  }
  expect(filled).toEqual([HANDOFF, HANDOFF])
})

test('a draft in the prompt box is kept after the request', async ($, on) => {
  const { box, filled } = engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  box.tokens = 400_000
  await $.turn.complete(turn)
  box.draft = 'also the open question on the tests'

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  await ui.press({ key: 'handoff' })
  await ui.unmount()

  expect(filled).toEqual([`${HANDOFF}\n\nalso the open question on the tests`])
})

test('the thresholds come from the options', { options: { context_warn_k: 50, context_handoff_k: 80 } }, async ($, on) => {
  const { box, toasts } = engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  box.tokens = 60_000
  await $.turn.complete(turn)
  box.tokens = 90_000
  await $.turn.complete(turn)

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect(await ui.find({ type: 'Button', key: 'handoff' })).toBeDefined()
  await ui.unmount()
  expect(toasts).toEqual(['Context at 60k: past 50k.', 'Context at 90k: time to hand over to a new session.'])
})

test("a subagent's turn does not move the band", async ($, on) => {
  const { box } = engine(on)
  box.tokens = 100_000
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  box.tokens = 500_000
  await $.turn.complete({ ...turn, agentId: 'a1' })

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect((await ui.find({ type: 'Text', text: /Context/ }))?.text).toBe('Context 100k of 1M')
  await ui.unmount()
})

test('a /clear empties the band, and a new crossing toasts again', async ($, on) => {
  const { box, toasts } = engine(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  box.tokens = 250_000
  await $.turn.complete(turn)

  await $.session.end({ reason: 'clear', sessionId: 's1', resume: { id: 's1' } })
  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect(await ui.find({ type: 'Text', text: /Context/ })).toBeUndefined()
  await ui.unmount()

  box.tokens = 260_000
  await $.turn.complete(turn)
  expect(toasts).toEqual(['Context at 250k: past 200k.', 'Context at 260k: past 200k.'])
})

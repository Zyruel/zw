// The values the zw mods keep in $.state for the session.

/** The context window's fill after the last response of the main loop. */
export type ContextReading = { tokens: number; window: number }

/** 0 below the warning, 1 past the warning, 2 past the hand-over threshold. */
export type ContextLevel = 0 | 1 | 2

declare module 'claude-code' {
  interface PluginState {
    zw: { context: ContextReading | null; contextLevel: ContextLevel }
  }
}

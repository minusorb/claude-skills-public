export type Tokens = { input: number; output: number; cacheRead: number; cacheWrite: number; steps: number }

declare module 'claude-code' {
  interface PluginState {
    minusclaude: { tokens: Tokens }
  }
}

import type { Register, ThemeSetArgs } from 'claude-code'

import type { Tokens } from '../types'
import { makeColors } from './make-colors.js'

// ---- the look: neutral black surfaces, near-white text, green only on accents ----
const { theme, problems } = makeColors({
  label: 'minusclaude matrix',
  only: 'dark',
  roles: { accent: '#2ee66b', danger: '#ff4f4f', success: '#22e05a', warning: '#e8d24a', pro: '#3fe6c8' },
  dark: {
    gray: {
      anchors: {
        'surface-0': '#040504',
        'surface-1': '#090b09',
        'surface-2': '#0d100d',
        'surface-3': '#121512',
        'text-primary': '#e3ebe4',
        'text-secondary': '#a9b7ab',
        'text-muted': '#7f8e82',
      },
    },
  },
})

const LOOK: ThemeSetArgs = { colors: theme }

// ---- tokens this chat used, counted per model request ----
const ZERO: Tokens = { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, steps: 0 }
const TOKENS = { plugin: 'minusclaude', key: 'tokens' } as const

const EFFORT_RANK = ['low', 'medium', 'high', 'xhigh', 'max']

const short = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : `${n}`)
const bar = (pct: number) => {
  const full = Math.max(0, Math.min(20, Math.round(pct / 5)))
  return '█'.repeat(full) + '░'.repeat(20 - full)
}
const pctText = (n: number) => (n > 0 && n < 0.01 ? '<0.01%' : `${n.toFixed(n >= 10 ? 0 : n >= 1 ? 1 : 2)}%`)

// Shower's learned rate: percent of a window per dollar, from its measured answers.
async function learnedRates($: any, now: number): Promise<Record<string, number>> {
  const out: Record<string, number> = {}
  const raw: Record<string, number> = {}
  try {
    const home = (await $.env.get('USERPROFILE')) ?? (await $.env.get('HOME'))
    const text: string = await $.fs.read(`${home}/.claude/shower/answers.jsonl`)
    const moved: Record<string, number> = {}
    const spent: Record<string, number> = {}
    for (const line of text.split('\n')) {
      if (!line.trim()) continue
      const r = JSON.parse(line)
      const cost = Object.values(r.models as Record<string, number>).reduce((a, b) => a + b, 0)
      // newer answers count more (half-life 2 days): plans and prices change
      const weight = Math.pow(0.5, Math.max(0, now - (r.t ?? 0)) / (2 * 24 * 3600 * 1000))
      for (const w of r.windows) {
        moved[w.label] = (moved[w.label] ?? 0) + w.d * weight
        spent[w.label] = (spent[w.label] ?? 0) + cost * weight
        raw[w.label] = (raw[w.label] ?? 0) + w.d
      }
    }
    for (const label of Object.keys(moved)) {
      const d = moved[label] ?? 0
      const c = spent[label] ?? 0
      if ((raw[label] ?? 0) >= 5 && d > 0 && c > 0) out[label] = d / c
    }
  } catch {
    // no Shower record: the chat's share is left out
  }
  return out
}

function resetIn(iso: string | undefined, now: number): string {
  if (!iso) return ''
  const ms = Date.parse(iso) - now
  if (!(ms > 0)) return ''
  const h = Math.floor(ms / 3600000)
  const m = Math.round((ms % 3600000) / 60000)
  return h >= 24 ? ` · resets in ${Math.floor(h / 24)}d ${h % 24}h` : ` · resets in ${h}h ${m}m`
}

async function usageText($: any): Promise<string> {
  await flush($)
  const u = await $.session.usage()
  const { value: t = ZERO } = await $.state.get(TOKENS)
  const now = await $.clock.now()
  const rates = await learnedRates($, now)
  const usd = u.cost?.usd ?? 0
  const lines: string[] = ['minusclaude · usage', '']
  lines.push(
    `This chat   ${short(t.input + t.output + t.cacheWrite)} tokens (+${short(t.cacheRead)} cache) · ${t.steps} requests · ≈$${usd.toFixed(2)} API price`,
  )
  if (u.context?.tokens !== undefined) {
    lines.push(`Context     ${bar(u.context.percent ?? 0)} ${u.context.percent ?? 0}% of ${short(u.context.window)}`)
  }
  lines.push('')
  const names: Record<string, [string, string]> = {
    five_hour: ['5-hour', '5-hour limit'],
    seven_day: ['Weekly', 'Weekly · all models'],
  }
  for (const w of u.rateLimits as { kind: string; percentUsed: number; resetsAt?: string }[]) {
    const [name, label] = names[w.kind] ?? [w.kind, w.kind]
    let est = rates[label] !== undefined ? rates[label] * usd : undefined
    // a chat that began inside this window cannot have used more of it than the window shows in all
    const span = w.kind === 'seven_day' ? 7 * 24 * 3600 * 1000 : 5 * 3600 * 1000
    if (est !== undefined && w.resetsAt && u.startedAt >= Date.parse(w.resetsAt) - span) est = Math.min(est, w.percentUsed)
    const share = est !== undefined ? ` · this chat ≈${pctText(est)}` : ''
    lines.push(`${name.padEnd(11)} ${bar(w.percentUsed)} ${w.percentUsed}% used${share}${resetIn(w.resetsAt, now)}`)
  }
  if (!u.rateLimits.length) lines.push('Plan limits: no reading yet (shows after the first answer on a subscription)')
  lines.push('', 'Costs are local estimates, not the bill.')
  return lines.join('\n')
}

const pending: Tokens = { ...ZERO }
async function flush($: any) {
  if (!pending.steps) return
  const add = { ...pending }
  Object.assign(pending, ZERO)
  const { value: t = ZERO } = await $.state.get(TOKENS)
  await $.state.set(TOKENS, {
    input: t.input + add.input,
    output: t.output + add.output,
    cacheRead: t.cacheRead + add.cacheRead,
    cacheWrite: t.cacheWrite + add.cacheWrite,
    steps: t.steps + add.steps,
  })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const unpainted = problems.find(line => line.startsWith("Desktop won't paint"))
    if (unpainted !== undefined) $.ui.toast(unpainted)
    if ((await $.store.get('theme')) !== 'off') {
      const set = await $.theme.set(LOOK)
      if (!set.isDrawn) $.ui.status(set.reason)
    }
    await $.command.register({ name: 'matrixtheme', description: 'Matrix theme on or off', argumentHint: 'on | off' })
    await $.command.register({ name: 'mc-usage', description: 'Usage of this chat and the plan limits' })
    return next(e)
  })

  on('ui.render', { component: 'ContextMenu' }, async ($, e, next) => {
    const isOn = (await $.store.get('theme')) !== 'off'
    const { Box, Button, Text } = $.ui.resolve(e)
    const rest = await next(e)
    const flip = async () => {
      await $.store.set('theme', isOn ? 'off' : 'on')
      if (isOn) await $.theme.clear()
      else await $.theme.set(LOOK)
    }
    return (
      <Box flexDirection="column">
        {rest}
        <Button key="matrix" onPress={flip}>
          {isOn ? 'Matrix look: on' : 'Matrix look: off'} <Text dimColor>{isOn ? 'Turn off' : 'Turn on'}</Text>
        </Button>
      </Box>
    )
  })

  // count every main-loop model request; keep effort at least high
  on('turn.step', async function* ($, e, next) {
    const isMain = e.agentId === undefined
    const low = typeof e.effort === 'string' && EFFORT_RANK.indexOf(e.effort) < EFFORT_RANK.indexOf('high')
    const res = yield* next(isMain && low ? { ...e, effort: 'high' } : e)
    const u = res.usage
    if (u && isMain) {
      pending.input += u.input_tokens
      pending.output += u.output_tokens
      pending.cacheRead += u.cache_read_input_tokens
      pending.cacheWrite += u.cache_creation_input_tokens
      pending.steps += 1
    }
    return res
  })

  // fold the counted requests into the session's state at each turn's end and before /usage reads it
  on('turn.complete', async ($, e, next) => {
    await flush($)
    return next(e)
  })

  on('command.run', { command: 'usage' }, async $ => ({ text: await usageText($), isTextDisplayOnly: true }))
  on('command.run', { command: 'mc-usage' }, async $ => ({ text: await usageText($), isTextDisplayOnly: true }))

  on('command.run', { command: 'matrixtheme' }, async ($, e) => {
    const off = e.args.trim().toLowerCase() === 'off'
    await $.store.set('theme', off ? 'off' : 'on')
    if (off) {
      await $.theme.clear()
      return { text: 'Matrix theme off.', isTextDisplayOnly: true }
    }
    const set = await $.theme.set(LOOK)
    return { text: set.isDrawn ? 'Matrix theme on.' : `Matrix theme set, not drawn here: ${set.reason}`, isTextDisplayOnly: true }
  })
}

export const CODEX_EXEC_USAGE_SOURCE = 'codex-exec-turn-completed';
const SCOPE = 'native-session-total';
export const APP_SERVER_USAGE_SOURCE = 'codex-app-server-token-usage-updated';
export const APP_SERVER_USAGE_SCOPE = 'native-thread-total';
export const APP_SERVER_NATIVE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const PROFILE_ID = /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/;
const MAX_REROUTED_MODELS = 8;
const TOKEN_FIELDS = Object.freeze([
  'input_tokens', 'cached_input_tokens', 'cache_write_input_tokens',
  'output_tokens', 'reasoning_output_tokens'
]);
const tokenCount = value => Number.isSafeInteger(value) && value >= 0 ? value : 'UNAVAILABLE';

// This is native runtime metadata, never part of the worker semantic result.
// Codex 0.160.0 emits a session-total snapshot (including its own zero fallback).
// Keep the native counters separate: cached/reasoning counts are not additions
// to input/output and exec JSONL does not expose a total_tokens counter.
export function normalizeCodexUsage(value) {
  const native = value?.source === CODEX_EXEC_USAGE_SOURCE && value?.scope === SCOPE;
  const appServer = value?.source === APP_SERVER_USAGE_SOURCE && value?.scope === APP_SERVER_USAGE_SCOPE &&
    typeof value.observed_turn_id === 'string' && APP_SERVER_NATIVE_ID.test(value.observed_turn_id) &&
    tokenCount(value.total_tokens) !== 'UNAVAILABLE';
  return {
    source: appServer ? APP_SERVER_USAGE_SOURCE : native ? CODEX_EXEC_USAGE_SOURCE : 'UNAVAILABLE',
    scope: appServer ? APP_SERVER_USAGE_SCOPE : native ? SCOPE : 'UNAVAILABLE',
    ...Object.fromEntries(TOKEN_FIELDS.map(field => [field, native || appServer ? tokenCount(value[field]) : 'UNAVAILABLE'])),
    total_tokens: appServer ? value.total_tokens : 'UNAVAILABLE',
    ...(appServer ? {
      observed_turn_id: value.observed_turn_id.toLowerCase(),
      model_context_window: value.model_context_window > 0 ? tokenCount(value.model_context_window) : 'UNAVAILABLE'
    } : {})
  };
}

const profileId = value => typeof value === 'string' && PROFILE_ID.test(value) ? value : 'UNAVAILABLE';

export function normalizeAppServerCodexProfile(value) {
  const reroutedModels = new Set();
  if (Array.isArray(value?.reroutedModels)) {
    for (const model of value.reroutedModels.slice(0, MAX_REROUTED_MODELS)) {
      const id = profileId(model);
      if (id !== 'UNAVAILABLE') reroutedModels.add(id);
    }
  }
  return {
    selectedModel: profileId(value?.selectedModel),
    selectedEffort: profileId(value?.selectedEffort),
    ...([null, 'default', 'priority', 'flex', 'ultrafast'].includes(value?.selectedServiceTier)
      ? { selectedServiceTier: value.selectedServiceTier } : {}),
    reroutedModels: [...reroutedModels],
    subagentsUsed: typeof value?.subagentsUsed === 'boolean' ? value.subagentsUsed : 'UNAVAILABLE'
  };
}

export function usageFromCodexJsonLines(stdout, { truncated = false } = {}) {
  const unavailable = () => normalizeCodexUsage();
  if (truncated) return unavailable();
  let completed;
  let started = 0;
  let threads = 0;
  for (const line of String(stdout ?? '').split(/\r?\n/).filter(line => line.trim())) {
    let event;
    try { event = JSON.parse(line); } catch { return unavailable(); }
    if (!event || typeof event !== 'object' || Array.isArray(event)) return unavailable();
    if (event.type === 'thread.started' && (++threads > 1 || completed)) return unavailable();
    if (event.type === 'turn.started' && (++started > 1 || completed)) return unavailable();
    if (event.type === 'turn.failed' || event.type === 'error') return unavailable();
    if (event.type !== 'turn.completed') continue;
    // One-shot exec has one terminal snapshot. Duplicate/conflicting events
    // cannot establish a per-run figure and must never be summed or selected.
    if (completed) return unavailable();
    completed = event;
  }
  const usage = completed?.usage;
  if (!usage || typeof usage !== 'object' || Array.isArray(usage)) return unavailable();
  return normalizeCodexUsage({ ...usage, source: CODEX_EXEC_USAGE_SOURCE, scope: SCOPE });
}

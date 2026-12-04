import {
  APP_SERVER_NATIVE_ID, APP_SERVER_USAGE_SCOPE, APP_SERVER_USAGE_SOURCE,
  normalizeAppServerCodexProfile, normalizeCodexUsage
} from './codex-usage.mjs';
import { isUnsupportedFastTierWarning } from '../../runtime/src/codex-profile.mjs';

const MAX_PENDING_TURNS = 128;

function nativeUsage(params) {
  const total = params.tokenUsage?.total;
  return normalizeCodexUsage({
    source: APP_SERVER_USAGE_SOURCE, scope: APP_SERVER_USAGE_SCOPE, observed_turn_id: params.turnId,
    input_tokens: total?.inputTokens, cached_input_tokens: total?.cachedInputTokens,
    cache_write_input_tokens: total?.cacheWriteInputTokens, output_tokens: total?.outputTokens,
    reasoning_output_tokens: total?.reasoningOutputTokens, total_tokens: total?.totalTokens,
    model_context_window: params.tokenUsage?.modelContextWindow
  });
}

function latestUsage(previous, received) {
  // Within a turn, duplicate and earlier cumulative snapshots do not advance
  // the observation. A call's last usage is never added to the thread total.
  return received && (!previous || received.total_tokens > previous.total_tokens) ? received : previous;
}

export function appServerTelemetry() {
  const pending = new Map();
  let unsupportedTier = false;
  return {
    receive(state, method, params) {
      if (!['turn-starting', 'turn-started'].includes(state?.phase) || params?.threadId !== state.threadId) return;
      if (method === 'warning' && state.speed === 'fast' && isUnsupportedFastTierWarning(params.message)) {
        unsupportedTier = true;
      }
      if (typeof params.turnId !== 'string' || !APP_SERVER_NATIVE_ID.test(params.turnId)) return;
      const turnId = params.turnId.toLowerCase();
      const observation = pending.get(turnId) ?? {};
      if (method === 'thread/tokenUsage/updated') {
        const usage = nativeUsage(params);
        if (usage.source !== APP_SERVER_USAGE_SOURCE) return;
        observation.usage = latestUsage(observation.usage, usage);
      } else if (method === 'model/rerouted') {
        const reroutes = [...(observation.reroutedModels ?? []), params.toModel];
        observation.reroutedModels = normalizeAppServerCodexProfile({
          reroutedModels: [...new Set(reroutes)]
        }).reroutedModels;
      } else return;
      pending.delete(turnId);
      pending.set(turnId, observation);
      if (pending.size > MAX_PENDING_TURNS) pending.delete(pending.keys().next().value);
    },

    capture(turns, state) {
      // Only a freshly verified original user marker and causal turn history
      // may admit observations. Notifications alone grant no execution proof.
      const ids = turns.map(turn => turn.id.toLowerCase());
      let usage = normalizeCodexUsage(state.codexUsage);
      const profile = normalizeAppServerCodexProfile(state.codexProfile);
      const reroutedModels = new Set(profile.reroutedModels);
      const previousIndex = ids.indexOf(usage.observed_turn_id);
      if (previousIndex < 0) usage = normalizeCodexUsage();
      for (const [index, id] of ids.entries()) {
        const observation = pending.get(id);
        if (!observation) continue;
        if (observation.usage && index >= previousIndex) {
          usage = index === previousIndex ? latestUsage(usage, observation.usage) : observation.usage;
        }
        for (const model of observation.reroutedModels ?? []) reroutedModels.add(model);
        pending.delete(id);
      }
      return { codexUsage: usage, codexProfile: normalizeAppServerCodexProfile({ ...profile, reroutedModels: [...reroutedModels] }),
        ...(unsupportedTier || state.unsupportedTier === true ? { unsupportedTier: true } : {}) };
    }
  };
}

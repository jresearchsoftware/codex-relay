import { CONSUMER } from '../../consumer/consumer.mjs';
// Project defaults and bounded argument syntax only. Codex/backend owns
// executable capability truth; a new model or effort needs no project update.
export const CANONICAL_CODEX_DEFAULT_PROFILE = CONSUMER.defaultProfile;
const secretLike = value => /(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{20,}/.test(value);
export const safeModel = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value) && !/[\r\n]/.test(value) && !secretLike(value);
export const safeEffort = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(value) && !/[\r\n]/.test(value) && !secretLike(value);

// Codex 0.173 calls the Fast service tier "priority". Models and accounts
// have their own native capabilities and Ultrafast is a separate tier.
export function nativeServiceTier(speed) {
  if (speed === undefined) return undefined;
  if (speed === 'standard') return 'default';
  if (speed === 'fast') return 'priority';
  throw Object.assign(new Error('Invalid admitted speed'), { code: 'MODEL_PROFILE_INVALID' });
}

// Codex 0.173 emits this native warning when it drops an unsupported Fast
// request. Agent messages and command output are separate event types.
export function isUnsupportedFastTierWarning(message) {
  return typeof message === 'string' &&
    /^Configured service tier `priority` is not advertised as supported for model `[^`\r\n]+` and will be omitted from requests\.$/.test(message);
}

export function resolveCodexProfile({ cliModelId, effort, speed } = {}) {
  const profile = {
    cliModelId: cliModelId === undefined ? CANONICAL_CODEX_DEFAULT_PROFILE.cliModelId : cliModelId,
    effort: effort === undefined ? CANONICAL_CODEX_DEFAULT_PROFILE.effort : effort,
    // Speed was already resolved at admission. Omission is itself preserved.
    ...(speed === undefined ? {} : { speed })
  };
  if (!safeModel(profile.cliModelId) || !safeEffort(profile.effort)) {
    throw Object.assign(new Error('Model and effort must be bounded argument identifiers'), { code: 'MODEL_PROFILE_INVALID' });
  }
  nativeServiceTier(speed);
  return profile;
}

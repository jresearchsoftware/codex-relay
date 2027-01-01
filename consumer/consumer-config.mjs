import { readFileSync, lstatSync } from 'node:fs';
import { isAbsolute } from 'node:path';

// These observations are safe even during an uncaught module-import failure.
// Never attach a raw configuration value or parser excerpt to enumerable fields.
const observedValue = value => value === null ? { type: 'null' }
  : typeof value === 'string' ? { type: 'string', characters: value.length }
    : Array.isArray(value) ? { type: 'array', length: value.length }
      : typeof value === 'object' ? { type: 'object', keys: Object.keys(value).length }
        : ['number', 'boolean'].includes(typeof value) && (typeof value !== 'number' || Number.isFinite(value))
          ? { type: typeof value, value } : { type: typeof value };
const reject = (field, check, expected, observed, cause) => {
  const error = Object.assign(new Error('CONSUMER_CONFIG_INVALID'), { code: 'CONSUMER_CONFIG_INVALID',
    observation: { field, check, expected, observed: observedValue(observed) } });
  // Existing protected causal capture follows runtimeCause. Unlike Error.cause,
  // this non-enumerable property is omitted by Node's default uncaught inspect,
  // which could otherwise disclose JSON.parse's original source excerpt.
  if (cause !== undefined) Object.defineProperty(error, 'runtimeCause', { value: cause });
  throw error;
};
const requireConfig = (valid, field, check, expected, observed) => {
  if (!valid) reject(field, check, expected, observed);
};
const text = (v, re) => typeof v === 'string' && re.test(v);
const login = v => text(v, /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/) && !v.includes('--');
export const safeBranch = v => text(v, /^[A-Za-z0-9][A-Za-z0-9._/-]{0,239}$/)
  && v.split('/').every(p => p && !p.startsWith('.') && !p.endsWith('.lock')) && !v.includes('..') && !v.endsWith('.');
const path = v => text(v, /^\/[A-Za-z0-9_./-]+$/) && v.split('/').slice(1).every(p => p && p !== '.' && p !== '..');
const unixIdentity = v => text(v, /^[a-z_][a-z0-9_-]{0,31}$/) && v !== 'root';
const repositoryName = value => {
  const parts = typeof value === 'string' ? value.split('/') : [];
  return parts.length === 2 && login(parts[0]) && text(parts[1], /^[A-Za-z0-9_.-]{1,100}$/)
    && !['.', '..'].includes(parts[1]);
};
const overlaps = (a, b) => a === b || a.startsWith(`${b}/`) || b.startsWith(`${a}/`);
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const keys = (value, required, optional = []) => object(value) && required.every(key => Object.hasOwn(value, key))
  && Object.keys(value).every(key => [...required, ...optional].includes(key));
function freeze(value) { if (object(value) || Array.isArray(value)) { Object.values(value).forEach(freeze); Object.freeze(value); } return value; }
export const configuredRepositories = c => c.repositories ?? [c.repository];

function target(value, field) {
  requireConfig(keys(value, ['socketPath', 'workspaceRoot'], ['codexHome', 'projectRoot']), field,
    'exact-native-target-fields', 'socketPath/workspaceRoot and optional codexHome/projectRoot', value);
  requireConfig(path(value.socketPath) && value.socketPath.length <= 107, field + '.socketPath',
    'unix-socket-path', 'safe absolute socket path of at most 107 bytes', value.socketPath);
  requireConfig(path(value.workspaceRoot), field + '.workspaceRoot', 'absolute-path', 'safe absolute path', value.workspaceRoot);
  if (Object.hasOwn(value, 'codexHome')) requireConfig(path(value.codexHome), field + '.codexHome', 'absolute-path', 'safe absolute path', value.codexHome);
  if (Object.hasOwn(value, 'projectRoot')) requireConfig(typeof value.projectRoot === 'string'
    && value.projectRoot.startsWith('/') && !/[\x00-\x1f\x7f]/.test(value.projectRoot)
    && value.projectRoot.slice(1).split('/').every(part => part && part !== '.' && part !== '..'),
    field + '.projectRoot', 'absolute-project-root', 'safe absolute saved Project Root', value.projectRoot);
  requireConfig(!overlaps(value.socketPath, value.workspaceRoot)
    && (!value.projectRoot || !overlaps(value.socketPath, value.projectRoot)),
    field, 'distinct-native-control-path', 'socket separate from checkout roots', true);
}

export function validateConsumer(c) {
  const multiple = object(c) && Object.hasOwn(c, 'repositories');
  requireConfig(keys(c, ['version', ...(multiple ? ['repositories'] : ['repository']), 'owner', 'baseBranch'],
    ['writerApp', 'reviewerApp', 'runtimeUser', 'generalRunnerPool', 'repositoryAppServerTargets', 'projectRootRefreshRepositories', 'validationWorkflow', 'paths']),
    'configuration', 'exact-native-fields', 'declared Native infrastructure fields', c);
  requireConfig(c.version === 1, 'version', 'supported-version', '1', c.version);
  const repositories = configuredRepositories(c);
  requireConfig(Array.isArray(repositories) && repositories.length > 0 && repositories.length <= 1024
    && repositories.every(repositoryName) && new Set(repositories.map(item => item.toLowerCase())).size === repositories.length,
    multiple ? 'repositories' : 'repository', 'repository-allowlist', 'unique valid owner/name repositories', repositories);
  requireConfig(login(c.owner), 'owner', 'github-login', 'valid owner login', c.owner);
  requireConfig(safeBranch(c.baseBranch), 'baseBranch', 'safe-git-branch', 'safe bounded branch', c.baseBranch);
  if (c.validationWorkflow !== undefined) requireConfig(text(c.validationWorkflow, /^\.github\/workflows\/[A-Za-z0-9_-]+\.ya?ml$/),
    'validationWorkflow', 'workflow-path', 'consumer CI workflow path', c.validationWorkflow);
  if (c.runtimeUser !== undefined) requireConfig(unixIdentity(c.runtimeUser), 'runtimeUser', 'non-root-unix-identity', 'standalone CLI account', c.runtimeUser);
  if (c.generalRunnerPool !== undefined) requireConfig(keys(c.generalRunnerPool, ['desiredCapacity'])
    && Number.isInteger(c.generalRunnerPool.desiredCapacity) && c.generalRunnerPool.desiredCapacity >= 1 && c.generalRunnerPool.desiredCapacity <= 32,
    'generalRunnerPool', 'managed-capacity', 'desiredCapacity integer 1–32', c.generalRunnerPool);
  requireConfig(Object.hasOwn(c, 'writerApp') === Object.hasOwn(c, 'reviewerApp'), 'apps', 'paired-apps', 'both separate App identities or neither in refresh-only config', true);
  for (const role of ['writerApp', 'reviewerApp']) if (Object.hasOwn(c, role)) {
    const app = c[role];
    requireConfig(keys(app, ['slug', 'appId', 'installationId', 'expectedActor']), role, 'exact-app-fields', 'slug/appId/installationId/expectedActor', app);
    requireConfig(text(app.slug, /^[a-z0-9][a-z0-9-]{0,99}$/), role + '.slug', 'app-slug', 'bounded App slug', app.slug);
    for (const key of ['appId', 'installationId']) requireConfig(text(app[key], /^[1-9][0-9]{0,15}$/), role + '.' + key, 'native-app-id', 'positive decimal string', app[key]);
    requireConfig(app.expectedActor === app.slug + '[bot]', role + '.expectedActor', 'app-actor-binding', 'configured App bot actor', app.expectedActor);
  }
  if (c.writerApp) for (const key of ['slug', 'appId', 'installationId', 'expectedActor']) requireConfig(c.writerApp[key] !== c.reviewerApp[key],
    'reviewerApp.' + key, 'separate-writer-reviewer', 'distinct Writer and Reviewer identities', c.reviewerApp[key]);
  if (c.paths !== undefined) requireConfig(keys(c.paths, ['credentialEnv', 'credentialKeyFile'])
    && Object.values(c.paths).every(path) && c.paths.credentialEnv !== c.paths.credentialKeyFile,
    'paths', 'protected-credential-references', 'separate absolute Writer credential metadata/key references', true);
  if (c.repositoryAppServerTargets !== undefined) {
    const targets = c.repositoryAppServerTargets;
    requireConfig(object(targets), 'repositoryAppServerTargets', 'target-map', 'object keyed by configured repositories', targets);
    for (const [repository, pair] of Object.entries(targets)) {
      requireConfig(repositories.includes(repository) && object(pair), 'repositoryAppServerTargets', 'configured-repository', 'exact configured repository', repository);
      const { privileged, ...standard } = pair;
      target(standard, 'repositoryAppServerTargets');
      if (Object.hasOwn(pair, 'privileged')) {
        target(privileged, 'repositoryAppServerTargets.privileged');
        requireConfig([standard, privileged].every(value => value.codexHome && value.projectRoot),
          'repositoryAppServerTargets', 'complete-native-pair', 'two homes and two saved Project Roots', true);
        requireConfig([standard, privileged].every(value => !overlaps(value.workspaceRoot, value.projectRoot)
          && !overlaps(value.codexHome, value.workspaceRoot) && !overlaps(value.codexHome, value.projectRoot)),
          'repositoryAppServerTargets', 'distinct-owning-paths', 'separate worktrees, saved Project Root and home for each environment', true);
        const paths = value => [value.socketPath, value.workspaceRoot, value.codexHome, value.projectRoot].filter(Boolean);
        requireConfig(!paths(standard).some(left => paths(privileged).some(right => overlaps(left, right))),
          'repositoryAppServerTargets', 'distinct-environment-paths', 'separate Standard and Privileged paths', true);
      }
    }
  }
  if (c.projectRootRefreshRepositories !== undefined) requireConfig(
    Array.isArray(c.projectRootRefreshRepositories)
    && new Set(c.projectRootRefreshRepositories).size === c.projectRootRefreshRepositories.length
    && c.projectRootRefreshRepositories.every(repository => repositories.includes(repository)
      && c.baseBranch === 'main' && c.repositoryAppServerTargets?.[repository]?.projectRoot
      && c.repositoryAppServerTargets[repository].privileged?.projectRoot),
    'projectRootRefreshRepositories', 'enabled-main-pairs', 'unique configured repositories with paired main roots', true);
  return freeze(structuredClone(c));
}

export function loadConsumer(pathname) {
  if (typeof pathname !== 'string' || !pathname || !isAbsolute(pathname)) reject('configurationPath', 'absolute-config-path', 'explicit absolute consumer path', pathname);
  let phase = 'lstat';
  try {
    const stat = lstatSync(pathname);
    requireConfig(stat.isFile() && !stat.isSymbolicLink(), 'configurationPath', 'regular-config-file', 'regular nonsymlink file', stat.isFile() && !stat.isSymbolicLink());
    requireConfig(stat.size <= 128 * 1024, 'configurationPath', 'bounded-config-file', 'at most 131072 bytes', stat.size);
    requireConfig(!(stat.mode & 0o022), 'configurationPath', 'protected-config-mode', 'no group/other write bits', stat.mode & 0o022);
    phase = 'read'; const source = readFileSync(pathname, 'utf8');
    phase = 'parse'; const parsed = parseConsumerJson(source);
    phase = 'validate'; return validateConsumer(parsed);
  } catch (error) {
    if (error?.code === 'CONSUMER_CONFIG_INVALID') throw error;
    reject('configurationPath', `config-${phase}`, 'readable valid consumer JSON', undefined, error);
  }
}

export function parseConsumerJson(source) {
  let value;
  try { value = JSON.parse(source); }
  catch (error) { reject('json', 'valid-json', 'valid consumer JSON', source, error); }
  // JSON.parse establishes syntax; inspect object-key tokens before accepting
  // its last-key-wins result. Escaped spellings of the same key also conflict.
  const tokens = source.match(/"(?:[^"\\]|\\.)*"|[{}\[\]:,]/g) ?? [];
  const stack = [];
  for (let i = 0; i < tokens.length; i++) {
    const token = tokens[i];
    if (token === '{' || token === '[') stack.push(token === '{' ? new Set() : null);
    else if (token === '}' || token === ']') stack.pop();
    else if (token.startsWith('"') && tokens[i + 1] === ':') {
      const key = JSON.parse(token); const keys = stack.at(-1);
      if (!keys || keys.has(key)) reject('json.object.keys', 'unique-json-keys', 'unique keys including escaped equivalents', true);
      keys.add(key);
    }
  }
  return value;
}

export function selectRepositoryConsumer(c, repository) {
  if (!c.repositories) {
    requireConfig(repository === undefined || repository === c.repository, 'repositorySelection', 'configured-repository', 'configured repository', repository);
    return c;
  }
  requireConfig(c.repositories.includes(repository), 'repositorySelection', 'configured-repository', 'explicit configured repository', repository);
  const { repositories, repositoryAppServerTargets, projectRootRefreshRepositories, ...shared } = c;
  return freeze({ ...shared, repository, ...(repositoryAppServerTargets?.[repository]
    ? { repositoryAppServerTargets: { [repository]: repositoryAppServerTargets[repository] } } : {}),
    ...(projectRootRefreshRepositories ? { projectRootRefreshRepositories:
      projectRootRefreshRepositories.filter(value => value === repository) } : {}) });
}

export function resolveAppServerTarget(c, repository = c.repository, environment = 'standard') {
  const targets = c.repositoryAppServerTargets;
  if (!targets || !Object.hasOwn(targets, repository)) return undefined;
  const { privileged, ...standard } = targets[repository];
  if (environment === 'standard') return freeze(standard);
  if (environment === 'privileged' && privileged) return freeze({ ...privileged, environment });
}

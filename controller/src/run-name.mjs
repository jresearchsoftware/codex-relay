export const RUN_NAME_MAX_CHARS = 80;
// PR titles are the existing native metadata consumed by the routing and
// validation workflow run-name expressions. Leave room for the longest phase
// prefix so that the final displayed name, not just the metadata, is bounded.
export const RUN_NAME_IDENTITY_MAX_CHARS = RUN_NAME_MAX_CHARS - Array.from('Exact-head validation · ').length;

const SEPARATOR = ' · ';
const TASK_PATTERN = /\bTask\s+#?([0-9]+)\b/i;
const STEP_PATTERN = /\bStep\s+([0-9]+)\b/i;

function normalized(value) {
  return String(value ?? '').normalize('NFC').replace(/\s+/g, ' ').trim();
}

function dropLeadingSeparators(value) {
  return value.replace(/^(?:[-–—:·|/]+|\s)+/, '').trim();
}

function threadParts(thread) {
  const text = normalized(thread);
  const task = text.match(TASK_PATTERN);
  const step = text.match(STEP_PATTERN);
  const identity = [task && `Task ${task[1]}`, step && `Step ${step[1]}`].filter(Boolean).join(SEPARATOR);
  const end = step?.index !== undefined
    ? step.index + step[0].length
    : task?.index !== undefined ? task.index + task[0].length : 0;
  const tail = dropLeadingSeparators(text.slice(end));
  return { text, identity: identity || text, tail };
}

export function threadCorrelationIdentity(thread) {
  const parts = threadParts(thread);
  return parts.tail && parts.identity !== parts.text
    ? `${parts.identity}${SEPARATOR}${parts.tail}`
    : parts.identity;
}

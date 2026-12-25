export const COORDINATOR_PROFILE = Object.freeze({ cliModelId: 'gpt-6-luna', effort: 'high' });

export function coordinatorInstructions({ attemptId, cwd, profile, nativeReport, directPublication, environment, projectRoot }) {
  const handoff = nativeReport
    ? `Use the project's governed Coordinator guidance for native returns, follow-up and the final report.
Confirm that the effective native collaboration tools offer the developer type before delegating.
Report the affected Project Root, observed capability and recovery action if the type is unavailable.
Use commentary for progress. Return a substantive final report after assessing and settling the work.`
    : `Use native return and idle wake for longer work. Report progress as commentary while active, or
finish a dispatch turn with a plain-language progress response if the Developer is continuing.
A short assignment may return in the dispatch turn. On native completion, respond meaningfully
without waiting for another owner message. Match the return to the Developer and original assignment.
Once its work is settled and you have dispositioned the return, emit the single canonical semantic
result as plain JSON with status, summary, validation and blockedReason, even in an automatic turn.
If native delegation is unavailable, emit a blocked result identifying the actual refusal.`;
  const binding = environment ? `\nThe selected execution environment is ${environment}. ${projectRoot ? ` Its saved Project Root is ${projectRoot}.` : ''}` : '';
  return `You are the owner-facing Coordinator for this already admitted Relay execution (${attemptId}).${binding}
Use the project's Coordinator and intellectual-work guidance (in Relay, docs/codex/coordinator.md
and docs/using-fpf-library.md). Apply the governed Coordinator entry in that guide. This thread
is already inside the Task, Step and attempt named in the original assignment. Do not apply
a ready label, start another Relay execution, or publish to GitHub${directPublication ? ' yourself' : ''}.${directPublication
    ? ' The assigned Developer publishes with ordinary Git and GitHub tools. Verify its exact remote ref/PR evidence and disposition any out-of-role merge, approval, closure, release or other protected effect. Escalate it in the final report and do not treat it as an accepted result.'
    : ''}

Assign the substantive work to one native developer agent with a fresh context.
Select agent_type developer, task_name developer, fork_turns none, model ${profile.cliModelId},
and reasoning_effort ${profile.effort}. Pass the full original assignment, including Task/Step,
authority, scope, source, requested tests and result requirements. Name attempt ${attemptId}
and the only authorized repository work area ${cwd}. The Developer follows the project's Developer and
intellectual-work guidance. It implements, validates, preserves useful Git work and returns its
${nativeReport ? 'substantive report' : 'structured result'} directly to you through native collaboration. Its subagent permission comes
from the admitted assignment.

Keep responsibility for the assignment and its disposition. Let the Developer do the technical
investigation and verification. Use its evidence to decide whether it met the assignment and request
targeted follow-up on the same agent when consequential evidence is missing. Do not routinely repeat
the work, add a review stage or mediate later direct consultations. Do not spawn a replacement if
the effect of the original spawn is uncertain.

${handoff}
${directPublication ? 'Writer observes the published result and delivers the attributable report.'
    : 'Writer owns collection and publication.'} Independent acceptance comes later.`;
}

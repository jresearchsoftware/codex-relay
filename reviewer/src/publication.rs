//! GitHub owns publication receipts. SQLite protects only unresolved effects,
//! immutable meaning and the single permitted auxiliary-check recovery send.
use crate::*;

// Cancellation before a decisive request is sent proves no external effect.
// Drop also covers timeout/task cancellation while an awaited read is pending.
// Once send begins, the durable reservation must survive every cancellation.
pub(crate) struct PreSendReservation {
    store: Arc<Mutex<store::Store>>,
    operation: String,
    armed: bool,
}
impl PreSendReservation {
    pub(crate) fn new(app: &RepositoryTarget<'_>, operation: &str) -> Self {
        Self {
            store: app.store.clone(),
            operation: operation.to_owned(),
            armed: true,
        }
    }
    pub(crate) fn sending(&mut self) {
        self.armed = false;
    }
}
impl Drop for PreSendReservation {
    fn drop(&mut self) {
        if self.armed {
            match self.store.lock() {
                Ok(store) => {
                    // Failure retains RESERVED and is therefore safe, though it
                    // requires explicit operator reconciliation rather than retry.
                    if let Err(error) = store.retryable_failure(&self.operation) {
                        crate::diagnostics::record(
                            "INTERNAL_RELAY_ERROR",
                            "pre-send-refund",
                            &format!(
                                "operation={} cause={error:?}; RESERVED retained",
                                self.operation
                            ),
                        );
                    }
                }
                Err(error) => crate::diagnostics::record(
                    "INTERNAL_RELAY_ERROR",
                    "pre-send-refund",
                    &format!(
                        "operation={} cause={error:?}; RESERVED retained",
                        self.operation
                    ),
                ),
            }
        }
    }
}

pub(crate) struct CheckEvidence {
    pub check: Value,
    pub warnings: Vec<&'static str>,
}

pub(crate) struct CheckFailure {
    pub code: &'static str,
    pub diagnostics: Value,
}

impl CheckFailure {
    fn observed(code: &'static str) -> Self {
        Self {
            code,
            diagnostics: json!({"phase":"readback"}),
        }
    }

    pub fn result(&self, operation: &str) -> Value {
        let mut result = task_authority::error(self.code);
        result["structuredContent"] = json!({"operation":operation,"diagnostics":self.diagnostics,
        "operator_action":if self.code == "AUTHORITY_ORIGINAL_BINDING_REQUIRED" {
            "Recover the original protected authority binding for this historical operation. Do not attach its Review to current Task Decisions, reset its state or repeat the Review."
        } else if self.code == "CHECK_RETRY_EXHAUSTED" {
            "Inspect the original operation's native Review and filter=all Check Runs. Restore missing GitHub visibility or resolve conflicting evidence; do not repeat the Review or reset publication state."
        } else {
            "Repeat the identical tool input to reconcile the original native publication. At most one recovery Check Run POST is allowed; the decisive publication is never repeated."
        }});
        result
    }
}

fn verify_check(
    app: &RepositoryTarget<'_>,
    check: &Value,
    payload: &Value,
) -> Result<(), &'static str> {
    if ["name", "head_sha", "external_id", "status", "conclusion"]
        .iter()
        .any(|key| check[*key] != payload[*key])
        || check["app"]["slug"] != app.policy.slug
        || check["app"]["id"]
            .as_u64()
            .map(|id| id.to_string())
            .as_deref()
            != Some(app.policy.app_id.as_str())
        || check["id"].as_i64().is_none_or(|id| id <= 0)
        || check["html_url"].as_str().is_none_or(str::is_empty)
    {
        return Err("CHECK_VERIFICATION_FAILED");
    }
    Ok(())
}

async fn observed_check(
    app: &RepositoryTarget<'_>,
    operation: &str,
    payload: &Value,
) -> Result<Option<CheckEvidence>, &'static str> {
    let checks = app
        .github
        .find_checks(
            &app.repository,
            payload["head_sha"].as_str().unwrap(),
            operation,
        )
        .await?;
    for check in &checks {
        verify_check(app, check, payload)?;
    }
    // find_checks rejects conflicting or excessive duplicates, and sorts by ID.
    Ok(checks.first().cloned().map(|check| CheckEvidence {
        check,
        warnings: if checks.len() == 2 {
            vec!["IDENTICAL_CHECK_DUPLICATE_OBSERVED"]
        } else {
            vec![]
        },
    }))
}

pub(crate) async fn ensure_check(
    app: &RepositoryTarget<'_>,
    operation: &str,
    payload: &Value,
    allow_send: bool,
) -> Result<CheckEvidence, CheckFailure> {
    if let Some(check) = observed_check(app, operation, payload)
        .await
        .map_err(CheckFailure::observed)?
    {
        return Ok(check);
    }
    if !allow_send {
        return Err(CheckFailure::observed(
            "AUTHORITY_ORIGINAL_BINDING_REQUIRED",
        ));
    }
    send_check(app, operation, payload).await
}

async fn send_check(
    app: &RepositoryTarget<'_>,
    operation: &str,
    payload: &Value,
) -> Result<CheckEvidence, CheckFailure> {
    // Authentication and request construction cannot spend a possible-send grant.
    let prepared = app
        .github
        .prepare_check(&app.repository, payload)
        .await
        .map_err(|failure| CheckFailure {
            code: failure.code,
            diagnostics: failure.diagnostics(),
        })?;
    let reservation = app
        .store
        .lock()
        .map_err(|error| {
            CheckFailure::observed(crate::diagnostics::failure("INTERNAL_RELAY_ERROR", error))
        })?
        .reserve_check_send(operation)
        .map_err(|error| {
            CheckFailure::observed(crate::diagnostics::failure("INTERNAL_RELAY_ERROR", error))
        })?
        .ok_or_else(|| CheckFailure::observed("CHECK_RETRY_EXHAUSTED"))?;
    let sent = app.github.send_mutation(prepared).await;
    if let Err(failure) = &sent {
        if failure.safe_to_retry {
            app.store
                .lock()
                .map_err(|error| {
                    CheckFailure::observed(crate::diagnostics::failure(
                        "INTERNAL_RELAY_ERROR",
                        error,
                    ))
                })?
                .restore_check_send(operation, reservation)
                .map_err(|error| {
                    CheckFailure::observed(crate::diagnostics::failure(
                        "INTERNAL_RELAY_ERROR",
                        error,
                    ))
                })?;
            return Err(CheckFailure {
                code: failure.code,
                diagnostics: failure.diagnostics(),
            });
        }
    }
    // Even a successful POST response needs complete native readback. A lost
    // response can already be a completed effect; never trust a local receipt.
    match observed_check(app, operation, payload)
        .await
        .map_err(CheckFailure::observed)?
    {
        Some(check) => Ok(check),
        None => Err(CheckFailure {
            code: if reservation.next == 2 {
                "CHECK_RETRY_EXHAUSTED"
            } else {
                "CHECK_PUBLICATION_UNCERTAIN"
            },
            diagnostics: sent
                .err()
                .map(|failure| failure.diagnostics())
                .unwrap_or_else(|| json!({"phase":"post_readback"})),
        }),
    }
}

const REVIEW_REQUEST_BUDGET: std::time::Duration = std::time::Duration::from_secs(60);

struct ReviewEvidence {
    native: Value,
    outcome: &'static str,
}

impl ReviewEvidence {
    fn id(&self) -> i64 {
        self.native["id"].as_i64().unwrap()
    }

    fn result(
        &self,
        operation: &str,
        code: &str,
        check: Option<&CheckEvidence>,
        continuation: Value,
        lifecycle: Value,
    ) -> Value {
        let mut result = json!({"content":[{"type":"text","text":code}],"structuredContent":{
            "operation":operation,"review_id":self.id(),"review_url":self.native["html_url"],
            "actor_login":self.native["user"]["login"],"reviewed_sha":self.native["commit_id"],
            "review_effect":"verified","check_effect":"unverified",
            "post_review_continuation":continuation,"pr_lifecycle":lifecycle}});
        if let Some(evidence) = check {
            let fields = &mut result["structuredContent"];
            fields["check_effect"] = json!("verified");
            fields["check_run_id"] = evidence.check["id"].clone();
            fields["check_run_url"] = evidence.check["html_url"].clone();
            fields["warnings"] = json!(evidence.warnings);
        } else {
            result["isError"] = json!(true);
        }
        result
    }
}

enum ReviewFailure {
    Code(&'static str),
    Mutation(github::MutationFailure),
}

impl From<&'static str> for ReviewFailure {
    fn from(code: &'static str) -> Self {
        Self::Code(code)
    }
}

struct ReviewProgress {
    phase: &'static str,
    no_decisive_send: bool,
}

fn live_review_target(
    app: &RepositoryTarget<'_>,
    pr: &Value,
    arguments: &Value,
    require_ready: bool,
) -> Result<(), &'static str> {
    if let Some(code) = target_binding_rejection(&app.policy, pr, arguments)
        .or_else(|| publication_rejection(pr, &arguments["expected_head_sha"], require_ready))
    {
        return Err(code);
    }
    Ok(())
}

fn verify_review(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    review: &Value,
    body: &str,
) -> Result<(), &'static str> {
    if review["body"] != body
        || review["state"]
            != if arguments["action"] == "APPROVE" {
                "APPROVED"
            } else {
                "CHANGES_REQUESTED"
            }
    {
        return Err("REVIEW_CONTRACT_VERIFICATION_FAILED");
    }
    if review["commit_id"] != arguments["expected_head_sha"]
        || review["user"]["login"] != app.policy.actor
        || review["user"]["type"] != "Bot"
        || review["id"].as_i64().is_none_or(|id| id <= 0)
        || review["html_url"].as_str().is_none_or(str::is_empty)
    {
        return Err("ACTOR_VERIFICATION_FAILED");
    }
    Ok(())
}

async fn read_review(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    review: &Value,
    body: &str,
) -> Result<Value, &'static str> {
    verify_review(app, arguments, review, body)?;
    let number = arguments["pr_number"].as_u64().unwrap();
    let id = review["id"].as_u64().unwrap();
    let native = app
        .github
        .authority_source(app.repository, "review", number, id)
        .await?;
    if verify_review(app, arguments, &native, body).is_err()
        || native["id"].as_u64() != Some(id)
        || native["pull_request_url"]
            != format!(
                "https://api.github.com/repos/{}/pulls/{number}",
                app.repository
            )
    {
        return Err("APPROVAL_NATIVE_BINDING_MISMATCH");
    }
    Ok(native)
}

fn body_for_authority(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    operation: &str,
    binding: Option<&Value>,
) -> String {
    let mut body = native_review_body(&app.policy.validation_names, arguments, operation);
    if let Some(binding) = binding {
        body.push_str(&format!(
            "\n<!-- jresearchsoftware-reviewer-acceptance:v1 authority_sha256={} -->",
            binding["authority"]["sha256"].as_str().unwrap()
        ));
        if binding["source_pr"].is_object() {
            body.push_str("\n<!-- jresearchsoftware-reviewer-source-pr:v1 -->");
        }
    }
    body
}

async fn establish_review(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    operation: &str,
    progress: &mut ReviewProgress,
) -> Result<ReviewEvidence, ReviewFailure> {
    let number = arguments["pr_number"].as_i64().unwrap();
    let marker = format!("jresearchsoftware-reviewer-relay:v1 operation={operation}");
    let (known, retained) = {
        let store = app
            .store
            .lock()
            .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
        let known = store
            .known(operation)
            .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
        let retained = store
            .publication_body(operation)
            .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
        (known, retained)
    };
    let identity = app.github.app_identity().await?;
    if !identity_matches(&app.policy, &identity) {
        return Err("ACTOR_VERIFICATION_FAILED".into());
    }
    let (native, _) = app
        .github
        .review_publication(app.repository, number, &marker, &app.policy.actor)
        .await?;
    let legacy_cr = (arguments["action"] == "REQUEST_CHANGES").then(|| {
        format!(
            "{}\n\n<!-- {marker} -->",
            executable_cr::render_legacy(&app.policy.validation_names, arguments)
                .expect("validated CR")
        )
    });

    if let Some(native) = native {
        progress.phase = "review_readback";
        let mut recovered_binding = None;
        let body = if let Some(retained) = retained {
            retained
        } else if legacy_cr.as_deref() == native["body"].as_str() && legacy_cr.is_some() {
            legacy_cr.clone().unwrap()
        } else {
            // Recover only known renderer bytes without a frozen local body.
            if arguments["action"] == "APPROVE" && app.policy.github_native_authority_enabled {
                let pr = app.github.get_pr(app.repository, number).await?;
                live_review_target(app, &pr, arguments, true)?;
                recovered_binding = current_approval_authority(app, arguments, &pr).await?;
                verify_approval_authority(app, operation, recovered_binding.as_ref(), false)?;
            }
            body_for_authority(app, arguments, operation, recovered_binding.as_ref())
        };
        let verified = read_review(app, arguments, &native, &body).await?;
        let (_, frozen) = app
            .store
            .lock()
            .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?
            .recover_publication(operation, &body, legacy_cr.as_deref().unwrap_or(&body))
            .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
        if frozen != body {
            return Err("REVIEW_CONTRACT_VERIFICATION_FAILED".into());
        }
        if recovered_binding.is_some() {
            verify_approval_authority(app, operation, recovered_binding.as_ref(), true)?;
        }
        return Ok(ReviewEvidence {
            native: verified,
            outcome: "DUPLICATE_SUPPRESSED",
        });
    }

    if known
        .as_ref()
        .is_some_and(|entry| entry.status != "RETRYABLE_FAILURE")
    {
        return Err("PUBLICATION_UNCERTAIN".into());
    }
    progress.phase = "before_review_send";
    let pr = app.github.get_pr(app.repository, number).await?;
    live_review_target(app, &pr, arguments, arguments["action"] == "APPROVE")?;
    let binding = current_approval_authority(app, arguments, &pr).await?;
    verify_approval_authority(app, operation, binding.as_ref(), false)?;
    let current_body = body_for_authority(app, arguments, operation, binding.as_ref());
    let legacy_body = legacy_cr.as_deref().unwrap_or(&current_body);
    if app.policy.github_native_authority_enabled && legacy_cr.is_some() && known.is_none() {
        return Err("CURRENT_PROTOCOL_REQUIRED".into());
    }
    let (reserved, body) = app
        .store
        .lock()
        .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?
        .reserve_publication(operation, &current_body, legacy_body)
        .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
    if !reserved {
        return Err("PUBLICATION_UNCERTAIN".into());
    }
    let mut reservation = PreSendReservation::new(app, operation);
    progress.no_decisive_send = true;
    verify_approval_authority(app, operation, binding.as_ref(), true)?;
    if let Some(code) = new_cr_step_rejection(&pr, arguments) {
        return Err(code.into());
    }
    step_sync::prepare(app, operation, arguments).await?;
    let payload =
        json!({"commit_id":arguments["expected_head_sha"],"event":arguments["action"],"body":body});
    let prepared = app
        .github
        .prepare_review(app.repository, number, &payload)
        .await
        .map_err(ReviewFailure::Mutation)?;
    let fresh = app.github.get_pr(app.repository, number).await?;
    live_review_target(app, &fresh, arguments, true)?;
    let latest_authority = current_approval_authority(app, arguments, &fresh).await?;
    verify_approval_authority(app, operation, latest_authority.as_ref(), false)?;
    require_body_binding(&body, latest_authority.as_ref())?;
    progress.phase = "review_send";
    progress.no_decisive_send = false;
    reservation.sending();
    let review = match app.github.send_mutation(prepared).await {
        Ok(review) => review,
        Err(failure) => {
            if failure.safe_to_retry {
                app.store
                    .lock()
                    .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?
                    .retryable_failure(operation)
                    .map_err(|error| diagnostics::failure("INTERNAL_RELAY_ERROR", error))?;
            }
            return Err(ReviewFailure::Mutation(failure));
        }
    };
    progress.phase = "review_readback";
    let (native, (listed, _)) = tokio::try_join!(
        read_review(app, arguments, &review, &body),
        app.github
            .review_publication(app.repository, number, &marker, &app.policy.actor),
    )?;
    let listed = listed.ok_or("PUBLICATION_UNCERTAIN")?;
    verify_review(app, arguments, &listed, &body)?;
    if listed["id"] != native["id"] {
        return Err("APPROVAL_NATIVE_BINDING_MISMATCH".into());
    }
    Ok(ReviewEvidence {
        native,
        outcome: "PUBLISHED",
    })
}

pub(super) fn require_body_binding(
    body: &str,
    authority: Option<&Value>,
) -> Result<(), &'static str> {
    const PREFIX: &str = "<!-- jresearchsoftware-reviewer-acceptance:v1 authority_sha256=";
    let marker = body.lines().find(|line| line.starts_with(PREFIX));
    let expected = authority
        .and_then(|binding| binding["authority"]["sha256"].as_str())
        .map(|digest| format!("{PREFIX}{digest} -->"));
    let source_marker = body
        .lines()
        .any(|line| line == "<!-- jresearchsoftware-reviewer-source-pr:v1 -->");
    if marker != expected.as_deref()
        || source_marker != authority.is_some_and(|binding| binding["source_pr"].is_object())
    {
        return Err("AUTHORITY_APPROVAL_STALE_REQUEST");
    }

    Ok(())
}

async fn current_review(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    marker: &str,
    review: &ReviewEvidence,
) -> Result<(), &'static str> {
    let (original, latest) = app
        .github
        .review_publication(
            app.repository,
            arguments["pr_number"].as_i64().unwrap(),
            marker,
            &app.policy.actor,
        )
        .await?;
    let original = original.ok_or("APPROVAL_NATIVE_BINDING_MISMATCH")?;
    if latest != Some(review.id()) || original["id"].as_i64() != latest {
        return Err("AUTHORITY_APPROVAL_STALE_REQUEST");
    }
    if original["pull_request_url"] != review.native["pull_request_url"] {
        return Err("APPROVAL_NATIVE_BINDING_MISMATCH");
    }
    verify_review(
        app,
        arguments,
        &original,
        review.native["body"].as_str().unwrap(),
    )
}

fn continuation_refusal(arguments: &Value, code: &str) -> Value {
    json!({"policy":"native-approve-exact-head-squash-v1","approved_head_sha":arguments["expected_head_sha"],
    "merge_method":"squash","required_native_checks":"must_pass_for_exact_head",
    "automatic_continuation_authorized":false,"close_issue_authorized":false,
    "error_code":code,"merge_performed":false,"issue_closure_performed":false,
    "operator_action":match code {
        "PR_MERGED" | "PR_NOT_OPEN" => "Use this receipt as historical evidence. No continuation is authorized for this target.",
        "CONTINUATION_DEADLINE_EXCEEDED" | "AUTHORITY_COLLECTION_TIMEOUT" | "AUTHORITY_SOURCE_UNAVAILABLE" | "GITHUB_REQUEST_FAILED" =>
            "Repeat the identical input to recover current continuation evidence for this original operation.",
        _ => "Inspect the current exact-head target and Task authority before taking any continuation action."
    }})
}

#[tracing::instrument(skip_all, fields(repository = app.repository, pr_number = ?arguments["pr_number"], head = ?arguments["expected_head_sha"], action = ?arguments["action"]))]
pub(crate) async fn publish_review(app: &RepositoryTarget<'_>, arguments: &Value) -> Value {
    let mut scoped = app.app.clone();
    scoped.github = app.github.for_review_request(app.repository);
    let target = RepositoryTarget {
        app: &scoped,
        repository: app.repository,
    };
    #[cfg(not(test))]
    let budget = REVIEW_REQUEST_BUDGET;
    #[cfg(test)]
    let budget = app
        .github
        .test_review_budget
        .unwrap_or(REVIEW_REQUEST_BUDGET);
    publish_with_deadline(&target, arguments, tokio::time::Instant::now() + budget).await
}

async fn publish_with_deadline(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    deadline: tokio::time::Instant,
) -> Value {
    let operation = operation_id(&app.policy.validation_names, arguments);
    let mut progress = ReviewProgress {
        phase: "review_discovery",
        no_decisive_send: false,
    };
    let review = match tokio::time::timeout_at(
        deadline,
        establish_review(app, arguments, &operation, &mut progress),
    )
    .await
    {
        Ok(Ok(review)) => review,
        Ok(Err(ReviewFailure::Code("PUBLICATION_UNCERTAIN"))) => {
            return unverified_review(&operation, "PUBLICATION_UNCERTAIN", progress.phase, false);
        }
        Ok(Err(ReviewFailure::Code(code))) => return task_authority::error(code),
        Ok(Err(ReviewFailure::Mutation(failure))) => {
            let mut result = task_authority::error(failure.code);
            result["structuredContent"] = json!({"operation":operation,"diagnostics":failure.diagnostics(),"operator_action":
            if progress.no_decisive_send {
                "No decisive send began. Repeat the identical input after correcting the preparation failure."
            } else {
                "Repeat the identical input to reconcile this original operation. An uncertain decisive POST is never repeated."
            }});
            return result;
        }
        Err(_) => {
            // Report an unsent operation only when the guard's refund is
            // visible. A concurrent caller may already have reserved it.
            let not_sent = progress.no_decisive_send
                && app
                    .store
                    .lock()
                    .ok()
                    .and_then(|store| store.known(&operation).ok().flatten())
                    .is_some_and(|entry| entry.status == "RETRYABLE_FAILURE");
            let code = if not_sent {
                "REVIEW_DEADLINE_BEFORE_SEND"
            } else {
                "PUBLICATION_UNCERTAIN"
            };
            diagnostics::record(
                code,
                progress.phase,
                "Reviewer deadline elapsed; no verified Review receipt",
            );
            return unverified_review(&operation, code, progress.phase, not_sent);
        }
    };
    finish_review(app, arguments, &operation, &review, deadline).await
}

fn unverified_review(operation: &str, code: &str, phase: &str, not_sent: bool) -> Value {
    json!({"content":[{"type":"text","text":code}], "isError":true, "structuredContent":{
        "operation":operation,"diagnostics":{"phase":phase},
        "review_effect":if not_sent {"not_sent"} else {"unverified"},
        "operator_action":"Repeat the identical input to reconcile this original operation."
    }})
}

async fn finish_review(
    app: &RepositoryTarget<'_>,
    arguments: &Value,
    operation: &str,
    review: &ReviewEvidence,
    deadline: tokio::time::Instant,
) -> Value {
    let approve = arguments["action"] == "APPROVE";
    let number = arguments["pr_number"].as_i64().unwrap();
    let payload = json!({"name":app.policy.check_name,"head_sha":arguments["expected_head_sha"],"external_id":operation,
        "status":"completed","conclusion":if approve {"success"} else {"failure"},
        "output":{"title":if approve {"Review approved"} else {"Changes requested"},
        "summary":"GitHub App review completed for this exact pull-request head."}});
    let marker = format!("jresearchsoftware-reviewer-relay:v1 operation={operation}");
    let mut phase = "check_readback";
    let mut check_already_present = false;
    let check = tokio::time::timeout_at(deadline, async {
        if let Some(check) = observed_check(app, operation, &payload)
            .await
            .map_err(CheckFailure::observed)?
        {
            check_already_present = true;
            return Ok(check);
        }
        phase = "before_check_send";
        let pr = app
            .github
            .get_pr(app.repository, number)
            .await
            .map_err(CheckFailure::observed)?;
        live_review_target(app, &pr, arguments, approve).map_err(CheckFailure::observed)?;
        let binding = current_approval_authority(app, arguments, &pr)
            .await
            .map_err(CheckFailure::observed)?;
        verify_approval_authority(app, operation, binding.as_ref(), false)
            .map_err(CheckFailure::observed)?;
        require_body_binding(review.native["body"].as_str().unwrap(), binding.as_ref())
            .map_err(CheckFailure::observed)?;
        current_review(app, arguments, &marker, review)
            .await
            .map_err(CheckFailure::observed)?;
        phase = "review_metadata";
        if let Err(code) = step_sync::synchronize(app, operation, review.id(), arguments).await {
            return Err(CheckFailure {
                code: "REVIEW_PUBLISHED_METADATA_FAILED",
                diagnostics: json!({"phase":phase,"code":code}),
            });
        }
        phase = "check_send_or_readback";
        send_check(app, operation, &payload).await
    })
    .await;
    let check = match check {
        Ok(Ok(check)) => check,
        failure => {
            let failure = match failure {
                Ok(Err(mut failure)) => {
                    if failure.diagnostics["phase"] == "readback" {
                        failure.diagnostics["phase"] = json!(phase);
                    }
                    failure
                }
                Err(_) => CheckFailure {
                    code: "CHECK_DEADLINE_EXCEEDED",
                    diagnostics: json!({"phase":phase}),
                },
                Ok(Ok(_)) => unreachable!(),
            };
            diagnostics::record(
                failure.code,
                phase,
                "Review verified; Check verification incomplete",
            );
            let mut result = failure.result(operation);
            let receipt = review.result(operation, failure.code, None, Value::Null, Value::Null);
            result["structuredContent"]
                .as_object_mut()
                .unwrap()
                .extend(receipt["structuredContent"].as_object().unwrap().clone());
            if let Some(code) = failure
                .diagnostics
                .get("code")
                .filter(|_| failure.code == "REVIEW_PUBLISHED_METADATA_FAILED")
            {
                result["structuredContent"]["error_code"] = code.clone();
            }
            if phase == "before_check_send"
                && !matches!(
                    failure.code,
                    "GITHUB_REQUEST_FAILED"
                        | "GITHUB_AUTH_FAILED"
                        | "AUTHORITY_SOURCE_UNAVAILABLE"
                        | "AUTHORITY_COLLECTION_TIMEOUT"
                )
            {
                result["structuredContent"]["operator_action"] =
                    continuation_refusal(arguments, failure.code)["operator_action"].clone();
            }
            return result;
        }
    };

    let mut superseded = false;
    let mut metadata_failure = None;
    let evaluation = tokio::time::timeout_at(deadline, async {
        let (pr, current) = tokio::join!(
            app.github.get_pr(app.repository, number),
            current_review(app, arguments, &marker, review),
        );
        let pr = pr?;
        live_review_target(app, &pr, arguments, approve)?;
        superseded = current == Err("AUTHORITY_APPROVAL_STALE_REQUEST");
        current?;
        if approve {
            approval_continuation_plan(
                app,
                arguments,
                operation,
                review.id(),
                &pr,
                review.native["body"].as_str().unwrap(),
            )
            .await
        } else {
            // Retained CR recovery still verifies or completes its original
            // Step projection before returning a lifecycle action.
            if check_already_present {
                if let Err(code) =
                    step_sync::synchronize(app, operation, review.id(), arguments).await
                {
                    metadata_failure = Some(code);
                    return Err("REVIEW_PUBLISHED_METADATA_FAILED");
                }
            }
            Ok(Value::Null)
        }
    })
    .await
    .unwrap_or(Err("CONTINUATION_DEADLINE_EXCEEDED"));
    match evaluation {
        Ok(plan) => review.result(
            operation,
            review.outcome,
            Some(&check),
            plan,
            remediation_lifecycle_action(arguments, Some(review.id())),
        ),
        Err(code) => {
            diagnostics::record(
                code,
                "continuation",
                "Review and Check verified; continuation refused",
            );
            // Preserve explicit live-target and v4 authority refusals while
            // retaining their native receipts. A deadline still acknowledges
            // both effects and refuses only the continuation.
            let blocked = !approve
                || superseded
                || matches!(
                    code,
                    "PR_MERGED"
                        | "PR_NOT_OPEN"
                        | "STALE_HEAD"
                        | "PR_TARGET_MISMATCH"
                        | "APPROVAL_NATIVE_BINDING_MISMATCH"
                        | "REVIEW_PUBLISHED_METADATA_FAILED"
                )
                || (review.native["body"]
                    .as_str()
                    .unwrap()
                    .contains("jresearchsoftware-reviewer-acceptance:v1")
                    && matches!(
                        code,
                        "AUTHORITY_APPROVAL_STALE_REQUEST"
                            | "AUTHORITY_APPROVAL_CURRENT_TASK_REQUIRED"
                            | "CHARTER_CHANGED"
                    ));
            let refusal = continuation_refusal(arguments, code);
            let mut result = review.result(
                operation,
                if blocked { code } else { review.outcome },
                Some(&check),
                if approve {
                    refusal.clone()
                } else {
                    Value::Null
                },
                Value::Null,
            );
            result["structuredContent"]["diagnostics"] =
                json!({"phase":"continuation","code":code});
            result["structuredContent"]["operator_action"] = refusal["operator_action"].clone();
            if blocked {
                result["isError"] = json!(true);
            }
            if let Some(code) = metadata_failure {
                result["structuredContent"]["error_code"] = json!(code);
            }
            result
        }
    }
}

#[cfg(test)]
mod cancellation_tests {
    use super::*;
    async fn cancel_at_boundary(sending: bool) -> String {
        let store = Arc::new(Mutex::new(store::Store::open(":memory:").unwrap()));
        assert!(
            store
                .lock()
                .unwrap()
                .reserve_publication("cancelled", "body", "legacy")
                .unwrap()
                .0
        );
        let future = async {
            let mut guard = PreSendReservation {
                store: store.clone(),
                operation: "cancelled".into(),
                armed: true,
            };
            if sending {
                guard.sending();
            }
            std::future::pending::<()>().await;
        };
        assert!(
            tokio::time::timeout(std::time::Duration::from_millis(1), future)
                .await
                .is_err()
        );
        let status = store
            .lock()
            .unwrap()
            .known("cancelled")
            .unwrap()
            .unwrap()
            .status;
        status
    }
    #[tokio::test]
    async fn timeout_before_decisive_send_refunds_reservation() {
        assert_eq!(cancel_at_boundary(false).await, "RETRYABLE_FAILURE");
    }
    #[tokio::test]
    async fn timeout_after_decisive_send_preserves_unknown_effect_guard() {
        assert_eq!(cancel_at_boundary(true).await, "RESERVED");
    }
}

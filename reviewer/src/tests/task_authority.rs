//! Real MCP publication calls against bounded synthetic native GitHub records.
use super::*;

const CHARTER: &str = "Task 24: verify a bounded result.\nAuthority model: github-native-v1\nIssue closure policy: keep-open\nNo production mutation.";

fn admitted() -> MockState {
    let mut state = MockState::default();
    state.policy.github_native_authority_enabled = true;
    *state.issue.lock().unwrap() = Some(json!({"id":240,"number":24,"state":"open","body":CHARTER,
        "repository_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}"),
        "user":{"login":"example-owner","id":1,"type":"User"},
        "labels":[{"name":"step-1"},{"name":"task"}]}));
    state
}

fn request() -> Value {
    json!({"schema_version":"3.0","kind":"task-request","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "step":1,"route":"manual","purpose":"Qualify the admitted result","scope":["Verify the bounded evidence."],
        "model":"gpt-6.1-sol","effort":"xhigh","subagents":true,"validation":["diff-check"],
        "boundaries":["No production mutation."],"decisions":[],"context":[],"supersedes":null,
        "branch":null,"base_sha":null,"starting_head":null,"existing_pr":null,"issue_closure_policy":"keep-open"})
}

fn source_ref(comment: &Value) -> Value {
    json!({"kind":"issue-comment","id":comment["id"],"parent":{"kind":"issue","number":24},
        "sha256":crate::task_authority::hash(comment["body"].as_str().unwrap())})
}

fn writer_outcome(state: &MockState, request: Value) -> (Value, Value) {
    let result = json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"bounded-run-1"}]});
    let record = json!({"schema_version":"3.0","kind":"outcome","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "request":request,"attempt":"run-10","status":"implemented","result":result,"warnings":[],
        "limitations":["Live deployment was outside this Task."],"summary":"The bounded qualification completed."});
    let native = json!({"id":2000,"body":crate::task_authority::render(&record),
        "html_url":format!("https://github.com/{TEST_REPOSITORY}/issues/24#issuecomment-2000"),
        "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),
        "user":{"login":"example-writer[bot]","id":3,"type":"Bot"}});
    state
        .authority_comments
        .lock()
        .unwrap()
        .push(native.clone());
    (source_ref(&native), record)
}

fn approval(request: Value, outcome: Value, result: Value) -> Value {
    json!({"schema_version":"3.0","kind":"task-approval","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "step":1,"request":request,"outcome":outcome,"result":result,"warnings":[],
        "limitations":["Live deployment was outside this Task."],"verdict":"APPROVE","summary":"The exact bounded result satisfies this Task Request."})
}

// Compatibility fixtures represent operations reserved before the current
// protocol was enabled, including retryable failures before a native POST.
fn retain_older_publication(store: &Arc<Mutex<store::Store>>, record: &Value) {
    if record["schema_version"] == "3.0"
        && matches!(
            record["kind"].as_str(),
            Some("decision" | "task-request" | "change-request")
        )
    {
        let operation = authority_operation(record);
        let store = store.lock().unwrap();
        if store.known(&operation).unwrap().is_none() {
            let body = format!(
                "{}\n<!-- jresearchsoftware-task-authority:v1 operation={operation} -->",
                crate::task_authority::render(record)
            );
            store.reserve_publication(&operation, &body, &body).unwrap();
            store.retryable_failure(&operation).unwrap();
        }
    }
}

async fn publish_retained(
    state: &MockState,
    http: &reqwest::Client,
    url: &str,
    record: &Value,
) -> Value {
    retain_older_publication(&state.store, record);
    publish_fresh(http, url, record).await
}

async fn publish_fresh(http: &reqwest::Client, url: &str, record: &Value) -> Value {
    rpc(http, url, 1, "tools/call", json!({"name":"publish_task_authority","arguments":{"repository":TEST_REPOSITORY,"record":record}})).await["result"].clone()
}

#[tokio::test]
async fn current_protocol_refuses_fresh_older_execution_authority_without_publication_or_reservation(
) {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut cr = request();
    cr["kind"] = json!("change-request");
    cr["parent"] = json!({"kind":"pull_request","number":25});
    cr["route"] = json!("auto");
    cr["step"] = json!(2);
    cr["branch"] = json!("codex/task-24");
    cr["base_sha"] = json!("b".repeat(40));
    cr["starting_head"] = json!(HEAD);
    cr["existing_pr"] = json!(25);
    cr["supersedes"] = json!({"kind":"issue-comment","id":1000,"parent":{"kind":"issue","number":24},"sha256":"f".repeat(64)});
    for field in [
        "purpose",
        "change_request_id",
        "reviewed_head_sha",
        "findings",
    ] {
        cr[field] = v4_cr()[field].clone();
    }
    let mut old_decision = decision_v4();
    old_decision["schema_version"] = json!("3.0");
    old_decision["amendments"] =
        json!({"purpose":"Retain the old independently admitted direction"});
    for record in [request(), cr, old_decision.clone()] {
        crate::task_authority::validate_record(&record).unwrap();
        for _ in 0..2 {
            let rejected = publish_fresh(&http, &url, &record).await;
            assert_eq!(
                rejected["content"][0]["text"], "CURRENT_PROTOCOL_REQUIRED",
                "{rejected}"
            );
            assert!(rejected["structuredContent"]["guidance"]
                .as_str()
                .unwrap()
                .contains("schema_version 4.0"));
        }
        assert!(state
            .store
            .lock()
            .unwrap()
            .known(&authority_operation(&record))
            .unwrap()
            .is_none());
    }
    let legacy = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":cr_fixture()}),
    )
    .await;
    assert_eq!(
        legacy["result"]["content"][0]["text"],
        "CURRENT_PROTOCOL_REQUIRED"
    );
    assert!(state
        .store
        .lock()
        .unwrap()
        .known(&operation_id(&[], &cr_fixture()))
        .unwrap()
        .is_none());
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(
            |path| (path.starts_with("POST ") && path.contains("/repos/"))
                || path.starts_with("PUT ")
                || path.starts_with("PATCH ")
        ));
    assert!(state.authority_comments.lock().unwrap().is_empty());
    assert!(state.reviews.lock().unwrap().is_empty());
    let retained = publish_retained(&state, &http, &url, &old_decision).await;
    assert_ne!(retained["isError"], true, "{retained}");
    let duplicate = publish_fresh(&http, &url, &old_decision).await;
    assert_eq!(
        duplicate["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{duplicate}"
    );
}

#[tokio::test]
async fn current_protocol_refuses_new_legacy_chain_on_unmarked_task_and_preserves_native_approval()
{
    let mut state = MockState::default();
    state.policy.github_native_authority_enabled = true;
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let legacy = rpc(
        &http,
        &url,
        1,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":cr_fixture()}),
    )
    .await;
    assert_eq!(
        legacy["result"]["content"][0]["text"],
        "CURRENT_PROTOCOL_REQUIRED"
    );
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(
            |path| (path.starts_with("POST ") && path.contains("/repos/"))
                || path.starts_with("PUT ")
                || path.starts_with("PATCH ")
        ));
    let accepted = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
    )
    .await;
    assert_eq!(
        accepted["result"]["content"][0]["text"], "PUBLISHED",
        "{accepted}"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn enabled_current_protocol_preserves_exact_legacy_reserved_partial_and_completed_operations()
{
    for phase in ["RESERVED", "REVIEW_PUBLISHED", "PUBLISHED"] {
        let mut state = MockState::default();
        let args = cr_fixture();
        let operation = operation_id(&[], &args);
        if phase == "RESERVED" {
            let body = native_review_body(&[], &args, &operation);
            state
                .store
                .lock()
                .unwrap()
                .reserve_publication(&operation, &body, &body)
                .unwrap();
            let app = native_app(&state).await;
            step_sync::prepare(&app.target(&args).unwrap(), &operation, &args)
                .await
                .unwrap();
            state
                .reviews
                .lock()
                .unwrap()
                .push(json!({"commit_id":HEAD,"event":"REQUEST_CHANGES","body":body}));
        } else {
            if phase == "REVIEW_PUBLISHED" {
                *state.metadata_failure.lock().unwrap() = Some("issues/24/labels".into());
            }
            let (http, url) = client_with_state(true, None, state.clone()).await;
            let first = rpc(
                &http,
                &url,
                1,
                "tools/call",
                json!({"name":"submit_pr_review","arguments":args}),
            )
            .await;
            assert_eq!(
                first["result"]["isError"] == true,
                phase == "REVIEW_PUBLISHED",
                "{first}"
            );
        }
        assert_eq!(
            state
                .store
                .lock()
                .unwrap()
                .known(&operation)
                .unwrap()
                .unwrap()
                .status,
            "RESERVED"
        );
        let original_body = state.reviews.lock().unwrap()[0]["body"].clone();
        state.policy.github_native_authority_enabled = true;
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let before = state.requests.lock().unwrap().len();
        let recovered = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":args}),
        )
        .await;
        assert_ne!(recovered["result"]["isError"], true, "{phase}: {recovered}");
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
        assert_eq!(state.reviews.lock().unwrap()[0]["body"], original_body);
        assert!(!state.requests.lock().unwrap()[before..]
            .iter()
            .any(|path| path.starts_with("POST ") && path.ends_with("/reviews")));
        let mut changed = args.clone();
        changed["change_request"]["remediation_thread_title"] =
            json!("Task 24 — Step 2 — New work cannot reuse the old operation");
        let rejected = rpc(
            &http,
            &url,
            3,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":changed}),
        )
        .await;
        assert_eq!(
            rejected["result"]["content"][0]["text"],
            "CURRENT_PROTOCOL_REQUIRED"
        );
    }
}

#[test]
fn current_tool_descriptors_require_v4_new_work_and_preserve_older_recovery() {
    let listed = tools(&[], &BTreeSet::from([TEST_REPOSITORY.into()]));
    for name in ["publish_task_authority", "submit_pr_review"] {
        let descriptor = listed
            .as_array()
            .unwrap()
            .iter()
            .find(|tool| tool["name"] == name)
            .unwrap();
        let description = descriptor["description"].as_str().unwrap();
        for required in [
            "NEW",
            "schema_version 4.0",
            "qualified enabled typed capability",
            "never downgrade",
        ] {
            assert!(description.contains(required), "{name}: {description}");
        }
    }
}

#[test]
fn rust_and_node_render_exact_same_typed_record() {
    let input: Value = serde_json::from_str(include_str!(
        "../../../contracts/test/fixtures/github-task-request-v3-input.json"
    ))
    .unwrap();
    crate::task_authority::validate_record(&input).unwrap();
    assert_eq!(
        crate::task_authority::render_legacy(&input),
        include_str!("../../../contracts/test/fixtures/github-task-request-v3.md")
    );
}

#[tokio::test]
async fn no_pr_task_has_trusted_result_approval_and_idempotent_native_identity() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let first = publish_retained(&state, &http, &url, &request()).await;
    assert_ne!(first["isError"], true, "{first}");
    let reference = first["structuredContent"]["reference"].clone();
    assert_eq!(reference["id"], 1000);
    let duplicate = publish_retained(&state, &http, &url, &request()).await;
    assert_eq!(duplicate["content"][0]["text"], "AUTHORITY_RECOVERED");
    assert_eq!(state.authority_comments.lock().unwrap().len(), 1);
    let (_, mut result) = writer_outcome(&state, reference.clone());
    result["status"] = json!("blocked");
    let outcome = replace_fixture_outcome(&state, &result);
    let accepted = publish_retained(
        &state,
        &http,
        &url,
        &approval(reference, outcome, result["result"].clone()),
    )
    .await;
    assert_ne!(accepted["isError"], true, "{accepted}");
    assert_eq!(
        accepted["structuredContent"]["issue_closure_policy"],
        "keep-open"
    );
    assert_eq!(
        accepted["structuredContent"]["issue_closure_performed"],
        false
    );
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.contains("/pulls/")));
    assert!(state.reviews.lock().unwrap().is_empty());
}

#[tokio::test]
async fn closed_disposable_pr_context_does_not_require_reopening_for_approval() {
    let state = admitted();
    let mut pr = live_pr();
    pr["state"] = json!("closed");
    *state.pr.lock().unwrap() = Some(pr);
    let context = json!({"id":91,"body":"The disposable investigation is complete.",
        "pull_request_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/pulls/25"),
        "user":{"login":"example-owner","id":1,"type":"User"}});
    state
        .authority_sources
        .lock()
        .unwrap()
        .insert("pulls/comments/91".into(), context.clone());
    let mut requested = request();
    requested["context"] = json!([{"kind":"review-comment","id":91,"parent":{"kind":"pull_request","number":25},"sha256":crate::task_authority::hash(context["body"].as_str().unwrap())}]);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let first = publish_retained(&state, &http, &url, &requested).await;
    assert_ne!(first["isError"], true, "{first}");
    assert_eq!(
        first["structuredContent"]["context_provenance"][0]["author"]["id"],
        1
    );
    let reference = first["structuredContent"]["reference"].clone();
    let (_, mut result) = writer_outcome(&state, reference.clone());
    result["parent"] = json!({"kind":"pull_request","number":25});
    let mut native = state.authority_comments.lock().unwrap().pop().unwrap();
    native["body"] = json!(crate::task_authority::render(&result));
    native["issue_url"] = json!(format!(
        "https://api.github.com/repos/{TEST_REPOSITORY}/issues/25"
    ));
    let outcome = json!({"kind":"issue-comment","id":native["id"],"parent":result["parent"],"sha256":crate::task_authority::hash(native["body"].as_str().unwrap())});
    state
        .authority_sources
        .lock()
        .unwrap()
        .insert("issues/comments/2000".into(), native);
    let accepted = publish_retained(
        &state,
        &http,
        &url,
        &approval(reference, outcome, result["result"].clone()),
    )
    .await;
    assert_ne!(accepted["isError"], true, "{accepted}");
    assert_eq!(
        state.pr.lock().unwrap().as_ref().unwrap()["state"],
        "closed"
    );
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.starts_with("PATCH ") && path.contains("/pulls/")));
}

#[tokio::test]
async fn ambiguous_publication_recovers_existing_native_comment_and_never_blind_retries() {
    for mode in ["ambiguous", "missing"] {
        let state = admitted();
        *state.authority_publication_mode.lock().unwrap() = Some(mode.into());
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let first = publish_retained(&state, &http, &url, &request()).await;
        assert_eq!(first["isError"], true);
        let second = publish_retained(&state, &http, &url, &request()).await;
        if mode == "ambiguous" {
            assert_eq!(
                second["content"][0]["text"], "AUTHORITY_RECOVERED",
                "{second}"
            );
            assert_eq!(state.authority_comments.lock().unwrap().len(), 1);
        } else {
            assert_eq!(
                second["content"][0]["text"],
                "AUTHORITY_PUBLICATION_UNCERTAIN"
            );
            assert!(state.authority_comments.lock().unwrap().is_empty());
        }
        assert_eq!(
            state
                .requests
                .lock()
                .unwrap()
                .iter()
                .filter(|path| *path == "POST /repos/example-org/sample-project/issues/24/comments")
                .count(),
            1
        );
    }
}

#[tokio::test]
async fn superseded_request_wrong_result_or_writer_identity_cannot_be_approved() {
    for failure in [
        "superseded",
        "result",
        "writer",
        "unrelated-outcome",
        "limits",
    ] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let first = publish_retained(&state, &http, &url, &request()).await;
        let reference = first["structuredContent"]["reference"].clone();
        let (outcome, result) = writer_outcome(&state, reference.clone());
        let mut review = approval(reference.clone(), outcome, result["result"].clone());
        match failure {
            "superseded" => {
                let mut next = request();
                next["purpose"] = json!("Verify the remaining result");
                next["supersedes"] = reference;
                let next = publish_retained(&state, &http, &url, &next).await;
                assert_ne!(next["isError"], true, "{next}");
            }
            "result" => review["result"]["identities"][0]["id"] = json!("unrelated-run"),
            "writer" => {
                let mut comments = state.authority_comments.lock().unwrap();
                comments[1]["user"]["id"] = json!(999);
            }
            "unrelated-outcome" => {
                let mut altered = result.clone();
                altered["request"]["id"] = json!(99);
                let mut comments = state.authority_comments.lock().unwrap();
                comments[1]["body"] = json!(crate::task_authority::render(&altered));
                review["outcome"] = source_ref(&comments[1]);
            }
            "limits" => review["limitations"] = json!([]),
            _ => unreachable!(),
        }
        let before = state.authority_comments.lock().unwrap().len();
        let rejected = publish_retained(&state, &http, &url, &review).await;
        assert_eq!(rejected["isError"], true, "{failure}: {rejected}");
        assert_eq!(state.authority_comments.lock().unwrap().len(), before);
    }
}

#[tokio::test]
async fn typed_findings_are_durable_evidence_then_next_request_not_an_executable_cr() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let first = publish_retained(&state, &http, &url, &request()).await;
    let reference = first["structuredContent"]["reference"].clone();
    let (outcome, result) = writer_outcome(&state, reference.clone());
    let mut findings = approval(reference.clone(), outcome, result["result"].clone());
    findings["kind"] = json!("task-review");
    findings["verdict"] = json!("REQUEST_CHANGES");
    findings["findings"] = json!([{"id":"F1","severity":"major","problem":"Qualification evidence omits one required bound.","impact":"The acceptance requirement is unresolved.","remediation":"Record the missing bounded evidence.","acceptance_criteria":["The bound is documented."]}]);
    let review = publish_retained(&state, &http, &url, &findings).await;
    assert_ne!(review["isError"], true, "{review}");
    let mut next = request();
    next["purpose"] = json!("Complete remaining qualification evidence");
    next["supersedes"] = reference;
    next["step"] = json!(2);
    next["context"] = json!([review["structuredContent"]["reference"]]);
    let next = publish_retained(&state, &http, &url, &next).await;
    assert_ne!(next["isError"], true, "{next}");
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["labels"],
        json!([{"name":"task"},{"name":"step-2"}])
    );
    assert!(state.reviews.lock().unwrap().is_empty());
}

#[tokio::test]
async fn reference_digest_and_native_parent_are_rechecked_before_mutation() {
    for field in ["body", "issue_url", "id"] {
        let state = admitted();
        let original = json!({"id":50,"body":"Selected owner evidence.","issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),"user":{"login":"example-owner","id":1,"type":"User"}});
        let mut changed = original.clone();
        changed[field] = if field == "id" {
            json!(51)
        } else {
            json!("altered-source")
        };
        state
            .authority_sources
            .lock()
            .unwrap()
            .insert("issues/comments/50".into(), changed);
        let mut selected = request();
        selected["context"] = json!([source_ref(&original)]);
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let result = publish_retained(&state, &http, &url, &selected).await;
        assert_eq!(result["isError"], true, "{field}: {result}");
        assert!(state.authority_comments.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn typed_pr_cr_uses_native_review_check_and_recoverable_step_projection() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut initial = request();
    initial["route"] = json!("auto");
    initial["branch"] = json!("codex/task-24");
    initial["base_sha"] = json!("b".repeat(40));
    initial["starting_head"] = json!(HEAD);
    initial["existing_pr"] = json!(25);
    let first = publish_retained(&state, &http, &url, &initial).await;
    assert_ne!(first["isError"], true, "{first}");
    let mut cr = initial;
    cr["kind"] = json!("change-request");
    cr["parent"] = json!({"kind":"pull_request","number":25});
    cr["step"] = json!(2);
    cr["supersedes"] = first["structuredContent"]["reference"].clone();
    cr["change_request_id"] = json!("CR-24-001");
    cr["reviewed_head_sha"] = json!(HEAD);
    cr["purpose"] = json!("Repair the admitted PR defect");
    cr["findings"] = json!([{"id":"F1","severity":"major","problem":"The candidate violates the input bound.","impact":"The existing contract cannot be approved.","remediation":"Enforce the admitted input bound.","acceptance_criteria":["The bounded case passes."]}]);
    *state.metadata_failure.lock().unwrap() = Some("issues/24/labels".into());
    let partial = publish_retained(&state, &http, &url, &cr).await;
    assert_eq!(
        partial["content"][0]["text"], "AUTHORITY_PUBLISHED_METADATA_FAILED",
        "{partial}"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    let recovered = publish_retained(&state, &http, &url, &cr).await;
    assert_eq!(
        recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{recovered}"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(
        recovered["structuredContent"]["reference"]["kind"],
        "review"
    );
    assert_eq!(recovered["structuredContent"]["check"]["head_sha"], HEAD);
    assert_eq!(
        recovered["structuredContent"]["pr_lifecycle"],
        json!({"operation":"begin-remediation","prNumber":25,"reviewId":1,"head":HEAD})
    );
    state.pr.lock().unwrap().as_mut().unwrap()["draft"] = json!(true);
    let replay = publish_retained(&state, &http, &url, &cr).await;
    assert_ne!(replay["isError"], true, "{replay}");
    assert_eq!(
        replay["structuredContent"]["pr_lifecycle"],
        recovered["structuredContent"]["pr_lifecycle"]
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["labels"],
        json!([{"name":"task"},{"name":"step-2"}])
    );
    assert_eq!(
        state.pr.lock().unwrap().as_ref().unwrap()["labels"],
        json!([{"name":"step-2"}])
    );
    assert!(state.pr.lock().unwrap().as_ref().unwrap()["title"]
        .as_str()
        .unwrap()
        .starts_with("Task 24 · Step 2 · CR-24-001"));
}

#[tokio::test]
async fn typed_charter_rejects_legacy_cr_writer_but_preserves_native_approve() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let rejected = rpc(
        &http,
        &url,
        1,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":cr_fixture()}),
    )
    .await;
    assert_eq!(rejected["result"]["isError"], true, "{rejected}");
    assert!(state.reviews.lock().unwrap().is_empty());
    outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"issue","number":24}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    let approved = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
    )
    .await;
    assert_ne!(approved["result"]["isError"], true, "{approved}");
    let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
    assert_eq!(plan["approved_head_sha"], HEAD);
    assert_eq!(plan["merge_method"], "squash");
    assert_eq!(plan["required_native_checks"], "must_pass_for_exact_head");
    assert!(plan.get("close_issue_authorized").is_none());
    assert!(plan.get("execution_supported").is_none());
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.contains("/merge")));
}

#[tokio::test]
async fn trusted_decisions_are_normalized_and_untrusted_or_superseded_sources_fail() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let decision = json!({"schema_version":"3.0","kind":"decision","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "purpose":"Specify the selected validation purpose","amendments":{"purpose":"Validate the admitted native evidence"},"supersedes":null,"context":[]});
    let published = publish_retained(&state, &http, &url, &decision).await;
    assert_ne!(published["isError"], true, "{published}");
    let mut requested = request();
    requested["decisions"] = json!([published["structuredContent"]["reference"]]);
    let mismatch = publish_retained(&state, &http, &url, &requested).await;
    assert_eq!(
        mismatch["content"][0]["text"],
        "AUTHORITY_DECISION_NOT_NORMALIZED"
    );
    requested["purpose"] = decision["amendments"]["purpose"].clone();
    let accepted = publish_retained(&state, &http, &url, &requested).await;
    assert_ne!(accepted["isError"], true, "{accepted}");
    let mut next_decision = decision.clone();
    next_decision["supersedes"] = published["structuredContent"]["reference"].clone();
    next_decision["purpose"] = json!("Clarify the selected purpose");
    let next = publish_retained(&state, &http, &url, &next_decision).await;
    assert_ne!(next["isError"], true, "{next}");
    let mut next_request = requested.clone();
    next_request["supersedes"] = accepted["structuredContent"]["reference"].clone();
    let rejected = publish_retained(&state, &http, &url, &next_request).await;
    assert_eq!(
        rejected["content"][0]["text"],
        "AUTHORITY_DECISION_SUPERSEDED"
    );
    next_request["decisions"] = json!([next["structuredContent"]["reference"]]);
    state.authority_comments.lock().unwrap().last_mut().unwrap()["user"]["id"] = json!(99);
    let rejected = publish_retained(&state, &http, &url, &next_request).await;
    assert_eq!(rejected["content"][0]["text"], "AUTHORITY_SOURCE_UNTRUSTED");
}

#[tokio::test]
async fn typed_publisher_disabled_unknown_fields_and_writer_outcomes_fail_without_mutation() {
    let state = admitted();
    let (http, url) = client_with_state(false, None, state.clone()).await;
    let rejected = publish_retained(&state, &http, &url, &request()).await;
    assert_eq!(rejected["content"][0]["text"], "RELAY_DISABLED");
    assert!(state.requests.lock().unwrap().is_empty());
    let mut old_policy = admitted();
    old_policy.policy.github_native_authority_enabled = false;
    let (enabled_http, enabled_url) = client_with_state(true, None, old_policy.clone()).await;
    let old = publish_fresh(&enabled_http, &enabled_url, &decision_v4()).await;
    assert_eq!(
        old["content"][0]["text"],
        "CURRENT_PROTOCOL_CAPABILITY_REQUIRED"
    );
    assert!(old["structuredContent"]["guidance"]
        .as_str()
        .unwrap()
        .contains("do not fall back"));
    assert!(old_policy
        .store
        .lock()
        .unwrap()
        .known(&authority_operation(&decision_v4()))
        .unwrap()
        .is_none());
    assert!(old_policy.requests.lock().unwrap().is_empty());
    let mut invalid = request();
    invalid["command"] = json!("arbitrary mutation");
    assert!(crate::task_authority::valid_input(
        &BTreeSet::from([TEST_REPOSITORY.into()]),
        &json!({"repository":TEST_REPOSITORY,"record":invalid})
    )
    .is_err());
    let (outcome, record) = writer_outcome(
        &state,
        json!({"kind":"issue-comment","id":99,"parent":{"kind":"issue","number":24},"sha256":"f".repeat(64)}),
    );
    let _ = outcome;
    assert_eq!(
        crate::task_authority::valid_input(
            &BTreeSet::from([TEST_REPOSITORY.into()]),
            &json!({"repository":TEST_REPOSITORY,"record":record})
        ),
        Err("WRITER_OUTCOME_PUBLICATION_FORBIDDEN")
    );
}

#[tokio::test]
async fn next_direction_requires_selected_current_task_decision_and_bounded_step() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let decision = json!({"schema_version":"3.0","kind":"decision","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "purpose":"Continue the admitted qualification","amendments":{"purpose":"Verify the remaining evidence"},
        "supersedes":null,"context":[]});
    let published = publish_retained(&state, &http, &url, &decision).await;
    assert_ne!(published["isError"], true, "{published}");
    let reference = published["structuredContent"]["reference"].clone();
    let mut requested = request();
    requested["purpose"] = decision["amendments"]["purpose"].clone();
    requested["decisions"] = json!([reference]);
    requested["continuation"] = json!({"hold":false,"task_complete":false,
        "next":{"task":24,"direction":reference,"step":2}});
    for failure in ["unselected", "task", "parent", "step"] {
        let mut invalid = requested.clone();
        match failure {
            "unselected" => invalid["decisions"] = json!([]),
            "task" => invalid["continuation"]["next"]["task"] = json!(26),
            "parent" => {
                invalid["continuation"]["next"]["direction"]["parent"] =
                    json!({"kind":"pull_request","number":25})
            }
            "step" => invalid["continuation"]["next"]["step"] = json!(3),
            _ => unreachable!(),
        }
        let rejected = publish_retained(&state, &http, &url, &invalid).await;
        assert_eq!(
            rejected["content"][0]["text"], "AUTHORITY_NEXT_REFERENCE_INVALID",
            "{failure}: {rejected}"
        );
        assert_eq!(state.authority_comments.lock().unwrap().len(), 1);
    }
    let accepted = publish_retained(&state, &http, &url, &requested).await;
    assert_ne!(accepted["isError"], true, "{accepted}");
    assert_eq!(
        accepted["structuredContent"]["record"]["continuation"]["next"]["step"],
        2
    );
    assert!(state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path == "GET /repos/example-org/sample-project/issues/comments/1000"));
}

#[tokio::test]
async fn native_approve_continuation_binds_current_writer_result_and_respects_explicit_hold() {
    for hold in [false, true] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let mut requested = request();
        requested["route"] = json!("auto");
        requested["branch"] = json!("codex/task-24");
        requested["base_sha"] = json!("b".repeat(40));
        requested["starting_head"] = json!(HEAD);
        requested["existing_pr"] = json!(25);
        requested["continuation"] = json!({"hold":hold,"task_complete":true,"next":null});
        let first = publish_retained(&state, &http, &url, &requested).await;
        assert_ne!(first["isError"], true, "{first}");
        let (_, mut outcome) =
            writer_outcome(&state, first["structuredContent"]["reference"].clone());
        outcome["result"]["kind"] = json!("git");
        outcome["result"]["revision"] = json!(HEAD);
        state.authority_comments.lock().unwrap().last_mut().unwrap()["body"] =
            json!(crate::task_authority::render(&outcome));
        let approved = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
        )
        .await;
        let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
        assert_eq!(plan["automatic_continuation_authorized"], !hold, "{plan}");
        assert_eq!(plan["hold"], hold);
        assert_eq!(plan["task_complete"], true);
        assert_eq!(plan["close_issue_authorized"], false);
        assert_eq!(plan["request_authority"]["outcome"]["id"], 2000);
        assert!(plan.get("execution_supported").is_none());
        assert!(!state
            .requests
            .lock()
            .unwrap()
            .iter()
            .any(|path| path.contains("/merge")));
    }
}

#[tokio::test]
async fn pr_scoped_decision_can_bind_existing_pr_request_without_promoting_fresh_task_scope() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let decision = json!({"schema_version":"3.0","kind":"decision","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"pull_request","number":25},"charter_sha256":crate::task_authority::hash(CHARTER),
        "purpose":"Bound the PR continuation","amendments":{"purpose":"Verify the existing PR result"},"supersedes":null,"context":[]});
    let published = publish_retained(&state, &http, &url, &decision).await;
    assert_ne!(published["isError"], true, "{published}");
    assert_eq!(
        published["structuredContent"]["reference"]["parent"]["kind"],
        "pull_request"
    );
    assert!(state.authority_comments.lock().unwrap().is_empty());
    assert_eq!(state.authority_pr_comments.lock().unwrap().len(), 1);
    let mut requested = request();
    requested["purpose"] = decision["amendments"]["purpose"].clone();
    requested["decisions"] = json!([published["structuredContent"]["reference"]]);
    let fresh = publish_retained(&state, &http, &url, &requested).await;
    assert_eq!(
        fresh["content"][0]["text"],
        "AUTHORITY_DECISION_SCOPE_MISMATCH"
    );
    requested["branch"] = json!("codex/task-24");
    requested["base_sha"] = json!("b".repeat(40));
    requested["starting_head"] = json!(HEAD);
    requested["existing_pr"] = json!(25);
    let bound = publish_retained(&state, &http, &url, &requested).await;
    assert_ne!(bound["isError"], true, "{bound}");
}

#[tokio::test]
async fn writer_created_artifact_cr_blocks_stale_approval_and_can_be_superseded_by_task_request() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut initial = request();
    initial["route"] = json!("auto");
    initial["branch"] = json!("codex/task-24");
    initial["base_sha"] = json!("b".repeat(40));
    initial["starting_head"] = json!(HEAD);
    let first = publish_retained(&state, &http, &url, &initial).await;
    assert_ne!(first["isError"], true, "{first}");
    let reference = first["structuredContent"]["reference"].clone();
    let mut artifact = live_pr();
    artifact["body"] = json!(format!(
        "Related to #24\nExecution request native ID: {}\nExecution request digest: {}",
        reference["id"],
        reference["sha256"].as_str().unwrap()
    ));
    *state.pr.lock().unwrap() = Some(artifact.clone());
    state
        .authority_sources
        .lock()
        .unwrap()
        .insert("pulls".into(), json!([artifact]));
    let (outcome, result) = writer_outcome(&state, reference.clone());
    let stale = approval(reference.clone(), outcome, result["result"].clone());
    let mut cr = initial;
    cr["kind"] = json!("change-request");
    cr["parent"] = json!({"kind":"pull_request","number":25});
    cr["step"] = json!(2);
    cr["supersedes"] = reference;
    cr["existing_pr"] = json!(25);
    cr["change_request_id"] = json!("CR-24-001");
    cr["reviewed_head_sha"] = json!(HEAD);
    cr["findings"] = json!([{"id":"F1","severity":"major","problem":"The artifact has an admitted defect.","impact":"Acceptance remains blocked.","remediation":"Repair the bounded defect.","acceptance_criteria":["The exact case passes."]}]);
    let change = publish_retained(&state, &http, &url, &cr).await;
    assert_ne!(change["isError"], true, "{change}");
    let rejected = publish_retained(&state, &http, &url, &stale).await;
    assert_eq!(
        rejected["content"][0]["text"],
        "AUTHORITY_APPROVAL_STALE_REQUEST"
    );
    let mut next = request();
    next["step"] = json!(2);
    next["supersedes"] = change["structuredContent"]["reference"].clone();
    let continued = publish_retained(&state, &http, &url, &next).await;
    assert_ne!(continued["isError"], true, "{continued}");
}

// These mocks implement native page/offset semantics. The older transport fixture
// intentionally returns one array and cannot exercise byte-driven page reduction.
mod pagination {
    use super::*;
    use std::collections::BTreeMap;

    #[derive(Clone, Debug, PartialEq, Eq)]
    struct PageRead {
        path: String,
        size: usize,
        page: usize,
    }

    #[derive(Clone)]
    struct PageReply {
        status: StatusCode,
        body: String,
        link: Option<String>,
    }

    #[derive(Clone)]
    struct Pages {
        native: MockState,
        sources: Arc<Mutex<BTreeMap<String, Vec<Value>>>>,
        overrides: Arc<Mutex<BTreeMap<(String, usize, usize), PageReply>>>,
        reads: Arc<Mutex<Vec<PageRead>>>,
    }

    impl Pages {
        fn new(native: MockState) -> Self {
            Self {
                native,
                sources: Default::default(),
                overrides: Default::default(),
                reads: Default::default(),
            }
        }

        fn source(&self, path: &str, records: Vec<Value>) {
            self.sources.lock().unwrap().insert(path.into(), records);
        }

        fn reply(&self, path: &str, size: usize, page: usize, reply: PageReply) {
            self.overrides
                .lock()
                .unwrap()
                .insert((path.into(), size, page), reply);
        }
    }

    fn list_path(source: &str, parent: u64) -> String {
        match source {
            "comments" => format!("issues/{parent}/comments"),
            "reviews" => format!("pulls/{parent}/reviews"),
            "artifacts" => "pulls".into(),
            _ => unreachable!(),
        }
    }

    fn records(count: usize, body_bytes: usize) -> Vec<Value> {
        (0..count)
            .map(|index| {
                json!({"id":10000 + index,"body":format!("Evidence {index}: {}", "x".repeat(body_bytes)),
                    "user":{"login":"example-owner","id":1,"type":"User"}})
            })
            .collect()
    }

    async fn paged_github(
        State(state): State<Pages>,
        headers: HeaderMap,
        method: Method,
        uri: Uri,
        body: axum::body::Bytes,
    ) -> axum::response::Response {
        let prefix = format!("/repos/{TEST_REPOSITORY}/");
        let path = uri.path().strip_prefix(&prefix).unwrap_or(uri.path());
        let collection = method == Method::GET
            && (path == "pulls"
                || path.ends_with("/comments") && path.starts_with("issues/")
                || path.ends_with("/reviews") && path.starts_with("pulls/"));
        if !collection {
            return mock_github(State(state.native), headers, method, uri, body).await;
        }
        if headers
            .get("user-agent")
            .and_then(|value| value.to_str().ok())
            != Some(github::USER_AGENT)
            || headers
                .get("authorization")
                .and_then(|value| value.to_str().ok())
                != Some("Bearer mock-installation-token")
        {
            return StatusCode::FORBIDDEN.into_response();
        }
        let query: BTreeMap<_, _> = uri
            .query()
            .unwrap_or("")
            .split('&')
            .filter_map(|field| field.split_once('='))
            .collect();
        let size = query.get("per_page").unwrap().parse::<usize>().unwrap();
        let page = query.get("page").unwrap().parse::<usize>().unwrap();
        assert!(matches!(size, 1 | 5 | 25 | 50 | 100));
        assert!(page > 0);
        state.reads.lock().unwrap().push(PageRead {
            path: path.into(),
            size,
            page,
        });
        state
            .native
            .requests
            .lock()
            .unwrap()
            .push(format!("GET {}", uri.path()));
        if path == "pulls" {
            assert_eq!(query.get("state"), Some(&"all"));
            assert_eq!(query.get("base"), Some(&"main"));
            assert!(query.get("head").unwrap().starts_with("example-org"));
        }
        let override_reply = state
            .overrides
            .lock()
            .unwrap()
            .get(&(path.into(), size, page))
            .cloned();
        let reply = override_reply.unwrap_or_else(|| {
            let sources = state.sources.lock().unwrap();
            let values = sources.get(path).cloned().unwrap_or_else(|| match path {
                "issues/24/comments" => state.native.authority_comments.lock().unwrap().clone(),
                "issues/25/comments" => state.native.authority_pr_comments.lock().unwrap().clone(),
                _ => Vec::new(),
            });
            let start = (page - 1) * size;
            let items: Vec<_> = values.iter().skip(start).take(size).cloned().collect();
            PageReply {
                status: StatusCode::OK,
                body: serde_json::to_string(&items).unwrap(),
                link: (start + items.len() < values.len()).then(|| {
                    // A cursor supplied by GitHub is evidence of another page,
                    // never an endpoint the reader is allowed to follow.
                    "<http://127.0.0.1:1/untrusted-cursor>; rel=\"next\"".into()
                }),
            }
        });
        let mut response = (reply.status, reply.body).into_response();
        response.headers_mut().insert(
            "content-type",
            axum::http::HeaderValue::from_static("application/json"),
        );
        if let Some(link) = reply.link {
            response
                .headers_mut()
                .insert("link", axum::http::HeaderValue::from_str(&link).unwrap());
        }
        response
    }

    async fn paged_api(state: Pages) -> github::Github {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let address = listener.local_addr().unwrap();
        tokio::spawn(async move {
            axum::serve(
                listener,
                Router::new().fallback(any(paged_github)).with_state(state),
            )
            .await
            .unwrap();
        });
        github::Github::mock_api(format!("http://{address}"))
    }

    async fn paged_client(state: Pages) -> (reqwest::Client, String) {
        let github = paged_api(state.clone()).await;
        let app = router(App {
            policy: state.native.policy.clone(),
            repositories: BTreeSet::from([TEST_REPOSITORY.into()]),
            observed_arguments: state.native.observed_arguments.clone(),
            enabled: true,
            store: state.native.store.clone(),
            github,
            trusted_client_ca: Arc::new(Vec::new()),
            maintenance: maintenance::Maintenance::default(),
        });
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let address = listener.local_addr().unwrap();
        tokio::spawn(async move {
            axum::serve(listener, app).await.unwrap();
        });
        (reqwest::Client::new(), format!("http://{address}/mcp"))
    }

    async fn collect(
        github: &github::Github,
        source: &str,
        parent: u64,
    ) -> Result<Vec<Value>, &'static str> {
        match source {
            "comments" => github.authority_comments(TEST_REPOSITORY, parent).await,
            "reviews" => github.authority_reviews(TEST_REPOSITORY, parent).await,
            "artifacts" => {
                github
                    .authority_artifacts(TEST_REPOSITORY, "main", "codex/task-24")
                    .await
            }
            _ => unreachable!(),
        }
    }

    #[tokio::test]
    async fn task84_and_task109_synthetic_histories_exceed_one_response_without_losing_records() {
        for (task, count, bytes) in [(84, 37, 12000), (109, 23, 16000)] {
            let state = Pages::new(admitted());
            let expected = records(count, bytes);
            assert!(serde_json::to_vec(&expected).unwrap().len() > 262144);
            state.source(&list_path("comments", task), expected.clone());
            let github = paged_api(state.clone()).await;
            assert_eq!(collect(&github, "comments", task).await.unwrap(), expected);
            let reads = state.reads.lock().unwrap();
            assert!(reads.iter().any(|read| read.size == 5));
            assert!(reads
                .iter()
                .all(|read| read.path == list_path("comments", task)));
        }
    }

    #[tokio::test]
    async fn every_native_collection_preserves_order_and_exact_record_capacity() {
        for source in ["comments", "reviews", "artifacts"] {
            for count in [0, 1, 99, 100, 101, 499, 500, 501] {
                let state = Pages::new(admitted());
                let mut expected = records(count, 16);
                if source == "artifacts" {
                    // Pull-list order is native API order, not ascending ID order.
                    expected.reverse();
                }
                state.source(&list_path(source, 24), expected.clone());
                let github = paged_api(state.clone()).await;
                let collected = collect(&github, source, 24).await;
                assert_eq!(collected.unwrap(), expected, "{source}/{count}");
                if count == 500 {
                    assert!(
                        state
                            .reads
                            .lock()
                            .unwrap()
                            .iter()
                            .any(|read| { (read.page - 1) * read.size == 500 }),
                        "{source}: completion needs a sentinel read"
                    );
                }
            }
        }
    }

    #[tokio::test]
    async fn reduction_after_a_complete_page_retries_only_the_unread_offset() {
        let state = Pages::new(admitted());
        let mut expected = records(100, 16);
        expected.extend(records(37, 12000).into_iter().map(|mut value| {
            value["id"] = json!(value["id"].as_u64().unwrap() + 100);
            value
        }));
        state.source("issues/24/comments", expected.clone());
        let github = paged_api(state.clone()).await;
        assert_eq!(collect(&github, "comments", 24).await.unwrap(), expected);
        let reads = state.reads.lock().unwrap();
        assert_eq!((reads[0].size, reads[0].page), (100, 1));
        assert_eq!((reads[1].size, reads[1].page), (100, 2));
        assert!(reads.iter().any(|read| read.size < 100));
        assert!(reads
            .iter()
            .skip(1)
            .all(|read| (read.page - 1) * read.size >= 100));
    }

    #[tokio::test]
    async fn reduced_page_size_still_accepts_exactly_500_records_with_completion_proof() {
        let state = Pages::new(admitted());
        let expected = records(500, 11000);
        state.source("issues/24/comments", expected.clone());
        let github = paged_api(state.clone()).await;
        assert_eq!(collect(&github, "comments", 24).await.unwrap(), expected);
        let reads = state.reads.lock().unwrap();
        assert_eq!(
            (reads.last().unwrap().size, reads.last().unwrap().page),
            (5, 101)
        );
        assert!(reads.len() <= 505);
    }

    #[tokio::test]
    async fn oversized_record_and_aggregate_budget_have_distinct_errors() {
        for (count, bytes, error) in [
            (1, 262144, "AUTHORITY_SOURCE_TOO_LARGE"),
            (1000, 16400, "AUTHORITY_COLLECTION_BUDGET_EXCEEDED"),
        ] {
            let state = Pages::new(admitted());
            let source = records(count, bytes);
            if count == 1000 {
                // The source itself fits. The 100/50/25-record pages all
                // exceed SOURCE_BYTES, so each failed attempt must consume at
                // least SOURCE_BYTES + 1 before reduction. Keep a proven lower
                // bound above the collection limit, independent of TCP chunks.
                let source_bytes = serde_json::to_vec(&source).unwrap().len();
                let minimum_failed_reads = 3 * (256 * 1024 + 1);
                for page_size in [100, 50, 25] {
                    assert!(serde_json::to_vec(&source[..page_size]).unwrap().len() > 256 * 1024);
                }
                assert!(source_bytes < 16 * 1024 * 1024);
                assert!(source_bytes + minimum_failed_reads > 16 * 1024 * 1024);
            }
            state.source("issues/24/comments", source);
            let github = paged_api(state.clone()).await;
            match collect(&github, "comments", 24).await {
                Err(actual) => assert_eq!(actual, error),
                Ok(records) => panic!("expected {error}, received {} records", records.len()),
            }
            assert!(state.reads.lock().unwrap().len() <= 1005);
            if count == 1 {
                assert_eq!(state.reads.lock().unwrap().last().unwrap().size, 1);
            }
        }
    }

    #[tokio::test]
    async fn incomplete_invalid_duplicate_and_failed_pages_never_return_a_prefix() {
        for (failure, error) in [
            ("api", "AUTHORITY_SOURCE_UNAVAILABLE"),
            ("json", "AUTHORITY_SOURCE_INVALID"),
            ("shape", "AUTHORITY_SOURCE_INVALID"),
            ("many", "AUTHORITY_SOURCE_INVALID"),
            ("duplicate", "AUTHORITY_SOURCE_INVALID"),
            ("missing-id", "AUTHORITY_SOURCE_INVALID"),
            ("incomplete", "AUTHORITY_SOURCE_TRUNCATED"),
        ] {
            let state = Pages::new(admitted());
            let expected = records(101, 16);
            state.source("issues/24/comments", expected.clone());
            let mut reply = PageReply {
                status: StatusCode::OK,
                body: "[]".into(),
                link: None,
            };
            match failure {
                "api" => reply.status = StatusCode::SERVICE_UNAVAILABLE,
                "json" => reply.body = "[{".into(),
                "shape" => reply.body = "{}".into(),
                "many" => reply.body = serde_json::to_string(&records(101, 0)).unwrap(),
                "duplicate" => {
                    reply.body = serde_json::to_string(&vec![expected[0].clone()]).unwrap()
                }
                "missing-id" => reply.body = "[{\"body\":\"Unverifiable native record\"}]".into(),
                "incomplete" => {
                    reply.link = Some("<http://127.0.0.1:1/do-not-follow>; rel=\"next\"".into())
                }
                _ => unreachable!(),
            }
            state.reply("issues/24/comments", 100, 2, reply);
            let github = paged_api(state.clone()).await;
            assert_eq!(
                collect(&github, "comments", 24).await,
                Err(error),
                "{failure}"
            );
            assert_eq!(state.reads.lock().unwrap().len(), 2, "{failure}");
        }
    }

    fn native_request(id: u64, record: &Value) -> Value {
        json!({"id":id,"body":crate::task_authority::render(record),
            "html_url":format!("https://github.com/{TEST_REPOSITORY}/issues/24#issuecomment-{id}"),
            "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),
            "user":{"login":"example-reviewer[bot]","id":2,"type":"Bot"}})
    }

    #[tokio::test]
    async fn task_approval_verifies_late_request_outcome_and_large_history_before_publication() {
        for (count, bytes) in [(37, 12000), (23, 16000), (105, 16)] {
            let state = Pages::new(admitted());
            let mut comments = records(count, bytes);
            let native = native_request(1000, &request());
            let reference = source_ref(&native);
            comments.push(native);
            *state.native.authority_comments.lock().unwrap() = comments;
            let (outcome, result) = writer_outcome(&state.native, reference.clone());
            let candidate = approval(reference, outcome, result["result"].clone());
            let (http, url) = paged_client(state.clone()).await;
            let accepted = publish_retained(&state.native, &http, &url, &candidate).await;
            assert_ne!(accepted["isError"], true, "{count}: {accepted}");
            assert_eq!(accepted["structuredContent"]["record"], candidate);
            assert_eq!(
                state.native.authority_comments.lock().unwrap().len(),
                count + 3
            );
            let requests = state.native.requests.lock().unwrap();
            for id in [1000, 2000] {
                assert!(
                    requests.iter().any(|path| path
                        == &format!("GET /repos/{TEST_REPOSITORY}/issues/comments/{id}")),
                    "native source {id} must be re-read"
                );
            }
            assert_eq!(
                requests
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/comments"))
                    .count(),
                1
            );
            assert!(state.native.reviews.lock().unwrap().is_empty());
        }
    }

    #[tokio::test]
    async fn paged_approval_rejects_stale_chain_wrong_actor_and_changed_digest_without_writes() {
        for failure in ["stale", "actor", "digest", "incomplete"] {
            let state = Pages::new(admitted());
            let native = native_request(1000, &request());
            let reference = source_ref(&native);
            let mut comments = vec![native];
            comments.extend(records(100, 16));
            *state.native.authority_comments.lock().unwrap() = comments;
            let (outcome, result) = writer_outcome(&state.native, reference.clone());
            let candidate = approval(reference.clone(), outcome, result["result"].clone());
            let error = match failure {
                "stale" => {
                    let mut successor = request();
                    successor["supersedes"] = reference;
                    successor["purpose"] = json!("Verify the remaining admitted evidence");
                    state
                        .native
                        .authority_comments
                        .lock()
                        .unwrap()
                        .push(native_request(3000, &successor));
                    "AUTHORITY_APPROVAL_STALE_REQUEST"
                }
                "actor" => {
                    state
                        .native
                        .authority_comments
                        .lock()
                        .unwrap()
                        .last_mut()
                        .unwrap()["user"]["id"] = json!(99);
                    "AUTHORITY_SOURCE_UNTRUSTED"
                }
                "digest" => {
                    state
                        .native
                        .authority_comments
                        .lock()
                        .unwrap()
                        .last_mut()
                        .unwrap()["body"] = json!("Changed native source");
                    "AUTHORITY_REFERENCE_CHANGED"
                }
                "incomplete" => {
                    state.reply(
                        "issues/24/comments",
                        100,
                        2,
                        PageReply {
                            status: StatusCode::OK,
                            body: "[]".into(),
                            link: Some("<http://127.0.0.1:1/untrusted>; rel=\"next\"".into()),
                        },
                    );
                    "AUTHORITY_SOURCE_TRUNCATED"
                }
                _ => unreachable!(),
            };
            let before = state.native.authority_comments.lock().unwrap().len();
            let (http, url) = paged_client(state.clone()).await;
            let rejected = publish_retained(&state.native, &http, &url, &candidate).await;
            assert_eq!(rejected["isError"], true, "{failure}: {rejected}");
            assert_eq!(
                rejected["content"][0]["text"], error,
                "{failure}: {rejected}"
            );
            assert_eq!(
                state.native.authority_comments.lock().unwrap().len(),
                before
            );
            assert!(!state
                .native
                .requests
                .lock()
                .unwrap()
                .iter()
                .any(|path| path.starts_with("POST ") && path.ends_with("/comments")));
        }
    }
}

fn decision_v4() -> Value {
    json!({"schema_version":"4.0","kind":"decision","repository":TEST_REPOSITORY,"task":24,
        "parent":{"kind":"issue","number":24},"charter_sha256":crate::task_authority::hash(CHARTER),
        "purpose":"Authorize the bounded continuation","amendments":{"issue_closure_policy":"close-authorized"},"supersedes":null,"context":[]})
}

fn authority_v4(
    decisions: Vec<Value>,
    change_request: Value,
    compatibility_request: Value,
) -> Value {
    let mut authority = json!({"charter":{"kind":"issue-body","id":240,"parent":{"kind":"issue","number":24},"sha256":crate::task_authority::hash(CHARTER)},
        "decisions":decisions,"change_request":change_request,"compatibility_request":compatibility_request});
    authority["sha256"] = json!(crate::task_authority::hash(
        &serde_json::to_string_pretty(&authority).unwrap()
    ));
    authority
}

fn outcome_v4(state: &MockState, authority: Value, parent: Value, result: Value) -> (Value, Value) {
    let record = json!({"schema_version":"4.0","kind":"outcome","repository":TEST_REPOSITORY,"task":24,"parent":parent,
        "charter_sha256":crate::task_authority::hash(CHARTER),"authority":authority,"admission":{"attempt":"run-10","step":1,"sha256":"a".repeat(64)},
        "attempt":"run-10","step":1,"status":"implemented","result":result,"warnings":[{"source":"bounded-check","impact":"Installed behavior is unverified.","resolution":"Deferred to authorized qualification.","next_action":"Obtain independent qualification.","evidence_gaps":["No live probe was authorized."]}],
        "limitations":["No live deployment evidence."],"summary":"The bounded result is available for independent review."});
    let native = json!({"id":2000,"body":crate::task_authority::render(&record),"html_url":format!("https://github.com/{TEST_REPOSITORY}/issues/{}#issuecomment-2000",parent["number"]),
        "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/{}",parent["number"]),"user":{"login":"example-writer[bot]","id":3,"type":"Bot"}});
    let reference = json!({"kind":"issue-comment","id":2000,"parent":parent,"sha256":crate::task_authority::hash(native["body"].as_str().unwrap())});
    if parent["kind"] == "issue" {
        state.authority_comments.lock().unwrap().push(native);
    } else {
        state
            .authority_sources
            .lock()
            .unwrap()
            .insert("issues/comments/2000".into(), native);
    }
    (reference, record)
}

fn replace_fixture_outcome(state: &MockState, record: &Value) -> Value {
    let parent = &record["parent"];
    let mut native = if parent["kind"] == "issue" {
        state.authority_comments.lock().unwrap().pop().unwrap()
    } else {
        state
            .authority_sources
            .lock()
            .unwrap()
            .remove("issues/comments/2000")
            .unwrap()
    };
    let body = crate::task_authority::render(record);
    let digest = crate::task_authority::hash(&body);
    native["body"] = json!(body);
    if parent["kind"] == "issue" {
        state.authority_comments.lock().unwrap().push(native);
    } else {
        state
            .authority_pr_comments
            .lock()
            .unwrap()
            .push(native.clone());
        state
            .authority_sources
            .lock()
            .unwrap()
            .insert("issues/comments/2000".into(), native);
    }
    json!({"kind":"issue-comment","id":2000,"parent":parent,"sha256":digest})
}

fn approval_v4(reference: Value, outcome: &Value) -> Value {
    let mut record = outcome.clone();
    let object = record.as_object_mut().unwrap();
    object.remove("attempt");
    object.remove("status");
    object.remove("authority_drift");
    object.remove("authority_resolution");
    object.insert("kind".into(), json!("task-approval"));
    object.insert("parent".into(), json!({"kind":"issue","number":24}));
    object.insert("outcome".into(), reference);
    object.insert("verdict".into(), json!("APPROVE"));
    object.insert(
        "summary".into(),
        json!("The exact bounded no-PR result meets the admitted objective."),
    );
    record
}

#[tokio::test]
async fn fresh_v4_migration_accepts_original_no_compatibility_outcome_despite_historical_v3_request(
) {
    for with_pr in [false, true] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let old = publish_retained(&state, &http, &url, &request()).await;
        assert_ne!(old["isError"], true, "{old}");
        let mut direction = decision_v4();
        direction["amendments"] = json!({"purpose":"Use current admitted purpose","scope":["Use the explicitly migrated bounded scope."]});
        let decision = publish_fresh(&http, &url, &direction).await;
        assert_ne!(decision["isError"], true, "{decision}");
        let authority = authority_v4(
            vec![decision["structuredContent"]["reference"].clone()],
            Value::Null,
            Value::Null,
        );
        let (reference, delivered) = outcome_v4(
            &state,
            authority.clone(),
            if with_pr {
                json!({"kind":"pull_request","number":25})
            } else {
                json!({"kind":"issue","number":24})
            },
            if with_pr {
                json!({"kind":"git","revision":HEAD,"identities":[]})
            } else {
                json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"fresh4-migrated-run"}]})
            },
        );
        if with_pr {
            let native = state.authority_sources.lock().unwrap()["issues/comments/2000"].clone();
            state.authority_pr_comments.lock().unwrap().push(native);
            let preview = rpc(&http, &url, 1, "tools/call", json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
            assert!(
                preview["result"]["structuredContent"]["task_acceptance"]
                    .get("error_code")
                    .is_none(),
                "{preview}"
            );
            assert_eq!(
                preview["result"]["structuredContent"]["task_acceptance"]["authority"],
                authority
            );
            let accepted = rpc(
                &http,
                &url,
                2,
                "tools/call",
                json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
            )
            .await;
            assert_ne!(accepted["result"]["isError"], true, "{accepted}");
        } else {
            let accepted = publish_fresh(&http, &url, &approval_v4(reference, &delivered)).await;
            assert_ne!(accepted["isError"], true, "{accepted}");
            assert_eq!(
                accepted["structuredContent"]["task_acceptance"]["authority"],
                authority
            );
        }
    }
}

#[tokio::test]
async fn retained_v4_outcome_keeps_exact_v3_compatibility_source_and_rejects_its_successor() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let old = publish_retained(&state, &http, &url, &request()).await;
    let old_reference = old["structuredContent"]["reference"].clone();
    let (reference, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, old_reference.clone()),
        json!({"kind":"issue","number":24}),
        json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"retained-compat-run"}]}),
    );
    let accepted = publish_fresh(&http, &url, &approval_v4(reference.clone(), &outcome)).await;
    assert_ne!(accepted["isError"], true, "{accepted}");
    let mut successor = request();
    successor["purpose"] = json!("Complete an older separately admitted direction");
    successor["supersedes"] = old_reference;
    let next = publish_retained(&state, &http, &url, &successor).await;
    assert_ne!(next["isError"], true, "{next}");
    let stale = publish_fresh(&http, &url, &approval_v4(reference, &outcome)).await;
    assert_eq!(
        stale["content"][0]["text"], "AUTHORITY_APPROVAL_STALE_REQUEST",
        "{stale}"
    );
}

#[tokio::test]
async fn fresh_v4_cr_omits_old_compatibility_but_reserved_original_binding_is_preserved() {
    for retained_binding in [false, true] {
        let state = admitted();
        let mut pr = live_pr();
        pr["base"]["sha"] = json!("b".repeat(40));
        *state.pr.lock().unwrap() = Some(pr);
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let old = publish_retained(&state, &http, &url, &request()).await;
        let cr = v4_cr();
        let operation = authority_operation(&cr);
        let original = authority_v4(
            vec![],
            Value::Null,
            old["structuredContent"]["reference"].clone(),
        );
        if retained_binding {
            let body = format!(
                "{}\n<!-- jresearchsoftware-task-authority:v1 operation={operation} -->",
                crate::task_authority::render(&cr)
            );
            let store = state.store.lock().unwrap();
            store.reserve_publication(&operation, &body, &body).unwrap();
            store
                .bind_authority(&operation, &original.to_string())
                .unwrap();
            store.retryable_failure(&operation).unwrap();
        }
        let published = publish_fresh(&http, &url, &cr).await;
        assert_ne!(
            published["isError"], true,
            "{retained_binding}: {published}"
        );
        let binding: Value = serde_json::from_str(
            &state
                .store
                .lock()
                .unwrap()
                .authority_binding(&operation)
                .unwrap()
                .unwrap(),
        )
        .unwrap();
        assert_eq!(
            binding["compatibility_request"],
            if retained_binding {
                original["compatibility_request"].clone()
            } else {
                Value::Null
            }
        );
        let replay = publish_fresh(&http, &url, &cr).await;
        assert_eq!(
            replay["content"][0]["text"], "AUTHORITY_RECOVERED",
            "{replay}"
        );
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
    }
}

#[tokio::test]
async fn v4_decisions_allocate_no_step_or_request_and_effective_closure_is_visible() {
    let state = admitted();
    state.issue.lock().unwrap().as_mut().unwrap()["labels"] = json!([]);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let first = publish_retained(&state, &http, &url, &decision_v4()).await;
    assert_ne!(first["isError"], true, "{first}");
    assert_eq!(
        first["structuredContent"]["issue_closure_policy"],
        "close-authorized"
    );
    let mut second = decision_v4();
    second["purpose"] = json!("Keep open for the remaining qualification");
    second["amendments"]["issue_closure_policy"] = json!("keep-open");
    second["supersedes"] = first["structuredContent"]["reference"].clone();
    let next = publish_retained(&state, &http, &url, &second).await;
    assert_ne!(next["isError"], true, "{next}");
    assert_eq!(
        next["structuredContent"]["issue_closure_policy"],
        "keep-open"
    );
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["labels"],
        json!([])
    );
    assert!(state
        .requests
        .lock()
        .unwrap()
        .iter()
        .all(|path| !path.contains("/labels") && !path.starts_with("PATCH ")));
    assert_eq!(state.authority_comments.lock().unwrap().len(), 2);
    let replay = publish_retained(&state, &http, &url, &second).await;
    assert_eq!(replay["content"][0]["text"], "AUTHORITY_RECOVERED");
}

#[tokio::test]
async fn v4_native_cr_needs_no_request_or_step_projection_and_cannot_change_task_closure() {
    let state = admitted();
    state.issue.lock().unwrap().as_mut().unwrap()["labels"] = json!([]);
    let mut pr = live_pr();
    pr["labels"] = json!([]);
    pr["base"]["sha"] = json!("b".repeat(40));
    *state.pr.lock().unwrap() = Some(pr.clone());
    let cr = json!({"schema_version":"4.0","kind":"change-request","repository":TEST_REPOSITORY,"task":24,"parent":{"kind":"pull_request","number":25},
        "charter_sha256":crate::task_authority::hash(CHARTER),"purpose":"Repair the exact reviewed defect","branch":"codex/task-24","base_sha":"b".repeat(40),"reviewed_head_sha":HEAD,
        "change_request_id":"CR-24-001","findings":[{"id":"F1","severity":"major","problem":"The input bound is missing.","impact":"Unbounded input violates the admitted contract.","remediation":"Enforce the bound.","acceptance_criteria":["The oversized input is rejected."]}],"context":[],
        "overrides":{"effort":"xhigh","validation":["diff-check"],"boundaries":["Preserve Task scope and Writer separation."]}});
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let first = publish_retained(&state, &http, &url, &cr).await;
    assert_ne!(first["isError"], true, "{first}");
    assert_eq!(first["structuredContent"]["reference"]["kind"], "review");
    assert_eq!(
        first["structuredContent"]["issue_closure_policy"],
        "keep-open"
    );
    assert_eq!(
        state.pr.lock().unwrap().as_ref().unwrap()["title"],
        pr["title"]
    );
    assert!(state
        .requests
        .lock()
        .unwrap()
        .iter()
        .all(|path| !path.contains("/labels") && !path.starts_with("PATCH ")));
    let mut forbidden = cr.clone();
    forbidden["overrides"]["issue_closure_policy"] = json!("close-authorized");
    assert_eq!(
        publish_retained(&state, &http, &url, &forbidden).await["isError"],
        true
    );
    state.pr.lock().unwrap().as_mut().unwrap()["draft"] = json!(true);
    assert_eq!(
        publish_retained(&state, &http, &url, &cr).await["content"][0]["text"],
        "AUTHORITY_RECOVERED"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn v4_fresh_cr_binds_observed_base_but_recovers_reserved_body_after_base_movement() {
    let state = admitted();
    let mut pr = live_pr();
    pr["base"]["sha"] = json!("c".repeat(40));
    *state.pr.lock().unwrap() = Some(pr);
    let mut cr = json!({"schema_version":"4.0","kind":"change-request","repository":TEST_REPOSITORY,"task":24,"parent":{"kind":"pull_request","number":25},
        "charter_sha256":crate::task_authority::hash(CHARTER),"purpose":"Repair the exact reviewed defect","branch":"codex/task-24","base_sha":"b".repeat(40),"reviewed_head_sha":HEAD,
        "change_request_id":"CR-24-001","findings":[{"id":"F1","severity":"major","problem":"The input bound is missing.","impact":"Unbounded input violates the admitted contract.","remediation":"Enforce the bound.","acceptance_criteria":["The oversized input is rejected."]}],"context":[]});
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let rejected = publish_retained(&state, &http, &url, &cr).await;
    assert_eq!(
        rejected["content"][0]["text"],
        "AUTHORITY_PR_BINDING_MISMATCH"
    );
    assert!(state.reviews.lock().unwrap().is_empty());
    cr["base_sha"] = json!("c".repeat(40));
    let published = publish_retained(&state, &http, &url, &cr).await;
    assert_ne!(published["isError"], true, "{published}");
    let native = state.reviews.lock().unwrap()[0].clone();
    let operation = crate::task_authority::hash(&format!(
        "task-authority-v1\n{}",
        crate::task_authority::render_legacy(&cr)
    ));
    let store = store::Store::open(":memory:").unwrap();
    store
        .reserve_publication(&operation, native["body"].as_str().unwrap(), "legacy")
        .unwrap();
    state.pr.lock().unwrap().as_mut().unwrap()["base"]["sha"] = json!("d".repeat(40));
    let app = App {
        policy: state.policy.clone(),
        repositories: BTreeSet::from([TEST_REPOSITORY.into()]),
        enabled: true,
        store: Arc::new(Mutex::new(store)),
        github: github::Github::mock_api(mock_api(state.clone()).await),
        trusted_client_ca: Arc::new(Vec::new()),
        maintenance: maintenance::Maintenance::default(),
        observed_arguments: Default::default(),
    };
    let args = json!({"repository":TEST_REPOSITORY,"record":cr});
    let target = app.target(&args).unwrap();
    let recovered = crate::task_authority::publish(&target, &args).await;
    assert_eq!(
        recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{recovered}"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.reviews.lock().unwrap()[0]["body"], native["body"]);
}

#[tokio::test]
async fn v4_no_pr_approval_binds_writer_admission_and_preserves_warnings_without_public_request() {
    for failure in [
        "none",
        "writer",
        "admission",
        "warnings",
        "limits",
        "decisions",
    ] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let first = publish_retained(&state, &http, &url, &decision_v4()).await;
        assert_ne!(first["isError"], true, "{first}");
        let authority = authority_v4(
            vec![first["structuredContent"]["reference"].clone()],
            Value::Null,
            Value::Null,
        );
        let (reference, outcome) = outcome_v4(
            &state,
            authority,
            json!({"kind":"issue","number":24}),
            json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"bounded-run-1"}]}),
        );
        let mut approval = approval_v4(reference, &outcome);
        match failure {
            "writer" => state.authority_comments.lock().unwrap()[1]["user"]["type"] = json!("User"),
            "admission" => approval["admission"]["sha256"] = json!("b".repeat(64)),
            "warnings" => approval["warnings"] = json!([]),
            "limits" => approval["limitations"] = json!([]),
            "decisions" => {
                let mut next = decision_v4();
                next["purpose"] = json!("Add the later scope");
                next["amendments"] = json!({"scope":["The later authorized work"]});
                let result = publish_retained(&state, &http, &url, &next).await;
                assert_ne!(result["isError"], true, "{result}");
            }
            _ => {}
        }
        let count = state.authority_comments.lock().unwrap().len();
        let result = publish_retained(&state, &http, &url, &approval).await;
        if failure == "none" {
            assert_ne!(result["isError"], true, "{result}");
            assert_eq!(
                result["structuredContent"]["issue_closure_policy"],
                "close-authorized"
            );
        } else {
            assert_eq!(result["isError"], true, "{failure}: {result}");
            assert_eq!(state.authority_comments.lock().unwrap().len(), count);
        }
        assert!(state.reviews.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn historical_authority_reservation_recovers_exact_original_body_across_renderer_upgrade() {
    let state = admitted();
    let record = request();
    let operation = crate::task_authority::hash(&format!(
        "task-authority-v1\n{}",
        crate::task_authority::render_legacy(&record)
    ));
    let body = format!(
        "{}\n<!-- jresearchsoftware-task-authority:v1 operation={operation} -->",
        crate::task_authority::render_legacy(&record)
    );
    state.authority_comments.lock().unwrap().push(json!({"id":1000,"body":body,"html_url":format!("https://github.com/{TEST_REPOSITORY}/issues/24#issuecomment-1000"),
        "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),"user":{"login":"example-reviewer[bot]","id":2,"type":"Bot"}}));
    let store = store::Store::open(":memory:").unwrap();
    store.reserve_publication(&operation, &body, &body).unwrap();
    let app = App {
        policy: state.policy.clone(),
        repositories: BTreeSet::from([TEST_REPOSITORY.into()]),
        enabled: true,
        store: Arc::new(Mutex::new(store)),
        github: github::Github::mock_api(mock_api(state.clone()).await),
        trusted_client_ca: Arc::new(Vec::new()),
        maintenance: maintenance::Maintenance::default(),
        observed_arguments: Default::default(),
    };
    let args = json!({"repository":TEST_REPOSITORY,"record":record});
    let target = app.target(&args).unwrap();
    let recovered = crate::task_authority::publish(&target, &args).await;
    assert_eq!(
        recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{recovered}"
    );
    let replay = crate::task_authority::publish(&target, &args).await;
    assert_eq!(
        replay["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{replay}"
    );
    assert_eq!(state.authority_comments.lock().unwrap().len(), 1);
    assert!(state
        .requests
        .lock()
        .unwrap()
        .iter()
        .all(|path| !path.starts_with("POST ") || !path.ends_with("/comments")));
}

#[tokio::test]
async fn manual_outcome_capability_is_optional_mtls_gated_and_cannot_select_reviewer_publication() {
    for enabled in [false, true] {
        let mut state = MockState::default();
        state.policy.manual_outcome_enabled = enabled;
        state.policy.manual_outcome_client_path = "/unavailable-synthetic-writer-capability".into();
        let (http, url) = client_with_state(false, None, state.clone()).await;
        let listed = rpc(&http, &url, 1, "tools/list", json!({})).await;
        assert_eq!(
            listed["result"]["tools"]
                .as_array()
                .unwrap()
                .iter()
                .any(|tool| tool["name"] == "submit_manual_outcome"),
            enabled
        );
        let args = json!({"repository":TEST_REPOSITORY,"task":24,"run_id":10,"result":{"summary":"Manual claimed result"}});
        let response=http.post(&url).json(&json!({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"submit_manual_outcome","arguments":args}})).send().await.unwrap();
        assert_eq!(response.status(), reqwest::StatusCode::FORBIDDEN);
        let mut forbidden = args.clone();
        forbidden["operation"] = json!("merge");
        let result = rpc(
            &http,
            &url,
            3,
            "tools/call",
            json!({"name":"submit_manual_outcome","arguments":forbidden}),
        )
        .await;
        assert_eq!(
            result["result"]["content"][0]["text"],
            "INVALID_MANUAL_OUTCOME"
        );
        {
            let result = rpc(
                &http,
                &url,
                4,
                "tools/call",
                json!({"name":"submit_manual_outcome","arguments":args}),
            )
            .await;
            assert_eq!(
                result["result"]["content"][0]["text"],
                if enabled {
                    "WRITER_CAPABILITY_UNAVAILABLE"
                } else {
                    "MANUAL_OUTCOME_CAPABILITY_DISABLED"
                }
            );
            assert!(result["result"]["structuredContent"]["guidance"]
                .as_str()
                .unwrap()
                .contains("do not replace"));
        }
        assert!(state.requests.lock().unwrap().is_empty());
        assert!(state.reviews.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn v4_closed_disposable_pr_approval_preserves_immutable_binding_without_reopening() {
    let state = admitted();
    let mut pr = live_pr();
    pr["state"] = json!("closed");
    *state.pr.lock().unwrap() = Some(pr);
    let (reference, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"pull_request","number":25}),
        json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"closed-artifact-result"}]}),
    );
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let result = publish_retained(&state, &http, &url, &approval_v4(reference, &outcome)).await;
    assert_ne!(result["isError"], true, "{result}");
    assert_eq!(
        state.pr.lock().unwrap().as_ref().unwrap()["state"],
        "closed"
    );
    assert!(state
        .requests
        .lock()
        .unwrap()
        .iter()
        .all(|path| !path.starts_with("PATCH ")));
}

#[tokio::test]
async fn v4_exact_native_approve_returns_conditional_closure_authority_without_inventing_completion(
) {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let decision = publish_retained(&state, &http, &url, &decision_v4()).await;
    assert_ne!(decision["isError"], true, "{decision}");
    let authority = authority_v4(
        vec![decision["structuredContent"]["reference"].clone()],
        Value::Null,
        Value::Null,
    );
    outcome_v4(
        &state,
        authority,
        json!({"kind":"issue","number":24}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    let approved = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
    )
    .await;
    assert_ne!(approved["result"]["isError"], true, "{approved}");
    let continuation = &approved["result"]["structuredContent"]["post_review_continuation"];
    assert_eq!(
        continuation["issue_closure_policy"], "close-authorized",
        "{approved}"
    );
    assert_eq!(
        continuation["completion_conditions"],
        "trusted-owner-canonical-state-required"
    );
    assert!(continuation.get("task_complete").is_none());
    assert!(continuation.get("close_issue_authorized").is_none());
    assert!(continuation.get("execution_supported").is_none());
    assert_eq!(
        continuation["request_authority"]["admission"]["attempt"],
        "run-10"
    );
}

#[tokio::test]
async fn v4_closing_designation_preserves_exact_head_acceptance_and_replay() {
    let state = admitted();
    *state.pr.lock().unwrap() = Some(live_pr());
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let decision = publish_fresh(&http, &url, &decision_v4()).await;
    assert_ne!(decision["isError"], true, "{decision}");
    outcome_v4(
        &state,
        authority_v4(
            vec![decision["structuredContent"]["reference"].clone()],
            Value::Null,
            Value::Null,
        ),
        json!({"kind":"issue","number":24}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    let first = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
    assert_eq!(
        first["result"]["content"][0]["text"], "PUBLISHED",
        "{first}"
    );
    let binding = first["result"]["structuredContent"]["post_review_continuation"]
        ["request_authority"]
        .clone();
    // The trusted owner may designate the completing PR after acceptance.
    // Link-only changes neither change its head/authority nor repeat the review.
    for body in [
        "Closes #24".to_string(),
        format!("Fixes {TEST_REPOSITORY}#24"),
        format!("Resolves https://github.com/{TEST_REPOSITORY}/issues/24"),
    ] {
        state.pr.lock().unwrap().as_mut().unwrap()["body"] = json!(body);
        let replay = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            replay["result"]["content"][0]["text"], "DUPLICATE_SUPPRESSED",
            "{replay}"
        );
        let plan = &replay["result"]["structuredContent"]["post_review_continuation"];
        assert_eq!(plan["request_authority"], binding);
        assert_eq!(plan["issue_closure_policy"], "close-authorized");
        assert!(plan.get("task_complete").is_none());
        assert_eq!(plan["issue_closure_performed"], false);
        assert_eq!(plan["merge_performed"], false);
    }
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["state"],
        "open"
    );
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.starts_with("PATCH ")
            || path.starts_with("PUT ")
            || path.contains("/merge")));
}

#[tokio::test]
async fn v4_unsafe_closing_links_fail_before_approval_and_reservation() {
    for defect in [
        "keep-open",
        "invalid-policy",
        "close-on-final-result",
        "close-on-condition",
        "hold",
        "remaining-work",
        "foreign",
        "multiple",
    ] {
        let state = source_pr_state(false);
        let mut charter = CHARTER.to_string();
        let invalid_policy = match defect {
            "invalid-policy" => Some("invalid"),
            "close-on-final-result" | "close-on-condition" => Some(defect),
            _ => None,
        };
        if let Some(policy) = invalid_policy {
            charter = charter.replace(
                "Issue closure policy: keep-open",
                &format!("Issue closure policy: {policy}"),
            );
            state.issue.lock().unwrap().as_mut().unwrap()["body"] = json!(charter);
        }
        if defect != "keep-open" && invalid_policy.is_none() {
            let mut decision = decision_v4();
            if defect == "hold" {
                decision["amendments"]["continuation"] = json!({"hold":true,"next":null});
            } else if defect == "remaining-work" {
                let mut direction = decision_v4();
                direction["purpose"] = json!("Complete remaining qualification");
                direction["amendments"] =
                    json!({"purpose":"Verify the still-required qualification result"});
                let reference = source_pr_record(&state, 999, &direction);
                decision["amendments"]["continuation"] =
                    json!({"hold":false,"next":{"task":24,"direction":reference}});
            }
            source_pr_record(&state, 1000, &decision);
        }
        state.pr.lock().unwrap().as_mut().unwrap()["body"] = json!(match defect {
            "foreign" => "Related to #24\nCloses foreign/repository#24",
            "multiple" => "Closes #24\nFixes #26",
            _ => "Closes #24",
        });
        let expected = match defect {
            "foreign" => "AUTHORITY_CLOSING_LINK_MISMATCH",
            "multiple" => "CANONICAL_ISSUE_AMBIGUOUS",
            _ => "AUTHORITY_CLOSING_LINK_FORBIDDEN",
        };
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview = source_pr_preview(&http, &url).await;
        assert_eq!(
            preview["result"]["structuredContent"]["task_acceptance"]["error_code"], expected,
            "{defect}: {preview}"
        );
        let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            rejected["result"]["content"][0]["text"], expected,
            "{defect}: {rejected}"
        );
        assert!(state
            .store
            .lock()
            .unwrap()
            .known(&operation_id(&[], &base_args("APPROVE")))
            .unwrap()
            .is_none());
        assert!(state.reviews.lock().unwrap().is_empty());
        assert!(state.check_runs.lock().unwrap().is_empty());
        assert!(!state
            .requests
            .lock()
            .unwrap()
            .iter()
            .any(|path| path.starts_with("POST /repos/")
                || path.starts_with("PATCH ")
                || path.starts_with("PUT ")));
    }
}

#[tokio::test]
async fn v4_keep_open_continuation_retains_condition_authority_without_policy_conversion() {
    let state = source_pr_state(false);
    let charter = format!("{CHARTER}\nClose after the accepted package is published; source merge alone is insufficient.");
    state.issue.lock().unwrap().as_mut().unwrap()["body"] = json!(charter);
    let original = state.issue.lock().unwrap().clone();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
    assert_ne!(approved["result"]["isError"], true, "{approved}");
    let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
    assert_eq!(plan["issue_closure_policy"], "keep-open");
    assert_eq!(
        plan["completion_conditions"],
        "trusted-owner-canonical-state-required"
    );
    assert!(plan.get("close_issue_authorized").is_none());
    assert_eq!(
        plan["request_authority"]["authority"]["charter"]["sha256"],
        crate::task_authority::hash(&charter)
    );
    assert_eq!(plan["issue_closure_performed"], false);
    assert!(state.authority_comments.lock().unwrap().is_empty());
    assert_eq!(*state.issue.lock().unwrap(), original);
    assert_eq!(
        state.pr.lock().unwrap().as_ref().unwrap()["body"],
        "Related to #24"
    );
}

#[tokio::test]
async fn v4_trusted_task_decision_can_reconcile_invalid_original_closure_intent() {
    let state = source_pr_state(false);
    let charter = CHARTER.replace(
        "Issue closure policy: keep-open",
        "Issue closure policy: invalid",
    );
    state.issue.lock().unwrap().as_mut().unwrap()["body"] = json!(charter);
    let mut decision = decision_v4();
    decision["charter_sha256"] = json!(crate::task_authority::hash(&charter));
    source_pr_record(&state, 1000, &decision);
    state.pr.lock().unwrap().as_mut().unwrap()["body"] = json!("Closes #24");
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
    assert_ne!(approved["result"]["isError"], true, "{approved}");
    let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
    assert_eq!(plan["issue_closure_policy"], "close-authorized");
    assert_eq!(plan["warnings"], json!(["ISSUE_CLOSURE_POLICY_INVALID"]));
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["state"],
        "open"
    );
}

#[tokio::test]
async fn v4_abandoned_closing_pr_has_no_approval_or_task_closure_effect() {
    let state = source_pr_state(false);
    source_pr_record(&state, 1000, &decision_v4());
    {
        let mut pr = state.pr.lock().unwrap();
        let pr = pr.as_mut().unwrap();
        pr["body"] = json!("Closes #24");
        pr["state"] = json!("closed");
        pr["merged"] = json!(false);
    }
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
    assert_eq!(rejected["result"]["isError"], true, "{rejected}");
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["state"],
        "open"
    );
    assert!(state.reviews.lock().unwrap().is_empty());
    assert!(state.check_runs.lock().unwrap().is_empty());
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.starts_with("POST /repos/")
            || path.starts_with("PATCH ")
            || path.starts_with("PUT ")));
}

fn v4_cr() -> Value {
    json!({"schema_version":"4.0","kind":"change-request","repository":TEST_REPOSITORY,"task":24,"parent":{"kind":"pull_request","number":25},
        "charter_sha256":crate::task_authority::hash(CHARTER),"purpose":"Repair the exact reviewed defect","branch":"codex/task-24","base_sha":"b".repeat(40),"reviewed_head_sha":HEAD,
        "change_request_id":"CR-24-001","findings":[{"id":"F1","severity":"major","problem":"The input bound is missing.","impact":"Unbounded input violates the admitted contract.","remediation":"Enforce the bound.","acceptance_criteria":["The oversized input is rejected."]}],"context":[]})
}

async fn native_app(state: &MockState) -> App {
    App {
        policy: state.policy.clone(),
        repositories: BTreeSet::from([TEST_REPOSITORY.into()]),
        enabled: true,
        store: state.store.clone(),
        github: github::Github::mock_api(mock_api(state.clone()).await),
        trusted_client_ca: Arc::new(Vec::new()),
        maintenance: maintenance::Maintenance::default(),
        observed_arguments: Default::default(),
    }
}

async fn native_publish(app: &App, record: &Value) -> Value {
    retain_older_publication(&app.store, record);
    crate::task_authority::validate_record(record).unwrap();
    let args = json!({"repository":TEST_REPOSITORY,"record":record});
    crate::task_authority::publish(&app.target(&args).unwrap(), &args).await
}

async fn publication_cr(app: &App, version: &str) -> Value {
    if version == "4.0" {
        return v4_cr();
    }
    let mut initial = request();
    initial["route"] = json!("auto");
    initial["branch"] = json!("codex/task-24");
    initial["base_sha"] = json!("b".repeat(40));
    initial["starting_head"] = json!(HEAD);
    initial["existing_pr"] = json!(25);
    let published = native_publish(app, &initial).await;
    assert_ne!(published["isError"], true, "{published}");
    let mut cr = initial;
    cr["kind"] = json!("change-request");
    cr["parent"] = json!({"kind":"pull_request","number":25});
    cr["step"] = json!(2);
    cr["supersedes"] = published["structuredContent"]["reference"].clone();
    for field in [
        "purpose",
        "change_request_id",
        "reviewed_head_sha",
        "findings",
    ] {
        cr[field] = v4_cr()[field].clone();
    }
    cr
}

fn authority_operation(record: &Value) -> String {
    crate::task_authority::hash(&format!(
        "task-authority-v1\n{}",
        crate::task_authority::render_legacy(record)
    ))
}

#[tokio::test]
async fn original_outcome_accepts_current_amended_task_without_rewriting_execution_binding() {
    for scenario in ["new", "superseded", "equivalent"] {
        let state = admitted();
        let app = native_app(&state).await;
        let mut first = decision_v4();
        first["amendments"] = json!({"scope":["Original bounded scope"]});
        let prior = if scenario == "new" {
            Value::Null
        } else {
            native_publish(&app, &first).await["structuredContent"]["reference"].clone()
        };
        let original = authority_v4(
            if prior.is_null() {
                vec![]
            } else {
                vec![prior.clone()]
            },
            Value::Null,
            Value::Null,
        );
        let (reference, outcome) = outcome_v4(
            &state,
            original.clone(),
            json!({"kind":"issue","number":24}),
            json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"immutable-run"}]}),
        );
        let before = state
            .authority_comments
            .lock()
            .unwrap()
            .iter()
            .find(|native| native["id"] == 2000)
            .unwrap()["body"]
            .clone();
        let mut next = first;
        next["purpose"] = json!("Review the result against the current Task");
        next["supersedes"] = prior;
        if scenario != "equivalent" {
            next["amendments"] = json!({"scope":["Current bounded scope"]});
        }
        let current = native_publish(&app, &next).await;
        assert_ne!(current["isError"], true, "{current}");
        let mut accepted = approval_v4(reference, &outcome);
        let stale = native_publish(&app, &accepted).await;
        assert_eq!(
            stale["content"][0]["text"], "AUTHORITY_APPROVAL_STALE_REQUEST",
            "{scenario}: {stale}"
        );
        accepted["authority"] = authority_v4(
            vec![current["structuredContent"]["reference"].clone()],
            Value::Null,
            Value::Null,
        );
        let published = native_publish(&app, &accepted).await;
        assert_ne!(published["isError"], true, "{scenario}: {published}");
        assert_eq!(
            published["structuredContent"]["record"]["admission"],
            outcome["admission"]
        );
        assert_eq!(outcome["authority"], original);
        assert_eq!(
            state
                .authority_comments
                .lock()
                .unwrap()
                .iter()
                .find(|native| native["id"] == 2000)
                .unwrap()["body"],
            before
        );
        let mut later = decision_v4();
        later["amendments"] = json!({"validation":["diff-check"]});
        native_publish(&app, &later).await;
        let replay = native_publish(&app, &accepted).await;
        assert_eq!(
            replay["content"][0]["text"], "AUTHORITY_APPROVAL_STALE_REQUEST",
            "{replay}"
        );
    }
}

#[tokio::test]
async fn native_approve_requires_reviewed_current_task_on_material_drift_and_pins_that_acceptance()
{
    let state = admitted();
    let (reference, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"issue","number":24}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    let original_body = state.authority_comments.lock().unwrap()[0]["body"].clone();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut decision = decision_v4();
    decision["amendments"] = json!({"scope":["Current additional requirement"]});
    let current = publish_retained(&state, &http, &url, &decision).await;
    let preview = rpc(&http,&url,2,"tools/call",json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
    let accepted = &preview["result"]["structuredContent"]["task_acceptance"];
    assert_eq!(
        accepted["original_authority"], outcome["authority"],
        "{preview}"
    );
    assert_eq!(
        accepted["authority_drift"]["changed_fields"],
        json!(["scope"])
    );
    assert_eq!(accepted["outcome"], reference);
    assert_eq!(
        accepted["authority"]["decisions"],
        json!([current["structuredContent"]["reference"]])
    );
    let mut args = base_args("APPROVE");
    let missing = rpc(
        &http,
        &url,
        3,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":args}),
    )
    .await;
    assert_eq!(
        missing["result"]["content"][0]["text"], "AUTHORITY_APPROVAL_CURRENT_TASK_REQUIRED",
        "{missing}"
    );
    args["expected_task_authority_sha256"] = json!("f".repeat(64));
    let stale = rpc(
        &http,
        &url,
        4,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":args}),
    )
    .await;
    assert_eq!(
        stale["result"]["content"][0]["text"],
        "AUTHORITY_APPROVAL_STALE_REQUEST"
    );
    assert!(state.reviews.lock().unwrap().is_empty());
    assert!(state.check_runs.lock().unwrap().is_empty());
    args["expected_task_authority_sha256"] = accepted["authority"]["sha256"].clone();
    let approved = rpc(
        &http,
        &url,
        5,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":args}),
    )
    .await;
    assert_ne!(approved["result"]["isError"], true, "{approved}");
    assert_eq!(
        approved["result"]["structuredContent"]["post_review_continuation"]["request_authority"]
            ["authority"],
        accepted["authority"]
    );
    assert!(state.reviews.lock().unwrap()[0]["body"]
        .as_str()
        .unwrap()
        .contains(&format!(
            "jresearchsoftware-reviewer-acceptance:v1 authority_sha256={}",
            accepted["authority"]["sha256"].as_str().unwrap()
        )));
    assert_eq!(
        state.authority_comments.lock().unwrap()[0]["body"],
        original_body
    );
    decision["purpose"] = json!("Change the next current requirement");
    decision["amendments"] = json!({"boundaries":["New acceptance boundary"]});
    publish_retained(&state, &http, &url, &decision).await;
    let before = state.requests.lock().unwrap().len();
    let replay = rpc(
        &http,
        &url,
        6,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":args}),
    )
    .await;
    assert_eq!(
        replay["result"]["content"][0]["text"], "AUTHORITY_APPROVAL_STALE_REQUEST",
        "{replay}"
    );
    assert!(!state.requests.lock().unwrap()[before..]
        .iter()
        .any(
            |path| (path.starts_with("POST ") && path.contains("/repos/"))
                || path.starts_with("PUT ")
                || path.starts_with("PATCH ")
        ));
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn typed_cr_recovers_each_partial_publication_phase_without_duplicate_native_posts() {
    for version in ["3.0", "4.0"] {
        for phase in [
            "review-response",
            "issue-label",
            "pr-label",
            "title",
            "check-response",
            "check-reread",
            "completion",
        ] {
            if version == "4.0" && matches!(phase, "issue-label" | "pr-label" | "title") {
                continue;
            }
            let state = admitted();
            let mut pr = live_pr();
            pr["base"]["sha"] = json!("b".repeat(40));
            *state.pr.lock().unwrap() = Some(pr);
            let app = native_app(&state).await;
            let cr = publication_cr(&app, version).await;
            match phase {
                "review-response" => {
                    *state.authority_review_mode.lock().unwrap() = Some("lost".into())
                }
                "issue-label" => {
                    *state.metadata_failure.lock().unwrap() = Some("issues/24/labels".into())
                }
                "pr-label" => {
                    *state.metadata_failure.lock().unwrap() = Some("issues/25/labels".into())
                }
                "title" => *state.metadata_failure.lock().unwrap() = Some("pulls/25".into()),
                "check-response" => {
                    *state.authority_check_mode.lock().unwrap() = Some("lost".into())
                }
                "check-reread" => {
                    *state.authority_check_mode.lock().unwrap() = Some("reread".into())
                }
                _ => {}
            }
            let partial = native_publish(&app, &cr).await;
            if matches!(phase, "completion" | "check-response") {
                assert_ne!(partial["isError"], true, "{version}/{phase}: {partial}");
            } else {
                assert_eq!(partial["isError"], true, "{version}/{phase}: {partial}");
            }
            // Restart service ownership while retaining its protected journal.
            let restarted = App {
                store: app.store.clone(),
                github: github::Github::mock_api(mock_api(state.clone()).await),
                ..app
            };
            state.pr.lock().unwrap().as_mut().unwrap()["draft"] = json!(true);
            let recovered = native_publish(&restarted, &cr).await;
            assert_eq!(
                recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
                "{version}/{phase}: {recovered}"
            );
            assert_eq!(state.reviews.lock().unwrap().len(), 1);
            assert_eq!(state.check_runs.lock().unwrap().len(), 1);
            assert_eq!(
                state
                    .requests
                    .lock()
                    .unwrap()
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/reviews"))
                    .count(),
                1
            );
            assert_eq!(
                state
                    .requests
                    .lock()
                    .unwrap()
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
                    .count(),
                1
            );
            let row = restarted
                .store
                .lock()
                .unwrap()
                .known(&authority_operation(&cr))
                .unwrap()
                .unwrap();
            // Local state protects the original intent; GitHub owns receipts.
            assert_eq!(row.status, "RESERVED");
            assert_eq!(recovered["structuredContent"]["reference"]["id"], 1);
            assert!(recovered["structuredContent"]["check"]["id"].is_i64());
            assert_eq!(
                crate::step_sync::current_step(state.issue.lock().unwrap().as_ref().unwrap())
                    .unwrap(),
                if version == "3.0" { 2 } else { 1 }
            );
        }
    }
}

#[tokio::test]
async fn uncertain_absent_review_never_reposts_but_absent_check_has_one_recovery_send() {
    for stage in ["review", "check"] {
        let state = admitted();
        let mut pr = live_pr();
        pr["base"]["sha"] = json!("b".repeat(40));
        *state.pr.lock().unwrap() = Some(pr);
        let app = native_app(&state).await;
        let cr = v4_cr();
        if stage == "review" {
            *state.authority_review_mode.lock().unwrap() = Some("missing".into());
        } else {
            *state.authority_check_mode.lock().unwrap() = Some("missing".into());
        }
        assert_eq!(native_publish(&app, &cr).await["isError"], true);
        let before = state.requests.lock().unwrap().len();
        // A new service instance retains the original operation's send budget.
        let restarted = App {
            store: app.store.clone(),
            github: github::Github::mock_api(mock_api(state.clone()).await),
            ..app
        };
        if stage == "check" {
            *state.authority_check_mode.lock().unwrap() = Some("missing".into());
        }
        let retry = native_publish(&restarted, &cr).await;
        assert_eq!(
            retry["content"][0]["text"],
            if stage == "review" {
                "AUTHORITY_PUBLICATION_UNCERTAIN"
            } else {
                "CHECK_RETRY_EXHAUSTED"
            },
            "{retry}"
        );
        let requests = state.requests.lock().unwrap()[before..].to_vec();
        assert!(!requests
            .iter()
            .any(|path| path.starts_with("POST ") && path.ends_with("/reviews")));
        assert_eq!(
            requests
                .iter()
                .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
                .count(),
            usize::from(stage == "check")
        );
        let before = state.requests.lock().unwrap().len();
        let exhausted = native_publish(&restarted, &cr).await;
        assert_eq!(exhausted["content"][0]["text"], retry["content"][0]["text"]);
        assert!(!state.requests.lock().unwrap()[before..]
            .iter()
            .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
    }
}

#[tokio::test]
async fn typed_cr_recovers_verified_github_effects_after_complete_local_state_loss() {
    for version in ["3.0", "4.0"] {
        for missing_check in [false, true] {
            let state = admitted();
            let mut pr = live_pr();
            pr["base"]["sha"] = json!("b".repeat(40));
            *state.pr.lock().unwrap() = Some(pr);
            let app = native_app(&state).await;
            let cr = publication_cr(&app, version).await;
            let completed = native_publish(&app, &cr).await;
            assert_ne!(completed["isError"], true, "{completed}");
            let original_review = state.reviews.lock().unwrap()[0].clone();
            if missing_check {
                state.check_runs.lock().unwrap().clear();
            }
            let recovered_app = App {
                store: Arc::new(Mutex::new(store::Store::open(":memory:").unwrap())),
                github: github::Github::mock_api(mock_api(state.clone()).await),
                ..app
            };
            let arguments = json!({"repository":TEST_REPOSITORY,"record":cr});
            let before = state.requests.lock().unwrap().len();
            // Do not use the compatibility fixture helper: this store has no
            // original local row, body, binding, ID or completion receipt.
            let recovered = crate::task_authority::publish(
                &recovered_app.target(&arguments).unwrap(),
                &arguments,
            )
            .await;
            assert_eq!(
                recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
                "{version}/{missing_check}: {recovered}"
            );
            assert_eq!(
                recovered["structuredContent"]["reference"],
                completed["structuredContent"]["reference"]
            );
            assert_eq!(state.reviews.lock().unwrap().as_slice(), &[original_review]);
            let requests = state.requests.lock().unwrap()[before..].to_vec();
            assert_eq!(
                requests
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
                    .count(),
                usize::from(missing_check)
            );
            assert!(!requests
                .iter()
                .any(|path| path.starts_with("POST ") && path.ends_with("/reviews")));
            if missing_check {
                // Lost original send history gives one prospective recovery
                // grant; it cannot be recreated as a fresh original send.
                state.check_runs.lock().unwrap().clear();
                let before = state.requests.lock().unwrap().len();
                let exhausted = crate::task_authority::publish(
                    &recovered_app.target(&arguments).unwrap(),
                    &arguments,
                )
                .await;
                assert_eq!(
                    exhausted["content"][0]["text"], "CHECK_RETRY_EXHAUSTED",
                    "{version}: {exhausted}"
                );
                assert!(!state.requests.lock().unwrap()[before..]
                    .iter()
                    .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
            }
        }
    }
}

#[tokio::test]
async fn ordinary_review_uses_native_receipts_despite_missing_stale_or_historical_sqlite_receipts()
{
    static SEQUENCE: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    for status in [
        "missing",
        "RESERVED",
        "RETRYABLE_FAILURE",
        "REVIEW_PUBLISHED",
        "PUBLISHED",
    ] {
        for missing_check in [false, true] {
            let state = MockState::default();
            let app = native_app(&state).await;
            let args = base_args("APPROVE");
            let target = app.target(&args).unwrap();
            let completed = crate::publication::publish_review(&target, &args).await;
            assert_eq!(completed["content"][0]["text"], "PUBLISHED", "{completed}");
            let operation = operation_id(&[], &args);
            let body = state.reviews.lock().unwrap()[0]["body"].clone();
            let path = std::env::temp_dir().join(format!(
                "relay-lost-receipts-{}-{}.sqlite3",
                std::process::id(),
                SEQUENCE.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
            ));
            let db = rusqlite::Connection::open(&path).unwrap();
            db.execute_batch("CREATE TABLE operations(operation_id TEXT PRIMARY KEY,status TEXT NOT NULL,review_id INTEGER,review_url TEXT,actor_login TEXT,check_id INTEGER,check_url TEXT,finding_digest TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL,publication_body TEXT);").unwrap();
            if status != "missing" {
                // Deliberately incorrect legacy IDs/URLs must not overrule
                // verified exact-body GitHub records for this operation.
                db.execute("INSERT INTO operations(operation_id,status,review_id,review_url,actor_login,check_id,check_url,created_at,publication_body) VALUES(?1,?2,999,'stale-review','stale-actor',888,'stale-check',0,?3)", rusqlite::params![operation, status, body.as_str().unwrap()]).unwrap();
            }
            drop(db);
            if missing_check {
                state.check_runs.lock().unwrap().clear();
            }
            let recovered_app = App {
                store: Arc::new(Mutex::new(
                    store::Store::open(path.to_str().unwrap()).unwrap(),
                )),
                github: github::Github::mock_api(mock_api(state.clone()).await),
                ..app
            };
            let before = state.requests.lock().unwrap().len();
            let recovered =
                crate::publication::publish_review(&recovered_app.target(&args).unwrap(), &args)
                    .await;
            assert_eq!(
                recovered["content"][0]["text"], "DUPLICATE_SUPPRESSED",
                "{status}/{missing_check}: {recovered}"
            );
            assert_eq!(recovered["structuredContent"]["review_id"], 1);
            assert_eq!(recovered["structuredContent"]["check_run_id"], 2);
            assert_eq!(state.reviews.lock().unwrap().len(), 1);
            assert_eq!(state.reviews.lock().unwrap()[0]["body"], body);
            let requests = state.requests.lock().unwrap()[before..].to_vec();
            assert!(!requests
                .iter()
                .any(|path| path.starts_with("POST ") && path.ends_with("/reviews")));
            assert_eq!(
                requests
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
                    .count(),
                usize::from(missing_check)
            );
            drop(recovered_app);
            std::fs::remove_file(path).unwrap();
        }
    }
}

#[tokio::test]
async fn missing_native_review_remains_uncertain_despite_prior_completion_and_existing_check() {
    let state = MockState::default();
    let app = native_app(&state).await;
    let args = base_args("APPROVE");
    let completed = crate::publication::publish_review(&app.target(&args).unwrap(), &args).await;
    assert_eq!(completed["content"][0]["text"], "PUBLISHED", "{completed}");
    state.reviews.lock().unwrap().clear();
    let before = state.requests.lock().unwrap().len();
    let missing = crate::publication::publish_review(&app.target(&args).unwrap(), &args).await;
    assert_eq!(
        missing["content"][0]["text"], "PUBLICATION_UNCERTAIN",
        "{missing}"
    );
    assert!(!state.requests.lock().unwrap()[before..]
        .iter()
        .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
    assert!(state.reviews.lock().unwrap().is_empty());
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn missing_v4_local_binding_cannot_reinterpret_original_cr_after_decision_drift() {
    let state = admitted();
    let mut pr = live_pr();
    pr["base"]["sha"] = json!("b".repeat(40));
    *state.pr.lock().unwrap() = Some(pr);
    let app = native_app(&state).await;
    let cr = v4_cr();
    let completed = native_publish(&app, &cr).await;
    assert_ne!(completed["isError"], true, "{completed}");
    let mut direction = decision_v4();
    direction["amendments"] = json!({"scope":["A materially changed current requirement"]});
    let changed = native_publish(&app, &direction).await;
    assert_ne!(changed["isError"], true, "{changed}");
    state.check_runs.lock().unwrap().clear();
    let recovered_app = App {
        store: Arc::new(Mutex::new(store::Store::open(":memory:").unwrap())),
        github: github::Github::mock_api(mock_api(state.clone()).await),
        ..app
    };
    let arguments = json!({"repository":TEST_REPOSITORY,"record":cr});
    let before = state.requests.lock().unwrap().len();
    let rejected =
        crate::task_authority::publish(&recovered_app.target(&arguments).unwrap(), &arguments)
            .await;
    assert_eq!(rejected["isError"], true, "{rejected}");
    assert!(!state.requests.lock().unwrap()[before..]
        .iter()
        .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn lost_v3_projection_anchor_never_adopts_partial_step_or_title_state() {
    for phase in ["issues/24/labels", "issues/25/labels", "pulls/25"] {
        let state = admitted();
        let mut pr = live_pr();
        pr["base"]["sha"] = json!("b".repeat(40));
        *state.pr.lock().unwrap() = Some(pr);
        let app = native_app(&state).await;
        let cr = publication_cr(&app, "3.0").await;
        *state.metadata_failure.lock().unwrap() = Some(phase.into());
        let partial = native_publish(&app, &cr).await;
        assert_eq!(
            partial["content"][0]["text"], "AUTHORITY_PUBLISHED_METADATA_FAILED",
            "{phase}: {partial}"
        );
        let recovered_app = App {
            store: Arc::new(Mutex::new(store::Store::open(":memory:").unwrap())),
            github: github::Github::mock_api(mock_api(state.clone()).await),
            ..app
        };
        let arguments = json!({"repository":TEST_REPOSITORY,"record":cr});
        let before = state.requests.lock().unwrap().len();
        let rejected =
            crate::task_authority::publish(&recovered_app.target(&arguments).unwrap(), &arguments)
                .await;
        assert_eq!(rejected["isError"], true, "{phase}: {rejected}");
        assert_eq!(
            rejected["structuredContent"]["error_code"], "AUTHORITY_PROJECTION_BINDING_MISSING",
            "{phase}: {rejected}"
        );
        assert!(!state.requests.lock().unwrap()[before..]
            .iter()
            .any(
                |path| (path.starts_with("POST ") && path.contains("/repos/"))
                    || path.starts_with("PUT ")
                    || path.starts_with("PATCH ")
            ));
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
        assert!(state.check_runs.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn historical_v4_unmarked_cr_without_original_binding_observes_existing_check_but_cannot_send(
) {
    for retained_row in [false, true] {
        for observed_check in [false, true] {
            let state = admitted();
            let mut pr = live_pr();
            pr["base"]["sha"] = json!("b".repeat(40));
            *state.pr.lock().unwrap() = Some(pr);
            let original_app = native_app(&state).await;
            let cr = v4_cr();
            let completed = native_publish(&original_app, &cr).await;
            assert_ne!(completed["isError"], true, "{completed}");
            let operation = authority_operation(&cr);
            let body = format!(
                "{}\n<!-- jresearchsoftware-task-authority:v1 operation={operation} -->",
                crate::task_authority::render_legacy(&cr)
            );
            state.reviews.lock().unwrap()[0]["body"] = json!(body);
            if !observed_check {
                state.check_runs.lock().unwrap().clear();
            }
            let app = App {
                store: Arc::new(Mutex::new(store::Store::open(":memory:").unwrap())),
                github: github::Github::mock_api(mock_api(state.clone()).await),
                ..original_app
            };
            if retained_row {
                app.store
                    .lock()
                    .unwrap()
                    .reserve_publication(&operation, &body, &body)
                    .unwrap();
            }
            let arguments = json!({"repository":TEST_REPOSITORY,"record":cr});
            let before = state.requests.lock().unwrap().len();
            let recovered =
                crate::task_authority::publish(&app.target(&arguments).unwrap(), &arguments).await;
            assert_eq!(
                recovered["content"][0]["text"],
                if observed_check {
                    "AUTHORITY_RECOVERED"
                } else {
                    "AUTHORITY_ORIGINAL_BINDING_REQUIRED"
                },
                "{retained_row}/{observed_check}: {recovered}"
            );
            assert!(!state.requests.lock().unwrap()[before..]
                .iter()
                .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
            assert_eq!(state.reviews.lock().unwrap().len(), 1);
            assert_eq!(
                state.check_runs.lock().unwrap().len(),
                usize::from(observed_check)
            );
        }
    }
}

#[tokio::test]
async fn typed_cr_accepts_one_identical_late_check_duplicate_and_bounds_further_ambiguity() {
    let state = admitted();
    let mut pr = live_pr();
    pr["base"]["sha"] = json!("b".repeat(40));
    *state.pr.lock().unwrap() = Some(pr);
    let app = native_app(&state).await;
    let cr = v4_cr();
    *state.authority_check_mode.lock().unwrap() = Some("missing".into());
    let first = native_publish(&app, &cr).await;
    assert_eq!(
        first["content"][0]["text"], "CHECK_PUBLICATION_UNCERTAIN",
        "{first}"
    );
    let recovered = native_publish(&app, &cr).await;
    assert_eq!(
        recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{recovered}"
    );
    let mut late = state.check_runs.lock().unwrap()[0].clone();
    late["id"] = json!(3);
    late["html_url"] = json!("https://example/check-runs/3");
    state.check_runs.lock().unwrap().push(late.clone());
    let before = state.requests.lock().unwrap().len();
    let observed = native_publish(&app, &cr).await;
    assert_eq!(
        observed["content"][0]["text"], "AUTHORITY_RECOVERED",
        "{observed}"
    );
    assert!(observed["structuredContent"]["warnings"]
        .as_array()
        .unwrap()
        .contains(&json!("IDENTICAL_CHECK_DUPLICATE_OBSERVED")));
    assert_eq!(observed["structuredContent"]["check"]["id"], 2);
    late["id"] = json!(4);
    late["html_url"] = json!("https://example/check-runs/4");
    state.check_runs.lock().unwrap().push(late);
    let excessive = native_publish(&app, &cr).await;
    assert_eq!(excessive["isError"], true, "{excessive}");
    assert!(!state.requests.lock().unwrap()[before..]
        .iter()
        .any(|path| path.starts_with("POST ") && path.contains("/repos/")));
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(
        state
            .requests
            .lock()
            .unwrap()
            .iter()
            .filter(|path| path.starts_with("POST ") && path.ends_with("/reviews"))
            .count(),
        1
    );
    assert_eq!(
        state
            .requests
            .lock()
            .unwrap()
            .iter()
            .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
            .count(),
        2
    );
}

#[tokio::test]
async fn typed_cr_recovery_rejects_native_tampering_authority_drift_and_ambiguous_checks() {
    for defect in [
        "body",
        "actor",
        "parent",
        "review-head",
        "review-state",
        "native-reread-head",
        "pr-head",
        "pr-parent",
        "charter",
        "decision",
        "duplicate-review",
        "conflicting-review",
        "duplicate-check",
        "wrong-app",
        "wrong-app-id",
        "wrong-check-head",
        "wrong-check-state",
        "wrong-conclusion",
        "invalid-check-id",
    ] {
        let state = admitted();
        let mut pr = live_pr();
        pr["base"]["sha"] = json!("b".repeat(40));
        *state.pr.lock().unwrap() = Some(pr);
        let app = native_app(&state).await;
        let cr = v4_cr();
        let completed = native_publish(&app, &cr).await;
        assert_ne!(completed["isError"], true, "{completed}");
        let operation = authority_operation(&cr);
        let mut native = native_review(&state.reviews.lock().unwrap()[0]);
        match defect {
            "body" => native["body"] = json!("Tampered authority"),
            "actor" => native["user"]["id"] = json!(999),
            "parent" => {
                native["pull_request_url"] =
                    json!("https://api.github.com/repos/other/repository/pulls/25")
            }
            "review-head" | "native-reread-head" => native["commit_id"] = json!("c".repeat(40)),
            "review-state" => native["state"] = json!("APPROVED"),
            "pr-head" => {
                state.pr.lock().unwrap().as_mut().unwrap()["head"]["sha"] = json!("c".repeat(40))
            }
            "pr-parent" => {
                state.pr.lock().unwrap().as_mut().unwrap()["body"] = json!("Related to #26")
            }
            "charter" => {
                state.issue.lock().unwrap().as_mut().unwrap()["body"] =
                    json!(format!("{CHARTER}\nChanged charter"))
            }
            "decision" => {
                let mut changed = decision_v4();
                changed["amendments"] = json!({"scope":["Changed authority"]});
                native_publish(&app, &changed).await;
            }
            "duplicate-review" | "conflicting-review" => {
                let mut conflict = native.clone();
                conflict["id"] = json!(2);
                if defect == "conflicting-review" {
                    conflict["body"]=json!(format!("Tampered record\n<!-- jresearchsoftware-task-authority:v1 operation={operation} -->"));
                    conflict["user"]["id"] = json!(999);
                }
                *state.decisive_override.lock().unwrap() = Some(json!([native.clone(), conflict]));
            }
            "duplicate-check" => {
                let check = state.check_runs.lock().unwrap()[0].clone();
                state.check_runs.lock().unwrap().push(check);
            }
            "wrong-app" => state.check_runs.lock().unwrap()[0]["app"]["slug"] = json!("other-app"),
            "wrong-app-id" => state.check_runs.lock().unwrap()[0]["app"]["id"] = json!(999),
            "wrong-check-head" => {
                state.check_runs.lock().unwrap()[0]["head_sha"] = json!("c".repeat(40))
            }
            "wrong-check-state" => {
                state.check_runs.lock().unwrap()[0]["status"] = json!("in_progress")
            }
            "wrong-conclusion" => {
                state.check_runs.lock().unwrap()[0]["conclusion"] = json!("success")
            }
            "invalid-check-id" => state.check_runs.lock().unwrap()[0]["id"] = json!(0),
            _ => unreachable!(),
        }
        if matches!(
            defect,
            "body" | "actor" | "parent" | "review-head" | "review-state" | "native-reread-head"
        ) {
            state
                .authority_sources
                .lock()
                .unwrap()
                .insert("pulls/25/reviews/1".into(), native);
        }
        let before = state.requests.lock().unwrap().len();
        let retry = native_publish(&app, &cr).await;
        assert_eq!(retry["isError"], true, "{defect}: {retry}");
        assert!(
            !state.requests.lock().unwrap()[before..]
                .iter()
                .any(
                    |path| (path.starts_with("POST ") && path.contains("/repos/"))
                        || path.starts_with("PUT ")
                        || path.starts_with("PATCH ")
                ),
            "{defect}: {retry}"
        );
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
    }
}

#[tokio::test]
async fn ordinary_unlinked_pr_keeps_preview_and_native_approve_without_task_admission() {
    let state = MockState::default();
    let mut pr = live_pr();
    pr["body"] = json!("Ordinary contributor change.");
    pr["title"] = json!("Improve a bounded implementation");
    pr["labels"] = json!([]);
    *state.pr.lock().unwrap() = Some(pr);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let preview=rpc(&http,&url,1,"tools/call",json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
    assert_eq!(preview["result"]["content"][0]["text"], "OK");
    assert!(preview["result"]["structuredContent"]["task_acceptance"].is_null());
    let approved = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
    )
    .await;
    assert_eq!(
        approved["result"]["content"][0]["text"], "PUBLISHED",
        "{approved}"
    );
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn incomplete_task_link_inspection_refuses_governed_approval_and_preserves_generic_multi_links(
) {
    for scenario in [
        "projected-admission",
        "admission-only",
        "request-only",
        "unavailable-multi",
        "generic",
    ] {
        let state = admitted();
        let mut pr = live_pr();
        if scenario != "projected-admission" && scenario != "unavailable-multi" {
            pr["title"] = json!("Ordinary contributor improvement");
            pr["labels"] = json!([]);
        }
        let ids: Vec<u64> = if scenario == "unavailable-multi" {
            vec![1, 24]
        } else {
            (1..=20).chain(std::iter::once(24)).collect()
        };
        let mut body = ids
            .iter()
            .map(|id| format!("Related to #{id}"))
            .collect::<Vec<_>>()
            .join("\n");
        if matches!(scenario, "projected-admission" | "admission-only") {
            body.push_str(&format!("\nExecution admission digest: {}", "a".repeat(64)));
        } else if scenario == "request-only" {
            body.push_str(&format!("\nExecution request digest: {}", "a".repeat(64)));
        }
        pr["body"] = json!(body);
        *state.pr.lock().unwrap() = Some(pr);
        for id in 1..=20 {
            if scenario == "unavailable-multi" && id == 1 {
                continue;
            }
            state.authority_sources.lock().unwrap().insert(format!("issues/{id}"), json!({"id":id,"number":id,"state":"open","body":"Ordinary unmarked Issue.","user":{"login":"example-owner","id":1,"type":"User"}}));
        }
        if scenario == "generic" {
            state.issue.lock().unwrap().as_mut().unwrap()["body"] =
                json!("Ordinary unmarked Issue.");
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview=rpc(&http,&url,1,"tools/call",json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
        let before = state.requests.lock().unwrap().len();
        let approved = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
        )
        .await;
        if scenario == "generic" {
            assert!(preview["result"]["structuredContent"]["task_acceptance"].is_null());
            assert_eq!(
                approved["result"]["content"][0]["text"], "PUBLISHED",
                "{approved}"
            );
            assert_eq!(
                approved["result"]["structuredContent"]["post_review_continuation"]
                    ["automatic_continuation_authorized"],
                false
            );
            assert_eq!(state.reviews.lock().unwrap().len(), 1);
        } else {
            assert!(
                preview["result"]["structuredContent"]["task_acceptance"]["error_code"].is_string(),
                "{scenario}: {preview}"
            );
            assert_eq!(
                approved["result"]["isError"], true,
                "{scenario}: {approved}"
            );
            assert!(
                !state.requests.lock().unwrap()[before..]
                    .iter()
                    .any(|path| path.starts_with("POST ") && path.contains("/repos/")),
                "{scenario}: {approved}"
            );
            assert!(state.reviews.lock().unwrap().is_empty());
            assert!(state.check_runs.lock().unwrap().is_empty());
        }
    }
}

#[tokio::test]
async fn historical_cr_rows_keep_receipts_and_allow_one_prospective_absent_check_recovery() {
    static SEQUENCE: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    for version in ["3.0", "4.0"] {
        for observed_check in [false, true] {
            let state = admitted();
            let mut pr = live_pr();
            pr["base"]["sha"] = json!("b".repeat(40));
            *state.pr.lock().unwrap() = Some(pr);
            let app = native_app(&state).await;
            let cr = publication_cr(&app, version).await;
            let completed = native_publish(&app, &cr).await;
            assert_ne!(completed["isError"], true, "{completed}");
            let operation = authority_operation(&cr);
            let (body, step_binding) = {
                let store = app.store.lock().unwrap();
                (
                    store.publication_body(&operation).unwrap().unwrap(),
                    store.step_binding(&operation).unwrap(),
                )
            };
            let path = std::env::temp_dir().join(format!(
                "relay-historical-check-{}-{}.db",
                std::process::id(),
                SEQUENCE.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
            ));
            let db = rusqlite::Connection::open(&path).unwrap();
            db.execute_batch("CREATE TABLE operations(operation_id TEXT PRIMARY KEY,status TEXT NOT NULL,review_id INTEGER,review_url TEXT,actor_login TEXT,check_id INTEGER,check_url TEXT,finding_digest TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL,native_id INTEGER,native_url TEXT,publication_body TEXT,step_binding TEXT);").unwrap();
            db.execute("INSERT INTO operations(operation_id,status,actor_login,created_at,native_id,native_url,publication_body,step_binding) VALUES(?1,'AUTHORITY_PUBLISHED',?2,0,1,?3,?4,?5)",rusqlite::params![operation,state.policy.actor,completed["structuredContent"]["native_url"].as_str().unwrap(),body,step_binding]).unwrap();
            drop(db);
            let historical = App {
                store: Arc::new(Mutex::new(
                    store::Store::open(path.to_str().unwrap()).unwrap(),
                )),
                ..app
            };
            if !observed_check {
                state.check_runs.lock().unwrap().clear();
            }
            let before = state.requests.lock().unwrap().len();
            let recovered = native_publish(&historical, &cr).await;
            assert_eq!(
                recovered["content"][0]["text"], "AUTHORITY_RECOVERED",
                "{version}/{observed_check}: {recovered}"
            );
            assert!(!state.requests.lock().unwrap()[before..]
                .iter()
                .any(|path| path.starts_with("POST ") && path.ends_with("/reviews")));
            assert_eq!(
                state.requests.lock().unwrap()[before..]
                    .iter()
                    .filter(|path| path.starts_with("POST ") && path.ends_with("/check-runs"))
                    .count(),
                usize::from(!observed_check)
            );
            let db = rusqlite::Connection::open(&path).unwrap();
            let intent: Option<i64> = db
                .query_row(
                    "SELECT check_intent FROM operations WHERE operation_id=?1",
                    [&operation],
                    |row| row.get(0),
                )
                .unwrap();
            assert_eq!(intent, if observed_check { None } else { Some(2) });
            assert_eq!(
                db.query_row(
                    "SELECT status FROM operations WHERE operation_id=?1",
                    [&operation],
                    |row| row.get::<_, String>(0)
                )
                .unwrap(),
                "AUTHORITY_PUBLISHED"
            );
            drop(db);
            assert_eq!(state.reviews.lock().unwrap().len(), 1);
            drop(historical);
            std::fs::remove_file(path).unwrap();
        }
    }
}

#[tokio::test]
async fn ambiguous_marked_task_linkage_and_postpreview_drift_block_native_approval_before_mutation()
{
    for defect in [
        "ambiguous",
        "postpreview",
        "original-body",
        "original-actor",
        "original-parent",
    ] {
        let state = admitted();
        let (reference, outcome) = outcome_v4(
            &state,
            authority_v4(vec![], Value::Null, Value::Null),
            json!({"kind":"issue","number":24}),
            json!({"kind":"git","revision":HEAD,"identities":[]}),
        );
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let mut direction = decision_v4();
        direction["amendments"] = json!({"scope":["Current requirement"]});
        publish_retained(&state, &http, &url, &direction).await;
        let preview=rpc(&http,&url,1,"tools/call",json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
        let mut args = base_args("APPROVE");
        args["expected_task_authority_sha256"] = preview["result"]["structuredContent"]
            ["task_acceptance"]["authority"]["sha256"]
            .clone();
        match defect {
            "ambiguous" => {
                let mut pr = live_pr();
                pr["body"] = json!("Related to #24\nRelated to #26");
                *state.pr.lock().unwrap() = Some(pr);
            }
            "postpreview" => {
                direction["amendments"] = json!({"boundaries":["A new current boundary"]});
                publish_retained(&state, &http, &url, &direction).await;
            }
            _ => {
                let mut native = state.authority_comments.lock().unwrap()[0].clone();
                match defect {
                    "original-body" => native["body"] = json!("Changed Outcome"),
                    "original-actor" => native["user"]["id"] = json!(999),
                    _ => {
                        native["issue_url"] =
                            json!("https://api.github.com/repos/another/repository/issues/24")
                    }
                };
                state
                    .authority_sources
                    .lock()
                    .unwrap()
                    .insert(format!("issues/comments/{}", reference["id"]), native);
            }
        }
        let before = state.requests.lock().unwrap().len();
        let rejected = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":args}),
        )
        .await;
        assert_eq!(rejected["result"]["isError"], true, "{defect}: {rejected}");
        assert!(
            !state.requests.lock().unwrap()[before..]
                .iter()
                .any(|path| path.starts_with("POST ") && path.contains("/repos/")),
            "{defect}: {rejected}"
        );
        assert_eq!(outcome["admission"]["attempt"], "run-10");
        assert!(state.reviews.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn verified_nonstandard_resolution_proves_equivalent_defaults_and_old_outcomes_show_only_real_gaps(
) {
    for resolved in [false, true] {
        let state = admitted();
        let (_, mut outcome) = outcome_v4(
            &state,
            authority_v4(vec![], Value::Null, Value::Null),
            json!({"kind":"issue","number":24}),
            json!({"kind":"git","revision":HEAD,"identities":[]}),
        );
        if resolved {
            outcome["authority_resolution"] = json!({"project_defaults":{"model":"project-model","effort":"high","subagents":false,"validation":["diff-check"]},
                "purpose":"Original configured purpose","starting_state":{"branch":"codex/task-24","base_sha":"b".repeat(40),"starting_head":HEAD,"existing_pr":25}});
            crate::task_authority::validate_record(&outcome).unwrap();
            state.authority_comments.lock().unwrap()[0]["body"] =
                json!(crate::task_authority::render(&outcome));
        }
        let original_body = state.authority_comments.lock().unwrap()[0]["body"].clone();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let mut decision = decision_v4();
        decision["amendments"] = json!({"model":"project-model","effort":"high","subagents":false,"validation":["diff-check"],"purpose":"Original configured purpose","branch":"codex/task-24","base_sha":"b".repeat(40),"starting_head":HEAD,"existing_pr":25});
        publish_retained(&state, &http, &url, &decision).await;
        let preview=rpc(&http,&url,1,"tools/call",json!({"name":"check_pr_review_target","arguments":{"repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}})).await;
        let acceptance = &preview["result"]["structuredContent"]["task_acceptance"];
        assert_eq!(
            acceptance["authority_drift"]["changed_fields"],
            json!([]),
            "{preview}"
        );
        assert_eq!(
            acceptance["authority_drift"]["review_required"], !resolved,
            "{preview}"
        );
        if resolved {
            assert!(acceptance["authority_drift"]
                .get("comparison_gaps")
                .is_none());
        } else {
            assert_eq!(
                acceptance["authority_drift"]["comparison_gaps"],
                json!([
                    "base_sha",
                    "branch",
                    "effort",
                    "existing_pr",
                    "model",
                    "purpose",
                    "starting_head",
                    "subagents",
                    "validation"
                ])
            );
        }
        let rejected = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
        )
        .await;
        if resolved {
            assert_eq!(
                rejected["result"]["content"][0]["text"], "PUBLISHED",
                "{rejected}"
            );
        } else {
            assert_eq!(
                rejected["result"]["content"][0]["text"],
                "AUTHORITY_APPROVAL_CURRENT_TASK_REQUIRED"
            );
            assert!(state.reviews.lock().unwrap().is_empty());
            assert!(state.check_runs.lock().unwrap().is_empty());
        }
        assert_eq!(
            state.authority_comments.lock().unwrap()[0]["body"],
            original_body
        );
    }
}

#[test]
fn drift_shape_rejects_invalid_digest_flags_unsorted_or_overlapping_gaps() {
    let state = admitted();
    let (_, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"issue","number":24}),
        json!({"kind":"qualification","revision":null,"identities":[{"kind":"qualification-run","id":"shape-run"}]}),
    );
    for defect in ["digest", "flag", "sort", "overlap", "gap-sort", "gap-flag"] {
        let mut candidate = outcome.clone();
        candidate["authority_drift"] = json!({"current_authority":outcome["authority"],"changed_fields":["boundaries","scope"],"review_required":true});
        match defect {
            "digest" => {
                candidate["authority_drift"]["current_authority"]["sha256"] = json!("f".repeat(64))
            }
            "flag" => candidate["authority_drift"]["review_required"] = json!(false),
            "sort" => {
                candidate["authority_drift"]["changed_fields"] = json!(["scope", "boundaries"])
            }
            "overlap" => candidate["authority_drift"]["comparison_gaps"] = json!(["scope"]),
            "gap-sort" => {
                candidate["authority_drift"]["comparison_gaps"] = json!(["model", "effort"])
            }
            _ => {
                candidate["authority_drift"]["changed_fields"] = json!([]);
                candidate["authority_drift"]["comparison_gaps"] = json!(["model"]);
                candidate["authority_drift"]["review_required"] = json!(false);
            }
        }
        assert!(
            crate::task_authority::validate_record(&candidate).is_err(),
            "{defect}: {candidate}"
        );
    }
}

// An owner source PR is independent review evidence. It carries neither an
// execution admission nor an inference of permission from result prose.
fn source_pr_state(retained_manual: bool) -> MockState {
    let state = admitted();
    let mut pr = live_pr();
    pr["user"] = json!({"login":"example-owner","id":1,"type":"User"});
    if !retained_manual {
        state.issue.lock().unwrap().as_mut().unwrap()["labels"] = json!([{"name":"task"}]);
        pr["labels"] = json!([]);
        pr["title"] = json!("Improve the bounded source behavior");
    }
    *state.pr.lock().unwrap() = Some(pr);
    state
}

fn source_pr_record(state: &MockState, id: u64, record: &Value) -> Value {
    let native = json!({"id":id,"body":crate::task_authority::render(record),
        "html_url":format!("https://github.com/{TEST_REPOSITORY}/issues/24#issuecomment-{id}"),
        "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),
        "user":{"login":"example-reviewer[bot]","id":2,"type":"Bot"}});
    state
        .authority_comments
        .lock()
        .unwrap()
        .push(native.clone());
    source_ref(&native)
}

fn source_pr_manual_request(state: &MockState) -> Value {
    let mut manual = request();
    manual["purpose"] = json!("Launch Codex directly to implement and validate this bounded source change; no Relay run is required.");
    manual["branch"] = json!("codex/task-24");
    manual["base_sha"] = json!("b".repeat(40));
    manual["starting_head"] = json!(HEAD);
    manual["existing_pr"] = json!(25);
    crate::task_authority::validate_record(&manual).unwrap();
    source_pr_record(state, 1000, &manual)
}

async fn source_pr_preview(http: &reqwest::Client, url: &str) -> Value {
    rpc(
        http,
        url,
        1,
        "tools/call",
        json!({"name":"check_pr_review_target","arguments":{
        "repository":TEST_REPOSITORY,"pr_number":25,"expected_head_sha":HEAD}}),
    )
    .await
}

async fn source_pr_approve(http: &reqwest::Client, url: &str, args: &Value) -> Value {
    rpc(
        http,
        url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":args}),
    )
    .await
}

fn assert_source_pr_receipt(receipt: &Value) {
    assert_eq!(receipt["schema_version"], "4.0", "{receipt}");
    assert_eq!(
        receipt["owner_authorization"],
        "explicit-standalone-required"
    );
    assert_eq!(
        receipt["source_pr"],
        json!({"repository":TEST_REPOSITORY,"number":25,
        "head_sha":HEAD,"branch":"codex/task-24",
        "author":{"login":"example-owner","id":1,"type":"User"}})
    );
    for field in ["admission", "outcome", "attempt", "step", "request"] {
        assert!(receipt.get(field).is_none(), "invented {field}: {receipt}");
    }
}

#[tokio::test]
async fn source_pr_retained_direct_manual_result_approves_and_replays_without_inventing_execution()
{
    let state = source_pr_state(true);
    let reference = source_pr_manual_request(&state);
    state.authority_comments.lock().unwrap().push(json!({"id":1001,
        "body":"Implemented and tested directly in Codex. Source changes are ready for independent review; no Relay run or Writer result exists.",
        "issue_url":format!("https://api.github.com/repos/{TEST_REPOSITORY}/issues/24"),
        "user":{"login":"example-owner","id":1,"type":"User"}}));
    let original_issue = state.issue.lock().unwrap().clone();
    let original_pr = state.pr.lock().unwrap().clone();
    let original_comments = state.authority_comments.lock().unwrap().clone();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let preview = source_pr_preview(&http, &url).await;
    let receipt = &preview["result"]["structuredContent"]["task_acceptance"];
    assert_source_pr_receipt(receipt);
    assert_eq!(receipt["authority"]["compatibility_request"], reference);
    for expected in ["PUBLISHED", "DUPLICATE_SUPPRESSED"] {
        let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            approved["result"]["content"][0]["text"], expected,
            "{approved}"
        );
        let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
        assert_source_pr_receipt(&plan["request_authority"]);
        assert_eq!(plan["owner_authorization"], "explicit-standalone-required");
        assert_eq!(plan["required_native_checks"], "must_pass_for_exact_head");
        assert_eq!(plan["mergeability"], "enforced_by_github");
        assert_eq!(plan["unresolved_checks"], "block_continuation");
        assert!(plan.get("execution_supported").is_none());
        assert_eq!(plan["merge_performed"], false);
        assert_eq!(plan["issue_closure_performed"], false);
        assert!(plan.get("close_issue_authorized").is_none());
    }
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
    let body = state.reviews.lock().unwrap()[0]["body"]
        .as_str()
        .unwrap()
        .to_owned();
    assert!(body.contains("<!-- jresearchsoftware-reviewer-acceptance:v1 authority_sha256="));
    assert!(body.contains("<!-- jresearchsoftware-reviewer-source-pr:v1 -->"));
    assert_eq!(*state.issue.lock().unwrap(), original_issue);
    assert_eq!(*state.pr.lock().unwrap(), original_pr);
    assert_eq!(*state.authority_comments.lock().unwrap(), original_comments);
    assert!(state.authority_pr_comments.lock().unwrap().is_empty());
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.starts_with("PATCH ")
            || path.starts_with("PUT ")
            || (path.starts_with("POST /repos/")
                && !path.ends_with("/reviews")
                && !path.ends_with("/check-runs"))));
}

#[tokio::test]
async fn source_pr_current_charter_and_decisions_need_no_step_admission_or_result() {
    for hold in [false, true] {
        let state = source_pr_state(false);
        let mut decision = decision_v4();
        decision["amendments"] = json!({"issue_closure_policy":"close-authorized",
            "continuation":{"hold":hold,"next":null}});
        let reference = source_pr_record(&state, 1000, &decision);
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview = source_pr_preview(&http, &url).await;
        let receipt = &preview["result"]["structuredContent"]["task_acceptance"];
        assert_source_pr_receipt(receipt);
        assert_eq!(receipt["authority"]["decisions"], json!([reference]));
        assert!(receipt["authority"]["compatibility_request"].is_null());
        let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            approved["result"]["content"][0]["text"], "PUBLISHED",
            "{approved}"
        );
        let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
        assert_eq!(plan["automatic_continuation_authorized"], !hold, "{plan}");
        assert_eq!(plan["hold"], hold);
        assert_eq!(plan["issue_closure_policy"], "close-authorized");
        assert!(plan.get("close_issue_authorized").is_none());
        assert_eq!(
            plan["completion_conditions"],
            "trusted-owner-canonical-state-required"
        );
        assert_source_pr_receipt(&plan["request_authority"]);
    }
}

#[tokio::test]
async fn source_pr_changed_authority_refuses_stale_preview_and_published_replay() {
    for defect in [
        "preview-decision",
        "replay-decision",
        "replay-charter",
        "replay-unmarked",
    ] {
        let state = source_pr_state(false);
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview = source_pr_preview(&http, &url).await;
        let mut args = base_args("APPROVE");
        args["expected_task_authority_sha256"] = preview["result"]["structuredContent"]
            ["task_acceptance"]["authority"]["sha256"]
            .clone();
        if defect.starts_with("replay") {
            let first = source_pr_approve(&http, &url, &args).await;
            assert_eq!(
                first["result"]["content"][0]["text"], "PUBLISHED",
                "{first}"
            );
        }
        if defect.ends_with("unmarked") {
            state.issue.lock().unwrap().as_mut().unwrap()["body"] =
                json!(CHARTER.replace("Authority model: github-native-v1\n", ""));
        } else if defect.ends_with("charter") {
            state.issue.lock().unwrap().as_mut().unwrap()["body"] = json!(format!(
                "{CHARTER}\nOwner correction: inspect the current source boundaries."
            ));
        } else {
            let mut decision = decision_v4();
            decision["amendments"] =
                json!({"boundaries":["Preserve the corrected owner boundary."]});
            source_pr_record(&state, 1000, &decision);
        }
        let before = state.requests.lock().unwrap().len();
        let rejected = source_pr_approve(&http, &url, &args).await;
        assert_eq!(rejected["result"]["isError"], true, "{defect}: {rejected}");
        if defect.starts_with("replay") {
            let receipt = assert_review_effects(&rejected["result"]);
            assert_eq!(
                receipt["post_review_continuation"]["automatic_continuation_authorized"],
                false
            );
        }
        assert!(
            !state.requests.lock().unwrap()[before..]
                .iter()
                .any(|path| path.starts_with("POST /repos/")
                    || path.starts_with("PATCH ")
                    || path.starts_with("PUT ")),
            "{defect}: {rejected}"
        );
        assert_eq!(
            state.reviews.lock().unwrap().len(),
            usize::from(defect.starts_with("replay"))
        );
    }
}

#[tokio::test]
async fn source_pr_requires_verified_owner_same_repository_and_exact_head() {
    for defect in [
        "owner-id",
        "owner-type",
        "owner-missing-id",
        "owner-login",
        "fork",
        "base-repository",
        "head",
        "branch",
    ] {
        let state = source_pr_state(false);
        {
            let mut locked = state.pr.lock().unwrap();
            let pr = locked.as_mut().unwrap();
            match defect {
                "owner-id" => pr["user"]["id"] = json!(999),
                "owner-type" => pr["user"]["type"] = json!("Bot"),
                "owner-missing-id" => {
                    pr["user"].as_object_mut().unwrap().remove("id");
                }
                "owner-login" => pr["user"]["login"] = json!("contributor"),
                "fork" => pr["head"]["repo"]["full_name"] = json!("another/project"),
                "base-repository" => pr["base"]["repo"]["full_name"] = json!("another/project"),
                "head" => pr["head"]["sha"] = json!("c".repeat(40)),
                _ => pr["head"]["ref"] = json!(""),
            }
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(rejected["result"]["isError"], true, "{defect}: {rejected}");
        assert!(
            state.reviews.lock().unwrap().is_empty(),
            "{defect}: {rejected}"
        );
        assert!(state.check_runs.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn source_pr_never_falls_back_for_admission_markers_automatic_requests_or_writer_results() {
    for defect in [
        "admission-marker",
        "request-marker",
        "attempt-marker",
        "legacy-relay-marker",
        "automatic-request",
        "writer-stale-head",
        "writer-request",
    ] {
        let state = source_pr_state(defect == "automatic-request" || defect == "writer-request");
        match defect {
            "admission-marker" | "request-marker" | "attempt-marker" | "legacy-relay-marker" => {
                let marker = match defect {
                    "admission-marker" => format!("Execution admission digest: {}", "a".repeat(64)),
                    "request-marker" => format!("Execution request digest: {}", "a".repeat(64)),
                    "legacy-relay-marker" => "<!-- relay:run-10 -->".into(),
                    _ => "Attempt: run-10".into(),
                };
                state.pr.lock().unwrap().as_mut().unwrap()["body"] =
                    json!(format!("Related to #24\n{marker}"));
            }
            "automatic-request" => {
                let mut automatic = request();
                automatic["route"] = json!("auto");
                automatic["branch"] = json!("codex/task-24");
                automatic["base_sha"] = json!("b".repeat(40));
                automatic["starting_head"] = json!(HEAD);
                automatic["existing_pr"] = json!(25);
                source_pr_record(&state, 1000, &automatic);
            }
            "writer-request" => {
                let reference = source_pr_manual_request(&state);
                writer_outcome(&state, reference);
            }
            _ => {
                let (_, mut record) = outcome_v4(
                    &state,
                    authority_v4(vec![], Value::Null, Value::Null),
                    json!({"kind":"pull_request","number":25}),
                    json!({"kind":"git","revision":"c".repeat(40),"identities":[]}),
                );
                record["status"] = json!("blocked");
                let mut native = state
                    .authority_sources
                    .lock()
                    .unwrap()
                    .remove("issues/comments/2000")
                    .unwrap();
                native["body"] = json!(crate::task_authority::render(&record));
                state.authority_pr_comments.lock().unwrap().push(native);
            }
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        if matches!(defect, "automatic-request" | "writer-request") {
            assert_retained_approval_without_source_continuation(
                &state,
                &http,
                &url,
                &rejected,
                "AUTHORITY_EXACT_OUTCOME_REQUIRED",
            )
            .await;
            continue;
        }
        assert_eq!(rejected["result"]["isError"], true, "{defect}: {rejected}");
        assert!(
            state.reviews.lock().unwrap().is_empty(),
            "{defect}: {rejected}"
        );
        assert!(state.check_runs.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn source_pr_ignores_forged_writer_identity_without_using_it_as_execution_evidence() {
    let state = source_pr_state(false);
    let (_, mut forged) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"issue","number":24}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    forged["status"] = json!("blocked");
    {
        let mut comments = state.authority_comments.lock().unwrap();
        comments[0]["body"] = json!(crate::task_authority::render(&forged));
        comments[0]["user"]["id"] = json!(999);
    }
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
    assert_eq!(
        approved["result"]["content"][0]["text"], "PUBLISHED",
        "{approved}"
    );
    assert_source_pr_receipt(
        &approved["result"]["structuredContent"]["post_review_continuation"]["request_authority"],
    );
}

#[tokio::test]
async fn source_pr_retained_manual_request_keeps_branch_and_step_bindings() {
    for defect in ["branch", "issue-step", "pr-step"] {
        let state = source_pr_state(true);
        source_pr_manual_request(&state);
        match defect {
            "branch" => {
                state.pr.lock().unwrap().as_mut().unwrap()["head"]["ref"] = json!("another-branch")
            }
            "issue-step" => {
                state.issue.lock().unwrap().as_mut().unwrap()["labels"] = json!([{"name":"step-2"}])
            }
            _ => state.pr.lock().unwrap().as_mut().unwrap()["labels"] = json!([{"name":"step-2"}]),
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_retained_approval_without_source_continuation(
            &state,
            &http,
            &url,
            &rejected,
            "AUTHORITY_APPROVAL_STALE_REQUEST",
        )
        .await;
    }
}

#[tokio::test]
async fn source_pr_acceptance_marker_cannot_be_supplied_in_review_prose() {
    let state = source_pr_state(false);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut args = base_args("APPROVE");
    args["review_body"] =
        json!("Source reviewed.\n<!-- jresearchsoftware-reviewer-source-pr:v1 -->");
    let rejected = source_pr_approve(&http, &url, &args).await;
    assert_eq!(rejected["result"]["isError"], true, "{rejected}");
    assert!(state.reviews.lock().unwrap().is_empty());
    assert!(state.check_runs.lock().unwrap().is_empty());
}

async fn assert_retained_approval_without_source_continuation(
    state: &MockState,
    http: &reqwest::Client,
    url: &str,
    first: &Value,
    expected_error: &str,
) {
    assert_eq!(
        first["result"]["content"][0]["text"], "PUBLISHED",
        "{first}"
    );
    let duplicate = source_pr_approve(http, url, &base_args("APPROVE")).await;
    assert_eq!(
        duplicate["result"]["content"][0]["text"], "DUPLICATE_SUPPRESSED",
        "{duplicate}"
    );
    for approved in [first, &duplicate] {
        let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
        assert_eq!(plan["error_code"], expected_error, "{approved}");
        assert_eq!(plan["automatic_continuation_authorized"], false);
        assert!(plan.get("execution_supported").is_none());
        assert_eq!(plan["merge_performed"], false);
        assert_eq!(plan["issue_closure_performed"], false);
        assert!(!plan["request_authority"]["source_pr"].is_object());
    }
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
    assert!(!state.reviews.lock().unwrap()[0]["body"]
        .as_str()
        .unwrap()
        .contains("<!-- jresearchsoftware-reviewer-source-pr:v1 -->"));
    assert!(!state
        .requests
        .lock()
        .unwrap()
        .iter()
        .any(|path| path.starts_with("PATCH ")
            || path.starts_with("PUT ")
            || path.ends_with("/merge")));
}

#[tokio::test]
async fn source_pr_owner_authored_retained_writer_result_keeps_original_exact_result_path() {
    for route in ["manual", "auto"] {
        let state = source_pr_state(true);
        let mut manual = request();
        manual["route"] = json!(route);
        manual["branch"] = json!("codex/task-24");
        manual["base_sha"] = json!("b".repeat(40));
        manual["starting_head"] = json!(HEAD);
        manual["existing_pr"] = json!(25);
        let reference = source_pr_record(&state, 1000, &manual);
        let (outcome_reference, mut record) = writer_outcome(&state, reference.clone());
        record["result"] = json!({"kind":"git","revision":HEAD,"identities":[]});
        state.authority_comments.lock().unwrap().last_mut().unwrap()["body"] =
            json!(crate::task_authority::render(&record));
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview = source_pr_preview(&http, &url).await;
        assert!(
            preview["result"]["structuredContent"]["task_acceptance"].is_null(),
            "{preview}"
        );
        for expected in ["PUBLISHED", "DUPLICATE_SUPPRESSED"] {
            let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
            assert_eq!(
                approved["result"]["content"][0]["text"], expected,
                "{approved}"
            );
            let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
            assert_eq!(plan["automatic_continuation_authorized"], true, "{plan}");
            assert!(plan.get("error_code").is_none(), "{plan}");
            assert_eq!(plan["request_authority"]["request"], reference);
            assert_eq!(
                plan["request_authority"]["outcome"]["id"],
                outcome_reference["id"]
            );
            assert!(plan["request_authority"].get("source_pr").is_none());
            assert_eq!(plan["merge_performed"], false);
            assert_eq!(plan["issue_closure_performed"], false);
        }
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
        assert_eq!(state.check_runs.lock().unwrap().len(), 1);
        assert!(!state.reviews.lock().unwrap()[0]["body"]
            .as_str()
            .unwrap()
            .contains("<!-- jresearchsoftware-reviewer-source-pr:v1 -->"));
    }
}

#[tokio::test]
async fn source_pr_retained_manual_branch_binding_supports_original_null_existing_pr() {
    let state = source_pr_state(true);
    let mut manual = request();
    manual["branch"] = json!("codex/task-24");
    manual["base_sha"] = json!("b".repeat(40));
    manual["starting_head"] = json!(HEAD);
    manual["existing_pr"] = Value::Null;
    let reference = source_pr_record(&state, 1000, &manual);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let preview = source_pr_preview(&http, &url).await;
    let receipt = &preview["result"]["structuredContent"]["task_acceptance"];
    assert_source_pr_receipt(receipt);
    assert_eq!(receipt["authority"]["compatibility_request"], reference);
    for expected in ["PUBLISHED", "DUPLICATE_SUPPRESSED"] {
        let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            approved["result"]["content"][0]["text"], expected,
            "{approved}"
        );
        assert_source_pr_receipt(
            &approved["result"]["structuredContent"]["post_review_continuation"]
                ["request_authority"],
        );
    }
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn source_pr_current_v4_ignores_unrelated_historical_request_branch_and_pr() {
    for existing_pr in [Value::Null, json!(26)] {
        let state = source_pr_state(false);
        let mut historical = request();
        historical["branch"] = json!("codex/historical-work");
        historical["base_sha"] = json!("b".repeat(40));
        historical["starting_head"] = json!("c".repeat(40));
        historical["existing_pr"] = existing_pr;
        source_pr_record(&state, 1000, &historical);
        if !historical["existing_pr"].is_null() {
            let mut old_pr = live_pr();
            old_pr["number"] = json!(26);
            old_pr["head"]["ref"] = historical["branch"].clone();
            state
                .authority_sources
                .lock()
                .unwrap()
                .insert("pulls/26".into(), old_pr);
            state
                .authority_sources
                .lock()
                .unwrap()
                .insert("pulls/26/reviews".into(), json!([]));
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let preview = source_pr_preview(&http, &url).await;
        let receipt = &preview["result"]["structuredContent"]["task_acceptance"];
        assert_source_pr_receipt(receipt);
        assert!(receipt["authority"]["compatibility_request"].is_null());
        let approved = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            approved["result"]["content"][0]["text"], "PUBLISHED",
            "{approved}"
        );
        assert_source_pr_receipt(
            &approved["result"]["structuredContent"]["post_review_continuation"]
                ["request_authority"],
        );
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
    }
}

#[tokio::test]
async fn native_v4_result_binding_ignores_incidental_display_drift_and_supports_no_change() {
    for kind in ["git", "no-change"] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let decision = publish_retained(&state, &http, &url, &decision_v4()).await;
        let authority = authority_v4(
            vec![decision["structuredContent"]["reference"].clone()],
            Value::Null,
            Value::Null,
        );
        outcome_v4(
            &state,
            authority,
            json!({"kind":"issue","number":24}),
            json!({"kind":kind,"revision":HEAD,"identities":[]}),
        );
        state.issue.lock().unwrap().as_mut().unwrap()["labels"] =
            json!([{"name":"steps-to-reproduce"},{"name":"step-8"}]);
        let mut pr = live_pr();
        pr["labels"] = json!([{"name":"steps-to-reproduce"}]);
        pr["title"] = json!("Owner edited presentation");
        *state.pr.lock().unwrap() = Some(pr);
        let approved = rpc(
            &http,
            &url,
            2,
            "tools/call",
            json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
        )
        .await;
        assert_ne!(approved["result"]["isError"], true, "{kind}: {approved}");
        assert_eq!(
            approved["result"]["structuredContent"]["post_review_continuation"]
                ["request_authority"]["admission"]["step"],
            1
        );
    }
}

#[tokio::test]
async fn v4_blocked_candidate_keeps_original_outcome_after_decision_ready_and_exact_approval() {
    let state = admitted();
    let mut pr = live_pr();
    pr["draft"] = json!(true);
    *state.pr.lock().unwrap() = Some(pr);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut original = decision_v4();
    original["amendments"] = json!({"scope":["Observe Desktop placement on TEST."]});
    let original = publish_fresh(&http, &url, &original).await;
    let original = original["structuredContent"]["reference"].clone();
    assert!(original.is_object());
    let authority = authority_v4(vec![original.clone()], Value::Null, Value::Null);
    let (_, mut record) = outcome_v4(
        &state,
        authority.clone(),
        json!({"kind":"pull_request","number":25}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    record["status"] = json!("blocked");
    let reference = replace_fixture_outcome(&state, &record);
    let mut decision = decision_v4();
    decision["purpose"] = json!("Dispose of the repeated Desktop observation");
    decision["amendments"] = json!({"scope":["Verify the exact source result."]});
    decision["supersedes"] = original;
    let decision = publish_fresh(&http, &url, &decision).await;
    assert_ne!(decision["isError"], true, "{decision}");
    let preview = source_pr_preview(&http, &url).await;
    assert_eq!(
        preview["result"]["structuredContent"]["ready_for_review"],
        false
    );
    let binding = &preview["result"]["structuredContent"]["task_acceptance"];
    assert_eq!(binding["outcome"], reference, "{preview}");
    assert_eq!(binding["original_authority"], authority);
    assert_eq!(
        binding["authority_drift"]["changed_fields"],
        json!(["scope"])
    );
    let mut args = base_args("APPROVE");
    args["expected_task_authority_sha256"] = binding["authority"]["sha256"].clone();
    let draft = source_pr_approve(&http, &url, &args).await;
    assert_eq!(draft["result"]["content"][0]["text"], "DRAFT_PR_NOT_READY");
    assert!(state.reviews.lock().unwrap().is_empty());

    // Loopback provider fixture for the owner's ordinary Ready transition.
    // The production Reviewer performs no lifecycle mutation.
    state.pr.lock().unwrap().as_mut().unwrap()["draft"] = json!(false);
    let approved = source_pr_approve(&http, &url, &args).await;
    assert_eq!(
        approved["result"]["content"][0]["text"], "PUBLISHED",
        "{approved}"
    );
    let plan = &approved["result"]["structuredContent"]["post_review_continuation"];
    assert_eq!(plan["automatic_continuation_authorized"], true, "{plan}");
    assert_eq!(plan["merge_performed"], false);
    assert_eq!(plan["issue_closure_performed"], false);
    assert_eq!(plan["request_authority"]["outcome"], reference);
    assert_eq!(plan["request_authority"]["admission"], record["admission"]);
    let replay = source_pr_approve(&http, &url, &args).await;
    assert_eq!(
        replay["result"]["content"][0]["text"], "DUPLICATE_SUPPRESSED",
        "{replay}"
    );
    let reviews = state.reviews.lock().unwrap();
    assert_eq!(reviews.len(), 1);
    assert_eq!(reviews[0]["event"], "APPROVE");
    assert_eq!(reviews[0]["commit_id"], HEAD);
    assert_eq!(
        approved["result"]["structuredContent"]["actor_login"],
        "example-reviewer[bot]"
    );
    assert_eq!(
        approved["result"]["structuredContent"]["reviewed_sha"],
        HEAD
    );
    let comments = state.authority_pr_comments.lock().unwrap();
    assert_eq!(comments.len(), 1);
    assert_eq!(comments[0]["body"], crate::task_authority::render(&record));
}

#[tokio::test]
async fn ready_v4_blocked_candidate_gets_exact_native_change_request_for_missing_criterion() {
    let state = admitted();
    let mut pr = live_pr();
    pr["base"]["sha"] = json!("b".repeat(40));
    *state.pr.lock().unwrap() = Some(pr);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let mut cr = v4_cr();
    let mut decision = decision_v4();
    decision["purpose"] = json!("Require rejection of oversized input");
    decision["amendments"] = json!({"scope":cr["findings"][0]["acceptance_criteria"]});
    let published_decision = publish_fresh(&http, &url, &decision).await;
    assert_eq!(
        published_decision["content"][0]["text"], "AUTHORITY_PUBLISHED",
        "{published_decision}"
    );
    let criterion = &published_decision["structuredContent"]["reference"];
    let authority = authority_v4(vec![criterion.clone()], Value::Null, Value::Null);
    let (_, mut record) = outcome_v4(
        &state,
        authority.clone(),
        json!({"kind":"pull_request","number":25}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    record["status"] = json!("blocked");
    record["summary"] = json!("The source was published. It still accepts oversized input.");
    let outcome = replace_fixture_outcome(&state, &record);

    let preview = source_pr_preview(&http, &url).await;
    let target = &preview["result"]["structuredContent"];
    assert_eq!(target["ready_for_review"], true, "{preview}");
    assert_eq!(target["current_head_sha"], HEAD);
    assert_eq!(target["task_acceptance"]["authority"], authority);
    assert_eq!(target["task_acceptance"]["outcome"], outcome);
    cr["context"] = json!([criterion, outcome]);
    let finding = publish_fresh(&http, &url, &cr).await;
    assert_eq!(
        finding["content"][0]["text"], "AUTHORITY_PUBLISHED",
        "{finding}"
    );
    let receipt = &finding["structuredContent"];
    assert_eq!(receipt["record"], cr);
    assert_eq!(receipt["actor"]["login"], "example-reviewer[bot]");
    assert_eq!(receipt["reference"]["kind"], "review");
    assert_eq!(receipt["reference"]["parent"], record["parent"]);
    assert_eq!(receipt["merge_performed"], false);
    assert_eq!(receipt["issue_closure_performed"], false);
    assert_eq!(receipt["context_provenance"][0]["reference"], *criterion);
    assert_eq!(receipt["context_provenance"][1]["reference"], outcome);

    let readback = format!(
        "GET /repos/{TEST_REPOSITORY}/pulls/25/reviews/{}",
        receipt["reference"]["id"].as_u64().unwrap()
    );
    assert!(state.requests.lock().unwrap().contains(&readback));
    let reviews = state.reviews.lock().unwrap();
    assert_eq!(reviews.len(), 1);
    assert_eq!(reviews[0]["event"], "REQUEST_CHANGES");
    assert_eq!(reviews[0]["commit_id"], HEAD);
    assert_eq!(state.pr.lock().unwrap().as_ref().unwrap()["draft"], false);
    let comments = state.authority_pr_comments.lock().unwrap();
    assert_eq!(comments.len(), 1);
    assert_eq!(comments[0]["body"], crate::task_authority::render(&record));
}

#[tokio::test]
async fn v4_pr_refuses_blocked_receipt_without_publication_and_conflicting_or_stale_candidates() {
    for case in ["unpublished", "newer-head", "conflict"] {
        let state = admitted();
        *state.pr.lock().unwrap() = Some(live_pr());
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let (_, mut record) = outcome_v4(
            &state,
            authority_v4(vec![], Value::Null, Value::Null),
            json!({"kind":"pull_request","number":25}),
            json!({"kind":if case == "unpublished" {"no-change"} else {"git"},"revision":HEAD,"identities":[]}),
        );
        record["status"] = json!("blocked");
        replace_fixture_outcome(&state, &record);
        let mut comments = state.authority_pr_comments.lock().unwrap();
        if case == "unpublished" {
            comments[0]["body"] = json!(format!(
                "## Codex Outcome\n\nStatus: BLOCKED\nToken: terminal-run-10\nDurable/published head: NONE PUBLISHED\n\n{}",
                crate::task_authority::render(&record)
            ));
        } else {
            if case == "newer-head" {
                record["step"] = json!(2);
                record["admission"]["step"] = json!(2);
                record["result"]["revision"] = json!("c".repeat(40));
            }
            record["attempt"] = json!("run-20");
            record["admission"]["attempt"] = json!("run-20");
            let mut other = comments[0].clone();
            other["id"] = json!(2001);
            other["body"] = json!(crate::task_authority::render(&record));
            comments.push(other);
        }
        drop(comments);
        let rejected = source_pr_approve(&http, &url, &base_args("APPROVE")).await;
        assert_eq!(
            rejected["result"]["content"][0]["text"], "AUTHORITY_EXACT_OUTCOME_REQUIRED",
            "{case}: {rejected}"
        );
        assert!(state.reviews.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn v4_no_pr_task_approves_exact_bounded_evidence_from_terminal_execution() {
    for status in ["blocked", "failed"] {
        let state = admitted();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let (_, mut record) = outcome_v4(
            &state,
            authority_v4(vec![], Value::Null, Value::Null),
            json!({"kind":"issue","number":24}),
            json!({"kind":"qualification","revision":"run-10","identities":[]}),
        );
        record["status"] = json!(status);
        let reference = replace_fixture_outcome(&state, &record);
        let result = publish_fresh(&http, &url, &approval_v4(reference, &record)).await;
        assert_ne!(result["isError"], true, "{status}: {result}");
        assert!(state.reviews.lock().unwrap().is_empty());
        assert_eq!(
            state.authority_comments.lock().unwrap()[0]["body"],
            crate::task_authority::render(&record)
        );
    }
}

#[tokio::test]
async fn draft_v4_candidate_accepts_substantive_findings_without_approval() {
    let state = admitted();
    let mut pr = live_pr();
    pr["draft"] = json!(true);
    pr["base"]["sha"] = json!("b".repeat(40));
    *state.pr.lock().unwrap() = Some(pr);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let result = publish_retained(&state, &http, &url, &v4_cr()).await;
    assert_ne!(result["isError"], true, "{result}");
    let approved = rpc(
        &http,
        &url,
        2,
        "tools/call",
        json!({"name":"submit_pr_review","arguments":base_args("APPROVE")}),
    )
    .await;
    assert_eq!(
        approved["result"]["content"][0]["text"],
        "DRAFT_PR_NOT_READY"
    );
    assert!(state.pr.lock().unwrap().as_ref().unwrap()["draft"] == true);
}

#[tokio::test]
async fn no_pr_v4_acceptance_uses_native_admission_when_owner_numbering_has_advanced() {
    let state = admitted();
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let (reference, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"issue","number":24}),
        json!({"kind":"qualification","revision":"run-10","identities":[]}),
    );
    state.issue.lock().unwrap().as_mut().unwrap()["labels"] =
        json!([{"name":"step-8"},{"name":"steps-to-reproduce"}]);
    let result = publish_retained(&state, &http, &url, &approval_v4(reference, &outcome)).await;
    assert_ne!(result["isError"], true, "{result}");
    assert_eq!(
        state.issue.lock().unwrap().as_ref().unwrap()["labels"][0]["name"],
        "step-8"
    );
}

// Exercise cancellation inside both actual typed publication handlers, after
// their durable reservation and at a real pending GitHub HTTP await. No clock
// policy or production delay is changed by this deterministic fault fixture.
#[derive(Clone)]
struct PublicationCancellationGate {
    state: MockState,
    operation: String,
    decisive_path: String,
    after_send: bool,
    blocked: Arc<std::sync::atomic::AtomicBool>,
    reached: Arc<tokio::sync::Notify>,
    release: Arc<tokio::sync::Notify>,
}

async fn gated_publication_github(
    State(gate): State<PublicationCancellationGate>,
    headers: HeaderMap,
    method: Method,
    uri: Uri,
    body: axum::body::Bytes,
) -> axum::response::Response {
    let reserved = gate
        .state
        .store
        .lock()
        .unwrap()
        .known(&gate.operation)
        .unwrap()
        .is_some_and(|operation| operation.status == "RESERVED");
    let boundary = if gate.after_send {
        method == Method::POST && uri.path() == gate.decisive_path
    } else {
        method == Method::GET && reserved
    };
    let block = boundary && !gate.blocked.swap(true, std::sync::atomic::Ordering::SeqCst);
    if block && !gate.after_send {
        gate.reached.notify_one();
        gate.release.notified().await;
    }
    let response = mock_github(State(gate.state.clone()), headers, method, uri, body).await;
    if block && gate.after_send {
        // The synthetic native effect exists; only its HTTP response is lost.
        gate.reached.notify_one();
        gate.release.notified().await;
    }
    response
}

async fn cancellation_app(gate: PublicationCancellationGate) -> App {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let state = gate.state.clone();
    tokio::spawn(async move {
        axum::serve(
            listener,
            Router::new()
                .fallback(any(gated_publication_github))
                .with_state(gate),
        )
        .await
        .unwrap();
    });
    App {
        policy: state.policy.clone(),
        repositories: BTreeSet::from([TEST_REPOSITORY.into()]),
        enabled: true,
        store: state.store.clone(),
        github: github::Github::mock_api(format!("http://{address}"))
            .with_test_installation(state.installation_id),
        trusted_client_ca: Arc::new(Vec::new()),
        maintenance: maintenance::Maintenance::default(),
        observed_arguments: state.observed_arguments.clone(),
    }
}

async fn typed_handler_cancellation(review: bool, after_send: bool) {
    let state = admitted();
    let (arguments, operation, decisive_path) = if review {
        outcome_v4(
            &state,
            authority_v4(vec![], Value::Null, Value::Null),
            json!({"kind":"issue","number":24}),
            json!({"kind":"git","revision":HEAD,"identities":[]}),
        );
        let args = base_args("APPROVE");
        let operation = operation_id(&state.policy.validation_names, &args);
        (
            args,
            operation,
            format!("/repos/{TEST_REPOSITORY}/pulls/25/reviews"),
        )
    } else {
        let record = decision_v4();
        crate::task_authority::validate_record(&record).unwrap();
        let operation = authority_operation(&record);
        (
            json!({"repository":TEST_REPOSITORY,"record":record}),
            operation,
            format!("/repos/{TEST_REPOSITORY}/issues/24/comments"),
        )
    };
    let gate = PublicationCancellationGate {
        state: state.clone(),
        operation: operation.clone(),
        decisive_path: decisive_path.clone(),
        after_send,
        blocked: Default::default(),
        reached: Default::default(),
        release: Default::default(),
    };
    let app = cancellation_app(gate.clone()).await;
    let worker_app = app.clone();
    let worker_arguments = arguments.clone();
    let mut worker = tokio::spawn(async move {
        let target = worker_app.target(&worker_arguments).unwrap();
        if review {
            crate::publication::publish_review(&target, &worker_arguments).await
        } else {
            crate::task_authority::publish(&target, &worker_arguments).await
        }
    });
    tokio::select! {
        result = &mut worker => panic!("typed handler returned before cancellation boundary: {result:?}"),
        reached = tokio::time::timeout(std::time::Duration::from_secs(5), gate.reached.notified()) => reached.expect("handler reached reserved HTTP await"),
    }
    assert_eq!(
        state
            .store
            .lock()
            .unwrap()
            .known(&operation)
            .unwrap()
            .unwrap()
            .status,
        "RESERVED"
    );
    let decisive_sends = || {
        state
            .requests
            .lock()
            .unwrap()
            .iter()
            .filter(|request| *request == &format!("POST {decisive_path}"))
            .count()
    };
    assert_eq!(decisive_sends(), usize::from(after_send));
    worker.abort();
    assert!(worker.await.unwrap_err().is_cancelled());
    assert_eq!(
        state
            .store
            .lock()
            .unwrap()
            .known(&operation)
            .unwrap()
            .unwrap()
            .status,
        if after_send {
            "RESERVED"
        } else {
            "RETRYABLE_FAILURE"
        }
    );
    gate.release.notify_one();
    let target = app.target(&arguments).unwrap();
    let recovered = tokio::time::timeout(std::time::Duration::from_secs(5), async {
        if review {
            crate::publication::publish_review(&target, &arguments).await
        } else {
            crate::task_authority::publish(&target, &arguments).await
        }
    })
    .await
    .expect("identical typed retry/recovery completes");
    assert_ne!(recovered["isError"], true, "{recovered}");
    // Before-send cancellation permits one new decisive send. After-send
    // cancellation recovers the existing exact native effect without another.
    assert_eq!(decisive_sends(), 1, "{recovered}");
}

#[tokio::test]
async fn current_typed_review_cancellation_refunds_only_before_decisive_http_send() {
    typed_handler_cancellation(true, false).await;
    typed_handler_cancellation(true, true).await;
}

#[tokio::test]
async fn current_typed_authority_cancellation_refunds_only_before_decisive_http_send() {
    typed_handler_cancellation(false, false).await;
    typed_handler_cancellation(false, true).await;
}

fn deadline_fixture() -> MockState {
    use std::time::Duration;
    let mut state = admitted();
    state.review_budget = Some(Duration::from_millis(1200));
    let (_, outcome) = outcome_v4(
        &state,
        authority_v4(vec![], Value::Null, Value::Null),
        json!({"kind":"pull_request","number":25}),
        json!({"kind":"git","revision":HEAD,"identities":[]}),
    );
    replace_fixture_outcome(&state, &outcome);
    state
}

fn assert_review_effects(result: &Value) -> &Value {
    let receipt = &result["structuredContent"];
    assert_eq!(receipt["review_effect"], "verified", "{result}");
    assert_eq!(receipt["check_effect"], "verified", "{result}");
    assert_eq!(receipt["review_id"], 1, "{result}");
    assert_eq!(receipt["check_run_id"], 2, "{result}");
    assert_eq!(receipt["reviewed_sha"], HEAD);
    receipt
}

#[tokio::test]
async fn v4_review_publication_and_concurrent_replay_fit_delayed_http_provider_budget() {
    use std::time::{Duration, Instant};
    let mut state = deadline_fixture();
    state.provider_delay = Duration::from_millis(22);
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let args = base_args("APPROVE");
    let start = Instant::now();
    let first = source_pr_approve(&http, &url, &args).await;
    let fresh_elapsed = start.elapsed();
    let receipt = assert_review_effects(&first["result"]);
    assert_eq!(
        first["result"]["content"][0]["text"], "PUBLISHED",
        "{first}"
    );
    assert_eq!(
        receipt["post_review_continuation"]["automatic_continuation_authorized"], true,
        "{first}"
    );
    let fresh_requests = std::mem::take(&mut *state.requests.lock().unwrap());
    assert_eq!(state.token_requests.lock().unwrap().len(), 1);
    let pr_read = format!("GET /repos/{TEST_REPOSITORY}/pulls/25");
    let issue_read = format!("GET /repos/{TEST_REPOSITORY}/issues/24");
    for endpoint in [&pr_read, &issue_read] {
        assert_eq!(
            fresh_requests.iter().filter(|r| *r == endpoint).count(),
            4,
            "{endpoint}: {fresh_requests:?}",
        );
    }

    let start = Instant::now();
    let (replay_a, replay_b) = tokio::join!(
        source_pr_approve(&http, &url, &args),
        source_pr_approve(&http, &url, &args)
    );
    let replay_elapsed = start.elapsed();
    for replay in [&replay_a, &replay_b] {
        let recovered = assert_review_effects(&replay["result"]);
        assert_eq!(recovered, receipt);
        assert_eq!(
            replay["result"]["content"][0]["text"],
            "DUPLICATE_SUPPRESSED"
        );
    }
    let replay_requests = state.requests.lock().unwrap();
    assert_eq!(
        replay_requests.iter().filter(|r| *r == &issue_read).count(),
        2
    );
    assert_eq!(state.token_requests.lock().unwrap().len(), 3);
    assert_eq!(state.reviews.lock().unwrap().len(), 1);
    assert_eq!(state.check_runs.lock().unwrap().len(), 1);
    eprintln!(
        "22 ms per provider request: fresh {fresh_elapsed:?}, {} requests, concurrent replay {replay_elapsed:?}, {} requests total",
        fresh_requests.len(), replay_requests.len(),
    );
}

#[tokio::test]
async fn v4_review_http_deadline_preserves_the_last_verified_boundary() {
    use std::time::{Duration, Instant};
    for phase in [
        "before_review_send",
        "review_send",
        "check_send_or_readback",
        "continuation",
    ] {
        let state = deadline_fixture();
        match phase {
            "before_review_send" => *state.stall_path.lock().unwrap() = Some(("/pulls/25", 2)),
            "review_send" => *state.authority_review_mode.lock().unwrap() = Some("deadline".into()),
            "check_send_or_readback" => {
                *state.authority_check_mode.lock().unwrap() = Some("deadline".into())
            }
            "continuation" => *state.stall_path.lock().unwrap() = Some(("/issues/24/comments", 4)),
            _ => unreachable!(),
        }
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let args = base_args("APPROVE");
        let operation = operation_id(&state.policy.validation_names, &args);
        let started = Instant::now();
        let reply = source_pr_approve(&http, &url, &args).await;
        assert!(started.elapsed() < Duration::from_secs(2), "{phase}");
        let result = &reply["result"];
        let receipt = &result["structuredContent"];
        let response = &result["content"][0]["text"];
        match phase {
            "before_review_send" => {
                assert_eq!(response, "REVIEW_DEADLINE_BEFORE_SEND", "{reply}");
                assert_eq!(receipt["review_effect"], "not_sent");
                assert!(state.reviews.lock().unwrap().is_empty());
                assert_eq!(
                    state
                        .store
                        .lock()
                        .unwrap()
                        .known(&operation)
                        .unwrap()
                        .unwrap()
                        .status,
                    "RETRYABLE_FAILURE"
                );
            }
            "review_send" => {
                assert_eq!(response, "PUBLICATION_UNCERTAIN", "{reply}");
                assert_eq!(receipt["review_effect"], "unverified");
                assert_eq!(state.reviews.lock().unwrap().len(), 1);
                assert!(state.check_runs.lock().unwrap().is_empty());
            }
            "check_send_or_readback" => {
                assert_eq!(response, "CHECK_DEADLINE_EXCEEDED", "{reply}");
                assert_eq!(receipt["review_id"], 1);
                assert_eq!(receipt["check_effect"], "unverified");
                assert_eq!(state.check_runs.lock().unwrap().len(), 1);
            }
            "continuation" => {
                assert_eq!(response, "PUBLISHED", "{reply}");
                assert_review_effects(result);
                let continuation = &receipt["post_review_continuation"];
                assert_eq!(continuation["automatic_continuation_authorized"], false);
                assert_eq!(continuation["error_code"], "CONTINUATION_DEADLINE_EXCEEDED");
            }
            _ => unreachable!(),
        }
        if phase != "continuation" {
            assert_eq!(receipt["diagnostics"]["phase"], phase);
            assert!(receipt["post_review_continuation"].is_null());
        }
        let recovered = source_pr_approve(&http, &url, &args).await;
        let expected = if phase == "before_review_send" {
            "PUBLISHED"
        } else {
            "DUPLICATE_SUPPRESSED"
        };
        assert_eq!(
            recovered["result"]["content"][0]["text"], expected,
            "{phase}: {recovered}"
        );
        assert_eq!(
            assert_review_effects(&recovered["result"])["post_review_continuation"]
                ["automatic_continuation_authorized"],
            true
        );
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
        assert_eq!(state.check_runs.lock().unwrap().len(), 1);
        assert_eq!(
            state.check_runs.lock().unwrap()[0]["external_id"],
            operation
        );
    }
}

#[tokio::test]
async fn v4_review_recovery_reports_closed_merged_or_moved_effects_without_new_mutation() {
    for (state_value, merged, head, code) in [
        ("closed", false, HEAD, "PR_NOT_OPEN"),
        ("closed", true, HEAD, "PR_MERGED"),
        (
            "open",
            false,
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            "STALE_HEAD",
        ),
    ] {
        let state = deadline_fixture();
        let (http, url) = client_with_state(true, None, state.clone()).await;
        let args = base_args("APPROVE");
        let first = source_pr_approve(&http, &url, &args).await;
        assert_review_effects(&first["result"]);
        let mut pr = live_pr();
        pr["state"] = json!(state_value);
        pr["merged"] = json!(merged);
        pr["head"]["sha"] = json!(head);
        *state.pr.lock().unwrap() = Some(pr);
        let request_count = state.requests.lock().unwrap().len();

        let replay = source_pr_approve(&http, &url, &args).await;
        let receipt = assert_review_effects(&replay["result"]);
        assert_eq!(replay["result"]["content"][0]["text"], code);
        assert_eq!(
            receipt["post_review_continuation"]["automatic_continuation_authorized"],
            false
        );
        assert_eq!(receipt["post_review_continuation"]["error_code"], code);

        // A missing historical Check cannot be recreated against a stale target.
        state.check_runs.lock().unwrap().clear();
        let partial = source_pr_approve(&http, &url, &args).await;
        assert_eq!(partial["result"]["content"][0]["text"], code);
        assert_eq!(
            partial["result"]["structuredContent"]["review_effect"],
            "verified"
        );
        assert_eq!(
            partial["result"]["structuredContent"]["check_effect"],
            "unverified"
        );
        assert!(state.requests.lock().unwrap()[request_count..]
            .iter()
            .all(|request| !request.starts_with("POST /repos/")));
        assert_eq!(state.reviews.lock().unwrap().len(), 1);
        assert!(state.check_runs.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn v4_review_replay_preserves_unknown_decisive_send_without_retrying_it() {
    let state = deadline_fixture();
    *state.authority_review_mode.lock().unwrap() = Some("missing".into());
    let (http, url) = client_with_state(true, None, state.clone()).await;
    let args = base_args("APPROVE");
    let first = source_pr_approve(&http, &url, &args).await;
    assert_eq!(first["result"]["isError"], true, "{first}");
    assert_eq!(
        first["result"]["structuredContent"]["diagnostics"]["safe_to_retry"], false,
        "{first}"
    );
    let (a, b) = tokio::join!(
        source_pr_approve(&http, &url, &args),
        source_pr_approve(&http, &url, &args),
    );
    for reply in [a, b] {
        assert_eq!(
            reply["result"]["content"][0]["text"],
            "PUBLICATION_UNCERTAIN"
        );
        let receipt = &reply["result"]["structuredContent"];
        assert_eq!(receipt["review_effect"], "unverified");
        assert!(receipt["post_review_continuation"].is_null());
    }
    let requests = state.requests.lock().unwrap();
    let review_post = format!("POST /repos/{TEST_REPOSITORY}/pulls/25/reviews");
    assert_eq!(
        requests
            .iter()
            .filter(|request| **request == review_post)
            .count(),
        1
    );
    assert!(state.reviews.lock().unwrap().is_empty());
    assert!(state.check_runs.lock().unwrap().is_empty());
}

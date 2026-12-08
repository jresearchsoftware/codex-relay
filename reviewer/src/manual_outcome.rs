//! A narrow mTLS-authenticated handoff to the protected Writer capability.
//! No caller can choose a program, configuration, credential or Writer operation.
use crate::*;
use std::process::Stdio;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

const MAX_INPUT: usize = 60_000;
const MAX_RECEIPT: usize = 32 * 1024;

async fn helper_stderr(
    mut stderr: tokio::process::ChildStderr,
    args: &Value,
) -> Result<(), &'static str> {
    struct Captured {
        bytes: Vec<u8>,
        truncated: bool,
        identity: String,
    }
    impl Drop for Captured {
        fn drop(&mut self) {
            if !self.bytes.is_empty() || self.truncated {
                crate::diagnostics::record(
                    "WRITER_HELPER_STDERR",
                    "writer-helper-stderr",
                    &format!(
                        "{} stderr_truncated={} stderr={}",
                        self.identity,
                        self.truncated,
                        String::from_utf8_lossy(&self.bytes)
                    ),
                );
            }
        }
    }
    // Drain concurrently with stdout to preserve the helper's pipe behavior.
    // Drop records the captured prefix even when the outer deadline cancels it.
    let mut captured = Captured {
        bytes: Vec::new(),
        truncated: false,
        identity: format!(
            "repository={} task={} run_id={}",
            args["repository"], args["task"], args["run_id"]
        ),
    };
    let mut chunk = [0; 4096];
    loop {
        let count = stderr
            .read(&mut chunk)
            .await
            .map_err(|error| crate::diagnostics::failure("WRITER_RECEIPT_UNAVAILABLE", error))?;
        if count == 0 {
            break;
        }
        let retained = count.min(4096 - captured.bytes.len());
        captured.bytes.extend_from_slice(&chunk[..retained]);
        captured.truncated |= retained < count;
    }
    Ok(())
}

// Start all three pipe operations together. A helper may write diagnostics or
// reject its request before consuming stdin, including a request larger than a
// pipe's capacity. Keep draining excess output so it cannot mask exit evidence.
async fn helper_io(
    mut child: tokio::process::Child,
    args: &Value,
) -> Result<(Vec<u8>, std::process::ExitStatus), &'static str> {
    let mut stdin = child.stdin.take().ok_or("WRITER_CAPABILITY_UNAVAILABLE")?;
    let mut stdout = child.stdout.take().ok_or("WRITER_CAPABILITY_UNAVAILABLE")?;
    let stderr = child.stderr.take().ok_or("WRITER_CAPABILITY_UNAVAILABLE")?;
    let request = serde_json::to_vec(args)
        .map_err(|error| crate::diagnostics::failure("INVALID_MANUAL_OUTCOME", error))?;
    let input =
        async move {
            stdin.write_all(&request).await.map_err(|error| {
                crate::diagnostics::failure("WRITER_CAPABILITY_UNAVAILABLE", error)
            })?;
            stdin.shutdown().await.map_err(|error| {
                crate::diagnostics::failure("WRITER_CAPABILITY_UNAVAILABLE", error)
            })
        };
    let output = async move {
        let mut bytes = Vec::new();
        let mut chunk = [0; 4096];
        loop {
            let count = stdout.read(&mut chunk).await.map_err(|error| {
                crate::diagnostics::failure("WRITER_RECEIPT_UNAVAILABLE", error)
            })?;
            if count == 0 {
                break;
            }
            let retained = count.min((MAX_RECEIPT + 1) - bytes.len());
            let was_oversized = bytes.len() > MAX_RECEIPT;
            bytes.extend_from_slice(&chunk[..retained]);
            if !was_oversized && bytes.len() > MAX_RECEIPT {
                crate::diagnostics::record("WRITER_RECEIPT_TOO_LARGE", "writer-helper-stdout", "Writer helper receipt exceeded the bounded capture; excess output is drained and omitted");
            }
        }
        if bytes.len() > MAX_RECEIPT {
            Err("WRITER_RECEIPT_TOO_LARGE")
        } else {
            Ok(bytes)
        }
    };
    let status = async {
        let status = child
            .wait()
            .await
            .map_err(|error| crate::diagnostics::failure("WRITER_RECEIPT_UNAVAILABLE", error))?;
        if !status.success() {
            crate::diagnostics::record(
                "WRITER_RECEIPT_UNAVAILABLE",
                "writer-helper-exit",
                &format!(
                    "task={} run_id={} status={status}",
                    args["task"], args["run_id"]
                ),
            );
        }
        Ok::<_, &'static str>(status)
    };
    let (input, output, diagnostic, status) =
        tokio::join!(input, output, helper_stderr(stderr, args), status);
    input?;
    diagnostic?;
    Ok((output?, status?))
}

pub(crate) fn tool(repositories: &BTreeSet<String>) -> Value {
    json!({"name":"submit_manual_outcome",
        "description":"Submit the result of an already admitted manual Codex attempt directly to trusted Writer. Writer validates binding and publishes or recovers one canonical Writer Bot Outcome. This is a claim submission, not independent acceptance; it never starts Codex, merges, or closes an Issue.",
        "inputSchema":{"type":"object","additionalProperties":false,"required":["repository","task","run_id","result"],"properties":{
            "repository":repository_schema(repositories),
            "task":{"type":"integer","minimum":1,"maximum":9007199254740991_u64},
            "run_id":{"type":"integer","minimum":1,"maximum":9007199254740991_u64},
            "result":{"type":"object"}}},
        "annotations":{"readOnlyHint":false,"destructiveHint":true,"idempotentHint":true,"openWorldHint":true}})
}

pub(crate) fn valid_input(
    repositories: &BTreeSet<String>,
    args: &Value,
) -> Result<(), &'static str> {
    let object = args.as_object().ok_or("INVALID_MANUAL_OUTCOME")?;
    if object.len() != 4
        || !["repository", "task", "run_id", "result"]
            .iter()
            .all(|key| object.contains_key(*key))
    {
        return Err("INVALID_MANUAL_OUTCOME");
    }
    if args["repository"]
        .as_str()
        .is_none_or(|repo| !repositories.contains(repo))
    {
        return Err("REPOSITORY_NOT_ALLOWED");
    }
    if args["task"]
        .as_u64()
        .is_none_or(|task| task == 0 || task > 9_007_199_254_740_991)
        || args["run_id"]
            .as_u64()
            .is_none_or(|run| run == 0 || run > 9_007_199_254_740_991)
        || args["result"]
            .as_object()
            .is_none_or(|result| result.is_empty())
        || args["result"]["status"] == "delivered"
    {
        return Err("INVALID_MANUAL_OUTCOME");
    }
    if serde_json::to_vec(args).map_or(true, |bytes| bytes.len() > MAX_INPUT) {
        return Err("MANUAL_OUTCOME_TOO_LARGE");
    }
    Ok(())
}

fn receipt(args: &Value, writer_actor: &str, bytes: &[u8]) -> Result<Value, &'static str> {
    let response = serde_json::from_slice::<strict_json::StrictJson>(bytes)
        .map_err(|error| crate::diagnostics::failure("WRITER_RECEIPT_INVALID", error))?
        .0;
    // Never return root helper diagnostics, raw output or caller-selected URLs.
    if let Some(code) = response["error_code"].as_str().filter(|code| {
        !code.is_empty()
            && code.len() <= 100
            && code
                .bytes()
                .all(|ch| ch.is_ascii_uppercase() || ch.is_ascii_digit() || ch == b'_')
    }) {
        return Ok(task_authority::error(code));
    }
    let status = response["status"]
        .as_str()
        .filter(|status| ["PUBLISHED", "RECOVERED", "DUPLICATE_SUPPRESSED"].contains(status))
        .ok_or("WRITER_RECEIPT_INVALID")?;
    let outcome = &response["outcome"];
    let native_id = outcome["id"]
        .as_u64()
        .filter(|id| *id > 0 && *id <= 9_007_199_254_740_991)
        .ok_or("WRITER_RECEIPT_INVALID")?;
    let parent = &outcome["parent"];
    let number = parent["number"]
        .as_u64()
        .filter(|id| *id > 0 && *id <= 9_007_199_254_740_991)
        .ok_or("WRITER_RECEIPT_INVALID")?;
    let segment = match parent["kind"].as_str() {
        Some("issue") if parent["number"] == args["task"] => "issues",
        Some("pull_request") => "pull",
        _ => return Err("WRITER_RECEIPT_INVALID"),
    };
    let expected_url = format!(
        "https://github.com/{}/{segment}/{number}#issuecomment-{native_id}",
        args["repository"].as_str().unwrap()
    );
    if response["repository"] != args["repository"]
        || response["task"] != args["task"]
        || response["run_id"] != args["run_id"]
        || response["writer_actor"] != writer_actor
        || outcome["parent"] != args["result"]["parent"]
        || outcome["url"] != expected_url
        || outcome["sha256"]
            .as_str()
            .is_none_or(|hash| !is_lower_hex(hash, 64))
    {
        return Err("WRITER_RECEIPT_INVALID");
    }
    Ok(
        json!({"content":[{"type":"text","text":status}],"structuredContent":{
        "status":status,"repository":args["repository"],"task":args["task"],"run_id":args["run_id"],
        "outcome":{"id":native_id,"url":expected_url,"sha256":outcome["sha256"],"parent":{"kind":parent["kind"],"number":number}},
        "writer_actor":writer_actor,"independent_acceptance":false,"merge_performed":false,"issue_closure_performed":false}}),
    )
}

#[tracing::instrument(skip_all, fields(repository = app.repository, task = ?args["task"], run_id = ?args["run_id"]))]
pub(crate) async fn submit(app: &RepositoryTarget<'_>, args: &Value) -> Value {
    if !app.policy.manual_outcome_enabled {
        return task_authority::error("MANUAL_OUTCOME_CAPABILITY_DISABLED");
    }
    let operation = async {
        let child = tokio::process::Command::new(&app.policy.manual_outcome_client_path)
            .env_clear()
            .env("PATH", "/usr/bin:/bin")
            .current_dir("/")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|error| crate::diagnostics::failure("WRITER_CAPABILITY_UNAVAILABLE", error))?;
        let (bytes, status) = helper_io(child, args).await?;
        // A nonzero helper exit can still carry a bounded public error code.
        let result = receipt(args, &app.policy.writer_actor, &bytes).map_err(|code| {
            crate::diagnostics::record(
                code,
                "writer-helper-receipt",
                &String::from_utf8_lossy(&bytes),
            );
            code
        })?;
        if result["isError"] == true {
            crate::diagnostics::record(
                "WRITER_RECEIPT_REJECTED",
                "writer-helper-receipt",
                &String::from_utf8_lossy(&bytes),
            );
        }
        if !status.success() && result["isError"] != true {
            return Err("WRITER_RECEIPT_UNAVAILABLE");
        }
        Ok(result)
    };
    match tokio::time::timeout(std::time::Duration::from_secs(60), operation).await {
        Ok(Ok(result)) => result,
        Ok(Err(code)) => task_authority::error(code),
        Err(error) => task_authority::error(crate::diagnostics::failure(
            "WRITER_CAPABILITY_TIMEOUT",
            error,
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn helper_diagnostics_before_reading_a_large_request_do_not_deadlock() {
        use tracing::instrument::WithSubscriber;
        let child = tokio::process::Command::new("python3")
            .args(["-c", "import sys; sys.stderr.write('native helper startup; token=private-helper-value; ' + 'x' * 131072); sys.stderr.flush(); sys.stdin.buffer.read(); print('{\"error_code\":\"WRITER_REJECTED\"}'); sys.exit(7)"])
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
            .kill_on_drop(true).spawn().unwrap();
        let mut args = input();
        args["result"]["summary"] = json!("x".repeat(50_000));
        valid_input(
            &BTreeSet::from(["example-org/sample-project".into()]),
            &args,
        )
        .unwrap();
        let (subscriber, journal) = crate::diagnostics::capture();
        let (bytes, status) = tokio::time::timeout(
            std::time::Duration::from_secs(5),
            helper_io(child, &args).with_subscriber(subscriber),
        )
        .await
        .expect("helper pipe deadlock")
        .unwrap();
        assert_eq!(status.code(), Some(7));
        assert_eq!(
            receipt(&args, "writer[bot]", &bytes).unwrap()["content"][0]["text"],
            "WRITER_REJECTED"
        );
        let journal = String::from_utf8(journal.lock().unwrap().clone()).unwrap();
        assert!(journal.contains("native helper startup"), "{journal}");
        assert!(journal.contains("writer-helper-exit"), "{journal}");
        assert!(journal.contains("stderr_truncated=true"), "{journal}");
        assert!(!journal.contains("private-helper-value"), "{journal}");
    }

    #[tokio::test]
    async fn oversized_helper_stdout_preserves_rejection_and_exit_evidence() {
        use tracing::instrument::WithSubscriber;
        let child = tokio::process::Command::new("python3")
            .args(["-c", "import sys; sys.stdin.buffer.read(); sys.stderr.write('original helper failure'); sys.stdout.write('x' * 131072); sys.exit(9)"])
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
            .kill_on_drop(true).spawn().unwrap();
        let (subscriber, journal) = crate::diagnostics::capture();
        let args = input();
        let result = tokio::time::timeout(
            std::time::Duration::from_secs(5),
            helper_io(child, &args).with_subscriber(subscriber),
        )
        .await
        .expect("helper stdout deadlock");
        assert_eq!(result.unwrap_err(), "WRITER_RECEIPT_TOO_LARGE");
        let journal = String::from_utf8(journal.lock().unwrap().clone()).unwrap();
        assert!(journal.contains("WRITER_RECEIPT_TOO_LARGE"), "{journal}");
        assert!(journal.contains("original helper failure"), "{journal}");
        assert!(journal.contains("exit status: 9"), "{journal}");
    }

    #[tokio::test]
    async fn helper_stderr_is_retained_on_cancellation_and_stays_out_of_public_error() {
        let mut child = tokio::process::Command::new("sh")
            .args([
                "-c",
                "printf 'native helper EPIPE; token=private-helper-value\\n' >&2; printf ready; read value",
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .unwrap();
        // Observe the write before testing cancellation, so CPU contention
        // cannot make the deadline fire before the fixture has emitted stderr.
        let mut ready = [0; 5];
        child
            .stdout
            .take()
            .unwrap()
            .read_exact(&mut ready)
            .await
            .unwrap();
        assert_eq!(&ready, b"ready");
        let (subscriber, journal) = crate::diagnostics::capture();
        let _subscriber = tracing::subscriber::set_default(subscriber);
        assert!(tokio::time::timeout(
            std::time::Duration::from_millis(100),
            helper_stderr(child.stderr.take().unwrap(), &input())
        )
        .await
        .is_err());
        let journal = String::from_utf8(journal.lock().unwrap().clone()).unwrap();
        assert!(journal.contains("native helper EPIPE"), "{journal}");
        assert!(journal.contains("run_id=10"));
        assert!(!journal.contains("private-helper-value"));
        let public = task_authority::error("WRITER_CAPABILITY_TIMEOUT").to_string();
        assert!(!public.contains("native helper"));
    }

    fn input() -> Value {
        json!({"repository":"example-org/sample-project","task":24,"run_id":10,"result":{"parent":{"kind":"issue","number":24},"summary":"Bounded result"}})
    }
    #[test]
    fn bounded_submission_rejects_transport_and_identity_overrides() {
        let repositories = BTreeSet::from(["example-org/sample-project".into()]);
        valid_input(&repositories, &input()).unwrap();
        for key in [
            "command",
            "config",
            "credential",
            "operation",
            "owner_authorization",
        ] {
            let mut args = input();
            args[key] = json!("caller-selected");
            assert_eq!(
                valid_input(&repositories, &args),
                Err("INVALID_MANUAL_OUTCOME")
            );
        }
        for run in [
            json!(0),
            json!("run-10"),
            json!(-1),
            json!(1.5),
            Value::Null,
        ] {
            let mut args = input();
            args["run_id"] = json!(run);
            assert_eq!(
                valid_input(&repositories, &args),
                Err("INVALID_MANUAL_OUTCOME")
            );
        }
        let mut args = input();
        args["result"] = json!({"summary":"x".repeat(MAX_INPUT)});
        assert_eq!(
            valid_input(&repositories, &args),
            Err("MANUAL_OUTCOME_TOO_LARGE")
        );
    }
    #[test]
    fn only_exact_public_writer_receipt_is_exposed() {
        let args = input();
        let public = json!({"status":"PUBLISHED","repository":args["repository"],"task":24,"run_id":10,"writer_actor":"writer[bot]",
            "outcome":{"id":99,"url":"https://github.com/example-org/sample-project/issues/24#issuecomment-99","sha256":"a".repeat(64),"parent":{"kind":"issue","number":24}},"protected_diagnostic":"private"});
        let result = receipt(&args, "writer[bot]", &serde_json::to_vec(&public).unwrap()).unwrap();
        assert!(!result.to_string().contains("private"));
        assert_eq!(result["structuredContent"]["independent_acceptance"], false);
        for key in ["repository", "run_id", "writer_actor"] {
            let mut invalid = public.clone();
            invalid[key] = json!("unexpected");
            assert_eq!(
                receipt(&args, "writer[bot]", &serde_json::to_vec(&invalid).unwrap()),
                Err("WRITER_RECEIPT_INVALID")
            );
        }
        let mut wrong_parent = public.clone();
        wrong_parent["outcome"]["parent"] = json!({"kind":"pull_request","number":25});
        wrong_parent["outcome"]["url"] =
            json!("https://github.com/example-org/sample-project/pull/25#issuecomment-99");
        assert_eq!(
            receipt(
                &args,
                "writer[bot]",
                &serde_json::to_vec(&wrong_parent).unwrap()
            ),
            Err("WRITER_RECEIPT_INVALID")
        );
        let error = receipt(
            &args,
            "writer[bot]",
            br#"{"error_code":"MANUAL_OUTCOME_BINDING_INVALID","private":"secret"}"#,
        )
        .unwrap();
        assert!(!error.to_string().contains("secret"));
        for code in [
            "MANUAL_PR_TARGET_MISMATCH",
            "MANUAL_PR_REPOSITORY_MISMATCH",
            "MANUAL_PR_TASK_MISMATCH",
            "MANUAL_PR_BRANCH_MISMATCH",
            "MANUAL_PR_BASE_MISMATCH",
            "MANUAL_PR_HEAD_MISMATCH",
        ] {
            let bytes = serde_json::to_vec(&json!({"error_code":code,"private":"secret"})).unwrap();
            let error = receipt(&args, "writer[bot]", &bytes).unwrap();
            assert_eq!(error["structuredContent"]["error_code"], code);
            assert!(
                error["structuredContent"]["guidance"]
                    .as_str()
                    .unwrap()
                    .len()
                    > 30
            );
            assert!(!error.to_string().contains("secret"));
        }
    }

    #[test]
    fn public_receipt_status_is_publication_only() {
        let args = input();
        let mut public = json!({"repository":args["repository"],"task":24,"run_id":10,"writer_actor":"writer[bot]",
            "outcome":{"id":99,"url":"https://github.com/example-org/sample-project/issues/24#issuecomment-99","sha256":"a".repeat(64),"parent":{"kind":"issue","number":24}}});
        for status in ["PUBLISHED", "RECOVERED", "DUPLICATE_SUPPRESSED"] {
            public["status"] = json!(status);
            let result =
                receipt(&args, "writer[bot]", &serde_json::to_vec(&public).unwrap()).unwrap();
            assert_eq!(result["structuredContent"]["status"], status);
            assert!(result["structuredContent"]
                .get("execution_status")
                .is_none());
        }
        for status in [
            "IMPLEMENTED",
            "IMPLEMENTED_PENDING_FRESH_REVIEW",
            "BLOCKED",
            "APPROVE",
            "PASS",
            "published",
            "",
        ] {
            public["status"] = json!(status);
            assert_eq!(
                receipt(&args, "writer[bot]", &serde_json::to_vec(&public).unwrap()),
                Err("WRITER_RECEIPT_INVALID")
            );
        }
    }

    #[test]
    fn large_complete_v3_and_v4_claims_fit_without_truncation() {
        let fixture: Value = serde_json::from_str(include_str!(
            "../../contracts/fixtures/publication-rendering.json"
        ))
        .unwrap();
        let repositories = BTreeSet::from(["example-org/sample-project".into()]);
        for version in ["3.0", "4.0"] {
            let mut record = fixture["cases"]
                .as_array()
                .unwrap()
                .iter()
                .find(|case| {
                    case["record"]["kind"] == "outcome"
                        && case["record"]["schema_version"] == version
                })
                .unwrap()["record"]
                .clone();
            record["limitations"] = json!(vec!["x".repeat(3000); 18]);
            task_authority::validate_record(&record).unwrap();
            let args = json!({"repository":record["repository"],"task":record["task"],"run_id":10,"result":record});
            let bytes = serde_json::to_vec(&args).unwrap();
            assert!(bytes.len() > 54_000 && bytes.len() < MAX_INPUT);
            valid_input(&repositories, &args).unwrap();
            assert_eq!(
                serde_json::from_slice::<Value>(&bytes).unwrap()["result"]["limitations"],
                args["result"]["limitations"]
            );
        }
    }
}

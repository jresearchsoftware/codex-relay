# Apply compatibility fixture provenance

All repository names, revisions, actors and configuration values used by the
fixtures are public-safe examples. No private receiver configuration is copied.

- `deployment-v4.yml` is the exact public projection from Relay
  `e75fe9a1bee20cdac82d573949ad0d89afbb4c42`, using that revision's
  `deploy/example.json`, normalized with its own `config.loads`, with
  `environment.localApply` set to `source=git`, repository `example/private`,
  configPath `prod/relay.json` and poolReservation `same-run-v1`.
  `workflow_projection.render_deployment(config, 'a' * 40, source,
  component_aware=True)` produces the stored text. Its final blank separator
  line is omitted to satisfy source whitespace checks; the blob-boundary replay
  restores that final newline before hashing. The fixture retains the
  original component/full-required jobs and observer. It is not a private
  deployed workflow or a promise to maintain the historical product.
- `owner-helper-v4.j2` is the exact owner wrapper template from that same e75
  Git object. `owner-helper-native-pre-receipt.j2` is the exact corresponding
  template at independently accepted Native
  `ea2e041f6b25cffd7d6ac17ec56da446d85493b1`.
- `owner-lifecycle-result-v1.json` is a synthetic positive schema example, not
  an attestation of an installation. Tests serialize it compactly on the wire
  and bind its run/attempt/repository/action to modeled GitHub context.

The tests execute frozen argument/consumer boundaries and the current helper's
receipt construction with isolated installed/API I/O. Historical same-run
workflow-blob checking is replayed through its retained Git-intent boundary;
this does not execute a historical full host upgrade. Actual recovery proof is
credited separately to the accepted #415 review linked in the operator contract.

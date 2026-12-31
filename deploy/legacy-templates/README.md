# Frozen ingress compatibility

`codex-relay-docker-c0e0b5c.conf.j2` preserves the exact Docker nginx template
from accepted source `c0e0b5ce3f52a311f473eca3a9f8694eb75c23f8`, at
`deploy/ansible/roles/relay_docker_nginx/templates/codex-relay-docker.conf.j2`.
Its Git blob is `121a00a16d213f9941ed7d9129bd57ea0f519ddf`; its SHA-256 is
`2d2fd7096c561630d29421a3f885b5b3ca38d7662b04a8c621ad800712c0f030`.

Native transition completion uses this one bundled shape only for the Docker
namespace fragment, with the original full-template placeholder comparison.
The original release's template remains accepted. System nginx has no historical
fallback. Unknown shapes refuse before removal; namespace/file checks and
validation, reload and restoration retain their existing owners.

The selected Git archive carries this file with the verified product source;
retirement performs no host history lookup. This is withdrawal compatibility,
not an ingress installation template. Preserve these historical bytes.

# MIG-004 — local legacy installation discovery

Initial Aurzola Linux adapter. Inspect conventional per-user .europa and
.aurzola locations, root wallet.dat and known wallet subdirectory layout,
config-file presence and first block-file presence. No wallet or config
contents are read. No files created, copied, opened as databases or modified.
An explicitly supplied absolute legacy root supports non-default installations.
Do not search unrelated directories or infer ownership from file names.

    python3 -m migration discover --coin aurzola

The report is local and contains filesystem paths; do not publish it.
Candidates are hints, not verified wallet identities or proof of complete
block archives, offline databases or safe migration. Symlink locations are
reported rather than traversed at the inspected paths. Discovery assumes a
trusted local home/explicit root and is not a security boundary against
concurrent changes. Before any migration, use verified closed backups and
native conversion/reconciliation. Never copy legacy configuration wholesale;
a separate allowlisted configuration migration design remains open.

Synthetic tests added; execution and actual legacy host qualification remain
open. No automatic deployment. GUI presentation deferred.

# MIG-001 — native wallet database conversion foundation

The module orchestrates native BDB-to-descriptor-SQLite conversion rather
than implementing private key conversion itself. The Aurzola RPC and Qt
native migration paths were inspected at ac8a0d669d12851ed2d53da2cdd14b5813d6f27b.

Linux/Python 3.10+ experimental tooling. Use a trusted local user and private
workspace; source must be a verified offline backup or cleanly closed wallet.
The confirmation flag is an operator assertion, not an automatic database
lock check. Never copy an active database. No upload, automatic installation,
production wallet replacement or spending.

    python3 -m unittest discover -s tests
    python3 -m migration stage --source /path/to/offline-backup.dat --workspace /private/new-workspace --confirm-offline-backup
    python3 -m migration convert --coin aurzola --workspace /private/new-workspace --daemon /path/to/verified/aurzolad

Add --encrypted for a local passphrase prompt. Native conversion receives the
passphrase via isolated loopback RPC, not command-line arguments or files.
Python strings cannot guarantee memory erasure; GUI integration should use
native SecureString and native wallet loader. Never upload evidence or logs.

The source copy, native backup, migrated wallets (including watch-only and
solvables), integrity checks and local evidence are preserved. Failure leaves
the workspace intact; retry using a fresh workspace. Structural success is
not wallet balance, ownership or spendability qualification.

The initial adapter is Aurzola only. Shared staging is currency neutral.
Future currency adapters must verify genesis, address/key semantics, native
conversion compatibility and legacy wallet format. Historical block/chainstate
databases are not converted by copying them: use independently validated replay
or rebuild. Full configuration migration and GUI integration remain open.

Before production approval independently compare legacy/modern historical
transaction IDs, owned scripts, UTXOs, mature/immature credits, encryption and
signing capability at a common canonical tip. Verify recovery and rollback.
Preserve original wallet and installation; require explicit deployment consent.
No change to genesis, monetary policy, network rules or balances is authorised.

## B-tree version 10 compatibility

When the native reader rejects a historical version-10 wallet from Berkeley DB
6.2, use the separate offline record bridge documented in
[MIG-003](BDB-V10-COMPATIBILITY.md). Its version-9 compatibility copy feeds
this same native descriptor SQLite conversion path. The historical Hopium
same-tip conversion and reconciliation have passed; the limits of the
qualification and private operator procedure are documented there.

# MIG-003 — offline Berkeley DB B-tree version compatibility

## Purpose

Some historical wallets, including Hopium, were created using Berkeley DB
6.2 and have B-tree metadata version 10. The existing modern native
Berkeley RO wallet reader only accepts B-tree version 9. Do not relax that
reader, replace the native descriptor migration, change wallet record
serialization, or introduce a permanent BDB 6.2 dependency into a coin.

Use the optional, currency-neutral, offline record bridge at source revision
`8f52c119eea48044e52947f01b9d561c4dc582a9` on
`development/database-conversion-v1`. Its output is a disposable BDB version
9 compatibility copy, not a replacement production wallet. The final format
remains the existing native descriptor SQLite wallet.

## Qualified operator-local procedure

1. Use a private, access-restricted workspace on the machine holding the wallet.
   Preserve the original and independent application-created consistent backups.
   Check the source SHA-256 against its pre-recorded value. Never copy an active
   wallet, use a live data directory, or overwrite an existing file.
2. Build the same `migration/bdb_record_bridge.c` source with the locally
   provisioned Berkeley DB 6.2.38 static library for the version-10 reader,
   and with Berkeley DB 5.3.28 headers and library for the version-9 reader
   and writer. Verify each runtime library version. Do not publish the
   BDB 6.2-linked binary or redistribute the historical library.
3. On the wallet host only, check the disposable source with `file` and
   `bdb62-read verify SOURCE`. Use an empty private output directory
   and a destination filename which does not exist. Disable core dumps.
4. With `set -Eeuo pipefail` and `umask 077`, run the following with absolute
   paths in that private workspace. Do not run either record reader without
   its intended local pipe. The program rejects non-FIFO stream endpoints,
   but the operator must ensure an anonymous local pipe rather than a named
   pipe, remote stream or external process.
   
   ```bash
   ./bdb62-read records "$SOURCE" | ./bdb53-write records "$DEST"
   ./bdb53-read verify "$DEST"
   ./bdb62-read records "$SOURCE" | sha256sum > source-records.sha256
   ./bdb53-read records "$DEST" | sha256sum > converted-records.sha256
   cmp source-records.sha256 converted-records.sha256
   ```

   The recorded hashes cover the complete ordered length-prefixed opaque
   key/value streams. No plaintext record dump is created. Verify both
   record counts, both database checks, the metadata version of the output,
   the matching ordered record stream hashes, and unchanged original
   checksums. Abort on any discrepancy or interrupted operation; retain
   evidence privately and start again in a new workspace from the original.
5. Feed only a separate verified copy of the compatible database into the
   existing native `migratewallet` path on a private network-disabled node
   at the same canonical tip as the original wallet baseline. Do not
   install or modify the live wallet. Verify SQLite and descriptors, all
   captured transaction IDs, observed address ownership, available outpoint
   identities and script/amounts, balance classification, and reopen.
   Preserve any companion watch-only/solvables wallets and explicitly
   reconcile them if present. Check both original backup checksums again.

## Evidence — 17 December 2026

An actual historical Hopium backup was verified by Berkeley DB 6.2.38, copied
with the opaque bridge into a B-tree version 9 database using Berkeley DB
5.3.28, and verified independently. All ordered database records matched
byte-for-byte by digest; both database checks and the source checksum passed.
A separate compatible copy then successfully migrated using the unchanged
Asveru native production binaries at
`016829a254eaf9bb6c4545c2de891fd8c48fd727` (test-only corrective source
`4ca6bb491a8345b2e99f66f28a44ca317e19125d`).

At the same validated historical tip, the exact captured wallet transaction
IDs, available UTXOs (outpoint, amount and script), observed address
ownership, available balance, combined immature mining and staking credit,
and unconfirmed balance all reconciled. Descriptor SQLite backup and wallet
reopen passed; the two historical backups remained unchanged. Network
isolation remained enabled. Private wallet files, paths, wallet fingerprints,
addresses and amounts are retained only by the operator.

## Scope and limits

This is evidence for the version-10-to-9 compatibility stage and subsequent
same-tip historical wallet migration on one real Hopium wallet. It is not a
claim of universal wallet support or production release approval. Encrypted
and companion-wallet cases, adverse/interrupted input, signing authority,
exhaustive unused-script inventory and independent restore from the SQLite
backup are not established by this run. Do not claim a repeat qualification
of those areas. Apply the common reconciliation contract and relevant
coin-specific checks before release; preserve the original. No changes to
a coin's native wallet, consensus, crypto parameters or network rules are
required by this bridge.

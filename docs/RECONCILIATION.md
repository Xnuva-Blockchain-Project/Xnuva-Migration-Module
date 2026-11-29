# MIG-002 — independent reconciliation contract

The comparison implementation accepts two private schema-1 JSON inventories
collected independently from the legacy and modern nodes at the same
canonical tip. No real wallet or key data is in this repository.

Fields: genesis, tip (64-character lowercase hex), height, complete (true),
scanning (false), txids (unique), owned_script_hashes (SHA-256 hashes of
canonical raw scripts), utxos (txid, vout, atomic, category, script_hash,
spendable), balances_atomic (mature, immature, unconfirmed, watchonly).
Amounts are exact integer atomic units, not floating point.

A currency-specific collector must exhaustively enumerate the owned scripts
and historical transactions and classify UTXOs, including immature and
watch-only outputs. Do not use a default limited listtransactions page as
the entire history. The completeness flag is a collector assertion, not
proof. Map all migrated companion wallets to one deduplicated ownership
inventory, preserving original watch-only/solvable status. Existing
spendability differences or newly generated change/keypool scripts require
explicit review; a mismatch must never be suppressed just to pass.

The strict baseline compares counts and outpoint content and does not
publish addresses, hashes, monetary values or keys in its output report.
Identical aggregate balances alone do not prove ownership preservation.
Collect signing evidence separately using a non-broadcast qualification
method; a match does not authorise production migration.

Collectors, actual native conversion execution, encrypted wallet fixtures,
GUI migration assistant, chain replay and rollback qualification remain
outstanding. Use disposable copies, and retain the offline original.

# MIG-003 — native blockchain recovery

Wallet conversion and chainstate recovery are distinct. This first Aurzola
adapter stages a complete, cleanly closed legacy or modern blocks directory,
copies only contiguous blkNNNNN.dat files and the optional eight-byte XOR
key, preserves a checksum-protected copy, and rebuilds the working block
index, UTXO chainstate and txindex using the native node with networking
and wallet disabled. It does not import LevelDB indexes, undo files,
configuration, peer databases or wallets. Pruned/incomplete history requires
fresh network sync or a separately qualified complete archive.

Source inspection: Aurzola TR2 8d04dd70483da78b95eb6e4da23453115d4e661c,
src/init.cpp, src/node/blockstorage.cpp, src/rpc/blockchain.cpp.
Native -reindex, -blocksxor, -assumevalid=0, verifychain 4 0 and getindexinfo
are used; native consensus is not replaced. A zero XOR key or absent key
supports unencrypted legacy flat files; a nonzero key is retained only in
the private workspace. Never copy active block files. The confirmation is
an operator assertion, not a database lock test. Use a private local
workspace and allow additional disk space for rebuilt databases.

    python3 -m migration chain-stage --source /offline/blocks --workspace /private/new-recovery --confirm-offline-backup
    python3 -m migration chain-recover --coin aurzola --workspace /private/new-recovery --daemon /path/to/verified/aurzolad --height HEIGHT --tip HASH --chainwork WORK

HEIGHT, HASH and WORK must be independently collected at a common canonical
tip from authoritative nodes before starting. Do not infer from an untrusted
archive or relax a mismatch. A successful replay requires exact tip and work,
synced txindex, native full-depth verification and clean shutdown. This does
not by itself qualify live network sync, explorer correctness, wallet balances
or production recovery. The original installation is never modified. Failure
retains evidence for diagnosis; retry in a new workspace.

Synthetic staging tests are included. Real historical replay, damaged/pruned
fixtures, interruption tests, disk exhaustion, legacy format compatibility,
verification memory sizing, recovery activation and live acceptance require
qualification. GUI integration and automatic deployment are deliberately not
implemented. Never publish private logs, block inventories or wallet data.

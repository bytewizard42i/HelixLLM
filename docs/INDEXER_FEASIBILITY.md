# Self-Hosted Midnight Preprod Indexer — Feasibility Study

**Date:** 2026-12-20
**Status:** Planning only — paused for POC (no paid VPS, no installation)
**Scope:** Shared EnterpriseZK Labs infrastructure for HelixLLM, DIDzMonolith, TestTown, and CryptoSure

---

## Verdict

- **Do not run on Terry.** Terry has ~19.2 GiB usable RAM, 4 cores / 8 threads, and a Proof or Bluff proof server that peaks at **13.69 GiB** (14 GiB cap). Even idle, 19.2 GiB is below the realistic **24–32 GB** RAM floor for the full Preprod stack.
- **No paid VPS during POC.** Use **Midnight Preview** (free, public, no API key) and local devnet for development, and **Blockfrost free tier** when promoting to Preprod. Revisit self-hosting when traffic or operational independence justifies a dedicated 32 GB host.

---

## Verified stack & versions

| Component | Version / Image | Key requirements |
| --- | --- | --- |
| `cardano-node` (Preprod) | Current stable (network magic `1`) | Mandatory partner-chain dependency; ~8–12 GB RAM |
| `cardano-db-sync` | Current stable | Mandatory; writes `cexplorer` DB; must reach tip before `midnight-node`; ~4–6 GB RAM |
| PostgreSQL | Current stable | **TLS `VerifyFull` required** since `midnight-node 2.1.101+` (`ALLOW_NON_SSL=true` is ignored); ~4–8 GB RAM |
| `midnight-node` | `midnightntwrk/midnight-node:2.1.300` (`specVersion: 2001300`) | **Archive mode mandatory** (`--state-pruning archive --blocks-pruning archive`); `CFG_PRESET=preprod`; `CARDANO_SECURITY_PARAMETER=2160`; `--rpc-methods Safe` on `127.0.0.1:9944`; ~4–8 GB RAM |
| `midnight-indexer` | `4.4.200` (standalone SQLite mode) | Use **standalone**, not cloud mode (`4.5.0-rc.0` removes cloud mode). Placeholder `APP__INFRA__SPO_NODE__BLOCKFROST_ID` removes hard Blockfrost dependency. Local block storage only (never NFS/EFS/CephFS); ~1–2 GB RAM |
| `ogmios` | Optional | Only needed for SPO registration or smart-contract building |

*Note:* Check `docs.midnight.network/relnotes/support-matrix` before deploying (`4.4.101` was still listed in the matrix while `4.4.200` targeted `node 2.1.300`).

---

## Hardware, sync time & storage

- **Recommended dedicated host:** Ubuntu 24.04 LTS x86-64 (GLIBC ≥ 2.39), **8 vCPU**, **32 GB RAM** (48 GB+ headroom), **250–500 GB NVMe SSD** (≥30,000 IOPS), 100 Mbps+.
- **Initial sync time:**
  - `cardano-node` (Preprod): hours to ~1 day (faster with Mithril snapshot).
  - `cardano-db-sync` (Preprod): hours to ~1 day.
  - `midnight-node` (archive) + `midnight-indexer`: several hours from genesis.
- **Storage growth:** `ledger-db.sqlite` garbage-collects states beyond `ledger_state_retention` (default `1000` blocks); `midnight-node` archive storage grows continuously.

---

## Backup, recovery & verification

1. **Primary backup (`midnight-indexer`):** Atomic volume snapshot (ZFS/LVM/cloud block snapshot) of `/data` capturing `indexer.sqlite`, `ledger-db.sqlite`, `-wal`, and `-shm` as one unit.
2. **Fallback backup:** Ordered `sqlite3 VACUUM INTO` copies — **`indexer.sqlite` first**, **`ledger-db.sqlite` second**, finishing within `ledger_state_retention` (1,000 blocks).
3. **Encrypting secret:** Store `APP__INFRA__SECRET` **separately** from DB backups (required to decrypt stored wallet viewing keys on restore).
4. **Node & Postgres:** Stop `midnight-node` to snapshot `chains/` + `ledger_storage/` together (`storage_separation=separate` default; upgrades are one-way). Snapshot or `pg_dump` PostgreSQL (`cexplorer`).
5. **Independent verification:** Compare tip height, block hash at a fixed finalized height, one known tx hash, and one contract-state query against external explorers (`preprod.midnightexplorer.com`, `midnight-preprod.subscan.io`) before trusting the service.

---

## Free alternatives while parked

- **Midnight Preview (no token):** `https://rpc.preview.midnight.network`, `https://indexer.preview.midnight.network/api/v4/graphql`
- **Cardano Preprod reads (no token):** `https://preprod.koios.rest/api/v1`
- **Preprod Midnight RPC/Indexer:** Blockfrost free tier (primary public provider since Midnight retired hosted Preprod/Mainnet endpoints).

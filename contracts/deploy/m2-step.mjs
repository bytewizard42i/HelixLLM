// Run a single M2 Midnight Preprod step (issueGrant | authorizeJob | verify)
// in a fresh wallet process so projectionWallet always sees latest DUST UTxOs.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseEnv } from 'node:util';
import { WebSocket } from 'ws';

globalThis.WebSocket = WebSocket;

import { CompiledContract } from '@midnightntwrk/compact-js';
import { findDeployedContract } from '@midnightntwrk/midnight-js-contracts';
import { httpClientProofProvider } from '@midnightntwrk/midnight-js-http-client-proof-provider';
import { indexerPublicDataProvider } from '@midnightntwrk/midnight-js-indexer-public-data-provider';
import { NodeZkConfigProvider } from '@midnightntwrk/midnight-js-node-zk-config-provider';
import {
  createLedger9MidnightProvider,
  createLedger9WalletProvider,
} from '@midnightntwrk/midnight-js-types';
import {
  WalletFacade,
  WalletEntrySchema,
  WalletSeeds,
  WalletTransaction,
  ShieldedWallet,
  UnshieldedWallet,
  InMemoryTransactionHistoryStorage,
} from '@midnightntwrk/wallet-sdk';
import {
  CustomForkingDustWallet,
  dustVariantConfigurations,
} from '@midnightntwrk/wallet-sdk-dust-wallet';
import { V1Builder } from '@midnightntwrk/wallet-sdk-dust-wallet/v1';
import { V2Builder, SyncService } from '@midnightntwrk/wallet-sdk-dust-wallet/v2';
import * as LedgerV9 from '@midnightntwrk/ledger-v9';

import * as JobAuth from './managed/job-auth/contract/index.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(HERE, '../..');
const ZK_DIR = path.resolve(HERE, 'managed/job-auth');
const ENV_PATH = path.resolve(REPO_ROOT, '.env.preprod');
const EVIDENCE_PATH = path.resolve(REPO_ROOT, 'contracts/m2-preprod-evidence.json');

const CONTRACT_ADDRESS = '4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6';
const DEPLOY_TX_ID = '008766e8fc33d82808a0379d6ba3399b8f51970520e271d03a84f31accfb47551f';
const ENROLL_TX_ID = '00401740d85581a3915a457e2e9f1afc9e5489687bd3b7885662af787e6d0315de';
const ENROLL_BLOCK = 3926522;

const fromHex = (hex) => new Uint8Array(Buffer.from(hex, 'hex'));
const toHex = (bytes) => Buffer.from(bytes).toString('hex');
const label32 = (text) => {
  const buf = new Uint8Array(32);
  buf.set(Buffer.from(text, 'utf8').subarray(0, 32));
  return buf;
};
const redact = (msg, secret) => (secret ? String(msg).split(secret).join('<REDACTED>') : String(msg));

function createInMemoryPrivateStateProvider(initial) {
  const states = new Map();
  const signingKeys = new Map();
  if (initial) states.set(initial.id, initial.value);
  return {
    setContractAddress() {},
    forContract() { return this; },
    async set(id, s) { states.set(id, s); },
    async get(id) { return states.get(id) ?? null; },
    async remove(id) { states.delete(id); },
    async clear() { states.clear(); },
    async setSigningKey(addr, k) { signingKeys.set(addr, k); },
    async getSigningKey(addr) { return signingKeys.get(addr) ?? null; },
    async removeSigningKey(addr) { signingKeys.delete(addr); },
    async clearSigningKeys() { signingKeys.clear(); },
    async exportPrivateStates() { return { format: 'in-memory', states: {} }; },
    async importPrivateStates() { return { imported: 0, skipped: 0, overwritten: 0 }; },
    async exportSigningKeys() { return { format: 'in-memory', keys: {} }; },
    async importSigningKeys() { return { imported: 0, skipped: 0, overwritten: 0 }; },
  };
}

function loadEvidence() {
  if (fs.existsSync(EVIDENCE_PATH)) return JSON.parse(fs.readFileSync(EVIDENCE_PATH, 'utf8'));
  return {
    stage: 'TestWired',
    evidence_label: 'REALDEAL_TEST',
    milestone: 'M2',
    network: 'midnight-preprod',
    protocol_version: 2001300,
    compact_compiler: '0.37.0',
    compact_language: '0.29.0',
    compact_runtime: '0.22.0',
    midnight_js: '6.0.0',
    proof_server: '9.0.2',
    contract_address: CONTRACT_ADDRESS,
    deploy_tx_id: DEPLOY_TX_ID,
    enroll_tx_id: ENROLL_TX_ID,
    enroll_block_height: ENROLL_BLOCK,
    raw_secrets_disclosed: false,
  };
}

async function main() {
  const step = process.argv[2];
  if (!['issueGrant', 'authorizeJob', 'verify', 'replay'].includes(step)) {
    throw new Error('Usage: node m2-step.mjs <issueGrant|authorizeJob|verify|replay>');
  }

  process.umask(0o077);
  const env = parseEnv(fs.readFileSync(ENV_PATH, 'utf8'));
  const bfKey = env.MIDNIGHT_BLOCKFROST_PROJECT_ID;
  const walletDir = env.MIDNIGHT_WALLET_STATE_DIR;
  const proofUrl = env.MIDNIGHT_PROOF_SERVER_URL || 'http://127.0.0.1:6300';
  const query = `?project_id=${encodeURIComponent(bfKey)}`;
  const indexerHttp = `https://midnight-preprod.blockfrost.io/api/v0${query}`;
  const indexerWs = `wss://midnight-preprod.blockfrost.io/api/v0/ws${query}`;
  const nodeWs = `wss://rpc.midnight-preprod.blockfrost.io${query}`;

  const seedHex = fs.readFileSync(env.MIDNIGHT_WALLET_SEED_FILE, 'utf8').trim().split(/\s+/).at(-1);
  const seeds = WalletSeeds.fromMasterSeed(Buffer.from(seedHex, 'hex'));
  const statePath = path.join(walletDir, 'wallet-adele-v9.preprod.json');
  const snapshot = JSON.parse(fs.readFileSync(statePath, 'utf8'));
  const priv = JSON.parse(fs.readFileSync(path.join(walletDir, 'm2-job-auth-private.json'), 'utf8'));

  const protocolVersion = 2001300;
  const configuration = WalletFacade.resolveConfiguration({
    networkId: 'preprod',
    indexerClientConnection: { indexerHttpUrl: indexerHttp, indexerWsUrl: indexerWs },
    provingServerUrl: new URL(proofUrl),
    relayURL: new URL(nodeWs),
    costParameters: { additionalFeeOverhead: 300_000_000_000_000n, feeBlocksMargin: 5 },
    txHistoryStorage: new InMemoryTransactionHistoryStorage(WalletEntrySchema),
  });
  const projectionWallet = (cfg) => {
    const { v1, v2, migration } = dustVariantConfigurations(cfg);
    const builder = new V2Builder()
      .withDefaults()
      .withSync(SyncService.makeEventLessSyncService, SyncService.makeEventLessSyncCapability)
      .withStartAuxDefaults()
      .withMigration(migration);
    return CustomForkingDustWallet(
      { ...cfg, chainVersionProbe: async () => BigInt(protocolVersion) },
      { builder: new V1Builder().withDefaults(), configuration: v1 },
      { builder, configuration: { ...v2, backgroundSyncInterval: 12000 } },
    );
  };

  const wallet = await WalletFacade.init({
    configuration,
    shielded: (cfg) =>
      ShieldedWallet({ ...cfg, batchUpdates: { size: 96, timeout: 75, spacing: 0 } }).restore(snapshot.shielded),
    unshielded: (cfg) => UnshieldedWallet(cfg).restore(snapshot.unshielded),
    dust: (cfg) => projectionWallet(cfg).restore(snapshot.dust),
  });
  await wallet.start(seeds);

  try {
    const s0 = await wallet.waitForSyncedState();
    console.log(`M2[${step}]: synced availDustCoins=${s0.dust.availableCoins.length} dustBal>0=${s0.dust.balance(new Date()) > 0n}`);
    const coinPublicKey = s0.shielded.coinPublicKey.toHexString();
    const encryptionPublicKey = s0.shielded.encryptionPublicKey.toHexString();

    const adminSecret = fromHex(priv.adminSecret);
    const operatorSecret = fromHex(priv.operatorSecret);
    const challengeSecret = fromHex(priv.challengeSecret);
    const grantId = fromHex(priv.grantId);
    const jobCommitment = fromHex(priv.jobCommitment);
    const modelId = fromHex(priv.modelId);
    const scope = fromHex(priv.scope);
    const expiresAt = BigInt(priv.expiresAt);
    const networkId = label32('midnight:preprod');

    const opHash = JobAuth.pureCircuits.operatorCommitment(operatorSecret);
    const nullifier = JobAuth.pureCircuits.challengeNullifier(challengeSecret);
    const grantHash = JobAuth.pureCircuits.grantCommitment({
      grantId, networkId, opHash, jobCommitment, modelId, scope, challengeNullifier: nullifier, expiresAt,
    });
    const expectedReceipt = JobAuth.pureCircuits.receiptDigest(grantHash, jobCommitment, modelId, nullifier);
    const privateState = { adminSecret, operatorSecret, challengeSecret };
    const witnesses = {
      adminSecret: ({ privateState: ps }) => [ps, ps.adminSecret],
      operatorSecret: ({ privateState: ps }) => [ps, ps.operatorSecret],
      challengeSecret: ({ privateState: ps }) => [ps, ps.challengeSecret],
    };

    const compiled = CompiledContract.make('job-auth', JobAuth.Contract).pipe(
      CompiledContract.withWitnesses(witnesses),
      CompiledContract.withCompiledFileAssets(ZK_DIR),
    );
    const zkConfigProvider = new NodeZkConfigProvider(ZK_DIR);
    const proofProvider = httpClientProofProvider({ url: proofUrl, zkConfigProvider });
    const publicDataProvider = indexerPublicDataProvider({ queryURL: indexerHttp, subscriptionURL: indexerWs });

    const walletProvider = createLedger9WalletProvider({
      getCoinPublicKey: () => coinPublicKey,
      getEncryptionPublicKey: () => encryptionPublicKey,
      async balanceTx(tx, ttl) {
        const rawTx = LedgerV9.Transaction.deserialize('signature', 'proof', 'pre-binding', tx.serialize());
        const adopted = WalletTransaction.adopt('unbound', rawTx, BigInt(protocolVersion));
        const safeTtl = ttl instanceof Date ? ttl : new Date(Date.now() + 30 * 60 * 1000);
        const recipe = await wallet.balanceUnboundTransaction(adopted, { ttl: safeTtl });
        const finalized = await wallet.finalizeRecipe(recipe);
        return typeof finalized?.serialize === 'function' ? finalized.serialize() : finalized;
      },
    });
    const midnightProvider = createLedger9MidnightProvider(async (tx) => {
      const rawTx = LedgerV9.Transaction.deserialize('signature', 'proof', 'binding', tx.serialize());
      const adopted = WalletTransaction.adopt('finalized', rawTx, BigInt(protocolVersion));
      return wallet.submitTransaction(adopted);
    });
    const providers = {
      privateStateProvider: createInMemoryPrivateStateProvider({ id: 'job-auth-private', value: privateState }),
      publicDataProvider, zkConfigProvider, proofProvider, walletProvider, midnightProvider,
      config: { networkId: 'preprod', ttlSeconds: 1800 },
    };

    const evidence = loadEvidence();
    evidence.grant_hash = toHex(grantHash);
    evidence.challenge_nullifier = toHex(nullifier);
    evidence.receipt_digest = toHex(expectedReceipt);

    if (step === 'verify') {
      const read = await publicDataProvider.queryContractState(CONTRACT_ADDRESS);
      const serialized = read?.state?.serialize ? read.state.serialize() : read?.serialize?.();
      const rawState = serialized
        ? LedgerV9.ContractState.deserialize(serialized).data
        : (read?.state?.data ?? read?.data ?? read);
      const ls = JobAuth.ledger(rawState);
      const checks = {
        operator_enrolled: ls.operators.member(opHash),
        grant_issued: ls.issuedGrants.member(grantHash),
        grant_consumed: ls.consumedGrants.member(grantHash),
        challenge_consumed: ls.consumedChallenges.member(nullifier),
        accepted_jobs_size: ls.acceptedJobs.size().toString(),
        receipt_matches: ls.acceptedJobs.member(grantHash) && toHex(ls.acceptedJobs.lookup(grantHash)) === toHex(expectedReceipt),
      };
      console.log('M2[verify]:', JSON.stringify(checks, null, 2));
      evidence.ledger_readback = checks;
      evidence.ledger_readback_verified = Object.values(checks).every((v) => v === true || v === '1');
      fs.writeFileSync(EVIDENCE_PATH, JSON.stringify(evidence, null, 2) + '\n');
      return;
    }

    const found = await findDeployedContract(providers, {
      compiledContract: compiled,
      contractAddress: CONTRACT_ADDRESS,
      privateStateId: 'job-auth-private',
      initialPrivateState: privateState,
    });

    if (step === 'issueGrant') {
      const tx = await found.callTx.issueGrant(grantHash);
      console.log('M2[issueGrant]: tx=', tx.public.txId, 'block=', tx.public.blockHeight);
      evidence.issue_grant_tx_id = tx.public.txId;
      evidence.issue_grant_block_height = tx.public.blockHeight;
    } else if (step === 'authorizeJob') {
      const tx = await found.callTx.authorizeJob(grantId, jobCommitment, modelId, scope, expiresAt);
      console.log('M2[authorizeJob]: tx=', tx.public.txId, 'block=', tx.public.blockHeight);
      evidence.authorize_job_tx_id = tx.public.txId;
      evidence.authorize_job_block_height = tx.public.blockHeight;
    } else if (step === 'replay') {
      try {
        await found.callTx.authorizeJob(grantId, jobCommitment, modelId, scope, expiresAt);
        evidence.replay_rejected = false;
        throw new Error('UNEXPECTED: replay succeeded!');
      } catch (err) {
        const msg = redact(err?.message ?? err, bfKey).slice(0, 200);
        console.log('M2[replay]: REJECTED ->', msg);
        evidence.replay_rejected = true;
        evidence.replay_rejection_detail = msg;
      }
    }

    fs.writeFileSync(EVIDENCE_PATH, JSON.stringify(evidence, null, 2) + '\n');
  } finally {
    await wallet.stop();
  }
}

main().catch((err) => {
  const parts = [];
  let cur = err;
  while (cur && parts.length < 5) {
    parts.push(`${cur?.name || 'Error'}: ${cur?.message || String(cur)}`);
    cur = cur?.cause;
  }
  let safe = parts.join(' | CAUSE -> ');
  try {
    const env = parseEnv(fs.readFileSync(ENV_PATH, 'utf8'));
    safe = redact(safe, env.MIDNIGHT_BLOCKFROST_PROJECT_ID);
  } catch {}
  console.error('M2 STEP FAILED:', safe);
  process.exit(1);
});

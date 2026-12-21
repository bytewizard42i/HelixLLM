// Deploy and exercise job-auth.compact on Midnight Preprod (TestWired).
// Reuses Adele's synced Preprod wallet state and local ember-proof-server 9.0.2.
// Never prints seeds, secrets, or Blockfrost project tokens.
import { randomBytes } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseEnv } from 'node:util';
import { WebSocket } from 'ws';

globalThis.WebSocket = WebSocket;

import { CompiledContract } from '@midnightntwrk/compact-js';
import { deployContract, findDeployedContract } from '@midnightntwrk/midnight-js-contracts';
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
  PublicKey,
  createKeystore,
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

const redact = (msg, secret) =>
  secret ? String(msg).split(secret).join('<REDACTED>') : String(msg);

function assertOwnerOnly(filePath) {
  const st = fs.lstatSync(filePath);
  if (st.uid !== process.getuid() || st.isSymbolicLink() || (st.mode & 0o077) !== 0) {
    throw new Error(`Expected owner-only non-symlink path: ${filePath}`);
  }
}

function random32() {
  return new Uint8Array(randomBytes(32));
}

function label32(text) {
  const buf = new Uint8Array(32);
  buf.set(Buffer.from(text, 'utf8').subarray(0, 32));
  return buf;
}

function toHex(bytes) {
  return Buffer.from(bytes).toString('hex');
}

function createInMemoryPrivateStateProvider(initial) {
  const states = new Map();
  let signingKeys = new Map();
  let currentAccount = 'default';
  if (initial) {
    states.set(initial.id, initial.value);
  }
  return {
    setContractAddress() {},
    forContract() {
      return this;
    },
    async set(id, state) {
      states.set(`${currentAccount}:${id}`, state);
      states.set(id, state);
    },
    async get(id) {
      return states.get(`${currentAccount}:${id}`) ?? states.get(id) ?? null;
    },
    async remove(id) {
      states.delete(`${currentAccount}:${id}`);
      states.delete(id);
    },
    async clear() {
      states.clear();
    },
    async setSigningKey(addr, key) {
      signingKeys.set(addr, key);
    },
    async getSigningKey(addr) {
      return signingKeys.get(addr) ?? null;
    },
    async removeSigningKey(addr) {
      signingKeys.delete(addr);
    },
    async clearSigningKeys() {
      signingKeys.clear();
    },
    async exportPrivateStates() {
      return { format: 'in-memory', states: {} };
    },
    async importPrivateStates() {
      return { imported: 0, skipped: 0, overwritten: 0 };
    },
    async exportSigningKeys() {
      return { format: 'in-memory', keys: {} };
    },
    async importSigningKeys() {
      return { imported: 0, skipped: 0, overwritten: 0 };
    },
  };
}

async function main() {
  process.umask(0o077);
  assertOwnerOnly(ENV_PATH);
  const env = parseEnv(fs.readFileSync(ENV_PATH, 'utf8'));
  const bfKey = env.MIDNIGHT_BLOCKFROST_PROJECT_ID;
  if (!bfKey || bfKey !== env.BLOCKFROST_PROJECT_ID || env.MIDNIGHT_NETWORK !== 'preprod') {
    throw new Error('Preprod env validation failed');
  }
  const walletDir = env.MIDNIGHT_WALLET_STATE_DIR;
  assertOwnerOnly(walletDir);
  assertOwnerOnly(env.MIDNIGHT_WALLET_SEED_FILE);
  const address = env.MIDNIGHT_UNSHIELDED_ADDRESS;

  // Verify local proof server 9.0.2 is healthy.
  const proofUrl = env.MIDNIGHT_PROOF_SERVER_URL || 'http://127.0.0.1:6300';
  const vRes = await fetch(`${proofUrl}/version`, { signal: AbortSignal.timeout(5000) });
  const rRes = await fetch(`${proofUrl}/ready`, { signal: AbortSignal.timeout(5000) });
  if (!vRes.ok || !rRes.ok) throw new Error('Local proof server not ready');
  const proofVersion = (await vRes.text()).trim();
  if (proofVersion !== '9.0.2') throw new Error(`Expected proof server 9.0.2, got ${proofVersion}`);

  // Verify Preprod RPC + Indexer protocol version.
  const query = `?project_id=${encodeURIComponent(bfKey)}`;
  const indexerHttp = `https://midnight-preprod.blockfrost.io/api/v0${query}`;
  const indexerWs = `wss://midnight-preprod.blockfrost.io/api/v0/ws${query}`;
  const nodeWs = `wss://rpc.midnight-preprod.blockfrost.io${query}`;

  const post = async (url, body) => {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', project_id: bfKey },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(15000),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} from ${url.split('?')[0]}`);
    return res.json();
  };
  const idxInfo = await post('https://midnight-preprod.blockfrost.io/api/v0', {
    query: 'query { block { height protocolVersion } }',
  });
  const rpcInfo = await post('https://rpc.midnight-preprod.blockfrost.io/', {
    jsonrpc: '2.0',
    method: 'state_getRuntimeVersion',
    params: [],
    id: 1,
  });
  const protocolVersion = idxInfo.data.block.protocolVersion;
  if (protocolVersion !== rpcInfo.result.specVersion || protocolVersion !== 2001300) {
    throw new Error(`Unexpected Preprod protocol version: ${protocolVersion}`);
  }
  console.log('M2: Verified Preprod protocolVersion=2001300, tip=' + idxInfo.data.block.height);

  // Restore Adele's synced wallet state using the same projection-wallet pattern.
  const seedHex = fs.readFileSync(env.MIDNIGHT_WALLET_SEED_FILE, 'utf8').trim().split(/\s+/).at(-1);
  if (!/^[a-f0-9]{64}$/i.test(seedHex)) throw new Error('Invalid seed format');
  const seeds = WalletSeeds.fromMasterSeed(Buffer.from(seedHex, 'hex'));
  const signer = createKeystore({ kind: 'schnorr', secret: seeds.unshielded }, 'preprod');
  if (signer.getBech32Address().asString() !== address) {
    throw new Error('Wallet address mismatch');
  }

  const statePath = path.join(walletDir, 'wallet-adele-v9.preprod.json');
  assertOwnerOnly(statePath);
  const snapshot = JSON.parse(fs.readFileSync(statePath, 'utf8'));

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

  console.log('M2: Restoring and syncing Adele wallet...');
  const wallet = await WalletFacade.init({
    configuration,
    shielded: (cfg) =>
      ShieldedWallet({ ...cfg, batchUpdates: { size: 96, timeout: 75, spacing: 0 } }).restore(
        snapshot.shielded,
      ),
    unshielded: (cfg) => UnshieldedWallet(cfg).restore(snapshot.unshielded),
    dust: (cfg) => projectionWallet(cfg).restore(snapshot.dust),
  });
  await wallet.start(seeds);

  try {
    const synced = await wallet.waitForSyncedState();
    const dustBal = synced.dust.balance(new Date());
    console.log('M2: Adele synced. dustBalance>0:', dustBal > 0n);
    if (dustBal <= 0n) throw new Error('No tDUST available for fees');

    const coinPublicKey = synced.shielded.coinPublicKey.toHexString();
    const encryptionPublicKey = synced.shielded.encryptionPublicKey.toHexString();

    const saveSnapshot = async () => {
      const [shielded, unshielded, dust] = await Promise.all([
        wallet.shielded.serializeState(),
        wallet.unshielded.serializeState(),
        wallet.dust.serializeState(),
      ]);
      const tmp = `${statePath}.${process.pid}.${Date.now()}`;
      fs.writeFileSync(
        tmp,
        JSON.stringify({ version: 2, networkId: 'preprod', address, savedAt: new Date().toISOString(), shielded, unshielded, dust }),
        { mode: 0o600 },
      );
      fs.renameSync(tmp, statePath);
    };

    const zkConfigProvider = new NodeZkConfigProvider(ZK_DIR);
    const proofProvider = httpClientProofProvider({ url: proofUrl, zkConfigProvider });
    const publicDataProvider = indexerPublicDataProvider({
      queryURL: indexerHttp,
      subscriptionURL: indexerWs,
    });

    // Generate fresh synthetic test identities & bounded grant (kept owner-only).
    const adminSecret = random32();
    const operatorSecret = random32();
    const challengeSecret = random32();
    const grantId = random32();
    const jobCommitment = random32();
    const modelId = label32('qwen3:4b:ember-v1');
    const scope = label32('ember:inference:public');
    const networkId = label32('midnight:preprod');
    const expiresAt = BigInt(Math.floor(Date.now() / 1000) + 3600);

    const adminHash = JobAuth.pureCircuits.adminCommitment(adminSecret);
    const opHash = JobAuth.pureCircuits.operatorCommitment(operatorSecret);
    const nullifier = JobAuth.pureCircuits.challengeNullifier(challengeSecret);
    const grantHash = JobAuth.pureCircuits.grantCommitment({
      grantId,
      networkId,
      opHash,
      jobCommitment,
      modelId,
      scope,
      challengeNullifier: nullifier,
      expiresAt,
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
      const submitted = await wallet.submitTransaction(adopted);
      console.log('M2: submitted tx to node =', submitted);
      return submitted;
    });

    const providers = {
      privateStateProvider: createInMemoryPrivateStateProvider({
        id: 'job-auth-private',
        value: privateState,
      }),
      publicDataProvider,
      zkConfigProvider,
      proofProvider,
      walletProvider,
      midnightProvider,
      config: { networkId: 'preprod', ttlSeconds: 1800 },
    };

    // Save private inputs owner-only before any broadcast.
    const privatePath = path.join(walletDir, 'm2-job-auth-private.json');
    fs.writeFileSync(
      privatePath,
      JSON.stringify(
        {
          createdAt: new Date().toISOString(),
          adminSecret: toHex(adminSecret),
          operatorSecret: toHex(operatorSecret),
          challengeSecret: toHex(challengeSecret),
          grantId: toHex(grantId),
          jobCommitment: toHex(jobCommitment),
          modelId: toHex(modelId),
          scope: toHex(scope),
          expiresAt: expiresAt.toString(),
        },
        null,
        2,
      ),
      { mode: 0o600 },
    );

    console.log('M2: Deploying job-auth.compact to Midnight Preprod...');
    const deployed = await deployContract(providers, {
      compiledContract: compiled,
      privateStateId: 'job-auth-private',
      initialPrivateState: privateState,
      args: [adminHash, networkId],
    });
    const contractAddress = deployed.deployTxData.public.contractAddress;
    console.log('M2: Deployed at', contractAddress, 'tx=', deployed.deployTxData.public.txId);

    console.log('M2: Calling enrollOperator...');
    const enrollTx = await deployed.callTx.enrollOperator(opHash);
    console.log('M2: enrollOperator tx=', enrollTx.public.txId);

    console.log('M2: Calling issueGrant...');
    const issueTx = await deployed.callTx.issueGrant(grantHash);
    console.log('M2: issueGrant tx=', issueTx.public.txId);

    console.log('M2: Calling authorizeJob...');
    const authTx = await deployed.callTx.authorizeJob(grantId, jobCommitment, modelId, scope, expiresAt);
    console.log('M2: authorizeJob tx=', authTx.public.txId);

    // Independent read-back via Preprod indexer public state.
    const found = await findDeployedContract(providers, {
      compiledContract: compiled,
      contractAddress,
      privateStateId: 'job-auth-private',
      initialPrivateState: privateState,
    });
    const state = await publicDataProvider.queryContractState(contractAddress);
    const ledgerState = JobAuth.ledger(state.data);

    const verified =
      ledgerState.operators.member(opHash) &&
      ledgerState.issuedGrants.member(grantHash) &&
      ledgerState.consumedGrants.member(grantHash) &&
      ledgerState.consumedChallenges.member(nullifier) &&
      ledgerState.acceptedJobs.size() === 1n &&
      toHex(ledgerState.acceptedJobs.lookup(grantHash)) === toHex(expectedReceipt);

    console.log('M2: Read-back verified =', verified);

    // Negative test: exact replay must be rejected before/at node.
    let replayRejected = false;
    let replayBoundary = '';
    try {
      await found.callTx.authorizeJob(grantId, jobCommitment, modelId, scope, expiresAt);
    } catch (err) {
      replayRejected = true;
      replayBoundary = redact(err?.message ?? err, bfKey).slice(0, 200);
    }
    console.log('M2: Replay rejected =', replayRejected, 'boundary =', replayBoundary);

    await saveSnapshot();

    const evidence = {
      stage: 'TestWired',
      evidence_label: 'REALDEAL_TEST',
      milestone: 'M2',
      network: 'midnight-preprod',
      protocol_version: protocolVersion,
      compact_compiler: '0.37.0',
      compact_language: '0.29.0',
      compact_runtime: '0.22.0',
      midnight_js: '6.0.0',
      proof_server: proofVersion,
      contract_address: contractAddress,
      deploy_tx_id: deployed.deployTxData.public.txId,
      deploy_block_height: deployed.deployTxData.public.blockHeight,
      enroll_tx_id: enrollTx.public.txId,
      enroll_block_height: enrollTx.public.blockHeight,
      issue_grant_tx_id: issueTx.public.txId,
      issue_grant_block_height: issueTx.public.blockHeight,
      authorize_job_tx_id: authTx.public.txId,
      authorize_job_block_height: authTx.public.blockHeight,
      grant_hash: toHex(grantHash),
      challenge_nullifier: toHex(nullifier),
      receipt_digest: toHex(expectedReceipt),
      ledger_readback_verified: verified,
      replay_rejected: replayRejected,
      replay_rejection_detail: replayBoundary,
      raw_secrets_disclosed: false,
    };
    fs.writeFileSync(EVIDENCE_PATH, JSON.stringify(evidence, null, 2) + '\n');
    console.log('M2: Evidence written to', EVIDENCE_PATH);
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
  console.error('M2 FAILED:', safe);
  process.exit(1);
});

// Exercise all remaining negative-path checks directly against the live
// Midnight Preprod contract state (4ca571a5...) before broadcast (zero DUST spent).
import { randomBytes } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseEnv } from 'node:util';
import { WebSocket } from 'ws';

globalThis.WebSocket = WebSocket;

import { indexerPublicDataProvider } from '@midnightntwrk/midnight-js-indexer-public-data-provider';
import { ContractState } from '@midnightntwrk/onchain-runtime-v4';
import { createCircuitContext, dummyContractAddress } from '@midnight-ntwrk/compact-runtime';
import * as JobAuth from './managed/job-auth/contract/index.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(HERE, '../..');
const CONTRACT_ADDR = '4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6';
const OUT_PATH = path.resolve(REPO_ROOT, 'contracts/m2-preprod-negative-checks.json');

const fromHex = (h) => new Uint8Array(Buffer.from(h, 'hex'));
const r32 = () => new Uint8Array(randomBytes(32));

async function main() {
  const env = parseEnv(fs.readFileSync(path.resolve(REPO_ROOT, '.env.preprod'), 'utf8'));
  const q = '?project_id=' + encodeURIComponent(env.MIDNIGHT_BLOCKFROST_PROJECT_ID);
  const p = indexerPublicDataProvider({
    queryURL: 'https://midnight-preprod.blockfrost.io/api/v0' + q,
    subscriptionURL: 'wss://midnight-preprod.blockfrost.io/api/v0/ws' + q,
  });
  const priv = JSON.parse(fs.readFileSync(path.join(env.MIDNIGHT_WALLET_STATE_DIR, 'm2-job-auth-private.json'), 'utf8'));
  const read = await p.queryContractState(CONTRACT_ADDR);
  const liveState = ContractState.deserialize(read.contractState.serialize()).data;

  const adminSecret = fromHex(priv.adminSecret);
  const operatorSecret = fromHex(priv.operatorSecret);
  const challengeSecret = fromHex(priv.challengeSecret);
  const grantId = fromHex(priv.grantId);
  const jobCommitment = fromHex(priv.jobCommitment);
  const modelId = fromHex(priv.modelId);
  const scope = fromHex(priv.scope);
  const expiresAt = BigInt(priv.expiresAt);
  const NOW = Math.floor(Date.now() / 1000);

  const makeContract = () => new JobAuth.Contract({
    adminSecret: ({ privateState }) => [privateState, privateState.adminSecret],
    operatorSecret: ({ privateState }) => [privateState, privateState.operatorSecret],
    challengeSecret: ({ privateState }) => [privateState, privateState.challengeSecret],
  });
  const ctx = (circuitId, ps, time = NOW) => createCircuitContext({
    circuitId,
    contractAddress: dummyContractAddress(),
    coinPublicKeyOrZswapState: '0'.repeat(64),
    contractState: liveState,
    privateState: ps,
    time,
  });

  const checks = [];
  async function expectReject(name, fn, pattern) {
    try {
      await fn();
      throw new Error('UNEXPECTED_SUCCESS');
    } catch (e) {
      const msg = String(e?.message || e);
      const ok = pattern.test(msg);
      checks.push({ case: name, rejected: ok, reason: msg.slice(0, 80) });
      if (!ok) throw new Error(`${name}: unexpected error: ${msg}`);
    }
  }

  const BEFORE_EXPIRY = Number(expiresAt) - 60;
  await expectReject('exact_replay', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret, challengeSecret }, BEFORE_EXPIRY), grantId, jobCommitment, modelId, scope, expiresAt),
    /challenge already used/);
  await expectReject('fresh_challenge_same_grant', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret, challengeSecret: r32() }, BEFORE_EXPIRY), grantId, jobCommitment, modelId, scope, expiresAt),
    /grant not issued/);
  await expectReject('wrong_admin_enroll', () =>
    makeContract().impureCircuits.enrollOperator(ctx('enrollOperator', { adminSecret: r32(), operatorSecret, challengeSecret }, BEFORE_EXPIRY), r32()),
    /not authorized admin/);
  await expectReject('unregistered_operator', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret: r32(), challengeSecret: r32() }, BEFORE_EXPIRY), grantId, jobCommitment, modelId, scope, expiresAt),
    /operator not enrolled/);
  await expectReject('extended_expiry', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret, challengeSecret: r32() }, BEFORE_EXPIRY), grantId, jobCommitment, modelId, scope, expiresAt + 60n),
    /grant not issued/);
  await expectReject('expired_at_equality', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret, challengeSecret: r32() }, Number(expiresAt)), grantId, jobCommitment, modelId, scope, expiresAt),
    /grant expired/);
  await expectReject('expired_in_real_time', () =>
    makeContract().impureCircuits.authorizeJob(ctx('authorizeJob', { adminSecret, operatorSecret, challengeSecret: r32() }, NOW), grantId, jobCommitment, modelId, scope, expiresAt),
    /grant expired/);

  const report = {
    stage: 'TestWired',
    contract_address: CONTRACT_ADDR,
    boundary: 'circuit execution against live Preprod state (before broadcast)',
    all_rejected: checks.every((c) => c.rejected),
    checks,
  };
  fs.writeFileSync(OUT_PATH, JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report, null, 2));
}

main().catch((err) => {
  console.error('NEG CHECKS FAILED:', err?.message || String(err));
  process.exit(1);
});

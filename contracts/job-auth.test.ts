import { randomBytes } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import {
  createCircuitContext,
  createConstructorContext,
  dummyContractAddress,
  type ChargedState,
  type ContractState,
  type StateValue,
} from '@midnight-ntwrk/compact-runtime';
import {
  Contract,
  ledger,
  pureCircuits,
  type GrantFields,
  type Witnesses,
} from './managed/job-auth/contract/index.js';

interface PrivateState {
  adminSecret: Uint8Array;
  operatorSecret: Uint8Array;
  challengeSecret: Uint8Array;
}

const witnesses: Witnesses<PrivateState> = {
  adminSecret: ({ privateState }) => [privateState, privateState.adminSecret],
  operatorSecret: ({ privateState }) => [privateState, privateState.operatorSecret],
  challengeSecret: ({ privateState }) => [privateState, privateState.challengeSecret],
};

const contract = new Contract<PrivateState>(witnesses);
const contractAddress = dummyContractAddress();
const coinPublicKey = '0'.repeat(64);

function random32(): Uint8Array {
  return new Uint8Array(randomBytes(32));
}

function label32(text: string): Uint8Array {
  const buf = new Uint8Array(32);
  buf.set(Buffer.from(text, 'utf8').subarray(0, 32));
  return buf;
}

function bytesEqual(a: Uint8Array, b: Uint8Array): boolean {
  return a.length === b.length && a.every((byte, idx) => byte === b[idx]);
}

const PREPROD_NET = label32('midnight:preprod');
const PREVIEW_NET = label32('midnight:preview');
const DEFAULT_SCOPE = label32('ember:inference:public');

async function deploy(adminSecret: Uint8Array, networkId: Uint8Array = PREPROD_NET) {
  const adminHash = pureCircuits.adminCommitment(adminSecret);
  const initState: PrivateState = {
    adminSecret,
    operatorSecret: new Uint8Array(32),
    challengeSecret: new Uint8Array(32),
  };
  const ctorCtx = createConstructorContext(initState, coinPublicKey);
  const init = await contract.initialState(ctorCtx, adminHash, networkId);
  return { state: init.currentContractState, adminHash };
}

function ctxFor(
  circuitId: 'enrollOperator' | 'revokeOperator' | 'issueGrant' | 'authorizeJob',
  contractState: ContractState | ChargedState | StateValue,
  privateState: PrivateState,
  timeSeconds: number,
) {
  return createCircuitContext({
    circuitId,
    contractAddress,
    coinPublicKeyOrZswapState: coinPublicKey,
    contractState,
    privateState,
    time: timeSeconds,
  });
}

function stateOf(result: { context: { queryContexts: Record<string, { state: ChargedState }> } }) {
  const qc = result.context.queryContexts[contractAddress];
  if (!qc) throw new Error('missing query context for contractAddress');
  return qc.state;
}

function makeGrant(params: {
  grantId: Uint8Array;
  networkId: Uint8Array;
  opHash: Uint8Array;
  jobCommitment: Uint8Array;
  modelId: Uint8Array;
  scope: Uint8Array;
  challengeSecret: Uint8Array;
  expiresAt: bigint;
}) {
  const nullifier = pureCircuits.challengeNullifier(params.challengeSecret);
  const fields: GrantFields = {
    grantId: params.grantId,
    networkId: params.networkId,
    opHash: params.opHash,
    jobCommitment: params.jobCommitment,
    modelId: params.modelId,
    scope: params.scope,
    challengeNullifier: nullifier,
    expiresAt: params.expiresAt,
  };
  return { nullifier, grantHash: pureCircuits.grantCommitment(fields) };
}

describe('job-auth.compact bounded grants (Compact 0.29 / runtime 0.22.0)', () => {
  const NOW = 1_800_000_000;

  async function setupEnrolledWithGrant(networkId: Uint8Array = PREPROD_NET) {
    const adminSecret = random32();
    const operatorSecret = random32();
    const challengeSecret = random32();
    const grantId = random32();
    const jobCommitment = random32();
    const modelId = random32();
    const scope = DEFAULT_SCOPE;
    const expiresAt = BigInt(NOW + 600);

    const { state: deployedState, adminHash } = await deploy(adminSecret, networkId);
    const opHash = pureCircuits.operatorCommitment(operatorSecret);
    const { nullifier, grantHash } = makeGrant({
      grantId,
      networkId,
      opHash,
      jobCommitment,
      modelId,
      scope,
      challengeSecret,
      expiresAt,
    });
    const ps: PrivateState = { adminSecret, operatorSecret, challengeSecret };

    const enrollRes = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', deployedState.data, ps, NOW),
      opHash,
    );
    const issueRes = await contract.impureCircuits.issueGrant(
      ctxFor('issueGrant', stateOf(enrollRes), ps, NOW),
      grantHash,
    );
    return {
      state: stateOf(issueRes),
      adminSecret,
      adminHash,
      operatorSecret,
      opHash,
      challengeSecret,
      nullifier,
      grantId,
      grantHash,
      jobCommitment,
      modelId,
      scope,
      expiresAt,
      ps,
    };
  }

  it('authorizes once against an admin-issued bounded grant and stores the receipt', async () => {
    const s = await setupEnrolledWithGrant();
    const expectedReceipt = pureCircuits.receiptDigest(s.grantHash, s.jobCommitment, s.modelId, s.nullifier);

    const authRes = await contract.impureCircuits.authorizeJob(
      ctxFor('authorizeJob', s.state, s.ps, NOW),
      s.grantId,
      s.jobCommitment,
      s.modelId,
      s.scope,
      s.expiresAt,
    );
    const finalState = ledger(stateOf(authRes));

    expect(bytesEqual(finalState.adminKeyHash, s.adminHash)).toBe(true);
    expect(finalState.operators.member(s.opHash)).toBe(true);
    expect(finalState.issuedGrants.member(s.grantHash)).toBe(true);
    expect(finalState.consumedGrants.member(s.grantHash)).toBe(true);
    expect(finalState.consumedChallenges.member(s.nullifier)).toBe(true);
    expect(finalState.acceptedJobs.size()).toBe(1n);
    expect(bytesEqual(finalState.acceptedJobs.lookup(s.grantHash), expectedReceipt)).toBe(true);

    // Raw secrets never appear in public ledger state.
    expect(finalState.operators.member(s.operatorSecret)).toBe(false);
    expect(finalState.consumedChallenges.member(s.challengeSecret)).toBe(false);
    expect(bytesEqual(finalState.adminKeyHash, s.adminSecret)).toBe(false);
  });

  it('rejects enrollOperator, revokeOperator, and issueGrant from wrong admin', async () => {
    const s = await setupEnrolledWithGrant();
    const badPs: PrivateState = { ...s.ps, adminSecret: random32() };

    await expect(
      contract.impureCircuits.enrollOperator(ctxFor('enrollOperator', s.state, badPs, NOW), random32()),
    ).rejects.toThrow(/not authorized admin/);
    await expect(
      contract.impureCircuits.revokeOperator(ctxFor('revokeOperator', s.state, badPs, NOW), s.opHash),
    ).rejects.toThrow(/not authorized admin/);
    await expect(
      contract.impureCircuits.issueGrant(ctxFor('issueGrant', s.state, badPs, NOW), random32()),
    ).rejects.toThrow(/not authorized admin/);
  });

  it('rejects unregistered and revoked operators', async () => {
    const s = await setupEnrolledWithGrant();
    const unregPs: PrivateState = { ...s.ps, operatorSecret: random32() };
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, unregPs, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/operator not enrolled/);

    const revokeRes = await contract.impureCircuits.revokeOperator(
      ctxFor('revokeOperator', s.state, s.ps, NOW),
      s.opHash,
    );
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', stateOf(revokeRes), s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/operator not enrolled/);
  });

  it('blocks exact replay AND fresh-challenge reuse against the same grant (Clara regression)', async () => {
    const s = await setupEnrolledWithGrant();
    const first = await contract.impureCircuits.authorizeJob(
      ctxFor('authorizeJob', s.state, s.ps, NOW),
      s.grantId,
      s.jobCommitment,
      s.modelId,
      s.scope,
      s.expiresAt,
    );
    const afterFirst = stateOf(first);

    // Exact replay
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', afterFirst, s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/challenge already used/);

    // Fresh challenge + later expiry against the SAME job/model/grantId MUST fail
    const freshPs: PrivateState = { ...s.ps, challengeSecret: random32() };
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', afterFirst, freshPs, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt + 600n,
      ),
    ).rejects.toThrow(/grant not issued/);

    expect(ledger(afterFirst).acceptedJobs.size()).toBe(1n);
  });

  it('rejects changed job, model, scope, extended expiry, and cross-network grant misuse', async () => {
    const s = await setupEnrolledWithGrant(PREPROD_NET);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, NOW),
        s.grantId,
        random32(),
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant not issued/);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        random32(),
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant not issued/);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        label32('ember:inference:private'),
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant not issued/);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt + 1n,
      ),
    ).rejects.toThrow(/grant not issued/);

    // Cross-network misuse: fresh Preprod contract where ONLY a Preview grant is issued.
    const { state: freshPreprod } = await deploy(s.adminSecret, PREPROD_NET);
    const enrolledOnly = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', freshPreprod.data, s.ps, NOW),
      s.opHash,
    );
    const { grantHash: previewGrant } = makeGrant({
      grantId: s.grantId,
      networkId: PREVIEW_NET,
      opHash: s.opHash,
      jobCommitment: s.jobCommitment,
      modelId: s.modelId,
      scope: s.scope,
      challengeSecret: s.challengeSecret,
      expiresAt: s.expiresAt,
    });
    const issuedPreview = await contract.impureCircuits.issueGrant(
      ctxFor('issueGrant', stateOf(enrolledOnly), s.ps, NOW),
      previewGrant,
    );
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', stateOf(issuedPreview), s.ps, NOW),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant not issued/);

    expect(ledger(stateOf(issuedPreview)).acceptedJobs.size()).toBe(0n);
  });

  it('rejects grants at equality (blockTime == expiresAt) and after expiry', async () => {
    const s = await setupEnrolledWithGrant();

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, Number(s.expiresAt)),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant expired/);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', s.state, s.ps, Number(s.expiresAt) + 1),
        s.grantId,
        s.jobCommitment,
        s.modelId,
        s.scope,
        s.expiresAt,
      ),
    ).rejects.toThrow(/grant expired/);

    expect(ledger(s.state).acceptedJobs.size()).toBe(0n);
  });
});

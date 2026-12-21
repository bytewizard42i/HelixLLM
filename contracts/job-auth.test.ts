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

function bytesEqual(a: Uint8Array, b: Uint8Array): boolean {
  return a.length === b.length && a.every((byte, idx) => byte === b[idx]);
}

async function deploy(adminSecret: Uint8Array) {
  const adminHash = pureCircuits.adminCommitment(adminSecret);
  const initState: PrivateState = {
    adminSecret,
    operatorSecret: new Uint8Array(32),
    challengeSecret: new Uint8Array(32),
  };
  const ctorCtx = createConstructorContext(initState, coinPublicKey);
  const init = await contract.initialState(ctorCtx, adminHash);
  return { state: init.currentContractState, adminHash };
}

function ctxFor(
  circuitId: 'enrollOperator' | 'revokeOperator' | 'authorizeJob',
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

describe('job-auth.compact (Compact 0.29 / runtime 0.22.0)', () => {
  const NOW = 1_800_000_000;

  it('enrolls an operator, authorizes a job, and stores the expected receipt', async () => {
    const adminSecret = random32();
    const operatorSecret = random32();
    const challengeSecret = random32();
    const jobCommitment = random32();
    const modelId = random32();

    const { state: deployedState, adminHash } = await deploy(adminSecret);
    const opHash = pureCircuits.operatorCommitment(operatorSecret);
    const nullifier = pureCircuits.challengeNullifier(challengeSecret);
    const expectedReceipt = pureCircuits.receiptDigest(jobCommitment, modelId, nullifier);

    const ps: PrivateState = { adminSecret, operatorSecret, challengeSecret };
    const enrollRes = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', deployedState.data, ps, NOW),
      opHash,
    );
    const afterEnroll = stateOf(enrollRes);

    const authRes = await contract.impureCircuits.authorizeJob(
      ctxFor('authorizeJob', afterEnroll, ps, NOW),
      jobCommitment,
      modelId,
      BigInt(NOW + 600),
    );
    const finalState = ledger(stateOf(authRes));

    expect(bytesEqual(finalState.adminKeyHash, adminHash)).toBe(true);
    expect(finalState.operators.member(opHash)).toBe(true);
    expect(finalState.consumedChallenges.member(nullifier)).toBe(true);
    expect(finalState.acceptedJobs.member(nullifier)).toBe(true);
    expect(bytesEqual(finalState.acceptedJobs.lookup(nullifier), expectedReceipt)).toBe(true);

    // Raw secrets must never appear in public ledger state.
    expect(finalState.operators.member(operatorSecret)).toBe(false);
    expect(finalState.consumedChallenges.member(challengeSecret)).toBe(false);
    expect(bytesEqual(finalState.adminKeyHash, adminSecret)).toBe(false);
  });

  it('rejects enrollOperator and revokeOperator from an unauthorized admin', async () => {
    const adminSecret = random32();
    const wrongAdmin = random32();
    const opHash = pureCircuits.operatorCommitment(random32());
    const { state } = await deploy(adminSecret);
    const badPs: PrivateState = {
      adminSecret: wrongAdmin,
      operatorSecret: new Uint8Array(32),
      challengeSecret: new Uint8Array(32),
    };

    await expect(
      contract.impureCircuits.enrollOperator(ctxFor('enrollOperator', state.data, badPs, NOW), opHash),
    ).rejects.toThrow(/not authorized admin/);

    await expect(
      contract.impureCircuits.revokeOperator(ctxFor('revokeOperator', state.data, badPs, NOW), opHash),
    ).rejects.toThrow(/not authorized admin/);
  });

  it('rejects authorizeJob from a non-enrolled or revoked operator', async () => {
    const adminSecret = random32();
    const operatorSecret = random32();
    const challengeSecret = random32();
    const opHash = pureCircuits.operatorCommitment(operatorSecret);
    const ps: PrivateState = { adminSecret, operatorSecret, challengeSecret };
    const { state } = await deploy(adminSecret);

    // Not enrolled yet
    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', state.data, ps, NOW),
        random32(),
        random32(),
        BigInt(NOW + 600),
      ),
    ).rejects.toThrow(/operator not enrolled/);

    // Enroll then revoke
    const enrollRes = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', state.data, ps, NOW),
      opHash,
    );
    const revokeRes = await contract.impureCircuits.revokeOperator(
      ctxFor('revokeOperator', stateOf(enrollRes), ps, NOW),
      opHash,
    );
    const afterRevoke = stateOf(revokeRes);
    expect(ledger(afterRevoke).operators.member(opHash)).toBe(false);

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', afterRevoke, ps, NOW),
        random32(),
        random32(),
        BigInt(NOW + 600),
      ),
    ).rejects.toThrow(/operator not enrolled/);
  });

  it('rejects expired grants (blockTime >= expiresAt)', async () => {
    const adminSecret = random32();
    const operatorSecret = random32();
    const opHash = pureCircuits.operatorCommitment(operatorSecret);
    const ps: PrivateState = { adminSecret, operatorSecret, challengeSecret: random32() };
    const { state } = await deploy(adminSecret);

    const enrollRes = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', state.data, ps, NOW),
      opHash,
    );

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', stateOf(enrollRes), ps, NOW),
        random32(),
        random32(),
        BigInt(NOW),
      ),
    ).rejects.toThrow(/grant expired/);
  });

  it('rejects replayed challenge nullifiers', async () => {
    const adminSecret = random32();
    const operatorSecret = random32();
    const challengeSecret = random32();
    const opHash = pureCircuits.operatorCommitment(operatorSecret);
    const ps: PrivateState = { adminSecret, operatorSecret, challengeSecret };
    const { state } = await deploy(adminSecret);

    const enrollRes = await contract.impureCircuits.enrollOperator(
      ctxFor('enrollOperator', state.data, ps, NOW),
      opHash,
    );
    const firstAuth = await contract.impureCircuits.authorizeJob(
      ctxFor('authorizeJob', stateOf(enrollRes), ps, NOW),
      random32(),
      random32(),
      BigInt(NOW + 600),
    );

    await expect(
      contract.impureCircuits.authorizeJob(
        ctxFor('authorizeJob', stateOf(firstAuth), ps, NOW),
        random32(),
        random32(),
        BigInt(NOW + 600),
      ),
    ).rejects.toThrow(/challenge already used/);
  });
});

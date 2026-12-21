// Read-only connectivity check for Midnight Preview + local proof server 9.0.2.
// No wallet seed, API key, or Blockfrost token required.

const INDEXER = process.env.MIDNIGHT_INDEXER_HTTP ?? 'https://indexer.preview.midnight.network/api/v4/graphql';
const PROOF_SERVER = process.env.PROOF_SERVER ?? 'http://127.0.0.1:6300';

async function main() {
  const gqlRes = await fetch(INDEXER, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ query: '{ block { height hash } }' }),
  });
  if (!gqlRes.ok) throw new Error(`Preview indexer returned HTTP ${gqlRes.status}`);
  const gql = await gqlRes.json();
  const block = gql?.data?.block;
  if (!block?.height || !block?.hash) throw new Error(`Unexpected indexer payload: ${JSON.stringify(gql)}`);

  const versionRes = await fetch(`${PROOF_SERVER}/version`);
  if (!versionRes.ok) throw new Error(`Proof server /version returned HTTP ${versionRes.status}`);
  const version = (await versionRes.text()).trim();

  const readyRes = await fetch(`${PROOF_SERVER}/ready`);
  if (!readyRes.ok) throw new Error(`Proof server /ready returned HTTP ${readyRes.status}`);
  const ready = await readyRes.json();

  console.log(JSON.stringify({ previewBlock: block, proofServer: { version, status: ready.status } }, null, 2));
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : String(err));
  process.exit(1);
});

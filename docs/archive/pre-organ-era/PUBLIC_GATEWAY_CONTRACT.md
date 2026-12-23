# Public Gateway Contract

**Verified:** July 22, 2026

**Evidence label:** `REALDEAL_TEST_PUBLIC_GATEWAY_CONTRACT_V1`

**NIGHTGATE integration review:** August 8, 2026, no contract change

## Outcome

HelixCTW now has a versioned, synthetic, read-only HTTP contract that can be
used by the existing React frontend without exposing the database, identity
records, agent memory, credentials, health records, grants, mutations, secrets,
or live providers.

The local URL is:

```text
http://127.0.0.1:8787
```

This is a tested local contract, not a public deployment. The same pure handler
also has an AWS Lambda adapter, but no Lambda function, API Gateway, public
domain, or cloud permission was created by this milestone.

## Public routes

| Method and path | Purpose |
| --- | --- |
| `GET /healthz` | Minimal process health with the evidence label |
| `GET /api/v1/status` | Truth-labeled deployment and capability status |
| `GET /api/v1/demo/legacykey` | Aggregate 500-user LegacyKey simulation evidence |
| `GET /api/v1/openapi.json` | OpenAPI 3.1 description of only these public routes |

All other paths return `404`. Every non-`GET` and non-`OPTIONS` request returns
`405`. The LegacyKey response deliberately omits owner and beneficiary user
labels plus individual transfer samples, even though the underlying fixture is
synthetic.

## Run locally

Open terminal 1 and leave it running:

```bash
cd /home/js/DIDzMonolith/HelixCTW/hackathon/app
npm run public:dev
```

Open terminal 2 for the requests:

```bash
curl http://127.0.0.1:8787/healthz
curl http://127.0.0.1:8787/api/v1/status
curl http://127.0.0.1:8787/api/v1/demo/legacykey
curl http://127.0.0.1:8787/api/v1/openapi.json
```

The local server binds only to `127.0.0.1`. Its default Cross-Origin Resource
Sharing (CORS) allowlist contains `http://127.0.0.1:5173` and
`http://localhost:5173` for a local Vite frontend. A deployed frontend origin
must be supplied explicitly through `HELIX_PUBLIC_ALLOWED_ORIGINS`; wildcard
origins and insecure non-local HTTP origins are rejected.

## Truth and safety boundaries

- Responses say `local-contract-only` until a real deployment is verified.
- Data is deterministic, synthetic, bucketed, and contains no raw personally
  identifiable information (PII).
- The public handler has no database, model, identity-provider, memory,
  mutation, or cloud-service dependency.
- The offline LegacyKey preview says that no legal will, on-chain transaction,
  or live identity proof executed.
- Security headers disable browser MIME guessing and framing, and responses are
  marked `no-store`.
- An explicit origin allowlist protects browser integration. It is not treated
  as authentication, and no private route exists behind it.
- The Lambda adapter preserves the same route handler and limitations. Its
  presence is source evidence only, not deployment evidence.

## NIGHTGATE non-expansion rule

The planned NIGHTGATE and NIGHTGATE-MCP references do not add, proxy, or alter
any public route. This contract remains exactly the four routes listed above.
NIGHTGATE OData services, MCP tools, wallet sessions, agent grants, witnesses,
documents, storage references, provider health, and chain-write operations must
not be reachable through this public handler.

Any future NIGHTGATE adapter belongs behind a separately authenticated private
gateway and requires the production gates in
[`NIGHTGATE_INTEGRATION.md`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/NIGHTGATE_INTEGRATION.md). Adding a private adapter
does not authorize changing `deploymentStatus`, connecting the frontend, or
claiming a public Midnight integration.

## Frontend inventory

The sibling `HelixCTW-Cloudflare/frontend-demoland` project is a useful visual
starting point, but it is not connected to this contract yet. Current review
found:

- `apiBase` is defined but unused;
- backend selection and infrastructure startup are animations;
- the compliance runner executes random browser-side rules;
- screen copy says Terraform, cloud services, storage, and Midnight verification
  are running even though those paths are not connected.

Therefore the frontend should first consume `/api/v1/status` and display its
truth boundary. The deterministic LegacyKey panel can then consume
`/api/v1/demo/legacykey`. Simulated compliance and false infrastructure startup
claims should remain visibly labeled or be replaced before a judge-facing URL
is presented as functional.

## AWS deployment seam

[`public-lambda.ts`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/public-lambda.ts) accepts the minimal
API Gateway HTTP API v2 event shape and returns the same response contract. The
smallest honest AWS deployment is:

1. bundle the compiled Lambda handler;
2. provision one Lambda function and one HTTP API;
3. set the exact frontend HTTPS origin in `HELIX_PUBLIC_ALLOWED_ORIGINS`;
4. expose only the four documented routes;
5. run a post-deployment evidence check before changing
   `deploymentStatus` from `local-contract-only`.

No CockroachDB or Amazon Bedrock credentials are needed for this first public
slice. Authenticated memory, private reads, and live model calls remain separate
later phases.

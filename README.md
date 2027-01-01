# AETHER Deterministic RTL, Code AST & Batch Verification GitHub Action

Automate Verilog/SystemVerilog synthesis lint, Python AST security checks, Zero-Knowledge R1CS/STARK circuit checks, and Biogenomic VCF callset validation inside every GitHub Pull Request with cryptographic SHA-256 SLA receipts from **AETHER COMPUTE** (`https://www.aethercomputeseries.com`).

- **Zero Third-Party Runner Dependencies**: Uses only the Python 3.9+ standard library pre-installed on GitHub-hosted and self-hosted runners.
- **Cryptographic Provenance**: Automatically verifies every downloaded `.output.json` report against both `output_sha256` and the canonical `receipt_verification_sha256` seal before passing your CI gate.
- **Zero-Charge Pre-Flight Quarantine**: Malformed inputs or latch-trap validation failures automatically settle at `$0.00` billed under the Zero-Charge Pre-Flight SLA.
- **24-Hour Ephemeral Lifecycle**: All staged inputs and outputs are encrypted with TLS 1.2/1.3 in transit and server-side AES-256 at rest, never used for shared model training, and purged automatically within 24 hours.

---

## Step-by-Step GitHub Marketplace Onboarding

### Step 1: Provision a Free Developer Sandbox API Key

Mint an instant no-card-required Developer Sandbox key (`ak_live_sbx_...`) via HTTPS:

```bash
curl -sS -X POST https://lrve9eb946.execute-api.us-east-1.amazonaws.com/v1/customer/sandbox/quickstart \
  -H "Content-Type: application/json" \
  -d '{"email":"ci-engineering@yourcompany.com","company_name":"Your Engineering Team"}'
```

### Step 2: Configure `AETHER_API_KEY` in GitHub Actions Secrets

1. Open your GitHub repository and navigate to **Settings -> Secrets and variables -> Actions**.
2. Click **New repository secret**.
3. Set **Name** to `AETHER_API_KEY` and paste your `ak_live_sbx_...` (sandbox) or `ak_live_...` (production) Bearer token.

### Step 3: Add a Workflow File to `.github/workflows/`

Copy any of the 3 ready-to-use workflow templates included in [`examples/workflows/`](examples/workflows/):

1. **Verilog / SystemVerilog Synthesis Lint**: [`.github/workflows/verilog-synthesis-lint.yml`](examples/workflows/verilog-synthesis-lint.yml) (`RTL_VERILOG_SYNTHESIS_LINT`)
2. **Python AST Security & Code Audit**: [`.github/workflows/python-ast-security-audit.yml`](examples/workflows/python-ast-security-audit.yml) (`SPECIALIST_AI_BATCH_CODE_RTL_AUDIT`)
3. **Zero-Knowledge R1CS & Biogenomic VCF Batch Verification**: [`.github/workflows/r1cs-and-vcf-batch-verification.yml`](examples/workflows/r1cs-and-vcf-batch-verification.yml) (`ZK_MERSENNE31_R1CS_CIRCUIT` + `BIOGENOMIC_VCF_CALLSET`)

Minimal workflow snippet:

```yaml
name: AETHER Verification Gate
on:
  pull_request:
  push:
    branches: [main]

jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run AETHER Deterministic Verification Gate
        id: aether
        uses: aethercomputeseries/aether-verify-action@v1
        with:
          api_key: ${{ secrets.AETHER_API_KEY }}
          workload_type: SPECIALIST_AI_BATCH_CODE_RTL_AUDIT
          target_path: src/
          fail_on_findings: 'true'
      - name: Print Verified SLA Receipt Digest
        run: |
          echo "Job ID: ${{ steps.aether.outputs.job_id }}"
          echo "Output SHA-256: ${{ steps.aether.outputs.output_sha256 }}"
          echo "SLA Receipt SHA-256: ${{ steps.aether.outputs.receipt_sha256 }}"
```

---

## Inputs & Outputs Reference

### Action Inputs

| Input | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `api_key` | Yes | - | AETHER COMPUTE Bearer API key (`ak_live_...` or `ak_live_sbx_...`), passed from `${{ secrets.AETHER_API_KEY }}`. |
| `workload_type` | No | `SPECIALIST_AI_BATCH_CODE_RTL_AUDIT` | Workload SKU (`RTL_VERILOG_SYNTHESIS_LINT`, `SPECIALIST_AI_BATCH_CODE_RTL_AUDIT`, `ZK_MERSENNE31_R1CS_CIRCUIT`, `ZK_STARK_FRI_PROVER`, `BIOGENOMIC_VCF_CALLSET`, or `GEOSPATIAL_NDVI_RASTER`). |
| `target_path` | Yes | - | Repository-relative file or directory path to verify. |
| `api_base_url` | No | `https://lrve9eb946.execute-api.us-east-1.amazonaws.com` | Commercial HTTPS API Gateway base URL. |
| `fail_on_findings` | No | `'true'` | Exit non-zero if inferred latches, syntax errors, unsatisfied constraints, or high-risk AST calls are detected. |

### Action Outputs

| Output | Description |
| :--- | :--- |
| `job_id` | Unique job identifier recorded in your tenant billing ledger. |
| `verdict` | Deterministic verification verdict (`PASS` or `FINDINGS_DETECTED`). |
| `output_sha256` | Verified SHA-256 digest of the downloaded JSON report. |
| `receipt_sha256` | Canonical `receipt_verification_sha256` seal of the signed SLA receipt. |

---

## Production Procurement & Support

- **AWS Marketplace Pay-As-You-Go (`ProductCode: ea4arh1wuducd136k5n5kgg2j`)**: Consolidated onto your existing AWS invoice with Standard and 50% Early-Adopter Charter pricing (`$0.075` / Code or RTL audit, `$0.025` / R1CS circuit check, `$0.10` / VCF callset under the 50% Early-Adopter Charter rate; see `https://www.aethercomputeseries.com/pricing/`).
- **Prepaid API Credit Packs & Enterprise Net-30 POs**: Contact `info@aethercomputeseries.com`.
- **Technical & SLA Support**: `support@aethercomputeseries.com` | Documentation: `https://www.aethercomputeseries.com/docs/`.

#!/usr/bin/env python3
"""
AETHER COMPUTE Zero-Dependency GitHub Actions & CLI Verification Runner
(`aether_ci_verify_cli.py`)
=======================================================================
Submits Verilog/SystemVerilog (`.v`/`.sv`), Python (`.py`), Zero-Knowledge
R1CS/STARK (`.json`), Biogenomic VCF (`.vcf`), or Geospatial NDVI (`.csv`)
targets to the AETHER COMPUTE HTTPS Gateway, verifies downloaded deliverables
against signed SHA-256 SLA receipts, writes a Markdown report to
`$GITHUB_STEP_SUMMARY`, and exports `$GITHUB_OUTPUT`.

Also supports `--offline-selftest` for air-gapped CI dry-run validation.

Provider: AETHER COMPUTE a series of AETHER Enterprises, LLC
Website : https://www.aethercomputeseries.com
Support : support@aethercomputeseries.com
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.request
import uuid

sys.dont_write_bytecode = True

SUPPORTED_EXTS = {".v", ".sv", ".py", ".json", ".vcf", ".csv"}
FILE_BATCH_WORKLOADS = {
    "RTL_VERILOG_SYNTHESIS_LINT",
    "ZK_MERSENNE31_R1CS_CIRCUIT",
    "ZK_STARK_FRI_PROVER",
    "BIOGENOMIC_VCF_CALLSET",
    "GEOSPATIAL_NDVI_RASTER",
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _https_request(
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    body_bytes: Optional[bytes] = None,
    timeout_val: float = 25.0,
) -> Tuple[int, bytes]:
    ctx = ssl.create_default_context()
    req_headers = {"User-Agent": "AetherGitHubVerifyAction/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout_val) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read()
            code = int(exc.code)
        finally:
            exc.close()
        return code, raw


def collect_target_files(target: Path, max_files: int = 12) -> List[Path]:
    if target.is_file():
        return [target]
    if not target.is_dir():
        raise FileNotFoundError(f"Target path not found: {target}")
    found: List[Path] = []
    for p in sorted(target.rglob("*")):
        if (
            p.is_file()
            and p.suffix.lower() in SUPPORTED_EXTS
            and "__pycache__" not in p.parts
            and ".git" not in p.parts
        ):
            found.append(p)
            if len(found) >= max_files:
                break
    if not found:
        raise ValueError(f"No supported verification files found under {target}")
    return found


def verify_sla_receipt_digests(output_bytes: bytes, sla_receipt: Dict[str, Any]) -> str:
    actual_out_sha = _sha256_bytes(output_bytes)
    expected_out_sha = str(sla_receipt.get("output_sha256") or "").strip().lower()
    if expected_out_sha and actual_out_sha != expected_out_sha:
        raise ValueError(
            f"Output SHA-256 mismatch against SLA receipt: expected {expected_out_sha}, got {actual_out_sha}"
        )
    rec_copy = dict(sla_receipt)
    expected_seal = str(rec_copy.pop("receipt_verification_sha256", "") or "").strip().lower()
    if expected_seal:
        canonical = _sha256_bytes(json.dumps(rec_copy, sort_keys=True).encode("utf-8"))
        if canonical != expected_seal:
            raise ValueError(
                f"SLA receipt seal mismatch: expected {expected_seal}, computed {canonical}"
            )
    return actual_out_sha


def run_offline_preflight_audit(files: List[Path], workload_type: str) -> Dict[str, Any]:
    findings: List[str] = []
    files_checked: List[Dict[str, Any]] = []

    for f in files:
        raw = f.read_bytes()
        src = raw.decode("utf-8", errors="replace")
        digest = _sha256_bytes(raw)
        ext = f.suffix.lower()
        item: Dict[str, Any] = {"file": f.name, "sha256": digest, "status": "PASS"}

        if ext in (".v", ".sv"):
            if not re.search(r"\bmodule\s+[A-Za-z_][A-Za-z0-9_$]*", src):
                item["status"] = "FAIL_NO_MODULE"
                findings.append(f"{f.name}: missing Verilog/SystemVerilog module declaration")
            if re.search(r"\balways_latch\b", src):
                item["status"] = "FAIL_LATCH"
                findings.append(f"{f.name}: explicit latch construct detected")
        elif ext == ".py":
            try:
                ast.parse(src)
            except SyntaxError as exc:
                item["status"] = f"FAIL_SYNTAX_LINE_{exc.lineno}"
                findings.append(f"{f.name}: Python syntax error on line {exc.lineno}")
            for bad in ("eval(", "exec(", "os.system(", "pickle.loads("):
                if bad in src:
                    item["status"] = "WARN_HIGH_RISK_CALL"
                    findings.append(f"{f.name}: high-risk primitive {bad[:-1]} detected")
        elif ext == ".json" and workload_type == "ZK_MERSENNE31_R1CS_CIRCUIT":
            try:
                doc = json.loads(src)
                if not isinstance(doc.get("constraints"), list) or not isinstance(doc.get("witness"), list):
                    item["status"] = "FAIL_R1CS_SCHEMA"
                    findings.append(f"{f.name}: R1CS JSON requires 'constraints' and 'witness' lists")
            except json.JSONDecodeError as exc:
                item["status"] = "FAIL_JSON"
                findings.append(f"{f.name}: invalid JSON ({exc.msg})")
        elif ext == ".vcf":
            has_header = any(line.startswith("#CHROM") for line in src.splitlines())
            if not has_header:
                item["status"] = "FAIL_VCF_HEADER"
                findings.append(f"{f.name}: missing #CHROM header row in VCF callset")

        files_checked.append(item)

    verdict = "PASS" if not findings else "FINDINGS_DETECTED"
    report_obj = {
        "provider": "AETHER COMPUTE a series of AETHER Enterprises, LLC",
        "provider_domain": "https://aethercomputeseries.com",
        "mode": "offline_selftest",
        "workload_type": workload_type,
        "files_checked": files_checked,
        "findings": findings,
        "verdict": verdict,
    }
    out_bytes = json.dumps(report_obj, sort_keys=True).encode("utf-8")
    out_sha = _sha256_bytes(out_bytes)
    rec_sha = _sha256_bytes((out_sha + ":" + verdict).encode("utf-8"))
    return {
        "job_id": f"ci-selftest-{rec_sha[:12]}",
        "workload_type": workload_type,
        "verdict": verdict,
        "findings": findings,
        "files_checked": files_checked,
        "output_sha256": out_sha,
        "receipt_sha256": rec_sha,
    }


def submit_presigned_batch_file_job(
    api_base_url: str,
    api_key: str,
    workload_type: str,
    target_file: Path,
    poll_limit: int = 45,
    poll_pause: float = 1.25,
) -> Dict[str, Any]:
    base = api_base_url.rstrip("/")
    auth_hdr = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    payload_bytes = target_file.read_bytes()
    in_sha = _sha256_bytes(payload_bytes)
    job_id = f"ghci-{uuid.uuid4().hex[:14]}"
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", target_file.name)[:80] or "input_payload.dat"

    st_code, st_raw = _https_request(
        "POST",
        f"{base}/v1/customer/jobs/stage",
        headers={**auth_hdr, "Content-Type": "application/json"},
        body_bytes=json.dumps(
            {
                "job_id": job_id,
                "workload_type": workload_type,
                "filename": safe_name,
                "input_bytes": len(payload_bytes),
                "input_sha256": in_sha,
            }
        ).encode("utf-8"),
    )
    if st_code != 200:
        raise RuntimeError(f"Stage request returned HTTP {st_code}: {st_raw.decode('utf-8', errors='replace')}")
    stage_doc = json.loads(st_raw.decode("utf-8"))

    put_code, put_raw = _https_request(
        "PUT",
        str(stage_doc["presigned_put_url"]),
        headers={"x-amz-server-side-encryption": "AES256"},
        body_bytes=payload_bytes,
    )
    if put_code not in (200, 204):
        raise RuntimeError(f"Presigned S3 upload returned HTTP {put_code}: {put_raw.decode('utf-8', errors='replace')}")

    sub_code, sub_raw = _https_request(
        "POST",
        f"{base}/v1/customer/jobs/submit",
        headers={**auth_hdr, "Content-Type": "application/json"},
        body_bytes=json.dumps({"job_id": job_id}).encode("utf-8"),
    )
    if sub_code != 200:
        raise RuntimeError(f"Submit request returned HTTP {sub_code}: {sub_raw.decode('utf-8', errors='replace')}")

    for _ in range(poll_limit):
        p_code, p_raw = _https_request("GET", f"{base}/v1/customer/jobs/{job_id}", headers=auth_hdr)
        if p_code == 200:
            done_doc = json.loads(p_raw.decode("utf-8"))
            sla_rec = done_doc.get("sla_receipt") or {}
            dl_code, dl_bytes = _https_request("GET", str(done_doc["presigned_output_get_url"]))
            if dl_code != 200:
                raise RuntimeError(f"Failed downloading output report: HTTP {dl_code}")
            out_sha = verify_sla_receipt_digests(dl_bytes, sla_rec)
            quarantined = bool(done_doc.get("quarantined") or sla_rec.get("quarantined"))
            verdict = "FINDINGS_DETECTED" if quarantined else "PASS"
            findings = [str(done_doc.get("diagnostic") or "Validation quarantined at zero charge")] if quarantined else []
            return {
                "job_id": job_id,
                "workload_type": workload_type,
                "verdict": verdict,
                "findings": findings,
                "files_checked": [{"file": target_file.name, "status": "QUARANTINED" if quarantined else "VERIFIED"}],
                "output_sha256": out_sha,
                "receipt_sha256": str(sla_rec.get("receipt_verification_sha256") or ""),
            }
        if p_code != 202:
            raise RuntimeError(f"Job poll returned HTTP {p_code}: {p_raw.decode('utf-8', errors='replace')}")
        time.sleep(poll_pause)

    raise TimeoutError(f"Job {job_id} remained in progress past polling window")


def submit_remote_specialist_audit(
    api_base_url: str,
    api_key: str,
    files: List[Path],
    poll_limit: int = 45,
    poll_pause: float = 1.25,
) -> Dict[str, Any]:
    base = api_base_url.rstrip("/")
    bundle = "\n\n".join(
        f"### File: {f.name}\n{f.read_text(encoding='utf-8', errors='replace')[:12000]}"
        for f in files
    )
    req_doc = {
        "model": "aether-specialist-code-rtl-v1",
        "temperature": 0.0,
        "messages": [
            {
                "role": "system",
                "content": "Audit the submitted repository files for RTL synthesis safety and AST security.",
            },
            {"role": "user", "content": bundle[:48000]},
        ],
    }
    auth_hdr = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    q_code, q_raw = _https_request(
        "POST",
        f"{base}/v1/customer/ai/chat/completions",
        headers={**auth_hdr, "Content-Type": "application/json"},
        body_bytes=json.dumps(req_doc).encode("utf-8"),
    )
    if q_code not in (200, 202):
        raise RuntimeError(f"Specialist submission returned HTTP {q_code}: {q_raw.decode('utf-8', errors='replace')}")
    queued = json.loads(q_raw.decode("utf-8"))
    job_id = str(queued.get("job_id") or queued.get("id"))

    for _ in range(poll_limit):
        p_code, p_raw = _https_request(
            "GET",
            f"{base}/v1/customer/ai/chat/completions/{job_id}",
            headers=auth_hdr,
        )
        if p_code == 200:
            p_body = json.loads(p_raw.decode("utf-8"))
            sla_rec = p_body.get("sla_receipt") or {}
            out_url = str(p_body.get("presigned_output_get_url") or "")
            out_sha = str(sla_rec.get("output_sha256") or "")
            if out_url:
                dl_code, dl_bytes = _https_request("GET", out_url)
                if dl_code == 200:
                    out_sha = verify_sla_receipt_digests(dl_bytes, sla_rec)
            content = str((((p_body.get("choices") or [{}])[0]).get("message") or {}).get("content") or "")
            has_fail = "FINDINGS_DETECTED" in content or "FAIL_" in content
            return {
                "job_id": job_id,
                "workload_type": "SPECIALIST_AI_BATCH_CODE_RTL_AUDIT",
                "verdict": "FINDINGS_DETECTED" if has_fail else "PASS",
                "findings": [] if not has_fail else [content[:240]],
                "files_checked": [{"file": f.name, "status": "AUDITED"} for f in files],
                "output_sha256": out_sha,
                "receipt_sha256": str(sla_rec.get("receipt_verification_sha256") or ""),
            }
        if p_code != 202:
            raise RuntimeError(f"Completion poll returned HTTP {p_code}: {p_raw.decode('utf-8', errors='replace')}")
        time.sleep(poll_pause)

    raise TimeoutError(f"Specialist job {job_id} remained in progress past polling window")


def emit_github_outputs(result: Dict[str, Any]) -> None:
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"job_id={result['job_id']}\n")
            fh.write(f"verdict={result['verdict']}\n")
            fh.write(f"output_sha256={result['output_sha256']}\n")
            fh.write(f"receipt_sha256={result['receipt_sha256']}\n")

    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_sum:
        with open(gh_sum, "a", encoding="utf-8") as fh:
            fh.write("## AETHER COMPUTE Deterministic CI/CD Verification Receipt\n\n")
            fh.write("| Field | Value |\n")
            fh.write("| :--- | :--- |\n")
            fh.write(f"| **Job ID** | `{result['job_id']}` |\n")
            fh.write(f"| **Workload Type** | `{result.get('workload_type', '')}` |\n")
            fh.write(f"| **Verdict** | **{result['verdict']}** |\n")
            fh.write(f"| **Output SHA-256** | `{result['output_sha256']}` |\n")
            fh.write(f"| **SLA Receipt SHA-256** | `{result['receipt_sha256']}` |\n")
            fh.write("| **Provider** | `https://aethercomputeseries.com` |\n")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="AETHER COMPUTE GitHub Actions & CLI Verification Runner")
    ap.add_argument("--workload-type", default="SPECIALIST_AI_BATCH_CODE_RTL_AUDIT")
    ap.add_argument("--target-path", required=True)
    ap.add_argument("--api-base-url", default="https://lrve9eb946.execute-api.us-east-1.amazonaws.com")
    ap.add_argument("--fail-on-findings", default="true")
    ap.add_argument("--offline-selftest", action="store_true")
    args = ap.parse_args(argv)

    wtype = str(args.workload_type).strip()
    files = collect_target_files(Path(args.target_path))
    api_key = os.environ.get("AETHER_API_KEY", "").strip()

    if args.offline_selftest:
        result = run_offline_preflight_audit(files, wtype)
    elif not api_key.startswith("ak_live_"):
        raise ValueError("Missing valid AETHER_API_KEY (expected Bearer token starting with ak_live_)")
    elif wtype in FILE_BATCH_WORKLOADS:
        result = submit_presigned_batch_file_job(args.api_base_url, api_key, wtype, files[0])
    else:
        result = submit_remote_specialist_audit(args.api_base_url, api_key, files)

    emit_github_outputs(result)
    print(json.dumps(result, indent=2, sort_keys=True))
    if str(args.fail_on_findings).lower() == "true" and result["verdict"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

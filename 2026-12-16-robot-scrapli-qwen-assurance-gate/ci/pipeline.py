#!/usr/bin/env python3
"""
Automated network change assurance pipeline invoked by /srv/git/netops.git/hooks/post-receive.

Workflow for every push to refs/heads/main (old_rev -> new_rev):
  Step 1 [PRE-SNAPSHOT]          : Archive last_good_snapshot (or old_rev devices) and run
                                   pre-change Robot Framework assurance suite.
  Step 2 [DEPLOY]                : Check out new_rev, save git diff, and deploy to live routers
                                   via devices/deploy.py --no-wait --settle-seconds 15.
  Step 3 [POST-CHANGE ASSURANCE] : Run Robot Framework assurance suite against live routers.
    - PASS -> update /srv/deploy/last_good_rev and /srv/deploy/last_good_snapshot/.
    - FAIL ->
      Step 4 [LLM EXPLAINER]       : Run assurance/explainer.py on post-robot/output.xml +
                                     change.diff (never applies any fix itself).
      Step 5 [AUTO-ROLLBACK]       : Restore /srv/deploy/last_good_snapshot to live routers via
                                     devices/rollback.py and wait for routing convergence.
      Step 6 [RECOVERY ASSURANCE]  : Re-run Robot Framework assurance suite to prove recovery.
                                     Keep /srv/deploy/last_good_rev at the known-good SHA.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

ZERO_REV = "0" * 40
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
BANNER_LINE = "=" * 72
SUB_LINE = "-" * 72


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(line_buffering=True)


def load_redaction_tokens(lab_dir: Path) -> List[str]:
    """
    Read secret strings from .env in memory ONLY to redact them if they ever
    appear in subprocess output. Never log or print these values.
    """
    candidates = []
    env_override = os.environ.get("RF_LAB_ENV")
    if env_override:
        candidates.append(Path(env_override))
    candidates.extend([lab_dir / ".env", Path.home() / "rf-lab" / ".env"])

    secrets: List[str] = []
    for key in ("LLM_BASE_URL", "LLM_API_KEY"):
        val = os.environ.get(key, "").strip()
        if val:
            secrets.append(val)

    for env_path in candidates:
        if not env_path.is_file():
            continue
        try:
            for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k in ("LLM_BASE_URL", "LLM_API_KEY") and v:
                    secrets.append(v)
                    if k == "LLM_BASE_URL":
                        parsed = urlparse(v)
                        if parsed.netloc:
                            secrets.append(parsed.netloc)
                        if parsed.hostname:
                            secrets.append(parsed.hostname)
        except OSError:
            pass
        break

    # Longest first so full URLs are scrubbed before hostnames.
    uniq = sorted({s for s in secrets if len(s) >= 6}, key=len, reverse=True)
    return uniq


def redact(text: str, tokens: Sequence[str]) -> str:
    out = text
    for tok in tokens:
        if tok in out:
            out = out.replace(tok, "[REDACTED]")
    return out


def print_banner(title: str) -> None:
    print("")
    print(BANNER_LINE)
    print(title)
    print(BANNER_LINE)


def print_step(title: str) -> None:
    print("")
    print(SUB_LINE)
    print(title)
    print(SUB_LINE)


def update_latest_symlink(deploy_root: Path, run_dir: Path) -> None:
    latest = deploy_root / "latest"
    tmp_link = deploy_root / f".latest.tmp.{os.getpid()}"
    if tmp_link.is_symlink() or tmp_link.exists():
        tmp_link.unlink()
    tmp_link.symlink_to(run_dir)
    os.replace(tmp_link, latest)


def atomic_copy_dir(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".{dst.name}.tmp.", dir=str(dst.parent)))
    try:
        shutil.copytree(src, tmp_dir, dirs_exist_ok=True)
        old_backup: Optional[Path] = None
        if dst.exists():
            old_backup = dst.parent / f".{dst.name}.old.{os.getpid()}"
            if old_backup.exists():
                shutil.rmtree(old_backup)
            os.replace(dst, old_backup)
        os.replace(tmp_dir, dst)
        if old_backup and old_backup.exists():
            shutil.rmtree(old_backup)
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def run_streaming(
    cmd: Sequence[str],
    *,
    cwd: Path,
    env: Optional[Dict[str, str]] = None,
    log_path: Optional[Path] = None,
    redaction_tokens: Sequence[str] = (),
    timeout: int = 300,
) -> Tuple[int, str]:
    """Run a subprocess, streaming redacted lines live to stdout and optionally saving to log_path."""
    proc_env = os.environ.copy()
    for git_var in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    ):
        proc_env.pop(git_var, None)
    proc_env["PYTHONUNBUFFERED"] = "1"
    proc_env["NO_COLOR"] = "1"
    if env:
        proc_env.update(env)

    captured: List[str] = []
    proc = subprocess.Popen(
        list(cmd),
        cwd=str(cwd),
        env=proc_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = redact(line, redaction_tokens)
            sys.stdout.write(clean)
            captured.append(clean)
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        msg = f"\n[CI PIPELINE ERROR] Command timed out after {timeout}s.\n"
        sys.stdout.write(msg)
        captured.append(msg)
        rc = 124

    full_out = "".join(captured)
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(full_out, encoding="utf-8")
    return rc, full_out


def git_archive_to_dir(repo_dir: Path, rev: str, dest_dir: Path, subpath: Optional[str] = None) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["git", f"--git-dir={repo_dir}", "archive", rev]
    if subpath:
        cmd.append(subpath)
    p_git = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p_tar = subprocess.Popen(
        ["tar", "-x", "-C", str(dest_dir)],
        stdin=p_git.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert p_git.stdout is not None
    p_git.stdout.close()
    _, tar_err = p_tar.communicate()
    _, git_err = p_git.communicate()
    if p_git.returncode != 0:
        raise RuntimeError(f"git archive {rev} failed: {git_err.decode('utf-8', 'replace').strip()}")
    if p_tar.returncode != 0:
        raise RuntimeError(f"tar extract failed: {tar_err.decode('utf-8', 'replace').strip()}")


def git_diff_devices(repo_dir: Path, old_rev: str, new_rev: str) -> str:
    base_rev = EMPTY_TREE_SHA if (not old_rev or old_rev == ZERO_REV) else old_rev
    res = subprocess.run(
        ["git", f"--git-dir={repo_dir}", "diff", "--no-color", base_rev, new_rev, "--", "devices"],
        text=True,
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        return f"# git diff failed (rc={res.returncode}): {res.stderr.strip()}\n"
    return res.stdout


def prepare_suites_dir(candidate_dir: Optional[Path], lab_dir: Path) -> Path:
    """
    Prefer approved Robot suites in candidate_dir/assurance/suites if present,
    ensuring sibling NetKeywords.py and inventory.yaml resolve cleanly for both
    `Library NetKeywords.py` and `Library ../NetKeywords.py`.
    Fallback to lab_dir/assurance/suites.
    """
    lab_assurance = lab_dir / "assurance"
    lab_suites = lab_assurance / "suites"

    if candidate_dir is not None:
        cand_assurance = candidate_dir / "assurance"
        cand_suites = cand_assurance / "suites"
        if cand_suites.is_dir() and list(cand_suites.glob("*.robot")):
            for helper_name in ("NetKeywords.py", "inventory.yaml"):
                src = lab_assurance / helper_name
                dst = cand_assurance / helper_name
                if src.is_file() and not dst.exists():
                    try:
                        dst.symlink_to(src)
                    except OSError:
                        shutil.copy2(src, dst)
            return cand_suites

    return lab_suites


def run_robot_suite(
    *,
    robot_bin: Path,
    suites_dir: Path,
    output_dir: Path,
    suite_name: str,
    lab_dir: Path,
    redaction_tokens: Sequence[str],
) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(robot_bin),
        "--pythonpath",
        str(lab_dir / "assurance"),
        "--outputdir",
        str(output_dir),
        "--output",
        "output.xml",
        "--log",
        "log.html",
        "--report",
        "report.html",
        "--consolecolors",
        "off",
        "--consolewidth",
        "100",
        "--name",
        suite_name,
        str(suites_dir),
    ]
    env = {
        "RF_LAB_DIR": str(lab_dir),
        "RF_INVENTORY": str(lab_dir / "assurance" / "inventory.yaml"),
        "RF_INVENTORY_PATH": str(lab_dir / "assurance" / "inventory.yaml"),
    }
    rc, _ = run_streaming(
        cmd,
        cwd=lab_dir,
        env=env,
        log_path=output_dir / "robot_console.log",
        redaction_tokens=redaction_tokens,
        timeout=300,
    )
    return rc


def read_last_good_rev(deploy_root: Path, fallback: str) -> str:
    rev_file = deploy_root / "last_good_rev"
    if rev_file.is_file():
        val = rev_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    return fallback


def write_last_good_rev(deploy_root: Path, rev: str) -> None:
    rev_file = deploy_root / "last_good_rev"
    tmp_file = deploy_root / f".last_good_rev.tmp.{os.getpid()}"
    tmp_file.write_text(rev + "\n", encoding="utf-8")
    os.replace(tmp_file, rev_file)


def write_result_json(run_dir: Path, data: Dict[str, object]) -> None:
    (run_dir / "result.json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    configure_stdio()

    parser = argparse.ArgumentParser(
        description="Run the Robot Framework + Scrapli + local LLM change assurance pipeline."
    )
    parser.add_argument("--repo-dir", type=Path, default=Path("/srv/git/netops.git"))
    parser.add_argument("--old-rev", required=True)
    parser.add_argument("--new-rev", required=True)
    parser.add_argument("--ref", default="refs/heads/main")
    parser.add_argument(
        "--lab-dir",
        type=Path,
        default=Path(os.environ.get("RF_LAB_DIR", "/home/netops/rf-lab")),
    )
    parser.add_argument(
        "--deploy-root",
        type=Path,
        default=Path(os.environ.get("RF_DEPLOY_ROOT", "/srv/deploy")),
    )
    parser.add_argument("--settle-seconds", type=int, default=15)
    parser.add_argument("--skip-llm", action="store_true")
    args = parser.parse_args()

    lab_dir = args.lab_dir.resolve()
    deploy_root = args.deploy_root.resolve()
    repo_dir = args.repo_dir.resolve()
    venv_dir = Path(os.environ.get("RF_VENV_DIR", str(lab_dir / ".venv")))
    venv_python = venv_dir / "bin" / "python"
    robot_bin = venv_dir / "bin" / "robot"
    deploy_py = lab_dir / "devices" / "deploy.py"
    rollback_py = lab_dir / "devices" / "rollback.py"
    explainer_py = lab_dir / "assurance" / "explainer.py"

    redaction_tokens = load_redaction_tokens(lab_dir)

    short_old = args.old_rev[:8]
    short_new = args.new_rev[:8]
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = deploy_root / "runs" / f"{ts}-{short_new}"
    run_dir.mkdir(parents=True, exist_ok=True)
    update_latest_symlink(deploy_root, run_dir)

    last_good_rev = read_last_good_rev(deploy_root, args.old_rev)
    last_good_snapshot = deploy_root / "last_good_snapshot"

    result: Dict[str, object] = {
        "timestamp_utc": ts,
        "ref": args.ref,
        "old_rev": args.old_rev,
        "new_rev": args.new_rev,
        "last_good_rev_before": last_good_rev,
        "last_good_rev_after": last_good_rev,
        "run_dir": str(run_dir),
        "status": "STARTED",
        "pre_robot_rc": None,
        "deploy_rc": None,
        "post_robot_rc": None,
        "explainer_rc": None,
        "rollback_rc": None,
        "rollback_robot_rc": None,
    }

    print_banner(
        f"[CI ASSURANCE PIPELINE] Push {short_old} -> {short_new} on {args.ref}\n"
        f"Run directory: {run_dir}"
    )

    # ------------------------------------------------------------------
    # Step 1 [PRE-SNAPSHOT]
    # ------------------------------------------------------------------
    print_step("Step 1 [PRE-SNAPSHOT]: Archiving known-good configs and running pre-change Robot suite")
    pre_snapshot_dir = run_dir / "pre-snapshot"
    if last_good_snapshot.is_dir() and any(last_good_snapshot.iterdir()):
        shutil.copytree(last_good_snapshot, pre_snapshot_dir, dirs_exist_ok=True)
        print(f"[PRE-SNAPSHOT] Archived known-good snapshot ({last_good_rev[:8]}) -> {pre_snapshot_dir}")
    elif args.old_rev and args.old_rev != ZERO_REV:
        git_archive_to_dir(repo_dir, args.old_rev, pre_snapshot_dir, subpath="devices")
        atomic_copy_dir(pre_snapshot_dir, last_good_snapshot)
        print(f"[PRE-SNAPSHOT] Archived git rev {short_old} devices/ -> {pre_snapshot_dir}")
    else:
        pre_snapshot_dir.mkdir(parents=True, exist_ok=True)
        print("[PRE-SNAPSHOT] No prior snapshot available; proceeding with initial run.")

    pre_suites_dir = prepare_suites_dir(None, lab_dir)
    pre_robot_dir = run_dir / "pre-robot"
    pre_rc = run_robot_suite(
        robot_bin=robot_bin,
        suites_dir=pre_suites_dir,
        output_dir=pre_robot_dir,
        suite_name="Pre-Change Assurance",
        lab_dir=lab_dir,
        redaction_tokens=redaction_tokens,
    )
    result["pre_robot_rc"] = pre_rc
    if pre_rc == 0:
        print("[PRE-SNAPSHOT] Pre-change Robot assurance: PASS")
    else:
        print(f"[PRE-SNAPSHOT] Pre-change Robot assurance exited with code {pre_rc} (continuing).")

    # ------------------------------------------------------------------
    # Step 2 [DEPLOY]
    # ------------------------------------------------------------------
    print_step(f"Step 2 [DEPLOY]: Checking out {short_new} and deploying to live routers")
    candidate_dir = run_dir / "candidate"
    git_archive_to_dir(repo_dir, args.new_rev, candidate_dir)
    print(f"[DEPLOY] Extracted commit {short_new} -> {candidate_dir}")

    diff_text = git_diff_devices(repo_dir, args.old_rev, args.new_rev)
    diff_file = run_dir / "change.diff"
    diff_file.write_text(diff_text, encoding="utf-8")
    diff_lines = len(diff_text.splitlines())
    print(f"[DEPLOY] Saved devices/ git diff ({diff_lines} lines) -> {diff_file}")

    deploy_cmd = [
        str(venv_python),
        str(deploy_py),
        "--config-dir",
        str(candidate_dir),
        "--no-wait",
        "--settle-seconds",
        str(args.settle_seconds),
    ]
    deploy_rc, _ = run_streaming(
        deploy_cmd,
        cwd=lab_dir,
        log_path=run_dir / "deploy.log",
        redaction_tokens=redaction_tokens,
        timeout=240,
    )
    result["deploy_rc"] = deploy_rc
    if deploy_rc != 0:
        print_banner(
            f"PIPELINE RESULT: FAIL — Deploy script exited with code {deploy_rc}\n"
            "Initiating safety rollback to last_good_snapshot..."
        )
        rb_rc, _ = run_streaming(
            [str(venv_python), str(rollback_py), "--config-dir", str(last_good_snapshot)],
            cwd=lab_dir,
            log_path=run_dir / "rollback.log",
            redaction_tokens=redaction_tokens,
            timeout=240,
        )
        result["rollback_rc"] = rb_rc
        result["status"] = "DEPLOY_ERROR"
        write_result_json(run_dir, result)
        return 1

    # ------------------------------------------------------------------
    # Step 3 [POST-CHANGE ASSURANCE]
    # ------------------------------------------------------------------
    print_step("Step 3 [POST-CHANGE ASSURANCE]: Running Robot Framework assurance suite against live routers")
    post_suites_dir = prepare_suites_dir(candidate_dir, lab_dir)
    post_robot_dir = run_dir / "post-robot"
    post_rc = run_robot_suite(
        robot_bin=robot_bin,
        suites_dir=post_suites_dir,
        output_dir=post_robot_dir,
        suite_name="Post-Change Assurance",
        lab_dir=lab_dir,
        redaction_tokens=redaction_tokens,
    )
    result["post_robot_rc"] = post_rc

    if post_rc == 0:
        cand_devices = candidate_dir / "devices"
        if cand_devices.is_dir():
            snap_stage = run_dir / ".new_good_snapshot"
            snap_stage.mkdir(parents=True, exist_ok=True)
            shutil.copytree(cand_devices, snap_stage / "devices", dirs_exist_ok=True)
            atomic_copy_dir(snap_stage, last_good_snapshot)
            shutil.rmtree(snap_stage, ignore_errors=True)
        write_last_good_rev(deploy_root, args.new_rev)
        result["last_good_rev_after"] = args.new_rev
        result["status"] = "PASS"
        write_result_json(run_dir, result)

        print_banner(
            f"PIPELINE RESULT: PASS\n"
            f"Commit {short_new} verified live by Robot Framework.\n"
            f"Updated last_good_rev -> {short_new}\n"
            f"Reports: {post_robot_dir / 'report.html'}"
        )
        return 0

    # ------------------------------------------------------------------
    # FAIL PATH: Explain via LLM -> Auto-Rollback -> Prove Recovery
    # ------------------------------------------------------------------
    print_banner(
        f"PIPELINE RESULT: FAIL — Robot assurance caught broken intent(s) (exit={post_rc})\n"
        f"Commit {short_new} FAILED live verification. Starting LLM explanation and auto-rollback."
    )

    # Step 4 [LLM EXPLAINER]
    print_step("Step 4 [LLM EXPLAINER]: Analyzing post-robot/output.xml with local LLM (read-only)")
    explanation_out = run_dir / "llm_explanation.md"
    if args.skip_llm:
        print("[LLM EXPLAINER] Skipped (--skip-llm).")
        result["explainer_rc"] = 0
    elif not explainer_py.is_file():
        print(f"[LLM EXPLAINER] WARNING: Explainer script not found at {explainer_py}; continuing to rollback.")
        result["explainer_rc"] = 127
    else:
        explainer_cmd = [
            str(venv_python),
            str(explainer_py),
            "--output-xml",
            str(post_robot_dir / "output.xml"),
            "--diff-file",
            str(diff_file),
            "--report-out",
            str(explanation_out),
        ]
        exp_rc, _ = run_streaming(
            explainer_cmd,
            cwd=lab_dir,
            log_path=run_dir / "explainer.log",
            redaction_tokens=redaction_tokens,
            timeout=780,
        )
        result["explainer_rc"] = exp_rc
        if exp_rc == 0:
            print(f"[LLM EXPLAINER] Plain-English explanation saved -> {explanation_out}")
        else:
            print(
                f"[LLM EXPLAINER] WARNING: Explainer exited with code {exp_rc}. "
                "Proceeding with automatic rollback regardless."
            )

    # Step 5 [AUTO-ROLLBACK]
    print_step(
        f"Step 5 [AUTO-ROLLBACK]: Restoring known-good snapshot ({last_good_rev[:8]}) to live routers"
    )
    rollback_cmd = [
        str(venv_python),
        str(rollback_py),
        "--config-dir",
        str(last_good_snapshot),
    ]
    rb_rc, _ = run_streaming(
        rollback_cmd,
        cwd=lab_dir,
        log_path=run_dir / "rollback.log",
        redaction_tokens=redaction_tokens,
        timeout=240,
    )
    result["rollback_rc"] = rb_rc
    if rb_rc != 0:
        print(f"[AUTO-ROLLBACK] WARNING: rollback.py exited with code {rb_rc}.")

    # Step 6 [RECOVERY ASSURANCE]
    print_step("Step 6 [RECOVERY ASSURANCE]: Re-running Robot Framework assurance suite to prove recovery")
    rollback_robot_dir = run_dir / "rollback-robot"
    rb_robot_rc = run_robot_suite(
        robot_bin=robot_bin,
        suites_dir=pre_suites_dir,
        output_dir=rollback_robot_dir,
        suite_name="Rollback Recovery Assurance",
        lab_dir=lab_dir,
        redaction_tokens=redaction_tokens,
    )
    result["rollback_robot_rc"] = rb_robot_rc

    if rb_rc == 0 and rb_robot_rc == 0:
        result["status"] = "ROLLED_BACK"
        write_result_json(run_dir, result)
        print_banner(
            f"AUTO-ROLLBACK RECOVERY: PASS\n"
            f"Live routers restored to known-good commit {last_good_rev[:8]} and verified by Robot.\n"
            f"last_good_rev remains {last_good_rev[:8]} (push a fixed commit to main without force-push).\n"
            f"Failure report:  {post_robot_dir / 'report.html'}\n"
            f"LLM explanation: {explanation_out}\n"
            f"Recovery report: {rollback_robot_dir / 'report.html'}"
        )
        return 1

    result["status"] = "ROLLBACK_FAILED"
    write_result_json(run_dir, result)
    print_banner(
        f"AUTO-ROLLBACK RECOVERY: FAIL (rollback_rc={rb_rc}, robot_rc={rb_robot_rc})\n"
        f"Manual inspection required. Run artifacts: {run_dir}"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())

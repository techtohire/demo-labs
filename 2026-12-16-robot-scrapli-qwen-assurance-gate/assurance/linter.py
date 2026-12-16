"""Robot Framework libdoc keyword/argument linter and --dryrun validator.

Uses `robot.libdoc.LibraryDocumentation` to extract the exact authoritative
keyword catalog from `assurance/NetKeywords.py`, validates candidate `.robot`
suites via `robot.api.get_model`, and verifies every suite with `robot --dryrun`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml
from robot.api import get_model
from robot.api.parsing import ModelVisitor
from robot.libdoc import LibraryDocumentation, libdoc


ASSURANCE_DIR = Path(__file__).resolve().parent
DEFAULT_LIBRARY_PATH = ASSURANCE_DIR / "NetKeywords.py"
DEFAULT_INVENTORY_PATH = ASSURANCE_DIR / "inventory.yaml"
DEFAULT_LIBDOC_JSON = ASSURANCE_DIR / "NetKeywords.libdoc.json"


def normalize_kw(name: str) -> str:
    """Normalize a Robot Framework keyword name (case/space/underscore insensitive)."""
    return "".join(ch for ch in name.lower() if ch not in (" ", "_"))


@dataclass
class KeywordSpec:
    name: str
    normalized: str
    arg_names: List[str]
    required_args: List[str]
    optional_args: List[str]
    minargs: int
    maxargs: int
    signature: str
    doc: str


@dataclass
class LintIssue:
    category: str
    file: str
    line: int
    message: str


@dataclass
class SuiteValidationResult:
    file: str
    passed: bool
    test_count: int
    linter_issues: List[LintIssue] = field(default_factory=list)
    dryrun_rc: int = 0
    dryrun_errors: List[str] = field(default_factory=list)

    def all_error_lines(self) -> List[str]:
        lines = [
            f"[{issue.category}] {Path(issue.file).name}:{issue.line}: {issue.message}"
            for issue in self.linter_issues
        ]
        for err in self.dryrun_errors:
            lines.append(f"[dryrun_error] {Path(self.file).name}: {err}")
        return lines

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file": self.file,
            "passed": self.passed,
            "test_count": self.test_count,
            "linter_issues": [asdict(i) for i in self.linter_issues],
            "dryrun_rc": self.dryrun_rc,
            "dryrun_errors": self.dryrun_errors,
        }


def load_keyword_specs(
    library_path: Path = DEFAULT_LIBRARY_PATH,
) -> Dict[str, KeywordSpec]:
    """Load authoritative keyword signatures from NetKeywords.py via libdoc."""
    doc = LibraryDocumentation(str(library_path))
    specs: Dict[str, KeywordSpec] = {}
    for kw in doc.keywords:
        arg_names: List[str] = []
        required: List[str] = []
        optional: List[str] = []
        sig_parts: List[str] = []

        for arg in kw.args:
            arg_names.append(arg.name)
            if arg.required:
                required.append(arg.name)
                sig_parts.append(arg.name)
            else:
                optional.append(arg.name)
                default_repr = "" if arg.default is None else f"={arg.default}"
                sig_parts.append(f"{arg.name}{default_repr}")

        minargs = len(required)
        maxargs = len(arg_names)
        signature = f"{kw.name}({', '.join(sig_parts)})"
        spec = KeywordSpec(
            name=kw.name,
            normalized=normalize_kw(kw.name),
            arg_names=arg_names,
            required_args=required,
            optional_args=optional,
            minargs=minargs,
            maxargs=maxargs,
            signature=signature,
            doc=(kw.doc or "").strip(),
        )
        specs[spec.normalized] = spec
    return specs


def export_libdoc_json(
    library_path: Path = DEFAULT_LIBRARY_PATH,
    output_path: Path = DEFAULT_LIBDOC_JSON,
) -> Path:
    """Export Robot Framework libdoc JSON spec for NetKeywords.py."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    libdoc(str(library_path), str(output_path), format="JSON", quiet=True)
    return output_path


def format_keyword_spec_for_llm(
    specs: Dict[str, KeywordSpec],
    inventory_path: Path = DEFAULT_INVENTORY_PATH,
) -> str:
    """Build a compact, exact keyword reference for the LLM prompt."""
    lines = ["ALLOWED ROBOT FRAMEWORK KEYWORDS (from NetKeywords.py via libdoc):"]
    for spec in sorted(specs.values(), key=lambda s: s.name):
        first_doc_line = spec.doc.splitlines()[0] if spec.doc else ""
        args_display = "    ".join(
            a if a in spec.required_args else f"[{a}]" for a in spec.arg_names
        )
        lines.append(
            f"- `{spec.name}` | args ({spec.minargs}..{spec.maxargs}): "
            f"`{spec.name}    {args_display}` — {first_doc_line}"
        )

    if inventory_path.is_file():
        inv = yaml.safe_load(inventory_path.read_text(encoding="utf-8")) or {}
        devices = inv.get("devices") or {}
        lines.append("")
        lines.append("VALID INVENTORY DEVICE NAMES:")
        for name, info in devices.items():
            lines.append(
                f"- `{name}` (host={info.get('host')}, platform={info.get('platform')}, "
                f"role={info.get('role')}, mgmt_ip={info.get('mgmt_ip')})"
            )
    return "\n".join(lines)


def load_valid_devices(inventory_path: Path = DEFAULT_INVENTORY_PATH) -> Set[str]:
    if not inventory_path.is_file():
        return set()
    inv = yaml.safe_load(inventory_path.read_text(encoding="utf-8")) or {}
    return set((inv.get("devices") or {}).keys())


class _SuiteLintVisitor(ModelVisitor):
    def __init__(
        self,
        file_path: str,
        specs: Dict[str, KeywordSpec],
        valid_devices: Set[str],
    ) -> None:
        self.file_path = file_path
        self.specs = specs
        self.valid_devices = valid_devices
        self.issues: List[LintIssue] = []
        self.has_netkeywords_import = False
        self.has_testcase_section = False
        self.test_count = 0
        self._in_testcase = False
        self._current_test_name = ""
        self._current_test_kw_count = 0

    def _add(self, category: str, line: int, message: str) -> None:
        self.issues.append(
            LintIssue(
                category=category,
                file=self.file_path,
                line=int(line or 0),
                message=message,
            )
        )

    def visit_Error(self, node: Any) -> None:  # noqa: N802
        errors = getattr(node, "errors", None) or ()
        msg = "; ".join(str(e) for e in errors) if errors else f"Syntax error near: {node.tokens}"
        self._add("syntax_error", node.lineno, msg)

    def visit_LibraryImport(self, node: Any) -> None:  # noqa: N802
        raw_name = (node.name or "").strip()
        normalized_path = raw_name.replace("\\", "/")
        basename = Path(normalized_path).name.lower()
        if basename in ("netkeywords.py", "netkeywords"):
            self.has_netkeywords_import = True
        else:
            self._add(
                "invalid_library",
                node.lineno,
                f"Library '{raw_name}' is not allowed. Only '../NetKeywords.py' (or 'NetKeywords.py') may be imported.",
            )

    def visit_ResourceImport(self, node: Any) -> None:  # noqa: N802
        self._add(
            "invalid_import",
            node.lineno,
            f"Resource import '{node.name}' is disallowed; use NetKeywords.py directly.",
        )

    def visit_VariablesImport(self, node: Any) -> None:  # noqa: N802
        self._add(
            "invalid_import",
            node.lineno,
            f"Variables import '{node.name}' is disallowed.",
        )

    def visit_KeywordSection(self, node: Any) -> None:  # noqa: N802
        # Disallow custom user keywords so suites cannot invent wrappers outside NetKeywords.py
        if getattr(node, "body", None):
            non_empty = [
                item for item in node.body
                if item.__class__.__name__ not in ("EmptyLine", "Comment")
            ]
            if non_empty:
                self._add(
                    "disallowed_user_keyword",
                    node.lineno,
                    "Custom `*** Keywords ***` section is disallowed; call NetKeywords.py keywords directly in test cases.",
                )

    def visit_TestCaseSection(self, node: Any) -> None:  # noqa: N802
        self.has_testcase_section = True
        self.generic_visit(node)

    def visit_TestCase(self, node: Any) -> None:  # noqa: N802
        self.test_count += 1
        self._in_testcase = True
        self._current_test_name = (node.name or "").strip()
        self._current_test_kw_count = 0
        self.generic_visit(node)
        if self._current_test_kw_count == 0:
            self._add(
                "empty_test_case",
                node.lineno,
                f"Test case '{self._current_test_name}' has no keyword calls.",
            )
        self._in_testcase = False

    def visit_For(self, node: Any) -> None:  # noqa: N802
        self._add("disallowed_control_flow", node.lineno, "FOR loops are disallowed; write explicit test cases.")

    def visit_If(self, node: Any) -> None:  # noqa: N802
        self._add("disallowed_control_flow", node.lineno, "IF blocks are disallowed; write declarative keyword calls.")

    def visit_Try(self, node: Any) -> None:  # noqa: N802
        self._add("disallowed_control_flow", node.lineno, "TRY blocks are disallowed; write declarative keyword calls.")

    def visit_While(self, node: Any) -> None:  # noqa: N802
        self._add("disallowed_control_flow", node.lineno, "WHILE loops are disallowed; write declarative keyword calls.")

    def visit_KeywordCall(self, node: Any) -> None:  # noqa: N802
        if self._in_testcase:
            self._current_test_kw_count += 1

        if getattr(node, "assign", None):
            self._add(
                "disallowed_assignment",
                node.lineno,
                f"Variable assignment '{' '.join(node.assign)}' is not supported; NetKeywords assertions do not return values.",
            )

        raw_kw = (node.keyword or "").strip()
        check_kw = raw_kw
        if "." in raw_kw:
            prefix, rest = raw_kw.split(".", 1)
            if normalize_kw(prefix) == "netkeywords":
                check_kw = rest
            else:
                self._add(
                    "invented_keyword",
                    node.lineno,
                    f"Keyword '{raw_kw}' references disallowed library prefix '{prefix}'. "
                    f"Allowed keywords: {', '.join(sorted(s.name for s in self.specs.values()))}.",
                )
                return

        norm = normalize_kw(check_kw)
        spec = self.specs.get(norm)
        if spec is None:
            allowed = ", ".join(sorted(s.name for s in self.specs.values()))
            self._add(
                "invented_keyword",
                node.lineno,
                f"Unknown/invented keyword '{raw_kw}'. Allowed keywords: {allowed}.",
            )
            return

        args = list(getattr(node, "args", ()) or ())
        self._validate_arguments(node.lineno, spec, args)

    def _validate_arguments(
        self, line: int, spec: KeywordSpec, args: List[str]
    ) -> None:
        positional: List[str] = []
        named: Dict[str, str] = {}
        seen_named = False

        for arg in args:
            if "=" in arg:
                k, v = arg.split("=", 1)
                if k in spec.arg_names:
                    seen_named = True
                    if k in named:
                        self._add(
                            "wrong_arg_count",
                            line,
                            f"Duplicate named argument '{k}' for '{spec.signature}'.",
                        )
                        return
                    named[k] = v
                    continue
            if seen_named:
                self._add(
                    "wrong_arg_count",
                    line,
                    f"Positional argument '{arg}' cannot follow named argument in '{spec.signature}'.",
                )
                return
            positional.append(arg)

        # Map positional arguments to arg_names and check collisions/counts
        if len(positional) + len(named) > spec.maxargs:
            self._add(
                "wrong_arg_count",
                line,
                f"Keyword '{spec.name}' expects {spec.minargs}..{spec.maxargs} arguments "
                f"({spec.signature}), got {len(args)}: {args}.",
            )
            return

        bound: Dict[str, str] = {}
        for idx, val in enumerate(positional):
            if idx >= len(spec.arg_names):
                self._add(
                    "wrong_arg_count",
                    line,
                    f"Too many positional arguments for '{spec.signature}': got {len(positional)}.",
                )
                return
            bound[spec.arg_names[idx]] = val

        for k, v in named.items():
            if k in bound:
                self._add(
                    "wrong_arg_count",
                    line,
                    f"Argument '{k}' specified both positionally and by name in '{spec.signature}'.",
                )
                return
            bound[k] = v

        missing_required = [req for req in spec.required_args if req not in bound]
        if missing_required:
            self._add(
                "wrong_arg_count",
                line,
                f"Keyword '{spec.name}' missing required argument(s) {missing_required}. "
                f"Expected signature: {spec.signature}; got {args}.",
            )
            return

        # Validate device name against inventory.yaml when literal
        if "device" in bound and self.valid_devices:
            dev_val = bound["device"].strip()
            if not (dev_val.startswith("${") and dev_val.endswith("}")):
                if dev_val not in self.valid_devices:
                    self._add(
                        "invalid_device",
                        line,
                        f"Unknown device '{dev_val}' in '{spec.name}'. "
                        f"Valid devices: {', '.join(sorted(self.valid_devices))}.",
                    )


def run_robot_dryrun(
    suite_path: Path,
    pythonpath: Path = ASSURANCE_DIR,
) -> Tuple[int, List[str]]:
    """Run `robot --dryrun` on a suite and return (exit_code, error_lines)."""
    cmd = [
        sys.executable,
        "-m",
        "robot",
        "--dryrun",
        "--pythonpath",
        str(pythonpath),
        "--output",
        "NONE",
        "--log",
        "NONE",
        "--report",
        "NONE",
        str(suite_path),
    ]
    proc = subprocess.run(
        cmd,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )
    errors: List[str] = []
    if proc.stderr:
        for line in proc.stderr.splitlines():
            clean = line.strip()
            if clean:
                errors.append(clean)
    if proc.returncode != 0:
        for line in (proc.stdout or "").splitlines():
            clean = line.strip()
            if not clean:
                continue
            if "| FAIL |" in clean or clean.startswith("[ ERROR ]") or "No keyword with name" in clean or "expected" in clean.lower():
                errors.append(clean)
        if not errors:
            errors.append(f"robot --dryrun exited with code {proc.returncode}")
    return proc.returncode, errors


def validate_suite(
    suite_path: Path,
    *,
    library_path: Path = DEFAULT_LIBRARY_PATH,
    inventory_path: Path = DEFAULT_INVENTORY_PATH,
    specs: Optional[Dict[str, KeywordSpec]] = None,
    valid_devices: Optional[Set[str]] = None,
    run_dryrun: bool = True,
) -> SuiteValidationResult:
    """Validate one .robot suite with both libdoc AST linting and `robot --dryrun`."""
    specs = specs if specs is not None else load_keyword_specs(library_path)
    valid_devices = (
        valid_devices
        if valid_devices is not None
        else load_valid_devices(inventory_path)
    )

    if not suite_path.is_file():
        return SuiteValidationResult(
            file=str(suite_path),
            passed=False,
            test_count=0,
            linter_issues=[
                LintIssue("missing_file", str(suite_path), 0, f"Suite file not found: {suite_path}")
            ],
            dryrun_rc=2,
        )

    model = get_model(str(suite_path))
    visitor = _SuiteLintVisitor(str(suite_path), specs, valid_devices)
    visitor.visit(model)

    if not visitor.has_netkeywords_import:
        visitor.issues.append(
            LintIssue(
                "missing_library",
                str(suite_path),
                1,
                "Suite must import `Library    ../NetKeywords.py` in `*** Settings ***`.",
            )
        )
    if not visitor.has_testcase_section or visitor.test_count == 0:
        visitor.issues.append(
            LintIssue(
                "missing_test_cases",
                str(suite_path),
                1,
                "Suite must define `*** Test Cases ***` with at least one test case.",
            )
        )

    dryrun_rc = 0
    dryrun_errors: List[str] = []
    if run_dryrun:
        dryrun_rc, dryrun_errors = run_robot_dryrun(
            suite_path, pythonpath=library_path.parent
        )

    passed = (len(visitor.issues) == 0) and (dryrun_rc == 0) and (len(dryrun_errors) == 0)
    return SuiteValidationResult(
        file=str(suite_path),
        passed=passed,
        test_count=visitor.test_count,
        linter_issues=visitor.issues,
        dryrun_rc=dryrun_rc,
        dryrun_errors=dryrun_errors,
    )


def collect_robot_files(targets: List[str]) -> List[Path]:
    files: List[Path] = []
    for raw in targets:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(p.glob("*.robot")))
        else:
            files.append(p)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lint Robot Framework suites against NetKeywords.py libdoc + robot --dryrun."
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="Path(s) to .robot files or directories containing .robot suites.",
    )
    parser.add_argument(
        "--library",
        default=str(DEFAULT_LIBRARY_PATH),
        help="Path to NetKeywords.py library.",
    )
    parser.add_argument(
        "--inventory",
        default=str(DEFAULT_INVENTORY_PATH),
        help="Path to inventory.yaml.",
    )
    parser.add_argument(
        "--export-libdoc",
        action="store_true",
        help="Export assurance/NetKeywords.libdoc.json and print keyword summary.",
    )
    parser.add_argument(
        "--no-dryrun",
        action="store_true",
        help="Run static libdoc AST linting only (skip robot --dryrun).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print validation report as JSON.",
    )
    args = parser.parse_args()

    lib_path = Path(args.library)
    inv_path = Path(args.inventory)
    specs = load_keyword_specs(lib_path)

    if args.export_libdoc:
        out = export_libdoc_json(lib_path, DEFAULT_LIBDOC_JSON)
        print(f"Exported libdoc JSON: {out}")
        print(format_keyword_spec_for_llm(specs, inv_path))
        if not args.targets:
            return 0

    if not args.targets:
        parser.error("Provide at least one .robot file/directory or --export-libdoc.")

    files = collect_robot_files(args.targets)
    results = [
        validate_suite(
            f,
            library_path=lib_path,
            inventory_path=inv_path,
            specs=specs,
            run_dryrun=not args.no_dryrun,
        )
        for f in files
    ]

    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
    else:
        for res in results:
            status = "PASS" if res.passed else "FAIL"
            print(f"[{status}] {Path(res.file).name} ({res.test_count} tests, dryrun_rc={res.dryrun_rc})")
            for line in res.all_error_lines():
                print(f"  - {line}")

    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())

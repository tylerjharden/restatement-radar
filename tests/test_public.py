from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_CIK = "000183" + "8987"
BANNED = (
    "Co-Authored-" + "By",
    "Generated " + "with",
    "AI-" + "assisted",
    "Cursor " + "Agent",
)
SCAN_ROOTS = (
    ROOT / "src",
    ROOT / "web" / "src",
    ROOT / "deploy",
    ROOT / "README.md",
    ROOT / ".github",
    ROOT / "pyproject.toml",
)
CIK_ALLOW = {ROOT / "src" / "restatement_radar" / "manifest.py"}


def _files():
    for root in SCAN_ROOTS:
        if root.is_file():
            yield root
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if {"node_modules", ".next", "__pycache__"} & set(path.parts):
                continue
            if path.suffix in {".pyc", ".pyo"}:
                continue
            yield path


def test_public_surface_has_no_attribution_and_no_live_spwr_cik():
    offenders = []
    for path in _files():
        text = path.read_text(encoding="utf-8", errors="replace")
        folded = text.casefold()
        for phrase in BANNED:
            if phrase.casefold() in folded:
                offenders.append(f"{path.relative_to(ROOT)} contains {phrase}")
        if path not in CIK_ALLOW and FORBIDDEN_CIK in text:
            offenders.append(f"{path.relative_to(ROOT)} contains the live SPWR CIK")
    assert offenders == []


def test_wrangler_has_no_account_id():
    text = (ROOT / "deploy" / "wrangler.toml").read_text(encoding="utf-8")
    assert "account_id" not in text
    assert "ASSETS" in text

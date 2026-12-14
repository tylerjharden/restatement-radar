"""Fetch and strip the primary documents named in the locked manifest.

The manifest lists every filing but carries no bodies. This module downloads
each primary document from EDGAR, strips the markup, and writes one UTF-8 text
file per accession. benchmark/corpus-index.json records the SHA-256 of every
stripped text, so a rerun can prove it rebuilt the same corpus. The texts
themselves are not committed.

Block-level tags become line breaks, so item and footnote headings still start
a line. That is what the retrieval arm chunks on.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from restatement_radar.manifest import load_dataset
from restatement_radar.models import Dataset

_IX_HEADER = re.compile(r"(?is)<ix:header>.*?</ix:header>")
_SCRIPT = re.compile(r"(?is)<(script|style)\b.*?</\1>")
_COMMENT = re.compile(r"(?s)<!--.*?-->")
_BLOCK_BREAK = re.compile(r"(?i)</(?:p|div|tr|li|h[1-6]|table|title)\s*>|<br\s*/?>|<hr\s*/?>")
_TAG = re.compile(r"(?s)<[^>]+>")
_SPACES = re.compile(r"[ \t\r\f\v]+")


def strip_filing(raw: str) -> str:
    text = _IX_HEADER.sub(" ", raw)
    text = _SCRIPT.sub(" ", text)
    text = _COMMENT.sub(" ", text)
    text = _BLOCK_BREAK.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text).replace("\xa0", " ").replace("\u200b", "")
    lines = (_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _user_agent() -> str:
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if not agent or "@" not in agent:
        raise SystemExit("set SEC_USER_AGENT to a string with a contact email, as EDGAR requires")
    return agent


def _download(url: str, agent: str, attempts: int = 4) -> str:
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:  # network errors vary; retried then re-raised
            last = exc
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"download failed for {url}: {last}")


def corpus_path(directory: Path, accession: str) -> Path:
    return directory / f"{accession}.txt"


def fetch_corpus(dataset_path: Path, directory: Path, index_path: Path, delay: float = 0.2) -> dict:
    agent = _user_agent()
    dataset = load_dataset(dataset_path)
    directory.mkdir(parents=True, exist_ok=True)
    index: dict[str, dict] = {}
    if index_path.exists():
        index = json.loads(index_path.read_text(encoding="utf-8"))
    for company in dataset.companies:
        for filing in company.filings:
            target = corpus_path(directory, filing.accession)
            if not target.exists():
                text = strip_filing(_download(filing.url, agent))
                target.write_text(text, encoding="utf-8")
                time.sleep(delay)
            text = target.read_text(encoding="utf-8")
            index[filing.accession] = {
                "case_id": company.id,
                "form": filing.form,
                "filed": filing.filed.isoformat(),
                "url": filing.url,
                "chars": len(text),
                "manifest_stripped_chars": filing.stripped_chars,
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
    index_path.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return index


def attach_corpus(dataset: Dataset, directory: Path, index: dict | None = None) -> Dataset:
    """Return the dataset with filing text filled in. Checks hashes when an index is given."""
    companies = []
    for company in dataset.companies:
        filings = []
        for filing in company.filings:
            path = corpus_path(directory, filing.accession)
            if not path.exists():
                raise FileNotFoundError(f"missing corpus text for {filing.accession}: {path}")
            text = path.read_text(encoding="utf-8")
            if index is not None:
                expected = index.get(filing.accession, {}).get("sha256")
                actual = hashlib.sha256(text.encode("utf-8")).hexdigest()
                if expected != actual:
                    raise ValueError(f"corpus text for {filing.accession} does not match corpus-index.json")
            filings.append(dataclasses.replace(filing, text=text))
        companies.append(dataclasses.replace(company, filings=tuple(filings)))
    return dataclasses.replace(dataset, companies=tuple(companies))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="restatement-radar-corpus")
    parser.add_argument("--dataset", type=Path, default=Path("benchmark/datasets/restatement-radar-dataset.json"))
    parser.add_argument("--out", type=Path, required=True, help="directory for stripped texts")
    parser.add_argument("--index", type=Path, default=Path("benchmark/corpus-index.json"))
    args = parser.parse_args(argv)
    index = fetch_corpus(args.dataset, args.out, args.index)
    print(f"{len(index)} filings, {sum(row['chars'] for row in index.values())} chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())

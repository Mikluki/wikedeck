# ABOUTME: Checks data/refs.bib harder than the build: near-duplicates, broken encoding, Scholar artefacts, and, online, Crossref and arXiv.
# ABOUTME: Entry point: `wikedeck refs [KEY ...]` (offline), `--online` (also ask Crossref and arXiv); run in the content repository, or name it with --content-root.
"""Check the reference registry.

Offline, on top of everything the build rejects:

    near-duplicate titles   the same paper under two keys, e.g. a preprint and its journal version
    mojibake                text decoded twice ("MÃ©zard"), typical of copy-paste through a bad editor
    Scholar artefacts       titles or author lists cut with "...", titles in capitals
    LaTeX hazards           bare & % # that break the file when reused in a LaTeX paper
    uncited                 entries no page cites

`--online` sends each entry's DOI, arXiv id or title (nothing else) to the public Crossref
and arXiv APIs and reports where they disagree with the entry: a DOI that names another
paper, a wrong year or first author, an unknown id. For an entry without a link it searches
Crossref by title and prints a `doi = {...}` line to paste when one matches.

Errors exit 1; warnings do not. Keys given on the command line limit what is checked (and
looked up); duplicates are still searched against the whole file.
"""

import argparse
import difflib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from wikedeck import build
from wikedeck.bib import RefProblem, Refs, Bib

_REFS_FILE = "refs.bib"
_USER_AGENT = "deck-check-refs/1 (python urllib)"
# Title similarity (0..1, after folding). At or above _SAME_TITLE two titles name one paper;
# below _OTHER_PAPER a DOI's own title says it points at another paper; in between is
# worth a look. Typesetting alone ("Li x CoO 2", "&") scores above _SAME_TITLE.
_SAME_TITLE = 0.95
_NEAR_TITLE = 0.90
_OTHER_PAPER = 0.80
# Crossref's public pool (no API key) allows one request at a time.
_CROSSREF_WORKERS = 1
_RETRIES = 4
_MOJIBAKE = re.compile(r"Ã.|Â.|â€|Å\u0081|Ä\u0081")


def _found(level: str, ref: dict, message: str) -> RefProblem:
    return RefProblem(level, ref["_line"], ref["id"], message)


# ==== offline ====


class Offline:
    @staticmethod
    def findings(refs: list[dict], entries: dict, selected: set) -> list[RefProblem]:
        """Every offline problem among the selected keys, beyond what the build rejects."""
        out = []
        for ref in refs:
            key = ref["id"]
            if key not in selected:
                continue
            for field in ("title", "authors", "venue"):
                if _MOJIBAKE.search(ref[field] or ""):
                    out.append(_found("error", ref, f"{field} looks double-encoded: {ref[field]!r}"))
            if re.search(r"\.\.\.|…", ref["title"] + ref["authors"]):
                out.append(_found("warn", ref, "title or authors cut short with '...' (Scholar truncates); paste the full text"))
            letters = re.sub(r"[^A-Za-z]", "", ref["title"])
            if len(letters) > 12 and letters.isupper():
                out.append(_found("warn", ref, "title is all capitals"))
            raw = entries[key]
            for field in ("title", "author", "journal", "booktitle", "publisher"):
                if re.search(r"(?<!\\)[&%#]", raw.get(field, "")):
                    out.append(_found("warn", ref, f"{field} has a bare & % or #; escape it (\\&) so LaTeX can reuse the file"))
        out += Offline.near_duplicates(refs, selected)
        return out

    @staticmethod
    def near_duplicates(refs: list[dict], selected: set) -> list[RefProblem]:
        folded = [(ref, Refs.title_key(ref["title"])) for ref in refs]
        out = []
        for index, (ref_a, title_a) in enumerate(folded):
            for ref_b, title_b in folded[index + 1:]:
                if ref_a["id"] not in selected and ref_b["id"] not in selected:
                    continue
                if not title_a or not title_b or title_a == title_b:
                    continue  # equal titles are a build error already
                matcher = difflib.SequenceMatcher(None, title_a, title_b)
                if matcher.real_quick_ratio() >= _NEAR_TITLE and matcher.ratio() >= _NEAR_TITLE:
                    out.append(_found("warn", ref_b, f"title nearly equals {ref_a['id']} "
                                f"({matcher.ratio():.2f}); one paper under two keys?"))
        return out


# ==== online ====


class _Online:
    @staticmethod
    def fetch(url: str) -> bytes | None:
        """GET, waiting out rate limits (Retry-After) and server errors; None on 404."""
        request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        for attempt in range(_RETRIES):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return None
                retryable = exc.code == 429 or exc.code >= 500
                if not retryable or attempt == _RETRIES - 1:
                    raise
                wait = exc.headers.get("Retry-After", "")
                time.sleep(int(wait) if wait.isdigit() else 2 ** (attempt + 1))
        return None

    @staticmethod
    def plain(text: str) -> str:
        """Crossref titles carry HTML and MathML tags; keep the text."""
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()

    @staticmethod
    def similarity(first_title: str, second_title: str) -> float:
        return difflib.SequenceMatcher(None, Refs.title_key(first_title), Refs.title_key(second_title)).ratio()

    @staticmethod
    def first_surname(ref: dict) -> str:
        return Refs.title_key(ref["label"].rsplit(" ", 1)[0] if ref["year"] else ref["label"])

    @staticmethod
    def compare(ref: dict, source: str, title: str, year: int | None, author: str) -> list[RefProblem]:
        """Findings for one entry against what Crossref or arXiv holds for its id."""
        out = []
        match = _Online.similarity(ref["title"], title)
        if match < _OTHER_PAPER:
            out.append(_found("error", ref, f"{source} has a different title ({match:.2f}): {title!r}"))
        elif match < _SAME_TITLE:
            out.append(_found("warn", ref, f"{source} title differs ({match:.2f}): {title!r}"))
        # Preprint and print years differ by one routinely; more than that is a wrong entry.
        if year and ref["year"] and abs(year - ref["year"]) > 1:
            out.append(_found("error", ref, f"year {ref['year']}, {source} says {year}"))
        surname, theirs = _Online.first_surname(ref), Refs.title_key(author)
        if surname and theirs and surname not in theirs and theirs not in surname:
            out.append(_found("warn", ref, f"first author {ref['label'].rsplit(' ', 1)[0]!r}, {source} says {author!r}"))
        return out

    @staticmethod
    def crossref_doi(ref: dict) -> list[RefProblem]:
        body = _Online.fetch("https://api.crossref.org/works/" + urllib.parse.quote(ref["doi"], safe="/"))
        if body is None:
            return [_found("error", ref, f"doi {ref['doi']} is unknown to Crossref (typo, or not a Crossref DOI)")]
        work = json.loads(body)["message"]
        titles = [_Online.plain(raw_title) for raw_title in work.get("title", [])]
        for sub in work.get("subtitle", []):
            titles += [f"{main_title}: {_Online.plain(sub)}" for main_title in titles[:1]]
        title = max(titles, key=lambda candidate: _Online.similarity(ref["title"], candidate), default="")
        date = (work.get("issued") or work.get("published") or {}).get("date-parts", [[None]])[0]
        authors = work.get("author", [])
        author = (authors[0].get("family") or authors[0].get("name", "")) if authors else ""
        return _Online.compare(ref, "Crossref", title, date[0] if date else None, author)

    @staticmethod
    def crossref_search(ref: dict) -> list[RefProblem]:
        query = urllib.parse.urlencode({
            "query.bibliographic": f"{ref['title']} {ref['label']}",
            "rows": 3,
            "select": "DOI,title",
        })
        body = _Online.fetch("https://api.crossref.org/works?" + query)
        items = json.loads(body)["message"]["items"] if body else []
        scored = [(_Online.similarity(ref["title"], _Online.plain((work.get("title") or [""])[0])), work["DOI"])
                  for work in items]
        best = max(scored, default=(0, ""))
        if best[0] >= _NEAR_TITLE:
            return [_found("warn", ref, f"no DOI; Crossref matches ({best[0]:.2f}): doi = {{{best[1]}}}")]
        return []  # the build already warns about an entry without any link

    @staticmethod
    def arxiv(refs: list[dict]) -> list[RefProblem]:
        """One batched query for every arXiv id (arXiv asks for few, large requests)."""
        if not refs:
            return []
        ids = [ref["arxiv"] for ref in refs]
        query = urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
        body = _Online.fetch("https://export.arxiv.org/api/query?" + query)
        atom = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
        found = {}
        for entry in ET.fromstring(body or b"<feed/>").findall("a:entry", atom):
            abs_id = (entry.findtext("a:id", "", atom) or "").rsplit("/abs/", 1)[-1]
            found[re.sub(r"v\d+$", "", abs_id)] = entry
        out = []
        for ref in refs:
            entry = found.get(re.sub(r"v\d+$", "", ref["arxiv"]))
            title = entry.findtext("a:title", "", atom) if entry is not None else ""
            if entry is None or not title or title.strip() == "Error":
                out.append(_found("error", ref, f"arXiv id {ref['arxiv']} is unknown to arXiv"))
                continue
            published = entry.findtext("a:published", "", atom)
            author = entry.findtext("a:author/a:name", "", atom).split()
            out += _Online.compare(ref, "arXiv", re.sub(r"\s+", " ", title).strip(),
                                   int(published[:4]) if published[:4].isdigit() else None,
                                   author[-1] if author else "")
            journal_doi = entry.findtext("arxiv:doi", "", atom)
            if journal_doi and not ref["doi"]:
                out.append(_found("warn", ref, f"arXiv lists the published version: doi = {{{journal_doi}}}"))
        return out

    @staticmethod
    def findings(refs: list[dict]) -> list[RefProblem]:
        by_doi = [ref for ref in refs if ref["doi"]]
        by_arxiv = [ref for ref in refs if ref["arxiv"] and not ref["doi"]]
        unlinked = [ref for ref in refs if not ref["doi"] and not ref["arxiv"] and ref["title"]]
        jobs = [(_Online.crossref_doi, ref) for ref in by_doi] + [(_Online.crossref_search, ref) for ref in unlinked]
        out = []
        with ThreadPoolExecutor(_CROSSREF_WORKERS) as pool:
            for job_findings in pool.map(lambda job: _Online.guarded(*job), jobs):
                out += job_findings
        try:
            out += _Online.arxiv(by_arxiv)
        except (urllib.error.URLError, ET.ParseError, TimeoutError) as exc:
            out.append(RefProblem("error", 0, "", f"arXiv lookup failed: {exc}"))
        return out

    @staticmethod
    def guarded(check, ref: dict) -> list[RefProblem]:
        try:
            return check(ref)
        except (urllib.error.URLError, json.JSONDecodeError, KeyError, TimeoutError) as exc:
            return [_found("error", ref, f"lookup failed: {exc}")]


# ==== presentation ====


def _report(findings: list[RefProblem], where: str) -> tuple[int, int]:
    for problem in sorted(findings, key=lambda finding: (finding.line, finding.level != "error", finding.message)):
        print(f"{problem.level:5}  {problem.text(where)}")
    errors = sum(finding.level == "error" for finding in findings)
    return errors, len(findings) - errors


# ==== CLI ====


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wikedeck refs", description="Check data/refs.bib (see the module docstring).")
    parser.add_argument("keys", nargs="*", help="check only these keys (default: all)")
    parser.add_argument("--online", action="store_true", help="also ask Crossref and arXiv")
    build.add_content_root(parser)
    args = parser.parse_args(argv)
    data_root = build.content_root_of(args) / build.DATA_DIR
    refs_path = data_root / _REFS_FILE

    refs, problems = Refs.load(refs_path)
    entries, _ = Bib.parse(refs_path.read_text(encoding="utf-8"))
    raw = {entry["_key"]: entry for entry in entries if entry["_key"]}
    unknown = [key for key in args.keys if key not in raw]
    if unknown:
        print(f"unknown key(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    selected = set(args.keys) or set(raw)

    # File-level problems (no key) always show; they can hide entries.
    findings = [problem for problem in problems if not problem.key or problem.key in selected]
    findings += Offline.findings(refs, raw, selected)
    graph, _ = build.build(data_root)
    uncited = set(graph["meta"]["uncited_refs"]) if graph else set()
    findings += [_found("warn", ref, "cited by no page") for ref in refs if ref["id"] in uncited & selected]

    checked = [ref for ref in refs if ref["id"] in selected]
    if args.online:
        print(f"asking Crossref and arXiv about {len(checked)} entries...", file=sys.stderr)
        findings += _Online.findings(checked)

    errors, warnings = _report(findings, f"{build.DATA_DIR}/{_REFS_FILE}")
    scope = "offline and online" if args.online else "offline"
    print(f"{len(checked)} entries checked ({scope}): {errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

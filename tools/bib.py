# ABOUTME: Reads data/refs.bib: a BibTeX parser for what Scholar, Zotero, DBLP and publishers export, LaTeX to Unicode, and one record per entry.
# ABOUTME: Entry point: Refs.load(path) -> (refs, problems); build.py and check_refs.py both call it.
import re
import unicodedata
from pathlib import Path
from typing import NamedTuple

# A refs.bib key: the id a page cites with [@key], `refs = [...]` or a number's `ref`.
REF_KEY = r"[A-Za-z0-9][A-Za-z0-9_.:-]*"

class RefProblem(NamedTuple):
    """One finding about refs.bib: `level` is "error" (blocks the build) or "warn"."""

    level: str
    line: int
    key: str
    message: str

    def text(self, where: str) -> str:
        return f"{where}:{self.line}: " + (f"{self.key}: " if self.key else "") + self.message


# Month macros are the only bare words BibTeX exports use in values.
BIB_MONTHS = {month: str(number) for number, month in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}

# TeX accent commands and the Unicode combining mark each one puts on the next letter.
TEX_ACCENTS = {
    "`": "\u0300", "'": "\u0301", "^": "\u0302", "~": "\u0303", "=": "\u0304", "u": "\u0306",
    ".": "\u0307", '"': "\u0308", "r": "\u030a", "H": "\u030b", "v": "\u030c", "d": "\u0323",
    "c": "\u0327", "k": "\u0328", "b": "\u0331",
}
TEX_SYMBOLS = {
    "ss": "ß", "o": "ø", "O": "Ø", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ", "oe": "œ",
    "OE": "Œ", "l": "ł", "L": "Ł", "i": "ı", "j": "ȷ", "dh": "ð", "th": "þ",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ",
    "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "times": "×", "pm": "±", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "sim": "∼",
    "approx": "≈", "infty": "∞", "ell": "ℓ", "cdot": "·", "to": "→", "rightarrow": "→",
    "textendash": "–", "textemdash": "—", "textquoteright": "’", "textquoteleft": "‘",
}
# Formatting commands whose argument is kept as plain text.
TEX_WRAPPERS = ("emph", "textit", "textbf", "textrm", "textsc", "texttt", "textsf", "textup",
                "text", "mbox", "mathrm", "mathbb", "mathcal", "mathbf", "mathit", "mathsf",
                "mathfrak", "operatorname", "url", "NoCaseChange")
# Characters a pasted entry should never contain: control codes and U+FFFD.
BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]")

DOI_FORM = re.compile(r"10\.\d{4,9}/\S+")
ARXIV_FORM = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?")


class Bib:
    """A BibTeX reader: the subset that Scholar, Zotero, DBLP and publishers export.

    Reads @type{key, field = {value} | "value" | number | month, ...} with nested braces and
    `#` joins, skips @comment, @preamble and `%` lines (biber's comments), and refuses
    @string macros rather than guessing. Values stay raw (LaTeX intact); `Bib.text` decodes them.
    """

    @staticmethod
    def parse(text: str) -> tuple[list[dict], list[RefProblem]]:
        entries, errors = [], []
        pos = 0

        def line(at):
            return text.count("\n", 0, at) + 1

        def balanced(at, close):
            """Index just past the `close` that ends a group opened just before `at`."""
            depth = 0
            while at < len(text):
                ch = text[at]
                if ch == "\\":
                    at += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}" and depth:
                    depth -= 1
                elif ch == close and depth == 0:
                    return at + 1
                at += 1
            return -1

        while (at := text.find("@", pos)) != -1:
            line_start = text.rfind("\n", 0, at) + 1
            if text[line_start:at].lstrip().startswith("%"):
                pos = at + 1
                continue
            match = re.compile(r"@\s*([A-Za-z]+)\s*([{(])").match(text, at)
            if not match:
                errors.append(RefProblem("error", line(at), "", "'@' not followed by an entry type and '{'"))
                pos = at + 1
                continue
            kind, opener = match.group(1).lower(), match.group(2)
            close = "}" if opener == "{" else ")"
            body = match.end()
            end = balanced(body, close)
            if end == -1:
                errors.append(RefProblem("error", line(at), "", f"@{kind} never closes (unbalanced braces)"))
                break
            pos = end
            if kind in ("comment", "preamble"):
                continue
            if kind == "string":
                errors.append(RefProblem("error", line(at), "", "@string macros are not supported; write the value out"))
                continue
            entry, problems = Bib.entry(text, body, end - 1, kind)
            entry["_line"] = line(at)
            errors += [RefProblem("error", line(at), entry["_key"], problem) for problem in problems]
            if entry.get("_key"):
                entries.append(entry)
        return entries, errors

    @staticmethod
    def entry(text: str, start: int, stop: int, kind: str) -> tuple[dict, list[str]]:
        """Fields of one entry; `text[start:stop]` is everything between its delimiters."""
        problems = []
        body = text[start:stop]
        comma = body.find(",")
        key = (body if comma == -1 else body[:comma]).strip()
        entry = {"_type": kind, "_key": key}
        if not re.fullmatch(REF_KEY, key):
            problems.append(f"key {key!r} must match {REF_KEY} (letters, digits, _ . : -)")
            entry["_key"] = ""
        at = len(body) if comma == -1 else comma + 1
        field_pattern = re.compile(r"\s*([A-Za-z][\w-]*)\s*=\s*")
        while True:
            while at < len(body) and (body[at].isspace() or body[at] == ","):
                at += 1
            if at >= len(body):
                break
            match = field_pattern.match(body, at)
            if not match:
                snippet = body[at:at + 30].split("\n")[0]
                problems.append(f"cannot read a field at {snippet!r} (missing comma or '='?)")
                break
            name = match.group(1).lower()
            at = match.end()
            parts = []
            while True:
                if at < len(body) and body[at] in "{\"":
                    close = "}" if body[at] == "{" else '"'
                    depth, scan = 0, at + 1
                    while scan < len(body):
                        ch = body[scan]
                        if ch == "\\":
                            scan += 2
                            continue
                        if ch == "{":
                            depth += 1
                        elif ch == "}" and depth:
                            depth -= 1
                        elif ch == close and depth == 0:
                            break
                        scan += 1
                    if scan >= len(body):
                        problems.append(f"field {name!r} never closes")
                        return entry, problems
                    parts.append(body[at + 1:scan])
                    at = scan + 1
                else:
                    word = re.compile(r"[A-Za-z0-9_.:-]+").match(body, at)
                    if not word:
                        problems.append(f"field {name!r} has no value")
                        return entry, problems
                    token = word.group(0)
                    if token.isdigit():
                        parts.append(token)
                    elif token.lower() in BIB_MONTHS:
                        parts.append(BIB_MONTHS[token.lower()])
                    else:
                        problems.append(f"field {name!r} uses macro {token!r}; write the value out")
                    at = word.end()
                hash_join = re.compile(r"\s*#\s*").match(body, at)
                if not hash_join:
                    break
                at = hash_join.end()
            if name in entry:
                problems.append(f"field {name!r} appears twice")
            entry[name] = "".join(parts)
            rest = re.compile(r"\s*(,|$)").match(body, at)
            if not rest:
                snippet = body[at:].lstrip()[:30].split("\n")[0]
                problems.append(f"after field {name!r}: expected ',' but found {snippet!r}")
                break
            at = rest.end()
        return entry, problems

    @staticmethod
    def text(raw: str) -> tuple[str, list[str]]:
        """Decode a LaTeX value to plain Unicode; report what cannot be decoded."""
        problems = []
        if BAD_CHARS.search(raw):
            problems.append("contains a control character or U+FFFD (broken encoding)")
        # Escaped specials first, parked in the private-use area so brace stripping skips them.
        escapes = {"&": "\ue000", "%": "\ue001", "_": "\ue002", "$": "\ue003", "#": "\ue004",
                   "{": "\ue005", "}": "\ue006"}
        out = re.sub(r"\\([&%_$#{}])", lambda escaped: escapes[escaped.group(1)], raw)

        def accent(match):
            letter = match.group(2) or match.group(3)
            return {"\\i": "i", "\\j": "j"}.get(letter, letter) + TEX_ACCENTS[match.group(1)]

        target = r"\s*(?:\{\s*(\\[ij]|[A-Za-z])\s*\}|(\\[ij](?![A-Za-z])|[A-Za-z]))"
        out = re.sub(r"\\([`'^~=.\"])" + target, accent, out)
        out = re.sub(r"\\([uvHckrdb])(?![A-Za-z])" + target, accent, out)
        out = re.sub(r"\\(" + "|".join(TEX_WRAPPERS) + r")(?![A-Za-z])\*?\s*", "", out)
        out = re.sub(r"\\([A-Za-z]+)(?![A-Za-z])\s?",
                     lambda command: TEX_SYMBOLS.get(command.group(1), command.group(0)), out)
        out = out.replace("\\ ", " ").replace("\\,", " ").replace("\\-", "")
        out = out.replace("---", "—").replace("--", "–").replace("``", "“").replace("''", "”")
        out = out.replace("$", "").replace("~", " ").replace("{", "").replace("}", "")
        for leftover in sorted(set(re.findall(r"\\[A-Za-z]+|\\.", out))):
            problems.append(f"cannot decode LaTeX {leftover!r}")
        for char, parked in escapes.items():
            out = out.replace(parked, char)
        out = unicodedata.normalize("NFC", re.sub(r"\s+", " ", out).strip())
        return out, problems

    @staticmethod
    def split_top(raw: str, separator: re.Pattern) -> list[str]:
        """Split on `separator` only outside braces (BibTeX protects text with braces)."""
        pieces, depth, start = [], 0, 0
        at = 0
        while at < len(raw):
            ch = raw[at]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            elif depth == 0 and (match := separator.match(raw, at)):
                pieces.append(raw[start:at])
                at = start = match.end()
                continue
            at += 1
        pieces.append(raw[start:])
        return [piece.strip() for piece in pieces if piece.strip()]

    @staticmethod
    def surnames(raw: str) -> tuple[list[str], bool, list[str]]:
        """Surnames from a BibTeX author field, whether it ends in `and others`, and problems.

        "Last, First" takes the part before the comma; "First von Last" takes the last word
        and any lowercase particles before it; a braced name ("{Google Quantum AI}") is kept whole.
        """
        names = Bib.split_top(raw, re.compile(r"\s+and\s+", re.I))
        others = bool(names) and names[-1].lower() == "others"
        if others:
            names = names[:-1]
        surnames, problems = [], []
        for name in names:
            parts = Bib.split_top(name, re.compile(r","))
            if len(parts) > 1:
                last = parts[0]
            else:
                words = Bib.split_top(name, re.compile(r"\s+"))
                keep = [words[-1]]
                for word in reversed(words[:-1]):
                    if not word[:1].islower():
                        break
                    keep.insert(0, word)
                last = " ".join(keep)
            decoded, issues = Bib.text(last)
            surnames.append(decoded)
            problems += issues
        return surnames, others, problems


# ==== references ====


class Refs:
    @staticmethod
    def record(entry: dict) -> tuple[dict, list[RefProblem]]:
        """One graph.json ref from one BibTeX entry, and its problems."""
        key = entry["_key"]
        found = []

        def error(message):
            found.append(RefProblem("error", entry["_line"], key, message))

        def decoded(field):
            value, problems = Bib.text(entry.get(field, ""))
            for problem in problems:
                error(f"{field}: {problem}")
            return value

        for field in ("title", "author", "year"):
            if not entry.get(field, "").strip():
                error(f"missing {field}")
        title = decoded("title")
        surnames, others, problems = Bib.surnames(entry.get("author", ""))
        for problem in problems:
            error(f"author: {problem}")
        year_text = entry.get("year", "").strip()
        year = int(year_text) if re.fullmatch(r"\d{4}", year_text) else None
        if year_text and year is None:
            error(f"year {year_text!r} is not four digits")

        venue_field = next((field for field in ("journal", "booktitle", "howpublished", "publisher",
                                        "school", "institution") if entry.get(field)), None)
        venue = decoded(venue_field) if venue_field else ""
        doi = entry.get("doi", "").strip()
        doi = re.sub(r"^(https?://)?(dx\.)?doi\.org/|^doi:\s*", "", doi, flags=re.I)
        url = entry.get("url", "").strip()
        if not doi and (doi_match := re.search(r"doi\.org/(10\.\S+)", url)):
            doi = doi_match.group(1)
        if doi and not DOI_FORM.fullmatch(doi):
            error(f"doi {doi!r} is not of the form 10.NNNN/suffix")
        arxiv = Refs.arxiv_id(entry)
        if entry.get("eprint") and not arxiv and Refs.is_arxiv(entry):
            error(f"eprint {entry['eprint']!r} is not an arXiv id")
        if arxiv and (not venue or re.fullmatch(r"arxiv( preprint)?( arxiv:.*)?", venue.lower())):
            venue = "arXiv preprint"
        link = (f"https://doi.org/{doi}" if doi else
                f"https://arxiv.org/abs/{arxiv}" if arxiv else url)
        if not link:
            found.append(RefProblem("warn", entry["_line"], key, "no doi, eprint or url; the viewer shows it without a link"))

        venue_parts = [venue]
        if entry.get("volume"):
            volume = decoded("volume")
            venue_parts.append(volume + (f"({decoded('number')})" if entry.get("number") else ""))
        if entry.get("pages"):
            venue_parts[-1] += ","
            venue_parts.append(decoded("pages"))
        shown = surnames[:3] if len(surnames) > 4 or others else surnames
        authors = ", ".join(shown) + (" et al." if len(shown) < len(surnames) or others else "")
        ref = {
            "id": key,
            "title": title,
            "authors": authors,
            "label": f"{surnames[0] if surnames else key} {year or ''}".strip(),
            "year": year,
            "venue": " ".join(part for part in venue_parts if part).strip(" ,"),
            "url": link,
            "doi": doi or None,
            "arxiv": arxiv or None,
            "_line": entry["_line"],
        }
        return ref, found

    @staticmethod
    def is_arxiv(entry: dict) -> bool:
        prefix = (entry.get("archiveprefix") or entry.get("eprinttype") or "").lower()
        return prefix in ("arxiv", "") and bool(entry.get("eprint"))

    @staticmethod
    def arxiv_id(entry: dict) -> str:
        """The arXiv id: from `eprint`, else from Scholar's "arXiv preprint arXiv:ID" or a URL."""
        if Refs.is_arxiv(entry):
            eprint = re.sub(r"^arxiv:", "", entry["eprint"].strip(), flags=re.I)
            return eprint if ARXIV_FORM.fullmatch(eprint) else ""
        for field in ("journal", "note", "howpublished", "url"):
            if arxiv_match := re.search(r"arxiv(?:\.org/(?:abs|pdf)/|:\s*)(" + ARXIV_FORM.pattern + ")",
                                        entry.get(field, ""), re.I):
                return arxiv_match.group(1)
        return ""

    @staticmethod
    def title_key(title: str) -> str:
        """A title folded for comparison: no accents, case, punctuation or spacing."""
        plain = unicodedata.normalize("NFKD", title)
        plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
        return re.sub(r"[^a-z0-9]+", " ", plain.casefold()).strip()

    @staticmethod
    def duplicates(refs: list[dict]) -> list[RefProblem]:
        """The same paper twice: equal key, DOI, arXiv id (any version) or folded title."""
        errors = []
        identities = {
            "key": lambda ref: ref["id"],
            "doi": lambda ref: ref["doi"] and ref["doi"].lower(),
            "arXiv id": lambda ref: ref["arxiv"] and re.sub(r"v\d+$", "", ref["arxiv"]),
            "title": lambda ref: Refs.title_key(ref["title"]),
        }
        for label, identity in identities.items():
            first = {}
            for ref in refs:
                value = identity(ref)
                if not value:
                    continue
                if value in first:
                    errors.append(RefProblem("error", ref["_line"], ref["id"], f"same {label} as "
                                             f"{first[value]['id']} (line {first[value]['_line']})"))
                else:
                    first[value] = ref
        return errors

    @staticmethod
    def load(path: Path) -> tuple[list[dict], list[RefProblem]]:
        """All refs from refs.bib, with every parse, decode and duplicate problem."""
        entries, problems = Bib.parse(path.read_text(encoding="utf-8"))
        refs = []
        for entry in entries:
            ref, found = Refs.record(entry)
            refs.append(ref)
            problems += found
        problems += Refs.duplicates(refs)
        return refs, problems

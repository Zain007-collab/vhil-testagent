#!/usr/bin/env python3
"""Pre-submission checks for the Phase 2 paper (run: python paper/check_paper.py [--build]).

Reports: remaining guide boxes / placeholders, title-page placeholders, \\nocite{*},
citations missing from references.bib, references never cited, reference count
(25-30 required) and DOI/URL presence, an estimate of your own word count, and,
with --build, the PDF page count (8-10 required, including references).
Exit status is 1 while any problem remains.
"""

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SECTIONS = sorted((HERE / "sections").glob("*.tex"))


def strip_comments(text: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", text)


def guide_free(text: str) -> str:
    """Remove \\guide{...} blocks (balanced braces) and \\writehere."""
    out, i = [], 0
    while True:
        j = text.find("\\guide{", i)
        if j < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        depth, k = 0, j + len("\\guide")
        while k < len(text):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        i = k + 1
    return "".join(out).replace("\\writehere", "")


def own_words(text: str) -> int:
    text = guide_free(strip_comments(text))
    text = re.sub(r"\\begin\{(figure|table)\*?\}.*?\\end\{\1\*?\}", " ", text, flags=re.S)
    text = re.sub(r"\\(begin|end)\{[^}]*\}", " ", text)
    text = re.sub(r"\\(input|label|ref|cite|includegraphics|IfFileExists)\{[^}]*\}(\{[^}]*\})*", " ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", text)
    text = re.sub(r"[{}$\\]", " ", text)
    return len([w for w in text.split() if re.search(r"[A-Za-z]", w)])


def pdf_pages(path: Path) -> int | None:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)
    except ImportError:
        pass
    try:  # macOS Spotlight metadata
        out = subprocess.run(["mdls", "-raw", "-name", "kMDItemNumberOfPages", str(path)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        if out.isdigit():
            return int(out)
    except (OSError, subprocess.SubprocessError):
        pass
    match = re.search(rb"/Type\s*/Pages\b.*?/Count\s+(\d+)", path.read_bytes(), re.S)
    return int(match.group(1)) if match else None


def main() -> int:
    problems = []
    main_tex = (HERE / "Phase2_G2-02_23I-0700.tex").read_text()
    body = main_tex.split("\\begin{document}", 1)[1]
    sources = {p.name: p.read_text() for p in SECTIONS}

    guides = {n: len(re.findall(r"\\guide\{", strip_comments(t))) for n, t in sources.items()}
    writes = {n: len(re.findall(r"\\writehere", strip_comments(t))) for n, t in sources.items()}
    for name in sources:
        if guides[name] or writes[name]:
            problems.append(f"{name}: {guides[name]} guide box(es), {writes[name]} unwritten paragraph(s)")
    for marker in ("TITLE —", "EMAIL"):
        if marker in body:
            problems.append(f"main.tex: title-page placeholder '{marker}' still present")
    if re.search(r"^\s*\\nocite\{\*\}", main_tex, re.M):
        problems.append("main.tex: remove \\nocite{*} once the text cites its references")
    if "\\drafttrue" in main_tex and not any(guides.values()):
        pass

    bib = (HERE / "references.bib").read_text()
    entries = re.findall(r"@\w+\{([^,]+),(.*?)\n\}", bib, re.S)
    keys = {k.strip() for k, _ in entries}
    cited = set()
    for text in list(sources.values()) + [body]:
        for group in re.findall(r"\\cite\{([^}]*)\}", strip_comments(guide_free(text))):
            cited.update(k.strip() for k in group.split(","))
    missing = sorted(cited - keys)
    uncited = sorted(keys - cited)
    if missing:
        problems.append(f"citations not in references.bib: {', '.join(missing)}")
    if uncited:
        problems.append(f"references never cited in your text ({len(uncited)}): {', '.join(uncited)}")
    if len(keys) < 25:
        problems.append(f"only {len(keys)} references; the brief requires at least 25-30")
    no_link = [k.strip() for k, fields in entries if "doi" not in fields.lower() and "url" not in fields.lower()]
    if no_link:
        problems.append(f"references without DOI or URL: {', '.join(no_link)}")

    words = {n: own_words(t) for n, t in sources.items()}
    total = sum(words.values())
    print("Own words per section:", ", ".join(f"{n.split('-', 1)[1][:-4]} {w}" for n, w in words.items()))
    print(f"Total own words: {total} (target about 5,500-6,500 for 8-10 pages)")
    abstract = words.get("00-abstract.tex", 0)
    if not 150 <= abstract <= 250:
        problems.append(f"abstract has {abstract} words; the brief asks for 150-250")

    if "--build" in sys.argv:
        proc = subprocess.run(["tectonic", "Phase2_G2-02_23I-0700.tex"], cwd=HERE, capture_output=True, text=True)
        if proc.returncode:
            problems.append("LaTeX build failed: " + proc.stderr.strip().splitlines()[-1])
        else:
            pages = pdf_pages(HERE / "Phase2_G2-02_23I-0700.pdf")
            print(f"PDF pages: {pages}")
            if pages is not None and not 8 <= pages <= 10:
                problems.append(f"paper has {pages} pages; the brief requires 8-10 including references")

    if problems:
        print("\nProblems:")
        for p in problems:
            print(" -", p)
        return 1
    print("\nNo problems found. Also check: Turnitin reports, file names, numbers match results/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

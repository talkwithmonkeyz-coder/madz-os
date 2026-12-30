#!/usr/bin/python3
"""Madz ScrapPY - generate a targeted wordlist from a PDF.

A small, dependency-light reimplementation of ScrapPY (RoseSecurity, MIT licensed,
https://github.com/RoseSecurity/ScrapPY) for Madz OS: it reads a PDF with python3-pypdf
and writes keywords for tools like Hydra, Dirb, ffuf and Nmap NSE. Works fully offline.

  madz-scrappy -f file.pdf [-m word-frequency|full|metadata|entropy] [-o out.txt]

For analysing documents you own or are authorised to test.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter

C_B = "\033[38;5;51m"
C_0 = "\033[0m"
if not sys.stdout.isatty():
    C_B = C_0 = ""

COMMON = {
    "and", "the", "at", "there", "some", "my", "of", "be", "use", "her", "than",
    "this", "an", "would", "first", "a", "have", "each", "to", "from", "which",
    "like", "been", "in", "or", "she", "him", "is", "one", "do", "into", "who",
    "you", "had", "how", "that", "by", "their", "has", "its", "it", "if", "he",
    "but", "was", "not", "up", "more", "for", "are", "were", "as", "we", "with",
    "when", "then", "no", "come", "his", "your", "them", "way", "they", "can",
    "these", "could", "may", "said", "so", "on", "all", "will", "our", "out",
}


def read_pdf(path: str):
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - older name
        from PyPDF2 import PdfReader  # type: ignore
    reader = PdfReader(path)
    return reader


def keywords(reader) -> list[str]:
    text = []
    for page in reader.pages:
        try:
            text.append(page.extract_text() or "")
        except Exception:
            continue
    blob = " ".join(text).lower()
    words = re.findall(r"[a-zA-Z][\w-]{2,}", blob)
    return [w for w in words if w not in COMMON]


def shannon(word: str) -> float:
    counts = Counter(word)
    n = len(word)
    return -sum((c / n) * math.log2(c / n) for c in counts.values()) if n else 0.0


def write_out(words, out: str | None) -> None:
    name = out or "ScrapPY.txt"
    with open(name, "w") as fh:
        fh.write("\n".join(words) + ("\n" if words else ""))
    print(f"{name} has been created! ({len(words)} words)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="madz-scrappy", description="Generate a wordlist from a PDF.")
    ap.add_argument("-f", "--file", required=True, help="PDF file to scrape")
    ap.add_argument("-m", "--mode", default="full",
                    choices=["word-frequency", "full", "metadata", "entropy"],
                    help="word-frequency=top 100, full=all keywords, metadata, entropy=top 100 by randomness")
    ap.add_argument("-o", "--output", help="output file name (default ScrapPY.txt)")
    args = ap.parse_args(argv)

    try:
        reader = read_pdf(args.file)
    except FileNotFoundError:
        print(f"File not found: {args.file}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover
        print(f"Could not read PDF: {exc}", file=sys.stderr)
        return 1

    if args.mode == "metadata":
        meta = reader.metadata or {}
        for label, key in (("Title", "/Title"), ("Subject", "/Subject"), ("Author", "/Author"),
                           ("Creator", "/Creator"), ("Producer", "/Producer"),
                           ("Creation Date", "/CreationDate")):
            val = meta.get(key)
            if val:
                print(f"{C_B}{label}:{C_0} {val}")
        return 0

    words = keywords(reader)
    if not words:
        print("No extractable text found in the PDF.", file=sys.stderr)
        return 1

    if args.mode == "word-frequency":
        top = [w for w, _ in Counter(words).most_common(100)]
        write_out(top, args.output)
    elif args.mode == "entropy":
        uniq = list(dict.fromkeys(words))
        ranked = sorted(uniq, key=shannon, reverse=True)[:100]
        if args.output:
            write_out(ranked, args.output)
        else:
            for w in ranked:
                print(f"{C_B}Keyword:{C_0} {w}\t{C_B}Entropy:{C_0} {shannon(w):.3f}")
    else:  # full
        write_out(list(dict.fromkeys(words)), args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

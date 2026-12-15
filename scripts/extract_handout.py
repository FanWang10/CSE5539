"""Extract final_project_handout.pdf to text so the requirements can be quoted exactly.

Written as a file rather than a python -c so the text goes to disk and can be read with the read
tool, avoiding the console encoding problem that has bitten one-liners here.
"""
from pathlib import Path

from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
src = root / "final_project_handout.pdf"
out = root / "docs" / "FINAL_PROJECT_REQUIREMENTS.txt"

reader = PdfReader(str(src))
parts = []
for i, page in enumerate(reader.pages, 1):
    parts.append(f"\n{'=' * 78}\nPAGE {i}\n{'=' * 78}\n")
    parts.append(page.extract_text() or "(no text extracted)")

text = "".join(parts)
out.write_text(text, encoding="utf-8", newline="\n")
print(f"pages: {len(reader.pages)}")
print(f"chars: {len(text)}")
print(f"wrote: {out}")

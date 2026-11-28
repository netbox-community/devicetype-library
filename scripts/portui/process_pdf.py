#!/usr/bin/env python3
"""
Stage 3: PDF Document Preprocessor.
Extracts text and renders high-resolution candidate faceplate images from datasheets.
Uses system utilities (pdftotext, pdftoppm) for fast and dependency-free execution.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys


LAYOUT_KEYWORDS = [
    r"front\s+panel",
    r"rear\s+panel",
    r"callout",
    r"chassis\s+view",
    r"port\s+layout",
    r"connectors\s+and\s+cabling",
    r"physical\s+characteristics",
    r"hardware\s+overview",
    r"uplink",
    r"console",
    r"ordering\s+information",
    r"technical\s+specifications",
]


def extract_pdf_pages_text(pdf_path: str, output_dir: str) -> list:
    """Extract page text using system pdftotext."""
    text_dir = os.path.join(output_dir, "text")
    os.makedirs(text_dir, exist_ok=True)

    # First get total page count via pdfinfo or pdftotext
    full_text_path = os.path.join(output_dir, "full_text.txt")
    subprocess.run(["pdftotext", pdf_path, full_text_path], check=True)

    with open(full_text_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    pages = content.split("\x0c") # Form feed character separates pages
    if pages and not pages[-1].strip():
        pages.pop()

    page_files = []
    for idx, page_text in enumerate(pages, start=1):
        p_path = os.path.join(text_dir, f"page_{idx:02d}.txt")
        with open(p_path, "w", encoding="utf-8") as pf:
            pf.write(page_text)
        page_files.append((idx, p_path, page_text))

    return page_files


def identify_candidate_pages(page_files: list) -> list:
    """Score and identify pages with faceplate diagrams and specs."""
    candidates = []
    pattern = re.compile("|".join(LAYOUT_KEYWORDS), re.IGNORECASE)

    for idx, path, text in page_files:
        matches = pattern.findall(text)
        if matches:
            score = len(matches)
            # Higher score for explicit visual terms
            if re.search(r"front\s+panel|callout|chassis", text, re.IGNORECASE):
                score += 5
            candidates.append({
                "page": idx,
                "score": score,
                "matches": list(set(m.lower() for m in matches)),
                "text_path": path,
            })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates


def render_page_image(pdf_path: str, page_num: int, output_dir: str, dpi: int = 150) -> str:
    """Render a single page to PNG using system pdftoppm."""
    images_dir = os.path.join(output_dir, "images")
    os.makedirs(images_dir, exist_ok=True)
    prefix = os.path.join(images_dir, f"page_{page_num:02d}")

    cmd = [
        "pdftoppm",
        "-png",
        "-r", str(dpi),
        "-f", str(page_num),
        "-l", str(page_num),
        pdf_path,
        prefix
    ]
    subprocess.run(cmd, check=True)

    # pdftoppm appends -01.png or -1.png
    rendered = glob.glob(f"{prefix}*.png")
    return rendered[0] if rendered else None


def process_datasheet_pdf(pdf_path: str, output_base: str = "data/extracted") -> dict:
    pdf_name = os.path.splitext(os.path.basename(pdf_path))[0]
    output_dir = os.path.join(output_base, pdf_name)
    os.makedirs(output_dir, exist_ok=True)

    print(f"Processing '{pdf_path}' -> '{output_dir}' ...")
    page_files = extract_pdf_pages_text(pdf_path, output_dir)
    print(f"Extracted text for {len(page_files)} pages.")

    candidates = identify_candidate_pages(page_files)
    print(f"Identified {len(candidates)} candidate layout/spec pages.")

    # Render top 5 candidate pages to PNG
    top_candidates = candidates[:5]
    for c in top_candidates:
        img_path = render_page_image(pdf_path, c["page"], output_dir)
        c["image_path"] = img_path
        print(f"  - Rendered Page {c['page']} (score {c['score']}) -> {img_path}")

    summary = {
        "pdf_path": pdf_path,
        "total_pages": len(page_files),
        "candidates": top_candidates,
    }

    summary_path = os.path.join(output_dir, "summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


def main():
    parser = argparse.ArgumentParser(description="Extract text and render layout pages from PDF.")
    parser.add_argument("pdf", help="Path to PDF datasheet")
    parser.add_argument("--output", default="data/extracted", help="Base output directory")
    args = parser.parse_args()

    process_datasheet_pdf(args.pdf, output_base=args.output)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build HW2_submission.pdf from README.md + cover page + screenshots."""
import re
import subprocess
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent
README = (ROOT / "README.md").read_text()

# --- Replace the mermaid block with the architecture.png reference ------------
README = re.sub(
    r"```mermaid\n.*?\n```",
    "",
    README,
    count=1,
    flags=re.DOTALL,
)

# --- Convert markdown to HTML -------------------------------------------------
html_body = markdown.markdown(
    README,
    extensions=["tables", "fenced_code", "toc", "sane_lists"],
)

# --- Cover page ---------------------------------------------------------------
cover = """
<section class="cover">
  <div class="kfupm">King Fahd University of Petroleum &amp; Minerals</div>
  <div class="dept">Information &amp; Computer Science Department</div>
  <hr/>
  <div class="course">SWE 455 &middot; Term 252</div>
  <div class="hwtag">Homework 2</div>
  <h1>Math as a Service (MaaS)</h1>
  <div class="subtitle">
    Estimating &pi; with a Serverless, Event-Driven Backend on AWS
  </div>
  <div class="student">
    <div><span class="lbl">Student</span><span class="val">Abdurahman Ahmed</span></div>
    <div><span class="lbl">Student ID</span><span class="val">202044300</span></div>
    <div><span class="lbl">Date</span><span class="val">April 18, 2026</span></div>
  </div>
  <div class="stamp">Submitted: POST /estimate_pi &rarr; 202 Accepted</div>
</section>
"""

# --- Final HTML ---------------------------------------------------------------
html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<title>SWE 455 HW2 — MaaS Submission</title>
<style>
  @page {{
    size: A4;
    margin: 18mm 16mm 20mm 16mm;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    font-family: -apple-system, "Helvetica Neue", Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.55;
    color: #1b1b1b;
    margin: 0;
  }}

  /* -------- Cover page -------- */
  .cover {{
    page-break-after: always;
    text-align: center;
    padding: 40mm 10mm 20mm 10mm;
    height: 100vh;
  }}
  .cover .kfupm  {{ font-size: 14pt; font-weight: 600; }}
  .cover .dept   {{ font-size: 11pt; color: #555; margin-top: 3mm; }}
  .cover hr      {{ width: 40mm; border: 0; border-top: 1.4pt solid #1b6b7a; margin: 12mm auto; }}
  .cover .course {{ font-size: 13pt; letter-spacing: 1px; color: #1b6b7a; font-weight: 600; }}
  .cover .hwtag  {{ font-size: 11pt; color: #555; margin-top: 2mm; text-transform: uppercase; letter-spacing: 2px; }}
  .cover h1      {{ font-size: 30pt; margin: 16mm 0 4mm 0; color: #102a43; }}
  .cover .subtitle {{ font-size: 13pt; color: #3b556b; max-width: 140mm; margin: 0 auto 24mm auto; }}
  .cover .student {{
    max-width: 110mm;
    margin: 18mm auto 0 auto;
    text-align: left;
    font-size: 12pt;
  }}
  .cover .student > div {{
    display: flex;
    justify-content: space-between;
    padding: 3mm 0;
    border-bottom: 0.7pt solid #cdd6dc;
  }}
  .cover .student .lbl {{ font-weight: 600; color: #556573; }}
  .cover .student .val {{ font-weight: 500; color: #102a43; }}
  .cover .stamp {{
    margin-top: 20mm;
    font-family: "SF Mono", Menlo, Consolas, monospace;
    font-size: 9pt;
    color: #1b6b7a;
    border: 0.7pt solid #1b6b7a;
    padding: 3mm 6mm;
    display: inline-block;
    border-radius: 2mm;
  }}

  /* -------- Body content -------- */
  h1, h2, h3, h4 {{
    color: #102a43;
    margin-top: 1.2em;
    margin-bottom: 0.4em;
  }}
  h1 {{ font-size: 18pt; border-bottom: 1pt solid #cfd8dc; padding-bottom: 2mm; }}
  h2 {{ font-size: 14pt; border-bottom: 0.5pt solid #e0e6ea; padding-bottom: 1mm; }}
  h3 {{ font-size: 12pt; }}
  h4 {{ font-size: 11pt; color: #1b6b7a; }}

  p {{ margin: 0.5em 0; }}

  table {{
    border-collapse: collapse;
    width: 100%;
    margin: 8px 0 14px 0;
    font-size: 9.5pt;
  }}
  th, td {{
    border: 0.5pt solid #bbc6cd;
    padding: 4pt 6pt;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: #eaf1f4; color: #102a43; }}

  /* Code blocks */
  pre {{
    background: #f4f6f8;
    border: 0.5pt solid #d5dde2;
    border-radius: 2mm;
    padding: 6pt 8pt;
    font-family: "SF Mono", Menlo, Consolas, monospace;
    font-size: 8.5pt;
    line-height: 1.35;
    white-space: pre-wrap;
    word-wrap: break-word;
    page-break-inside: avoid;
  }}
  code {{
    font-family: "SF Mono", Menlo, Consolas, monospace;
    font-size: 9pt;
    background: #f0f3f5;
    padding: 1pt 4pt;
    border-radius: 1mm;
  }}
  pre code {{ background: none; padding: 0; font-size: 8.5pt; }}

  /* Blockquote / callout */
  blockquote {{
    border-left: 3pt solid #1b6b7a;
    background: #eaf6f8;
    margin: 10pt 0;
    padding: 6pt 10pt;
    color: #1a3d44;
    page-break-inside: avoid;
  }}

  hr {{ border: 0; border-top: 0.5pt solid #d5dde2; margin: 10pt 0; }}

  /* Images (screenshots) */
  img {{
    max-width: 100%;
    max-height: 170mm;
    display: block;
    margin: 6pt auto;
    border: 0.5pt solid #d5dde2;
    border-radius: 1.5mm;
    page-break-inside: avoid;
  }}

  /* Screenshot sections should stick together */
  h3 + p > img {{ margin-top: 4pt; }}

  ul, ol {{ margin: 0.4em 0; padding-left: 20pt; }}
  li {{ margin: 2pt 0; }}

  /* Avoid orphan headings */
  h1, h2, h3, h4 {{ page-break-after: avoid; }}
  table, pre, blockquote {{ page-break-inside: avoid; }}
</style>
</head>
<body>
{cover}
{html_body}
</body>
</html>
"""

html_path = ROOT / "HW2_submission.html"
html_path.write_text(html)
print(f"HTML  -> {html_path}")

# --- Chrome headless HTML -> PDF ---------------------------------------------
chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
pdf_path = ROOT / "HW2_submission.pdf"
cmd = [
    chrome,
    "--headless=new",
    "--disable-gpu",
    "--no-pdf-header-footer",
    "--virtual-time-budget=5000",
    f"--print-to-pdf={pdf_path}",
    f"file://{html_path}",
]
result = subprocess.run(cmd, capture_output=True, text=True)
print(result.stdout)
if result.returncode != 0:
    print("STDERR:", result.stderr)
print(f"PDF   -> {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")

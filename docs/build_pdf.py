"""Genera docs/documento-tecnico.pdf a partir de docs/documento-tecnico.md.

Uso:  python docs/build_pdf.py
Requiere: markdown-it-py (pip install markdown-it-py) y Google Chrome instalado.
Las capturas se leen de docs/evidencias/; si falta alguna, se marca como pendiente.
"""

from __future__ import annotations

import html
import re
import shutil
import subprocess  # nosec B404 - se invoca Chrome local con argumentos fijos
import sys
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

DOCS = Path(__file__).resolve().parent
SOURCE = DOCS / "documento-tecnico.md"
OUTPUT = DOCS / "documento-tecnico.pdf"
REPO_URL = "https://github.com/GenesisDaniela/pagoagil-cicd"
# secciones que empiezan en página nueva (evita títulos huérfanos)
NEW_PAGE_BEFORE = ["2. Flujo", "3. Herramientas", "5. Reflexión"]

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
]

COVER = f"""
<section class="cover">
  <p class="cover-title">LABORATORIO TÉCNICO: CI/CD, SEGURIDAD Y MONITOREO DE PagoÁgil</p>
  <p class="cover-sub">Unidad 3 · Ecosistema DevOps: herramientas para CI/CD y monitoreo</p>
  <div class="cover-block">
    <p>INTEGRANTES:</p>
    <p>DANIELA JULIANA SÁNCHEZ BAYONA</p>
    <p>GÉNESIS DANIELA VARGAS JÁUREGUI</p>
    <p>JHON FREDY PRIETO CIFUENTES</p>
  </div>
  <div class="cover-block">
    <p>REPOSITORIO:</p>
    <p><a href="{REPO_URL}">{REPO_URL}</a></p>
  </div>
  <div class="cover-block">
    <p>UNIVERSIDAD DE LA SABANA</p>
    <p>FACULTAD DE INGENIERÍA</p>
    <p>MAESTRÍA EN ARQUITECTURA DE SOFTWARE</p>
    <p>FUNDAMENTOS DE DEVOPS</p>
  </div>
  <div class="cover-block">
    <p>BOGOTÁ D.C.</p>
    <p>2026</p>
  </div>
</section>
"""

CSS = """
@page { size: Letter; margin: 2.2cm 2.3cm; }
* { box-sizing: border-box; }
body { font-family: "Times New Roman", Times, serif; font-size: 11.5pt; line-height: 1.45;
       color: #111; }
a { color: #1a4fa0; text-decoration: none; }
h1, h2, h3 { font-family: "Times New Roman", Times, serif; color: #000; line-height: 1.2; }
h1 { font-size: 20pt; margin: 0 0 .6em; }
h2 { font-size: 16pt; margin: 1.4em 0 .5em; break-after: avoid; }
h3 { font-size: 13pt; margin: 1.1em 0 .4em; break-after: avoid; }
p { margin: .45em 0; text-align: justify; }
ul, ol { margin: .4em 0 .6em 1.2em; padding-left: 1em; }
li { margin: .15em 0; }
table { width: 100%; border-collapse: collapse; margin: .7em 0 1em; font-size: 9.8pt;
        break-inside: auto; }
tr { break-inside: avoid; }
th, td { border: 1px solid #333; padding: 4px 6px; vertical-align: top; text-align: left; }
th { background: #eef1f5; }
code { font-family: Menlo, Consolas, monospace; font-size: 8.8pt; background: #f3f4f6;
       padding: 0 3px; border-radius: 2px; }
pre { background: #f6f7f9; border: 1px solid #d9dde3; border-radius: 4px; padding: 8px 10px;
      overflow: hidden; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 8.5pt; }
blockquote { margin: .6em 0; padding: .3em .8em; border-left: 3px solid #999; color: #444; }
img { max-width: 100%; border: 1px solid #ccc; display: block; margin: .6em auto .2em; }
p:has(> img) { break-inside: avoid; }
em { color: #333; }
hr { display: none; }
.mermaid { text-align: center; margin: .8em 0; break-inside: avoid; background: none;
           border: none; }
.mermaid svg { max-height: 11cm; width: auto !important; }
.new-page { break-before: page; }
.missing { border: 2px dashed #b54708; color: #b54708; padding: 2.2em 1em; text-align: center;
           margin: .6em 0; font-family: sans-serif; font-size: 10pt; }
.cover { height: 23cm; display: flex; flex-direction: column; justify-content: space-between;
         align-items: center; text-align: center; break-after: page; padding-top: 1cm; }
.cover p { text-align: center; margin: .15em 0; }
.cover-title { font-size: 15pt; font-weight: bold; }
.cover-sub { font-size: 11.5pt; font-style: italic; }
.cover-block { font-size: 12pt; }
.repo-box { border: 1px solid #1a4fa0; background: #f2f6fc; padding: .6em .9em; margin: .2em 0 1em;
            border-radius: 4px; }
.repo-box p { margin: .15em 0; text-align: left; }
"""


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        path = c if Path(c).exists() else shutil.which(c)
        if path:
            return path
    sys.exit("No se encontró Google Chrome / Chromium para generar el PDF.")


def render_markdown(text: str) -> tuple[str, list[str]]:
    # quitar el encabezado de metadatos: la portada lo reemplaza
    title, _, body = text.partition("\n---\n")
    title_line = title.splitlines()[0].lstrip("# ").strip()

    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    default_fence = md.renderer.rules["fence"]

    def fence(_renderer, tokens, idx, options, env):
        tok = tokens[idx]
        if tok.info.strip() == "mermaid":
            return f'<pre class="mermaid">{html.escape(tok.content)}</pre>\n'
        return default_fence(tokens, idx, options, env)

    md.add_render_rule("fence", fence)
    rendered = md.render(body)

    for heading in NEW_PAGE_BEFORE:
        rendered = rendered.replace(f"<h2>{heading}", f'<h2 class="new-page">{heading}')

    missing: list[str] = []

    def check_img(m: re.Match) -> str:
        src, alt = m.group(1), m.group(2)
        if (DOCS / src).exists():
            return f'<img src="{(DOCS / src).as_uri()}" alt="{alt}">'
        missing.append(src)
        return f'<div class="missing">Captura pendiente: {alt}<br><code>docs/{src}</code></div>'

    rendered = re.sub(r'<img src="([^"]+)" alt="([^"]*)"\s*/?>', check_img, rendered)

    header = (
        f"<h1>{html.escape(title_line)}</h1>"
        '<div class="repo-box">'
        f'<p><b>Repositorio GitHub:</b> <a href="{REPO_URL}">{REPO_URL}</a></p>'
        f'<p><b>Pipeline CI:</b> <a href="{REPO_URL}/actions">{REPO_URL}/actions</a></p>'
        "<p><b>Configuración:</b> <code>.github/workflows/ci.yml</code>, "
        "<code>Jenkinsfile</code>, <code>k8s/</code>, <code>monitoring/</code>, "
        "<code>jenkins/</code></p>"
        "</div>"
    )
    return header + rendered, missing


def main() -> None:
    body, missing = render_markdown(SOURCE.read_text(encoding="utf-8"))
    page = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Documento técnico PagoÁgil</title>
<style>{CSS}</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{ startOnLoad: true, theme: "neutral",
  flowchart: {{ useMaxWidth: true }}, fontFamily: "Helvetica, Arial, sans-serif" }});</script>
</head><body>{COVER}{body}</body></html>"""

    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / "entregable.html"
        html_file.write_text(page, encoding="utf-8")
        subprocess.run(  # noqa: S603  # nosec B603 - Chrome local, argumentos fijos
            [
                find_chrome(),
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--allow-file-access-from-files",
                "--virtual-time-budget=20000",
                f"--print-to-pdf={OUTPUT}",
                html_file.as_uri(),
            ],
            check=True,
            capture_output=True,
        )

    print(f"PDF generado: {OUTPUT}")
    for m in missing:
        print(f"  ⚠ captura pendiente: docs/{m}")


if __name__ == "__main__":
    main()

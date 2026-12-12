# Minimal Artoo Report

A self-contained HTML artifact pairs presentation with private working files.
Everything under `site/` opens directly from a `file://` URL with no build step
or CDN; everything under `work/` stays behind the deny-by-default deploy firewall.

## What the evidence shows

`artoo build` compiles this Markdown into `site/index.html`, validates internal
links and `artoo-kit` class names against the vendored stylesheet, and checks
that private files cannot leak into the published tree.

## What this means for the reader

You can ship a reviewable, offline-capable HTML report from any repository while
keeping briefs, notebooks, and verification receipts beside the source.

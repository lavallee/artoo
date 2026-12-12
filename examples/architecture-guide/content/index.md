---
label: Overview
kicker: Architecture Guide
---
# Artoo Architecture Guide

An Artoo artifact is a directory with an `artifact.toml` manifest inside any
repository. This three-page collection demonstrates multi-page navigation,
breadcrumbs, previous/next paging, and the `ledger` visual look.

## Why a manifest first

`artifact.toml` is the single source of truth for discovery (`artoo list`),
deterministic rendering (`artoo build`), static and browser verification
(`artoo verify`), and deployment routing (`artoo deploy`).

## What each page covers

- **Build Pipeline** traces how Markdown, data packs, evidence, and diagrams
  compile into `site/`.
- **Publish Firewall** explains why working notes and briefs never leak into
  deployed output.

# SmartInfraLog

Source for **[smartinfralog.com](https://www.smartinfralog.com/)**, a bilingual (English / 中文) site by a NOC engineer covering data-center operations, server hardware, networking and getting into infra careers. It has hands-on posts, a beginner path, a 90-day roadmap and 1:1 consultation.

Built with **Hugo** (custom layouts, no theme) and deployed on **Vercel**.

## Site Sections

| Page | EN | 中文 |
|------|----|------|
| Home | `/` | `/zh/` |
| Start Here | `/start-here/` | `/zh/start-here/` |
| Blog | `/posts/` | `/zh/posts/` |
| Consult | `/consult/` | `/zh/consult/` |
| 90-Day Plan | `/90-day-plan/` | `/zh/90-day-plan/` |
| About | `/about/` | `/zh/about/` |

Contact, Privacy and Terms pages are also included. English is the default language and lives at the root. Chinese lives under `/zh/`.

## Repository Layout

```
site_payload/            Hugo site root
├── hugo.toml            Site config: languages, menus, permalinks, taxonomies
├── content/             Pages (*.en.md / *.zh.md) and posts
│   └── posts/YYYY/MM/   Blog posts, one file per language
├── layouts/             Custom templates (baseof, list, single, sitemap, JSON index)
│   ├── partials/extend_head.html   Head injection: SEO meta, styles, AdSense
│   └── shortcodes/      e.g. ad300
├── static/              Images, downloads (lead-magnet PDF), robots.txt, ads.txt
└── archetypes/          Template for `hugo new`
scripts/
├── download_from_s3.py  Vercel pre-build step (see Deployment)
└── jsonld_sanitizer.py  Strips malformed JSON-LD so it can't break the build
tests/                   pytest suite
vercel.json              Build command, redirects, cache headers
```

## Local Development

**Requirements:** [Hugo extended](https://gohugo.io/installation/) v0.162+, plus Python 3.11+ to run the build guard and tests.

```bash
cd site_payload
hugo server -D          # http://localhost:1313, with drafts included
```

Production build, the same command Vercel runs:

```bash
python3 scripts/download_from_s3.py
cd site_payload && hugo --gc --minify   # output: site_payload/public/
```

## Writing a Post

Each post has one file per language, side by side:

```
site_payload/content/posts/2026/12/<slug>.en.md
site_payload/content/posts/2026/12/<slug>.zh.md
```

Permalinks use the file's base name (`/posts/<slug>/`), so keep the slug identical across both languages.

Frontmatter:

```yaml
---
title: "Post title"
date: 2026-12-12T10:00:00+08:00
draft: false
description: "Meta description for search results (~150 chars)."
summary: "Short teaser shown on list pages."
categories: ["Server Operations"]
tags: ["idrac", "dell"]
cover:
  image: "/images/<file>.jpg"
  alt: "Describe the image"
---
```

### Hiding a post from search

To keep a page reachable while removing it from indexes, listings and the sitemap:

```yaml
noindex: true
sitemap:
  disable: true
build:
  list: never
  render: always
```

Also remove `categories` and `tags` from noindexed posts, so the taxonomy pages stay clean.

## Deployment

Pushing to `main` triggers a Vercel build (`vercel.json`):

1. **Install:** downloads Hugo extended 0.162.1 (Linux) into `bin/`.
2. **Pre-build:** `scripts/download_from_s3.py`
   - Git (`site_payload/content/`) is the source of truth. The optional S3 content pull is off unless `ENABLE_S3_CONTENT_PULL=1` and `AWS_S3_BUCKET` are set.
   - It always runs the JSON-LD sanitizer across all content, so one malformed `ld+json` block can't fail `hugo --minify`.
3. **Build:** `hugo --gc --minify`, which outputs to `site_payload/public/`.

`vercel.json` also holds permanent redirects for renamed URLs and the edge cache policy (`s-maxage=3600`, `stale-while-revalidate=600`).

## Tests

```bash
pip install pytest
pytest tests/test_jsonld_sanitizer.py
```

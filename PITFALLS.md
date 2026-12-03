# Pitfalls

## Malformed LLM-generated JSON-LD breaks the Hugo build

- **Symptom:** Vercel build fails with
  `failed to process ".../index.html": expected comma character or an array or object ending`
  pointing at a `<script type="application/ld+json">` block (e.g. `"@type": "Answer": "Last-Modified"`).
- **Root cause:** `coder_agent.py` asks DeepSeek to emit a raw FAQPage JSON-LD block. The model
  sometimes produces invalid JSON. Hugo's `--minify` parses JSON inside `ld+json` scripts and aborts
  the entire site build on a single bad post. The old `repair_json_ld` only handled *truncated*
  blocks (missing `</script>`), not syntactically invalid ones.
- **Fix:** `scripts/jsonld_sanitizer.py` validates every JSON-LD block with `json.loads` and drops
  invalid/truncated ones. It runs at generation time (`coder_agent.py`) and as a build-time guard
  after the S3 download (`download_from_s3.py`), so already-published bad content in S3 can't
  break deployments. Tests: `tests/test_jsonld_sanitizer.py`.

## S3 listing silently capped at 1000 objects

- **Root cause:** `list_objects_v2` returns at most 1000 keys per call; once the bucket grows past
  that, extra posts would silently never be downloaded.
- **Fix:** `download_from_s3.py` uses the `list_objects_v2` paginator.

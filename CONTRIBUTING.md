# Contributing

## Rules

- Add a failing test before changing behavior.
- Keep the helper Python 3 stdlib-only; no runtime dependencies.
- Never commit credentials or live API keys.
- Treat catalog values as upstream claims, not live verification.
- Preserve catalog entries and upstream claims; refreshes may remove only the leading marketing banner and add the dated snapshot note.

## Local verification

```bash
python3 -m unittest discover -s tests -t . -v
python3 scripts/catalog_integrity.py check
```

## Updating the catalog

```bash
python3 scripts/catalog_integrity.py refresh --dry-run
```

`refresh --dry-run` reports the upstream git blob SHA and normalized snapshot SHA-256 without writing. To apply a reviewed snapshot, rerun with `--expected-blob-sha <reviewed-sha>`. The script refuses unexpected upstream bytes. The monthly workflow opens a PR for review and never auto-merges.

"""Public-data connectors.

Each connector has two halves, kept apart on purpose:

  collect(...)  NETWORK. Fetches public data politely (rate-limited, cached,
                generic User-Agent) into raw/<source>/. Run on demand via
                `python -m voc.collect`; never called by the pipeline.
  *Loader       OFFLINE. Reads raw/ files and yields rows for stage 0. Its
                fingerprint() is the stage-0 cache key, so re-collecting new
                data is what triggers a re-run — not the passage of time.

Text loaders yield `items` rows; structured loaders (no free text, e.g. CFPB)
yield `public_complaints` rows that are counted in code, never sent to a model.
"""

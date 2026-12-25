"""Optional-cache write contention must not abort model evaluation on Windows."""
import json
from cached_record import FeatureCache as OriginalFeatureCache


class FeatureCache(OriginalFeatureCache):
    def flush(self):
        try:
            super().flush()
        except PermissionError as exc:
            # A concurrent reader can deny atomic replacement on Windows. The
            # feature values used for inference are already in memory; retaining
            # the older complete cache only costs future recomputation. Preserve
            # the temporary file for diagnostics and never replace non-cache IO.
            print('CACHE_WRITE_SKIPPED',json.dumps(dict(path=str(self.path),error=str(exc))),flush=True)
            self.dirty = False

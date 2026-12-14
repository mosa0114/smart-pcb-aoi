"""Integration-test bootstrap: isolate all mutable state.

Sets AOI_DATA_DIR to a fresh temporary directory *before* api.main or
aoi.settings are imported anywhere in the test process, so runs, stage
images, the SQLite database and saved settings never touch the station's
real data/ directory. The read-only assets (case images, DeepPCB dataset,
ablation results) stay where they are.
"""

import os
import tempfile

TEST_DATA_DIR = tempfile.mkdtemp(prefix="aoi_api_test_")
os.environ["AOI_DATA_DIR"] = TEST_DATA_DIR

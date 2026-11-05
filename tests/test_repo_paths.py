"""Every committed path stays short enough for a Windows clone (E9.3, WC5).

Windows refuses paths over 260 characters unless long paths are switched on. At 100 characters
or less, a clone works in any folder up to about 155 characters deep. On Nov 3 a cold run into
a deep folder failed on the replay recording's 139-character paths (now 74, eval/replay.py).
"""

import subprocess

from policylens.config import REPO_ROOT
from policylens.eval import replay

MAX_PATH_CHARS = 100


def test_no_committed_path_is_longer_than_100_characters():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True,
                         check=True).stdout.decode("utf-8")  # fmt: skip
    paths = [p for p in out.split("\0") if p]
    assert paths, "git ls-files listed nothing"
    too_long = sorted((p for p in paths if len(p) > MAX_PATH_CHARS), key=len, reverse=True)
    assert not too_long, f"{len(too_long)} paths over {MAX_PATH_CHARS} characters: {too_long[:3]}"


def test_a_recording_keeps_its_entries_at_short_paths(tmp_path):
    root = tmp_path / "evals" / "suites" / "fast"
    vec = replay.RecordedEmbeddingCache(root / "embeddings").path("BAAI/bge-m3@x:1024", "a" * 64)
    llm = replay.RecordedDiskCache(root / "llm").path("b" * 64)
    assert (
        vec.relative_to(tmp_path).as_posix()
        == f"evals/suites/fast/embeddings/{vec.parent.name}/{'a' * 32}.npy"
    )
    assert len(vec.relative_to(tmp_path).as_posix()) <= 74
    assert llm.relative_to(tmp_path).as_posix() == f"evals/suites/fast/llm/{'b' * 32}.json"

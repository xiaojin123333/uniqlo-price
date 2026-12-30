from __future__ import annotations

import os

from app.service import prune_image_cache


def test_image_cache_prunes_oldest_files_when_over_limit(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    files = []
    for index, age in enumerate((1000, 2000, 3000)):
        path = cache / ("%d.img" % index)
        path.write_bytes(b"x" * 60)
        os.utime(path, (age, age))
        files.append(path)
    # 忽略缓存目录里的临时文件。
    tmp_file = cache / "x.img.123.tmp"
    tmp_file.write_bytes(b"x" * 500)

    # 180 字节超过 100 上限：从最旧开始删，直到不超过 80 目标值。
    removed = prune_image_cache(cache, max_bytes=100, target_bytes=80)
    assert removed == 2
    assert not files[0].exists()
    assert not files[1].exists()
    assert files[2].exists()
    assert tmp_file.exists()

    # 未超过上限时不清理。
    assert prune_image_cache(cache, max_bytes=100, target_bytes=80) == 0
    assert files[2].exists()

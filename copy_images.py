import glob
import os
import shutil
from pathlib import Path


def main() -> None:
    """
    Copy matched images from source directory to destination directory.

    Configure with environment variables:
    - COPY_IMAGES_SRC_DIR
    - COPY_IMAGES_DST_DIR
    """
    src_dir = os.environ.get("COPY_IMAGES_SRC_DIR", "").strip()
    dst_dir = os.environ.get("COPY_IMAGES_DST_DIR", "").strip()
    if not src_dir or not dst_dir:
        raise SystemExit("Please set COPY_IMAGES_SRC_DIR and COPY_IMAGES_DST_DIR.")

    src_path = Path(src_dir)
    dst_path = Path(dst_dir)
    if not src_path.is_dir():
        raise SystemExit(f"Source dir not found: {src_path}")
    dst_path.mkdir(parents=True, exist_ok=True)

    patterns = [
        ("new_cover_image_zh2_*.png", "cover_zh.png"),
    ]

    for src_pattern, dst_name in patterns:
        matches = glob.glob(str(src_path / src_pattern))
        if not matches:
            continue
        src_file = matches[0]
        dst_file = str(dst_path / dst_name)
        shutil.copy2(src_file, dst_file)
        print(f"Copied {src_file} -> {dst_file}")


if __name__ == "__main__":
    main()

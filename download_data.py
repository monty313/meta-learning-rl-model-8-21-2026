"""Download Camillion M1 CSVs from the shared Google Drive folder."""

from __future__ import annotations

from pathlib import Path

import gdown

FOLDER_URL = "https://drive.google.com/drive/folders/1gwTD6535FilsKqRUsi7vi6WlT0vgdhui"
DATA_DIR = Path(__file__).resolve().parent / "data"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading into {DATA_DIR}")
    gdown.download_folder(
        url=FOLDER_URL,
        output=str(DATA_DIR),
        quiet=False,
        use_cookies=False,
    )
    files = sorted(DATA_DIR.glob("*.csv"))
    print("Files:")
    for path in files:
        print(f"  {path.name}  {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

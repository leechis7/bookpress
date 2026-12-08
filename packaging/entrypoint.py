"""PyInstaller entry point; absolute imports also work outside the package."""

from bookpress.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())

"""``python -m turkce_kit`` ile komut satırı (turkce-kit.exe engellendiğinde ya da PATH'te yoksa)."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())

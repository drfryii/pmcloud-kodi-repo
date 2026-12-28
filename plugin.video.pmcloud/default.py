"""Entry point for the PMCloud Kodi 21 (Omega) video add-on."""

import sys
from resources.lib.router import dispatch


if __name__ == "__main__":
    handle = int(sys.argv[1]) if len(sys.argv) > 1 else -1
    paramstring = sys.argv[2] if len(sys.argv) > 2 else ""
    dispatch(handle, paramstring)

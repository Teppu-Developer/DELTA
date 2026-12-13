# =====================================================================
# Delta.pyw  -  Double-click this file to start Delta
# =====================================================================
# The ".pyw" ending tells Windows to run Python WITHOUT a black console
# window. Only the desktop pet appears. The dashboard opens later from
# the pet's right-click menu.
#
# =====================================================================

import sys
from pathlib import Path

# Do not create __pycache__ folders full of compiled copies of the code.
sys.dont_write_bytecode = True

# Make sure Python can find Delta's own folders (core, pet, dashboard...)
# no matter which folder this file was started from.
PROGRAM_FOLDER = Path(__file__).resolve().parent
sys.path.insert(0, str(PROGRAM_FOLDER))

# This import has to come AFTER the line above, because main.py lives in
# the program folder we just added.
from main import main

if __name__ == "__main__":
    sys.exit(main())

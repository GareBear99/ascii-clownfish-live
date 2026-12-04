#!/bin/sh
# Run the living reef fullscreen in this terminal: the clownfish and
# his school of minnows, alive together.
# First run: installs numpy + Pillow if they are missing (one time only).
cd "$(dirname "$0")"

if ! python3 -c "import numpy, PIL" 2>/dev/null; then
    echo "Installing numpy + Pillow (one time only)..."
    python3 -m pip install --user numpy Pillow 2>/dev/null \
        || python3 -m pip install --user --break-system-externally-managed numpy Pillow
fi

# No seed: every run is a different swim. Any arguments are passed through:
#   sh run-reef-live.sh --camera minnows   watch the minnow school live
#   sh run-reef-live.sh --camera full      the whole reef, pulled back
exec python3 reef.py live "$@"

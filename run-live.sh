#!/bin/sh
# Run the live ASCII clownfish fullscreen in this terminal.
# First run: installs numpy + Pillow if they are missing (one time only).
cd "$(dirname "$0")"

if ! python3 -c "import numpy, PIL" 2>/dev/null; then
    echo "Installing numpy + Pillow (one time only)..."
    python3 -m pip install --user numpy Pillow 2>/dev/null \
        || python3 -m pip install --user --break-system-externally-managed numpy Pillow
fi

# No seed: every run is a different swim. Add --seed 1 to repeat a swim.
# Any arguments are passed through: sh run-live.sh --depth-blur 0 turns
# the shadow blur off, sh run-live.sh --depth-blur 0.5 halves it.
exec python3 live_clownfish.py live "$@"

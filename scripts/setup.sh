#!/usr/bin/env bash
# One-time setup: Python venv for the helper, plus the model files (~570 MB) in helper/model.
set -euo pipefail
cd "$(dirname "$0")/../helper"

# The revision speech.py was checked against with the mlx-audio commit in requirements.txt; bump both together.
MODEL_REVISION=a672c2ff33b580749bd81473b4526a1a0b021e9f

# mlx-audio needs 3.11+, and macOS's own /usr/bin/python3 is 3.9, which pip rejects with a confusing error.
PYTHON="${PYTHON:-python3}"
require_python() {
  local python=$1 label=$2 fix=$3
  if ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    echo "$label is $("$python" --version 2>/dev/null || echo "missing"); Tidy Parrot needs Python 3.11 or later." >&2
    echo "$fix" >&2
    exit 1
  fi
}

require_python "$PYTHON" "$PYTHON" \
  "Install a newer Python (python.org or Homebrew), then run: PYTHON=/path/to/python3.12 make setup"
"$PYTHON" -m venv .venv
# venv keeps an existing environment's Python, so a venv left by an earlier run on an old Python stays broken.
require_python .venv/bin/python "helper/.venv" "Remove it with: rm -rf helper/.venv, then run make setup again"
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt

# mlx-audio loads every *.safetensors in the folder, so other weights left here (an earlier model's) would be mixed in.
if [ -d model ]; then
  find model -maxdepth 1 -name '*.safetensors' ! -name model.safetensors -delete
fi
HF_HUB_DISABLE_TELEMETRY=1 .venv/bin/hf download mlx-community/cohere-transcribe-2.0-nano-8bit \
  config.json model.safetensors tokenizer.json processor_config.json \
  --revision "$MODEL_REVISION" --local-dir model

echo "Helper ready. Next: make build"

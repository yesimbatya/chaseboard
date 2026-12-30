#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${1:-}" == "--demo" ]]; then
  export PATRY_AI_BACKEND=llama
elif [[ "${1:-}" == "--ollama" ]]; then
  export PATRY_AI_BACKEND=ollama
elif [[ -n "${1:-}" ]]; then
  echo 'Use bash start.sh, bash start.sh --demo or bash start.sh --ollama'
  exit 1
fi
if ! command -v python3 >/dev/null; then echo 'Python 3.10 or newer is required.'; exit 1; fi
python3 -c 'import sys; sys.exit("Please install Python 3.10 or newer.") if sys.version_info < (3,10) else None'
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
if ! python -c 'import openpyxl; assert openpyxl.__version__=="3.1.5"' >/dev/null 2>&1; then
  python -m pip install -r requirements.txt
fi
if [[ "${PATRY_AI_BACKEND:-guided}" == "ollama" ]]; then
  if ! command -v ollama >/dev/null || ! ollama list >/dev/null 2>&1; then
    echo 'Start Ollama first, or run bash start.sh for guided drafting.'; exit 1
  fi
  if ! ollama show "${PATRY_OLLAMA_MODEL:-qwen2.5:1.5b}" >/dev/null 2>&1; then
    ollama pull "${PATRY_OLLAMA_MODEL:-qwen2.5:1.5b}"
  fi
elif [[ "${PATRY_AI_BACKEND:-guided}" == "llama" ]]; then
  if ! python -c 'import llama_cpp' >/dev/null 2>&1; then
    if [[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]]; then
      wheel_index=https://abetlen.github.io/llama-cpp-python/whl/metal
      export PATRY_GPU_LAYERS="${PATRY_GPU_LAYERS:-0}"
    else
      wheel_index=https://abetlen.github.io/llama-cpp-python/whl/cpu
    fi
    python -m pip install --prefer-binary --extra-index-url "$wheel_index" 'llama-cpp-python==0.3.38'
  fi
  export PATRY_MODEL_PATH="${PATRY_MODEL_PATH:-$PWD/.models/qwen.gguf}"
  if [[ ! -s "$PATRY_MODEL_PATH" ]]; then
    echo 'Downloading Qwen2.5 1.5B Instruct Q4_K_M (about 1.1 GB).'
    mkdir -p "$(dirname "$PATRY_MODEL_PATH")"
    curl -fL --retry 3 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf' -o "$PATRY_MODEL_PATH.part"
    python - "$PATRY_MODEL_PATH.part" <<'PY'
import hashlib, sys
h=hashlib.sha256()
with open(sys.argv[1],'rb') as f:
    for block in iter(lambda:f.read(2**20),b''):h.update(block)
if h.hexdigest()!='6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e':
    raise SystemExit("Unexpected model download. Re-run to retry, or use bash start.sh for guided mode.")
PY
    mv "$PATRY_MODEL_PATH.part" "$PATRY_MODEL_PATH"
  fi
fi
exec python server.py --port "${PORT:-8765}" --open

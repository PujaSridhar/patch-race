#!/bin/bash
# Run an Ollama server on one GPU of a Slurm cluster, for Patch Race to use through an ssh tunnel.
# Copy any partition/account/QOS lines your cluster needs from your other job scripts.
# Some clusters reject --cpus-per-task, so this script leaves CPUs to the default.
#SBATCH --job-name=patchrace-ollama
#SBATCH --gres=gpu:1
#SBATCH --mem=24G
#SBATCH --time=04:00:00
#SBATCH --output=patchrace-ollama-%j.out
set -euo pipefail

OLLAMA_DIR="${OLLAMA_DIR:-$HOME/ollama}"          # where you unpacked Ollama (bin/ollama)
PORT="${PORT:-11500}"                              # first port to try; a busy one is skipped
# shared nodes: another user's server may already hold the port, so move up to the next free one
for _ in $(seq 1 50); do
  (echo > "/dev/tcp/127.0.0.1/$PORT") 2>/dev/null || break
  PORT=$((PORT + 1))
done
export OLLAMA_MODELS="${OLLAMA_MODELS:-$OLLAMA_DIR/models}"
export OLLAMA_HOST="127.0.0.1:$PORT"               # only reachable from this machine and your tunnel
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-4}"   # one per race lane
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-4h}"
export OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-16384}"

echo "Patch Race Ollama server: node $(hostname), port $PORT, models in $OLLAMA_MODELS"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
exec "$OLLAMA_DIR/bin/ollama" serve

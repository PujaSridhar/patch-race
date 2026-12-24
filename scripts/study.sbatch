#!/bin/bash
# Run the Patch Race study on one GPU, start to finish, with no laptop or ssh tunnel involved.
# It starts Ollama on this node, downloads any missing models, races every bug in the list and
# appends results to $OUT. If the time limit stops it, submit it again: finished races are skipped.
#
#   OLLAMA_DIR=/path/to/ollama sbatch scripts/study.sbatch
#   MODELS=qwen2.5-coder:14b LANES=4 OLLAMA_DIR=... sbatch scripts/study.sbatch
#
# Copy any partition/account/QOS lines your cluster needs from your other job scripts.
#SBATCH --job-name=patchrace-study
#SBATCH --gres=gpu:1
#SBATCH --mem=24G
#SBATCH --time=04:00:00
#SBATCH --output=patchrace-study-%j.out
set -uo pipefail

cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")/..}"
OLLAMA_DIR="${OLLAMA_DIR:-$HOME/ollama}"
MODELS="${MODELS:-qwen2.5-coder:7b}"
LANES="${LANES:-1,4}"
ROUNDS="${ROUNDS:-6}"
BUGS="${BUGS:-bench/quixbugs/bugs.json}"
OUT="${OUT:-results/study.jsonl}"
PORT="${PORT:-11600}"
for _ in $(seq 1 50); do                       # skip ports another user's server already holds
  (echo > "/dev/tcp/127.0.0.1/$PORT") 2>/dev/null || break
  PORT=$((PORT + 1))
done
MAX_LANES=$(echo "$LANES" | tr ',' '\n' | sort -n | tail -1)

export OLLAMA_MODELS="${OLLAMA_MODELS:-$OLLAMA_DIR/models}"
export OLLAMA_HOST="127.0.0.1:$PORT"
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-$MAX_LANES}"
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-4h}"
export OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-16384}"

echo "Patch Race study: node $(hostname), port $PORT, models $MODELS, lanes $LANES, rounds $ROUNDS"
echo "Bugs: $BUGS   Results: $OUT"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
python3 -c 'import sys; v = sys.version_info; print("Python", sys.version.split()[0]); sys.exit(v < (3, 10))' \
  || { echo "Patch Race needs Python 3.10 or newer on this node."; exit 1; }

"$OLLAMA_DIR/bin/ollama" serve > "patchrace-study-ollama-${SLURM_JOB_ID:-local}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill $OLLAMA_PID 2>/dev/null' EXIT
for _ in $(seq 1 60); do
  "$OLLAMA_DIR/bin/ollama" list > /dev/null 2>&1 && break
  sleep 2
done
IFS=, read -ra MODEL_LIST <<< "$MODELS"
for m in "${MODEL_LIST[@]}"; do
  "$OLLAMA_DIR/bin/ollama" pull "$m" > /dev/null 2>&1 || { echo "Could not download $m"; exit 1; }
done

python3 scripts/study.py --bugs "$BUGS" --models "$MODELS" --lanes "$LANES" --rounds "$ROUNDS" --out "$OUT"

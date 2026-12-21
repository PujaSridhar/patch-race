# Running the models on a GPU server

A laptop runs a 7B model at roughly 15-30 tokens per second, and lanes take turns. One data-centre GPU
runs a bigger model several times faster and answers all lanes at once, which turns a race from
minutes into seconds. This guide uses Ollama on a Slurm cluster (for example a university GPU lab)
and reaches it from your laptop through an ssh tunnel. Nothing is exposed to the internet.

## 1. Install Ollama in your own folder (no admin rights needed)

On the cluster login machine, pick a folder with ~20 GB free (home folders are often small):

```bash
export OLLAMA_DIR=/path/with/space/ollama        # e.g. a project or scratch directory
mkdir -p "$OLLAMA_DIR" && cd "$OLLAMA_DIR"
# find the current Linux archive of the latest release (its file name changes between releases)
URL=$(curl -s https://api.github.com/repos/ollama/ollama/releases/latest \
      | grep -o 'https://[^"]*/ollama-linux-amd64\.t[^"]*' | head -1); echo "$URL"
curl -fL "$URL" -o ollama-archive
tar -xf ollama-archive || (zstd -dc ollama-archive | tar -x)
"$OLLAMA_DIR/bin/ollama" --version
```

## 2. Start the server as a GPU job

```bash
cd /path/to/patch-race
OLLAMA_DIR=$OLLAMA_DIR PORT=11517 sbatch scripts/gpu_ollama.sbatch
squeue -u $USER                                   # wait for state R, note the node name
tail patchrace-ollama-*.out                       # shows the node, port and GPU
```

Add your cluster's partition or account lines to the script if its jobs need them. Choose your own port
number: on a shared node, other users' servers may already use common ones.

## 3. Pull a model into the server (once)

Run the pull inside the job, so it works whichever node the job landed on:

```bash
srun --jobid=JOBID --overlap env OLLAMA_HOST=127.0.0.1:11517 "$OLLAMA_DIR/bin/ollama" pull qwen2.5-coder:14b
```

`qwen2.5-coder:14b` (about 9 GB) fits a 20 GB GPU with room for four lanes; `qwen2.5-coder:32b`
(about 20 GB) needs a 24 GB+ GPU.

## 4. Tunnel from your laptop and race

```bash
# job on the machine you ssh into:
ssh -N -L 11517:127.0.0.1:11517 NETID@login-host
# job on another node:
ssh -N -L 11517:127.0.0.1:11517 -J NETID@login-host NETID@NODE
```

Leave that running, and in another terminal:

```bash
export OLLAMA_HOST=127.0.0.1:11517
python3 -m patchrace check --models qwen2.5-coder:14b
python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest" --models qwen2.5-coder:14b --lanes 4
```

When you're done, stop the job with `scancel JOBID` so the GPU goes back to the queue.

Notes:
- `127.0.0.1` on a shared node is still reachable by other users logged in to that node. Ollama has no
  password, so keep the job short and stop it when you finish.
- vLLM works too: serve an OpenAI-compatible endpoint on the node, tunnel it the same way, and run
  Patch Race with `--provider custom` and `PATCHRACE_BASE_URL=http://127.0.0.1:PORT/v1`.

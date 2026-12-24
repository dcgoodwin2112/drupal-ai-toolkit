#!/usr/bin/env bash
# Verify a locally downloaded Hugging Face model directory against the repo's
# published file list: sha256 for LFS files, git blob sha1 for small files,
# and reject any file type that is not plain weights/config/tokenizer data.
#
# usage: verify-hf-model.sh <org/repo> [models-root]
set -euo pipefail

repo="${1:?usage: verify-hf-model.sh <org/repo> [models-root]}"
root="${2:-$HOME/AI/lmstudio-models}"
dir="$root/$repo"
allowed_ext="safetensors json jinja md txt gitattributes"

[ -d "$dir" ] || { echo "FAIL: directory not found: $dir" >&2; exit 2; }

manifest=$(mktemp)
trap 'rm -f "$manifest"' EXIT
curl -fsSL "https://huggingface.co/api/models/$repo?blobs=true" >"$manifest"

# Pass only data to python: the manifest path, the model dir, allowed extensions.
# -I isolates python from the cwd and user site-packages.
python3 -I - "$manifest" "$dir" "$allowed_ext" <<'PY'
import hashlib, json, os, sys

manifest, root, allowed = sys.argv[1], sys.argv[2], set(sys.argv[3].split())
data = json.load(open(manifest))
siblings = {s["rfilename"]: s for s in data.get("siblings", [])}
fail = []

local = []
for base, _, files in os.walk(root):
    for f in files:
        if f == ".DS_Store":
            continue
        local.append(os.path.relpath(os.path.join(base, f), root))

for rel in sorted(local):
    ext = rel.rsplit(".", 1)[-1] if "." in os.path.basename(rel) else ""
    if ext not in allowed and os.path.basename(rel) != ".gitattributes":
        fail.append(f"disallowed file type: {rel}")
    if rel not in siblings:
        fail.append(f"not in upstream manifest: {rel}")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()

def git_blob_sha1(path):
    size = os.path.getsize(path)
    h = hashlib.sha1(f"blob {size}\0".encode())
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()

checked = 0
for rel, s in sorted(siblings.items()):
    path = os.path.join(root, rel)
    lfs = s.get("lfs")
    if not os.path.isfile(path):
        if lfs:
            fail.append(f"missing locally: {rel}")
        else:
            print(f"note  not downloaded (small non-weight file, LM Studio skips these): {rel}")
        continue
    if lfs:
        expected, actual, kind = lfs.get("sha256") or lfs.get("oid"), sha256(path), "sha256"
        if os.path.getsize(path) != lfs.get("size", -1):
            fail.append(f"size mismatch: {rel}")
    else:
        expected, actual, kind = s.get("blobId"), git_blob_sha1(path), "sha1"
    if expected and expected != actual:
        fail.append(f"{kind} mismatch: {rel}")
    checked += 1
    print(f"ok  {rel}")

print(f"\n{checked} files checked, {len(fail)} problems")
for f in fail:
    print(f"FAIL: {f}")
sys.exit(1 if fail else 0)
PY

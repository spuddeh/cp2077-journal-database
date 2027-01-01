"""Write down the recorded lines the game ships without English subtitle text, to data/transcript.jsonl.

The quest database lists every line a scene speaks and whether a recording ships. A recorded line with no subtitle here is
exported from the game through Cyberdeck and transcribed on this machine by ffmpeg's whisper filter. The result is speech
recognition, not the game's own text, so it has its own kind: transcript.

    python transcribe.py --quest-db ../cp2077-quest-database/data/quest.db --vo-files ../cp2077-quest-database/data/vo_files.txt \
        --extract ../cp2077-quest-database/extract --model path/to/ggml-large-v3-turbo-q5_0.bin

--extract is the folder holding the quest database's mcp_client.py. A run continues from raw/transcripts.jsonl.
"""

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from build import scene_name, speaker_key

HERE = os.path.dirname(os.path.abspath(__file__))
CAPTION = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*")


def recordings(path):
    """string id -> the voice files that carry it."""
    found = defaultdict(list)
    with open(path, encoding="utf-8") as handle:
        for entry in json.load(handle)["files"]:
            m = re.search(r"_([0-9a-f]{16})\.wem$", entry["path"])
            if m:
                found[str(int(m[1], 16))].append(entry["path"])
    return found


def listen(ogg, model):
    model = model.replace("\\", "/").replace(":", "\\:")
    # A second of silence at the end keeps the last word of a short clip.
    chain = f"apad=pad_dur=1,whisper=model='{model}':language=en:queue=30:destination=-:format=text"
    done = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", ogg, "-af", chain, "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return " ".join(CAPTION.sub(" ", done.stdout).split())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quest-db", required=True)
    ap.add_argument("--vo-files", required=True)
    ap.add_argument("--extract", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    sys.path.insert(0, args.extract)
    from mcp_client import Mcp

    with open(os.path.join(HERE, "data", "subtitle.jsonl"), encoding="utf-8") as handle:
        known = {json.loads(row)["journal_id"] for row in handle}
    quest = sqlite3.connect(args.quest_db)
    lines = [row for row in quest.execute(
        "SELECT string_id, scene, line, speaker, addressee FROM line_context WHERE voiced = 1 AND speaker IS NOT NULL "
        "ORDER BY scene, line") if row[0] not in known]
    quest.close()
    files = recordings(args.vo_files)

    cache = os.path.join(HERE, "raw", "transcripts.jsonl")
    heard = {}
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as handle:
            heard = {r["s"]: r["t"] for r in map(json.loads, handle)}
    todo = [s for s in dict.fromkeys(row[0] for row in lines) if s not in heard]
    print(f"{len(lines):,} lines, {len(todo):,} recordings to transcribe", flush=True)
    if todo:
        with Mcp() as mcp, tempfile.TemporaryDirectory() as folder, open(cache, "a", encoding="utf-8") as out:
            clips = {}
            for s in todo:
                clips[s] = os.path.join(folder, s + ".ogg")
                mcp.call("wem_export", {"path_or_hash": sorted(files[s])[0], "output_path": clips[s]})
            with ThreadPoolExecutor(args.workers) as pool:
                for n, (s, text) in enumerate(zip(todo, pool.map(lambda s: listen(clips[s], args.model), todo)), 1):
                    heard[s] = text
                    out.write(json.dumps({"s": s, "t": text}, ensure_ascii=False) + "\n")
                    out.flush()
                    if n % 100 == 0:
                        print(f"  {n:,}", flush=True)

    written = set()
    with open(os.path.join(HERE, "data", "transcript.jsonl"), "w", encoding="utf-8", newline="\n") as out:
        for string_id, path, line, speaker, addressee in lines:
            scene = scene_name(path)
            # A scene can play one recording more than once; it is one entry, at its first place.
            if not heard[string_id] or (scene, string_id) in written:
                continue
            written.add((scene, string_id))
            record = {
                "id": f"transcript/{scene}/{string_id}", "kind": "transcript", "source": path.split("\\", 1)[0],
                "journal_id": string_id, "path": scene.split("/")[:-1], "scene": scene, "category": scene.split("/")[0],
                "line": line, "string_id": string_id, "title": scene.rsplit("/", 1)[-1], "text": heard[string_id],
                "speaker": speaker, "speaker_key": speaker_key(speaker),
            }
            if addressee:
                record.update(addressee=addressee, addressee_key=speaker_key(addressee))
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"{len(written):,} transcripts, {len({r[0] for r in lines if not heard[r[0]]}):,} recordings with no words")


if __name__ == "__main__":
    main()

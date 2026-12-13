"""Run the sound orchestrator's audio skill through the shared media endpoint."""
import subprocess


def generation_request(node, nodes, edges, prompt_override):
    """Use the current wired script, including edits since the trio was scaffolded."""
    node_id = node["id"]
    wired_prompts = []
    paths = []
    for edge in edges:
        source = (edge.get("from") or "").partition(".")[0]
        target = (edge.get("to") or "").partition(".")[0]
        if target == node_id and nodes.get(source, {}).get("kind") == "prompt":
            wired_prompts.append(nodes[source].get("text") or "")
        if source == node_id and nodes.get(target, {}).get("kind") == "asset":
            paths.append(nodes[target].get("path"))
    prompt = (prompt_override if prompt_override is not None else
              "\n".join(wired_prompts) if wired_prompts else node.get("prompt") or "").strip()
    output = node.get("output") or next((path for path in paths if path), "")
    if not prompt:
        raise ValueError("audio generation needs a script or sound prompt")
    if not output.startswith("source/") or ".." in output.split("/") or not output.lower().endswith(".mp3"):
        raise ValueError("audio generation needs an MP3 output inside source/")
    return {"skill": "audio-gen", "model": node.get("model") or "",
            "provider": node.get("provider") or "", "output": output,
            "prompt": prompt, "options": node.get("options") or {}}


def check_mp3(data, decoder=None):
    """Reject empty, truncated and non-audio responses before replacing the prior file."""
    if decoder:
        proc = subprocess.run([decoder, "-v", "error", "-xerror", "-f", "mp3", "-i",
                               "pipe:0", "-map", "0:a:0", "-f", "null", "-"],
                              input=data, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              timeout=120)
        if proc.returncode:
            raise ValueError("audio provider returned an undecodable MP3")
        return
    offset = 0
    if data.startswith(b"ID3") and len(data) >= 10:
        size = data[6:10]
        if any(b & 128 for b in size):
            raise ValueError("invalid MP3 tag")
        offset = 10 + sum(b << shift for b, shift in zip(size, (21, 14, 7, 0)))
        if data[3] == 4 and data[5] & 16:
            offset += 10
    header = data[offset:offset + 4]
    if len(header) == 4 and header[0] == 255 and header[1] & 224 == 224:
        version = (header[1] >> 3) & 3
        layer = (header[1] >> 1) & 3
        bitrate = header[2] >> 4
        rate = (header[2] >> 2) & 3
        if version != 1 and layer == 1 and 0 < bitrate < 15 and rate < 3:
            rates = (44100, 48000, 32000)
            high = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
            low = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
            sample_rate = rates[rate] // {3: 1, 2: 2, 0: 4}[version]
            factor, table = (144000, high) if version == 3 else (72000, low)
            frame_bytes = factor * table[bitrate] // sample_rate + ((header[2] >> 1) & 1)
            if len(data) - offset >= frame_bytes:
                return
    raise ValueError("audio provider returned no complete MP3 frame")

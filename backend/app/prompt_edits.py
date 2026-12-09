"""A small, explicit command language: no API key, arbitrary code or hidden LLM calls."""

import copy
import math
import re
import unicodedata
import uuid

from .render import scene_captions
from .schemas import EditSettings


def normalized(text):
    text = text.lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def apply_prompt(edit_raw, prompt, assets, replace_online=None):
    edit = copy.deepcopy(edit_raw)
    assets = list(assets)
    clips = edit["clips"]
    messages = []

    def scene(value):
        index = int(value) - 1
        if not 0 <= index < len(clips):
            raise ValueError(f"Scene {value} does not exist.")
        return index

    commands = [part.strip() for part in re.split(r"[;\n]+", prompt) if part.strip()]
    if not commands or len(commands) > 10:
        raise ValueError("Enter between 1 and 10 supported commands, separated by semicolons.")
    for original in commands:
        text = normalized(original).strip().rstrip(".")
        match = re.fullmatch(r"(?:przybliz|zoom in) (?:scene? )?(\d+)", text)
        out = re.fullmatch(r"(?:oddal|zoom out) (?:scene? )?(\d+)", text)
        none = re.fullmatch(r"(?:bez ruchu|no motion) (?:scene? )?(\d+)", text)
        move = re.fullmatch(r"(?:przenies|move) (?:scene? )?(\d+) (przed|za|before|after) (?:scene? )?(\d+)", text)
        split = re.fullmatch(r"(?:podziel|split) (?:scene? )?(\d+)(?: (?:po|at) (\d+(?:[.,]\d+)?)\s*(?:s|sekundach|seconds)?)?", text)
        style = re.fullmatch(r"(?:napisy|subtitles) (klasyczne|filmowe|classic|cinematic)", text)
        music = re.fullmatch(r"(?:muzyka|music)(?: (?:glosnosc|volume))? (\d{1,3})\s*%", text)
        replace = re.fullmatch(r"(?:zamien zdjecie|replace image) (\d+) (?:na|with) (.+)", text)
        search = re.fullmatch(r"(?:znajdz zdjecie|find image) (\d+)\s*:\s*(.+)", text)
        if match or out or none:
            index = scene((match or out or none)[1])
            asset = next((item for item in assets if item["id"] == clips[index]["asset_id"]), None)
            if not asset or asset["kind"] != "image":
                raise ValueError("Motion commands currently apply to photographs only.")
            clips[index]["effect"] = "zoom_in" if match else "zoom_out" if out else "none"
        elif move:
            index, target = scene(move[1]), scene(move[3])
            if index != target:
                item = clips.pop(index)
                target -= index < target
                clips.insert(target + (move[2] in {"za", "after"}), item)
        elif split:
            if len(clips) >= 200:
                raise ValueError("The 200-scene limit has been reached.")
            index = scene(split[1])
            item = clips[index]
            total_frames = math.ceil(item["duration"] * 30 - 1e-8)
            cut_frames = round(float(split[2].replace(",", ".")) * 30) if split[2] else total_frames // 2
            cut = cut_frames / 30
            if cut_frames < 8 or total_frames - cut_frames < 8:
                raise ValueError("Both parts of a split must be at least 0.25 seconds long.")
            second = {**copy.deepcopy(item), "id": uuid.uuid4().hex, "revision": 1,
                      "duration": (total_frames - cut_frames) / 30}
            asset = next(asset for asset in assets if asset["id"] == item["asset_id"])
            if asset["kind"] == "video":
                second["start"] += cut
            if item.get("narration_start") is not None:
                second["narration_start"] += cut
            cues = item.get("local_captions", [])
            second["local_captions"] = scene_captions(cues, cut, second["duration"])
            item["local_captions"] = scene_captions(cues, 0, cut)
            item["duration"] = cut
            for part in (item, second):
                part["narration_text"] = " ".join(cue["text"] for cue in part["local_captions"])
            clips.insert(index + 1, second)
        elif style:
            edit["subtitle_style"] = "classic" if style[1] in {"klasyczne", "classic"} else "cinematic"
            edit["subtitles"] = True
        elif music:
            if int(music[1]) > 100:
                raise ValueError("Music volume must be between 0% and 100%.")
            edit["music_volume"] = int(music[1]) / 100
        elif replace:
            index = scene(replace[1])
            choices = [asset for asset in assets if asset["kind"] == "image" and
                       (normalized(asset["name"]) == replace[2] or asset["id"] == replace[2])]
            if len(choices) != 1:
                raise ValueError("Use the exact, unique name (or ID) of an imported photograph.")
            clips[index].update(asset_id=choices[0]["id"], source_mode="manual")
        elif search and replace_online:
            index = scene(search[1])
            query = search[2].strip()
            if len(query) > 240:
                raise ValueError("An image search query may contain at most 240 characters.")
            asset = replace_online(query)
            if not any(item["id"] == asset["id"] for item in assets):
                assets.append(asset)
            clips[index].update(asset_id=asset["id"], source_mode="automatic", image_query=query)
        else:
            raise ValueError(f"Unsupported command: {original}. Examples: Przybliż scenę 2; Przenieś scenę 3 przed 1; Podziel scenę 2 po 4 s; Muzyka 12%; Napisy filmowe; Znajdz zdjecie 2: Frombork cathedral.")
        messages.append(original)
    return {"settings": EditSettings.model_validate(edit).model_dump(), "message": "Applied: " + "; ".join(messages),
            "previous_settings": edit_raw, "commands": messages, "parser": "local_commands"}

"""Complete-song MusicXML and offline engraving. No browser or network calls."""
import hashlib
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from collections import defaultdict

from . import audio, notation, storage

REVISION = 3
ORDER = ["vocals", "guitar", "bass", "drums", "piano", "other"]
NAMES = {"vocals": "Vocals", "guitar": "Guitar", "bass": "Bass", "drums": "Drums (approx.)",
         "piano": "Piano", "other": "Other", "original": "Original"}
PROGRAMS = {"vocals": 54, "guitar": 25, "bass": 34, "piano": 1, "other": 1, "original": 1}
TYPES = {16: ("whole", False), 12: ("half", True), 8: ("half", False), 6: ("quarter", True),
         4: ("quarter", False), 3: ("eighth", True), 2: ("eighth", False), 1: ("16th", False)}


def element(parent, name, text=None, **attributes):
    child = ET.SubElement(parent, name, {key: str(value) for key, value in attributes.items()})
    if text is not None:
        child.text = str(text)
    return child


def pitch(parent, midi, name="pitch"):
    step, alter = [("C", 0), ("C", 1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
                   ("F", 1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0)][midi % 12]
    result = element(parent, name)
    prefix = "tuning-" if name == "staff-tuning" else ""
    element(result, prefix + "step", step)
    if alter:
        element(result, prefix + "alter", alter)
    element(result, prefix + "octave", midi // 12 - 1)
    return result


def documents(project_id, selected="all"):
    project = storage.load(project_id)
    stems = [stem for stem in ORDER if any(s["id"] == stem for s in project["stems"])]
    stems = stems or ["original"]
    if selected != "all":
        if selected not in stems + ["original"]:
            raise ValueError("Неизвестная партия")
        stems = [selected]
    parts = []
    for stem in stems:
        if notation.transcription_path(project_id, stem).exists():
            data = notation.view(project_id, stem)
            full = data.get("start", 0) <= .05 and data.get("end", project["duration"]) >= project["duration"] - .05
            parts.append({**data, "ready": True, "full": full})
        else:
            parts.append({"stem": stem, "notes": [], "tuning": notation.default_tuning(stem),
                          "capo": 0, "max_fret": 24, "ready": False, "full": False})
    return project, parts


def voice_groups(notes, bpm, duration):
    """Keep chords with the same onset/release together, retain overlapping voices."""
    groups = defaultdict(list)
    total = max(1, math.ceil(duration * bpm / 60 * 4))
    for event in notes:
        if not 0 <= event["pitch"] <= 127 or event["end"] <= 0 or event["start"] >= duration:
            continue
        start = max(0, min(total - 1, round(event["start"] * bpm / 60 * 4)))
        end = max(start + 1, min(total, round(event["end"] * bpm / 60 * 4)))
        groups[(start, end)].append(event)
    voices = []
    for (start, end), events in sorted(groups.items()):
        voice = next((v for v in voices if v[-1][1] <= start), None)
        if voice is None:
            voice = []
            voices.append(voice)
        # A duplicate pitch at one onset is one written note, not a unison chord.
        distinct = {n["pitch"]: n for n in events}
        voice.append((start, end, sorted(distinct.values(), key=lambda n: n["pitch"])))
    return voices or [[]]


def pieces(start, end):
    while start < end:
        # Respect beat boundaries for short values and bar boundaries for every value.
        limit = min(end - start, 16 - start % 16)
        if start % 4:
            limit = min(limit, 4 - start % 4)
        length = next(n for n in TYPES if n <= limit)
        yield start, length
        start += length


def beams(measure):
    groups, cursor = defaultdict(list), 0
    for node in measure:
        if node.tag == "backup":
            cursor -= int(node.findtext("duration")); continue
        if node.tag != "note":
            continue
        if node.find("chord") is not None:
            continue
        length = int(node.findtext("duration"))
        key = (node.findtext("staff", "1"), node.findtext("voice", "1"))
        groups[key].append((cursor, length, node))
        cursor += length
    def add(node, level, value):
        beam = ET.Element("beam", number=str(level)); beam.text = value
        notations = node.find("notations")
        node.insert(list(node).index(notations) if notations is not None else len(node), beam)
    for events in groups.values():
        runs = []
        for start, length, node in events:
            if node.find("rest") is not None or length > 3:
                runs.append([]); continue
            if not runs or not runs[-1] or runs[-1][-1][0] // 4 != start // 4 or sum(runs[-1][-1][:2]) != start:
                runs.append([])
            runs[-1].append((start, length, node))
        for run in runs:
            if len(run) < 2:
                continue
            for index, (_, length, node) in enumerate(run):
                add(node, 1, "begin" if index == 0 else ("end" if index == len(run)-1 else "continue"))
                if length == 1:
                    before = index > 0 and run[index-1][1] == 1
                    after = index + 1 < len(run) and run[index+1][1] == 1
                    add(node, 2, ("continue" if after else "end") if before else ("begin" if after else ("forward hook" if index == 0 else "backward hook")))


def write_event(measure, events, start, end, original_start, original_end, voice, staff, data, part_id):
    for tick, length in pieces(start, end):
        for index, event in enumerate(events or [None]):
            attrs = {}
            if event is None and voice != 1:
                attrs["print-object"] = "no"
            if event is not None:
                attrs["id"] = f"{part_id}-s{staff}-n{event['id']}-t{tick}"
            node = element(measure, "note", **attrs)
            if index:
                element(node, "chord")
            if event is None:
                element(node, "rest", **({"measure": "yes"} if length == 16 else {}))
            elif data["stem"] == "drums":
                unpitched = element(node, "unpitched")
                display = {36: ("F", 4), 38: ("C", 5), 42: ("G", 5)}.get(event["pitch"], ("C", 5))
                element(unpitched, "display-step", display[0]); element(unpitched, "display-octave", display[1])
            else:
                pitch(node, event["pitch"])
            element(node, "duration", length)
            continuing = event is not None and data["stem"] != "drums" and tick > original_start
            continues = event is not None and data["stem"] != "drums" and tick + length < original_end
            if continuing:
                element(node, "tie", type="stop")
            if continues:
                element(node, "tie", type="start")
            element(node, "voice", voice)
            note_type, dotted = TYPES[length]
            element(node, "type", note_type)
            if dotted:
                element(node, "dot")
            if event is not None and data["stem"] == "drums" and event["pitch"] == 42:
                element(node, "notehead", "x")
            if data["stem"] in ("guitar", "bass", "piano"):
                element(node, "staff", staff)
            if event is not None and (continuing or continues or staff == 2):
                notations = element(node, "notations")
                if continuing:
                    element(notations, "tied", type="stop")
                if continues:
                    element(notations, "tied", type="start")
                if staff == 2 and data["stem"] in ("guitar", "bass") and event.get("string") and event.get("fret") is not None:
                    technical = element(notations, "technical")
                    element(technical, "string", event["string"])
                    element(technical, "fret", event["fret"])


def musicxml(project, parts):
    bpm = float(project["analysis"].get("bpm") or 120)
    bars = max(1, math.ceil(project["duration"] * bpm / 240))
    root = ET.Element("score-partwise", version="4.0")
    element(element(root, "work"), "work-title", project["title"])
    identity = element(root, "identification")
    element(identity, "creator", "SongLab · automatic draft", type="composer")
    element(element(identity, "encoding"), "software", "SongLab / Verovio")
    listing = element(root, "part-list")
    for index, data in enumerate(parts):
        pid = f"P{index + 1}"
        part = element(listing, "score-part", id=pid)
        label = NAMES[data["stem"]] + (" [not transcribed]" if not data["ready"] else (" [fragment]" if not data.get("full", True) else ""))
        element(part, "part-name", label)
        element(part, "part-abbreviation", NAMES[data["stem"]][:3])
        element(element(part, "score-instrument", id=pid + "I"), "instrument-name", label)
        midi = element(part, "midi-instrument", id=pid + "I")
        element(midi, "midi-channel", 10 if data["stem"] == "drums" else index + 1)
        element(midi, "midi-program", PROGRAMS.get(data["stem"], 1))
    for index, data in enumerate(parts):
        pid = f"P{index + 1}"
        part = element(root, "part", id=pid)
        is_tab = data["stem"] in ("guitar", "bass")
        staves = 2 if is_tab or data["stem"] == "piano" else 1
        voices_by_staff = {}
        for staff in range(1, staves + 1):
            events = data["notes"]
            if data["stem"] == "piano":
                events = [n for n in events if (n["pitch"] >= 60) == (staff == 1)]
            elif staff == 2:
                events = [n for n in events if n.get("string") and n.get("fret") is not None]
            voices_by_staff[staff] = voice_groups(events, bpm, project["duration"])
        for bar in range(bars):
            measure = element(part, "measure", number=bar + 1, id=f"{pid}-m{bar + 1}")
            if bar == 0:
                attributes = element(measure, "attributes")
                element(attributes, "divisions", 4)
                time = element(attributes, "time"); element(time, "beats", 4); element(time, "beat-type", 4)
                if staves > 1:
                    element(attributes, "staves", staves)
                clef = element(attributes, "clef", number=1)
                element(clef, "sign", "percussion" if data["stem"] == "drums" else ("F" if data["stem"] == "bass" else "G"))
                element(clef, "line", 4 if data["stem"] == "bass" else 2)
                if is_tab:
                    element(clef, "clef-octave-change", -1)
                    clef = element(attributes, "clef", number=2); element(clef, "sign", "TAB"); element(clef, "line", 5)
                    details = element(attributes, "staff-details", number=2)
                    element(details, "staff-lines", len(data["tuning"]))
                    for line, tuning in enumerate(data["tuning"], 1):
                        tuning_node = pitch(details, tuning, "staff-tuning"); tuning_node.set("line", str(line))
                    if data["capo"]:
                        element(details, "capo", data["capo"])
                elif data["stem"] == "piano":
                    clef = element(attributes, "clef", number=2); element(clef, "sign", "F"); element(clef, "line", 4)
                if index == 0:
                    direction = element(measure, "direction", placement="above")
                    element(element(direction, "direction-type"), "words", f"BPM = {bpm * project['settings']['tempo']:g}")
                    element(direction, "sound", tempo=round(bpm * project["settings"]["tempo"], 2))
            for staff in range(1, staves + 1):
                for voice_index, groups in enumerate(voices_by_staff[staff]):
                    if staff > 1 or voice_index:
                        element(element(measure, "backup"), "duration", 16)
                    cursor = bar * 16
                    for start, end, events in groups:
                        if end <= bar * 16 or start >= (bar + 1) * 16:
                            continue
                        a, b = max(start, bar * 16), min(end, (bar + 1) * 16)
                        if a > cursor:
                            write_event(measure, None, cursor, a, cursor, a, voice_index + 1, staff, data, pid)
                        write_event(measure, events, a, b, start, end, voice_index + 1, staff, data, pid)
                        cursor = b
                    if cursor < (bar + 1) * 16:
                        write_event(measure, None, cursor, (bar + 1) * 16, cursor, (bar + 1) * 16,
                                    voice_index + 1, staff, data, pid)
            beams(measure)
    return ET.tostring(root, encoding="unicode"), bars


def render(job, project_id, selected="all"):
    import resvg_py
    import verovio
    project, parts = documents(project_id, selected)
    signature = json.dumps([REVISION, project["title"], project["duration"], project["analysis"],
                            project["settings"]["tempo"], parts], sort_keys=True)
    digest = hashlib.sha256(signature.encode()).hexdigest()[:20]
    directory = storage.project_dir(project_id) / "score-cache" / digest
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    temporary = directory.with_name(digest + ".tmp")
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True)
    try:
        job.report(4, "Вёрстка полной партитуры…")
        xml, bars = musicxml(project, parts)
        (temporary / "score.musicxml").write_text(xml)
        toolkit = verovio.toolkit()
        toolkit.setOptions({"inputFrom": "xml", "pageWidth": 2400, "pageHeight": 3200, "scale": 50,
                            "adjustPageHeight": True, "svgViewBox": False, "header": "none", "footer": "none",
                            "spacingStaff": 10, "spacingSystem": 10, "mnumInterval": 1})
        if not toolkit.loadData(xml):
            raise ValueError("Не удалось построить нотную партитуру")
        pages = []
        note_lookup = [{str(n["id"]): n for n in p["notes"]} for p in parts]
        for number in range(1, toolkit.getPageCount() + 1):
            job.report(10 + 85 * number / toolkit.getPageCount(), f"Полная партитура · лист {number} из {toolkit.getPageCount()}")
            svg = toolkit.renderToSVG(number)
            tree = ET.fromstring(svg)
            width, height = (float(tree.attrib[key].replace("px", "")) for key in ("width", "height"))
            name = f"page-{number:03}"
            (temporary / (name + ".svg")).write_text(svg)
            (temporary / (name + ".png")).write_bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=2, background="white"))
            measures = sorted({int(node.attrib["id"].split("-m")[-1]) for node in tree.iter()
                               if node.attrib.get("class") == "measure" and "-m" in node.attrib.get("id", "")})
            hits = []
            ns = "{http://www.w3.org/2000/svg}"
            for node in tree.iter():
                match = re.fullmatch(r"P(\d+)-s([12])-n(.+)-t(\d+)", node.attrib.get("id", ""))
                if not match or node.attrib.get("class") != "note":
                    continue
                part_index, staff, note_id, tick = match.groups()
                part_index = int(part_index) - 1
                glyph = node.find(f".//{ns}use")
                translation = re.search(r"translate\(([-\d.]+),\s*([-\d.]+)\)", glyph.attrib.get("transform", "")) if glyph is not None else None
                if translation:
                    x, y = map(float, translation.groups())
                    x += 100  # Center of the notehead, in Verovio's internal units.
                else:
                    text = node.find(f".//{ns}text")
                    if text is None:
                        continue
                    x, y = float(text.attrib.get("x", 0)), float(text.attrib.get("y", 0)) - 100
                original = note_lookup[part_index].get(note_id)
                if original:
                    hits.append({"id": node.attrib["id"], "note_id": note_id, "stem": parts[part_index]["stem"],
                                 "x": (x + 500) * .05, "y": (y + 500) * .05,
                                 "time": max(original["start"], int(tick) * 15 / (project["analysis"].get("bpm") or 120))})
            pages.append({"number": number, "path": str(directory / (name + ".png")), "width": width,
                          "height": height, "first_bar": min(measures, default=1), "last_bar": max(measures, default=bars), "hits": hits})
        manifest = {"id": digest, "pages": pages, "bars": bars, "duration": project["duration"], "selected": selected,
                    "parts": [{"stem": p["stem"], "count": len(p["notes"]), "ready": p["ready"], "full": p["full"]} for p in parts],
                    "musicxml": str(directory / "score.musicxml"), "draft": True}
        (temporary / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False))
        job.check()
        directory.parent.mkdir(exist_ok=True)
        temporary.replace(directory)
        return manifest
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def export(project_id, selected, fmt):
    project, parts = documents(project_id, selected)
    directory = storage.project_dir(project_id) / "exports"
    directory.mkdir(exist_ok=True)
    target = directory / f"SongLab-{selected}.{fmt}"
    if fmt == "musicxml":
        target.write_text(musicxml(project, parts)[0])
    elif fmt == "mid":
        import pretty_midi
        ratio = project["settings"]["tempo"]
        midi = pretty_midi.PrettyMIDI(initial_tempo=(project["analysis"].get("bpm") or 120) * ratio)
        for part in parts:
            instrument = pretty_midi.Instrument(program=PROGRAMS.get(part["stem"], 1) - 1,
                                                is_drum=part["stem"] == "drums", name=NAMES[part["stem"]])
            for n in part["notes"]:
                if 0 <= n["pitch"] <= 127 and n["end"] > n["start"]:
                    instrument.notes.append(pretty_midi.Note(n["velocity"], n["pitch"], n["start"] / ratio, n["end"] / ratio))
            midi.instruments.append(instrument)
        midi.write(str(target))
    else:
        raise ValueError("Выберите MIDI или MusicXML")
    return target

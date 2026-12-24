"""Распознавание номеров и журнал."""
import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from functools import lru_cache
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np
from fast_alpr import ALPR

BASE = Path(__file__).resolve().parent.parent
DB, PHOTOS, DATASET = BASE / "journal.db", BASE / "photos", BASE / "dataset"
PHOTOS.mkdir(exist_ok=True)
DATASET.mkdir(exist_ok=True)

CYR = str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ")
LETTERS = "АВЕКМНОРСТУХ"
REGIONS = {f"{i:02d}" for i in range(1, 100)} | {str(i) for i in [
    102, 103, 116, *range(121, 145), 150, 152, 154, 156, 158, 159, 161, 163, 164,
    166, 168, 170, 172, 173, 174, 176, 177, 178, *range(180, 200),
    716, 750, 761, 763, 774, 777, 790, 797, 799, 977]}


@lru_cache(maxsize=1)
def load_models():
    det = "yolo-v9-s-608-license-plate-end2end"
    return [ALPR(detector_model=det, detector_conf_thresh=0.15, ocr_model=m)
            for m in ("cct-s-v2-global-model", "european-plates-mobile-vit-v2-model")]


def fix_plate(raw):
    """(текст, соответствует ли формату РФ). Чужие номера не искажаются."""
    raw = "".join(c for c in raw.upper() if c.isalnum())
    t = list(raw.translate(CYR))
    if len(t) in (8, 9):
        for i, c in enumerate(t):
            if i in (0, 4, 5):
                t[i] = {"0": "О", "8": "В"}.get(c, c)
            else:
                t[i] = {"О": "0", "В": "8"}.get(c, c)
        s = "".join(t)
        if (all(s[i] in LETTERS for i in (0, 4, 5)) and s[1:4].isdigit()
                and s[6:] in REGIONS):
            return s, True
    return raw, False


def gamma(img, g):
    return cv2.LUT(img, ((np.arange(256) / 255.0) ** g * 255).astype(np.uint8))


def clahe(img):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    lab[:, :, 0] = cv2.createCLAHE(2.5, (8, 8)).apply(lab[:, :, 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - w*h
    return w * h / union if union else 0


def detect(detector, img):
    """Поиск на оригинале, осветлённой и контрастной версиях без дублей."""
    boxes = []
    for version in (img, gamma(img, 0.45), clahe(img)):
        for d in detector.predict(version):
            b = d.bounding_box
            box = [max(0, int(v)) for v in (b.x1, b.y1, b.x2, b.y2)]
            if (box[2] - box[0] >= 40 and box[3] > box[1]
                    and all(iou(box, o) < 0.4 for o in boxes)):
                boxes.append(box)
    return boxes


def crop_variants(img, box):
    x1, y1, x2, y2 = box
    px, py = int((x2 - x1) * 0.04), int((y2 - y1) * 0.08)
    crop = img[max(0, y1 - py):y2 + py, max(0, x1 - px):x2 + px]
    if crop.shape[0] < 96:
        k = 96 / crop.shape[0]
        crop = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4)
    contrast = clahe(crop)
    soft = cv2.GaussianBlur(contrast, (0, 0), 2)
    return [crop, contrast,
            gamma(crop, 0.45),                       # темнота
            gamma(crop, 1.8),                        # засветка фарами
            cv2.addWeighted(contrast, 1.7, soft, -0.7, 0),
            cv2.fastNlMeansDenoisingColored(crop, None, 7, 7, 7, 21)]


def read_split(model, img):
    """Номер РФ по частям: серия и регион отдельно (иначе регион обрезается)."""
    h, w = img.shape[:2]
    for cut in (0.70, 0.72):
        parts = [model.ocr.predict(img[:, :int(w * cut)]),
                 model.ocr.predict(img[:int(h * 0.70), int(w * cut):])]
        if any(p is None or not p.text for p in parts):
            continue
        texts = [p.text.replace("_", "") for p in parts]
        if len(texts[0]) != 6 or not texts[1].isdigit():
            continue
        text, valid = fix_plate("".join(texts))
        chars = []
        for p, t in zip(parts, texts):
            conf = p.confidence
            chars += list(conf)[:len(t)] if isinstance(conf, list) else [conf] * len(t)
        if valid and len(chars) == len(text):
            yield {"text": text, "chars": chars, "valid": True, "split": True,
                   "score": float(np.mean(chars))}


def read_image(models, img):
    found, boxes = [], detect(models[0].detector, img)
    for box in boxes:
        for version in crop_variants(img, box):
            found += [{**c, "box": box, "img": img} for c in read_split(models[0], version)]
            for model in models:
                r = model.ocr.predict(version)
                if r is None or not r.text:
                    continue
                raw = r.text.replace("_", "")
                conf = r.confidence
                chars = list(conf)[:len(raw)] if isinstance(conf, list) else [conf] * len(raw)
                text, valid = fix_plate(raw)
                if len(text) >= 5 and len(text) == len(chars):
                    found.append({"text": text, "chars": chars, "valid": valid,
                                  "score": float(np.mean(chars)),
                                  "box": box, "img": img})
    return found, boxes


def vote(candidates):
    groups = []
    for c in sorted(candidates, key=lambda x: -x["score"]):
        for g in groups:
            if SequenceMatcher(None, c["text"].translate(CYR), g[0]["text"].translate(CYR)).ratio() >= 0.6:
                g.append(c)
                break
        else:
            groups.append([c])
    results = []
    for g in groups:
        weight = lambda c: c["score"] * (1.2 if c["valid"] else 1)
        split = [c for c in g if c.get("split")]
        support = len(g)
        if len(split) >= 3:  # раздельное чтение надёжнее для номеров РФ
            g = split
        lengths = {}
        for c in g:
            lengths[len(c["text"])] = lengths.get(len(c["text"]), 0) + weight(c)
        length = max(lengths, key=lengths.get)
        same = [c for c in g if len(c["text"]) == length]
        text, confs = "", []
        for i in range(length):
            v = {}
            for c in same:
                v[c["text"][i]] = v.get(c["text"][i], 0) + c["chars"][i] * (1.2 if c["valid"] else 1)
            ch = max(v, key=v.get)
            text += ch
            wins = [c["chars"][i] for c in same if c["text"][i] == ch]
            confs.append(v[ch] / sum(v.values()) * float(np.mean(wins)))
        text, valid = fix_plate(text)
        x1, y1, x2, y2 = same[0]["box"]
        results.append({"text": text, "valid": valid, "conf": float(np.mean(confs)),
                        "min": float(min(confs)), "crop": same[0]["img"][y1:y2, x1:x2],
                        "weak": [i + 1 for i, v in enumerate(confs) if v < 0.7],
                        "support": support})
    # случайные одиночные прочтения отбрасываем, если есть подтверждённые
    strong = [r for r in results if r["support"] >= 3]
    # одна машина = один номер: сначала подходящие под формат РФ, затем по уверенности
    return sorted(strong or results, key=lambda r: (r["valid"], r["conf"]), reverse=True)[:1]


def db():
    con = sqlite3.connect(DB, timeout=10)
    con.execute("""CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY,
        plate TEXT, direction TEXT, time TEXT, confidence REAL, photo TEXT)""")
    return con


def save_event(plate, direction, conf, image, crop):
    plate = fix_plate(plate)[0]
    if not plate:
        return False, "Пустой номер"
    now = datetime.now()
    with closing(db()) as con, con:
        last = con.execute("SELECT direction, time FROM journal WHERE plate=? "
                           "ORDER BY id DESC LIMIT 1", (plate,)).fetchone()
        if last and now - datetime.fromisoformat(last[1]) < timedelta(seconds=60):
            return False, f"{plate}: уже записан меньше минуты назад"
        if direction == "Авто":
            direction = "Выезд" if last and last[0] == "Въезд" else "Въезд"
        name = f"{now:%Y%m%d_%H%M%S_%f}.jpg"
        image.save(PHOTOS / name, quality=90)
        con.execute("INSERT INTO journal(plate,direction,time,confidence,photo) VALUES(?,?,?,?,?)",
                    (plate, direction, now.isoformat(timespec="seconds"), conf, name))
    if crop is not None:  # подтверждённые примеры для будущего дообучения
        cv2.imencode(".jpg", crop)[1].tofile(DATASET / name)
        with open(DATASET / "labels.csv", "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([name, plate])
    return True, f"{direction}: {plate}"


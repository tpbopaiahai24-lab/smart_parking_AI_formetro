"""Privacy-preserving OCR for an operator-supplied, tightly cropped plate image."""
import re


def recognize_plate_crop(image_bytes: bytes):
    try:
        import cv2
        import numpy as np
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError("Install the optional plate OCR dependencies first.") from exc
    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded image could not be decoded.")
    height, width = image.shape[:2]
    if width < 80 or height < 20 or width > 6000 or height > 3000:
        raise ValueError("Provide a readable, tightly cropped plate image.")
    return _read_roi(image, cv2, pytesseract, Output)


def recognize_plate_frame(image_bytes: bytes):
    try:
        import cv2
        import numpy as np
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError("Install the optional plate OCR dependencies first.") from exc
    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded image could not be decoded.")
    height, width = image.shape[:2]
    if width > 6000 or height > 3000 or width * height > 12_000_000:
        raise ValueError("Image dimensions exceed the one-time OCR limit.")
    cascade_path = cv2.data.haarcascades + "haarcascade_russian_plate_number.xml"
    detector = cv2.CascadeClassifier(cascade_path)
    if detector.empty():
        raise RuntimeError("OpenCV's optional plate cascade is unavailable. Use a cropped plate image instead.")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    boxes = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 20))
    candidates = []
    for x, y, w, h in boxes[:10]:
        result = _read_roi(image[y:y+h, x:x+w], cv2, pytesseract, Output)
        if result["text"]:
            candidates.append({"box": [int(x), int(y), int(w), int(h)], **result})
    return {"candidates": candidates, "image_stored": False,
            "notice": "OpenCV cascade and OCR candidate only; coverage is region-dependent and must be verified by an operator."}


def _read_roi(image, cv2, pytesseract, Output):
    height, width = image.shape[:2]
    if width < 60 or height < 15:
        return {"text": None, "confidence": None}
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    data = pytesseract.image_to_data(gray, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", output_type=Output.DICT)
    pieces, scores = [], []
    for word, raw_score in zip(data.get("text", []), data.get("conf", [])):
        text = re.sub(r"[^A-Z0-9]", "", word.upper())
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            continue
        if text and score >= 0:
            pieces.append(text)
            scores.append(score)
    return {"text": "".join(pieces) or None,
            "confidence": round(sum(scores) / len(scores) / 100, 3) if scores else None,
            "image_stored": False,
            "notice": "OCR output is a candidate only. Review it against the original image; no image or plate text was stored."}

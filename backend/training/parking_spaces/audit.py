"""Validate source images and annotations before producing training targets."""
from collections import Counter
from PIL import Image
from app.services.ai.parking_spaces.geometry import validate_polygon
from .cli import read_coco, safe_image, rectangle, convert_polygon, group_key


def audit(paths, root):
    issues = []
    images, annotations = read_coco(paths, issues=issues)
    valid = {}
    image_reasons, annotation_reasons = Counter(), Counter()
    details = []
    for iid, im in images.items():
        name = im.get("file_name", f"image_{iid}")
        reason = None
        converted = []
        try:
            group_key(im)
            if not isinstance(im.get("file_name"), str) or not im["file_name"]:
                raise ValueError("missing_file_name")
            roi = rectangle(im)
            width, height = int(im["width"]), int(im["height"])
            if min(width, height) <= 0:
                raise ValueError("invalid_dimensions")
        except (KeyError, TypeError, ValueError, OverflowError):
            reason = "invalid_image_metadata"
        if reason is None:
            try:
                source = safe_image(root, name, im.get("dataset"))
            except (ValueError, OSError, TypeError):
                reason = "missing_or_invalid_image_path"
        if reason is None:
            try:
                with Image.open(source) as image:
                    if image.size != (width, height):
                        reason = "image_dimension_mismatch"
                    else:
                        image.load()
            except (OSError, ValueError, Image.DecompressionBombError):
                reason = "unreadable_image"
        if reason is None and not annotations.get(iid):
            reason = "missing_annotations"
        if reason is None:
            for ann, label in annotations[iid]:
                if ann is None:
                    annotation_reasons["invalid_reference"] += 1
                    reason = "invalid_annotation"
                    continue
                try:
                    segments = ann.get("segmentation")
                    if not isinstance(segments, list) or len(segments) != 1:
                        raise ValueError("invalid_polygon")
                    coords = segments[0]
                    if not isinstance(coords, list) or len(coords) < 6 or len(coords) % 2:
                        raise ValueError("invalid_polygon")
                    validate_polygon([(float(x) / width, float(y) / height)
                                      for x, y in zip(coords[::2], coords[1::2])])
                    polygon = convert_polygon(ann, roi)
                    if polygon is None:
                        annotation_reasons["outside_annotated_region"] += 1
                    else:
                        converted.append((polygon, label))
                except (ValueError, TypeError, OverflowError, ZeroDivisionError):
                    annotation_reasons["invalid_polygon"] += 1
                    reason = "invalid_annotation"
            if reason is None and not converted:
                reason = "no_spots_in_annotated_region"
        if reason:
            image_reasons[reason] += 1
            details.append({"image": str(name), "reason": reason,
                            "annotations_in_excluded_image": len(annotations.get(iid, []))})
        else:
            valid[iid] = (im, converted)
    report = {"images_total": len(images), "images_accepted": len(valid),
              "images_excluded": len(details), "excluded_image_reasons": dict(image_reasons),
              "annotation_exclusion_reasons": dict(annotation_reasons),
              "annotations_accepted": sum(len(spots) for _, spots in valid.values()),
              "annotations_in_excluded_images": sum(d["annotations_in_excluded_image"] for d in details),
              "structural_issues": issues, "excluded_images": details,
              "note": "An invalid annotation excludes its entire image. Orphan references are reported separately."}
    return valid, report

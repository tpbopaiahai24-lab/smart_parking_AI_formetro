# Number-plate OCR prototype

The CCTV Cameras page offers one-time OCR for a still frame or a tightly cropped
plate. Install the Python OCR wrapper from `backend/requirements-ai.txt` and the
system Tesseract executable on the backend host. The still-frame path uses
OpenCV's bundled Russian plate Haar cascade; it is a generic candidate detector,
not a jurisdiction-specific production model. The crop path skips detection.

Each request requires the explicit consent header sent by the UI and is limited
to 5 MB. Neither the image nor recognized text is retained by the application
in the database or logs. OCR confidence is only a ranking hint; an
operator must verify each result. No plate-image benchmark is included, so the
reader's precision and recall are unknown until representative, legally
authorized plate images are supplied and annotated.

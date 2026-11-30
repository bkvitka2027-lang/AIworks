import time
from ultralytics import YOLO

_model = None


def load_model():
    global _model
    if _model is None:
        _model = YOLO("yolov8n.pt")
    return _model


def detect(image, conf_threshold: float = 0.25):
    model = load_model()
    start = time.perf_counter()
    results = model(image, conf=conf_threshold, verbose=False)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    result = results[0]
    detections = []
    for box in result.boxes:
        detections.append({
            "class": result.names[int(box.cls)],
            "confidence": round(float(box.conf), 4),
            "bbox": [round(float(v), 2) for v in box.xyxy[0].tolist()],
        })

    return {
        "detections": detections,
        "count": len(detections),
        "inference_ms": round(elapsed_ms, 2),
    }
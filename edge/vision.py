"""Camera and accelerator adapter for Kendryte Linux SDK 7db6f7a."""

from pathlib import Path

import cv2
import nncaseruntime as nn
import numpy as np

ROOT = Path("/root/app")
YOLO = ROOT / "object_detect_yolov8n/yolov8n_320.kmodel"


def nchw(rgb):
    return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])


class Model:
    def __init__(self, path):
        self.kpu = nn.Interpreter()
        self.kpu.load_model(str(path))
        self.shape = tuple(self.kpu.get_input_shape(0))

    def predict(self, rgb):
        data = nchw(rgb)
        if data.shape != self.shape:
            raise ValueError("unexpected KPU input")
        tensor = nn.RuntimeTensor.from_numpy(data)
        self.kpu.set_input_tensor(0, tensor)
        self.kpu.run()
        return self.kpu.get_output_tensor(0).to_numpy().copy()


class Detector:
    """YOLOv8 NCHW with decoded xywh and class probabilities."""

    def __init__(self, path=YOLO, labels=None):
        self.model = Model(path)
        self.labels = labels or {0: "person", 15: "cat", 16: "dog"}
        self.side = self.model.shape[-1]

    def detect(self, bgr, threshold):
        scale = self.side / max(bgr.shape[:2])
        w, h = (round(x * scale) for x in bgr.shape[1::-1])
        canvas = np.full((self.side, self.side, 3), 114, np.uint8)
        canvas[:h, :w] = cv2.resize(bgr, (w, h))[:, :, ::-1]
        out = self.model.predict(canvas)[0].T
        scores = out[:, 4:]
        ids = scores.argmax(1)
        keep = scores.max(1) >= threshold
        results = []
        for key, name in self.labels.items():
            rows = out[keep & (ids == key)]
            if not len(rows):
                continue
            boxes = rows[:, :4].copy() / scale
            boxes[:, :2] -= boxes[:, 2:] / 2
            conf = rows[:, 4 + key]
            for i in np.asarray(
                cv2.dnn.NMSBoxes(boxes.tolist(), conf.tolist(), threshold, 0.45)
            ).flatten():
                x, y, bw, bh = boxes[i]
                if x + bw / 2 < bgr.shape[1] and y + bh / 2 < bgr.shape[0]:
                    results.append(
                        {
                            "label": name,
                            "score": round(float(conf[i]), 3),
                            "box": [int(v) for v in (x, y, bw, bh)],
                        }
                    )
        return results

import cv2
import numpy as np
import pytest


@pytest.fixture()
def tiny_video(tmp_path):
    """20-frame 10 fps 160x120 synthetic video: a white square moving right."""
    path = tmp_path / "tiny.mp4"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (160, 120))
    for i in range(20):
        img = np.zeros((120, 160, 3), np.uint8)
        cv2.rectangle(img, (5 + i * 5, 40), (35 + i * 5, 70), (255, 255, 255), -1)
        w.write(img)
    w.release()
    return path

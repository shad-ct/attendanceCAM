import os
import numpy as np
import cv2
from uniface import SCRFD, MobileFace
from uniface.constants import SCRFDWeights, MobileFaceWeights

class VisionEngine:
    def __init__(self):
        os.environ.setdefault('CUDA_VISIBLE_DEVICES', '')
        self.detector = SCRFD(model_name=SCRFDWeights.SCRFD_500M_KPS, providers=['CPUExecutionProvider'])
        self.recognizer = MobileFace(model_name=MobileFaceWeights.MNET_V2, providers=['CPUExecutionProvider'])
    def analyze(self, image):
        faces = self.detector.detect(image)
        for face in faces:
            face.embedding = self.recognizer.get_normalized_embedding(image, face.landmarks)
        return faces

_engine = None
def get_engine():
    global _engine
    if _engine is None: _engine = VisionEngine()
    return _engine

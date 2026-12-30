"""Reads a printed size card back: python read_card.py FILE.pdf

Takes the picture and the paper size out of the PDF, looks for markers with OpenCV and prints
each one's number and the side of its black square in millimetres on paper.
"""

import json
import re
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

data = Path(sys.argv[1]).read_bytes()
paper = float(re.search(rb"/MediaBox\[0 0 ([\d.]+) ", data)[1]) / 72 * 25.4
head = re.search(rb"/Width (\d+)/Height (\d+)/.*?/Length (\d+)>>\nstream\n", data)
width, height, length = map(int, head.groups())
picture = np.frombuffer(zlib.decompress(data[head.end() :][:length]), np.uint8)
gray = cv2.cvtColor(picture.reshape(height, width, 3), cv2.COLOR_RGB2GRAY)
detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
corners, ids, _ = detector.detectMarkers(gray)
sides = [np.linalg.norm(c[0] - np.roll(c[0], 1, 0), axis=1).mean() for c in corners]
found = [dict(id=int(i), mm=round(float(s) * paper / width, 2)) for i, s in zip(ids.ravel(), sides)]
print(json.dumps(dict(paper=round(paper, 1), markers=found)))

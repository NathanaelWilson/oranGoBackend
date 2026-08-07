"""
Representasi internal data mentah satu sesi grading (sebelum diproses).
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np


@dataclass
class FruitData:
    device_id: str
    batch_id: Optional[str]
    timestamp: str
    weight_grams: float
    image: np.ndarray  # hasil cv2.imdecode dari foto yang diupload
    reference_marker_diameter_cm: Optional[float] = None

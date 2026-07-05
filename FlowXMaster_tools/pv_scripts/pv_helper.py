import re, subprocess
import numpy as np
from typing import List, Optional, Dict
from pathlib import Path


#================================================================
# Colorbar generation functions
#================================================================
viridis_csv = Path(__file__).parent / 'viridis_rgb_values.csv'

def create_viridis_v_rgb(min_value=0.0, max_value=1.0, num_points=256):
    """
    Read from CSV file skipping header, R, G, B
    return: RGBPoints in ParaView Style, mapped to [min_value, max_value]
    """
    data = np.loadtxt(viridis_csv, delimiter=',', skiprows=1, dtype=np.float64)
    R = data[:, 0]
    G = data[:, 1]
    B = data[:, 2]

    if len(data) != num_points:
        from numpy import interp
        indices = np.linspace(0, len(data) - 1, num_points)
        R_interp = interp(indices, np.arange(len(R)), R)
        G_interp = interp(indices, np.arange(len(G)), G)
        B_interp = interp(indices, np.arange(len(B)), B)
        colors = np.stack([R_interp, G_interp, B_interp], axis=1)
    else:
        colors = np.column_stack((R, G, B))

    scalars = np.linspace(min_value, max_value, num_points)

    rgb_points = []
    for s, (r, g, b) in zip(scalars, colors):
        rgb_points.extend([float(s), float(r), float(g), float(b)])

    return rgb_points


def create_cool2warm_v_rgb(min_value=0.0, max_value=1.0, num_points=256):
    if num_points < 3:
        raise ValueError("num_points should >= 3")

    color_low = np.array([0.231373, 0.298039, 0.752941])  # blue
    color_mid = np.array([0.865003, 0.865003, 0.865003])  # grey
    color_high = np.array([0.705882, 0.0156863, 0.14902])  # red

    scalars = np.linspace(min_value, max_value, num_points)

    rgb_points = []

    mid_value = (min_value + max_value) / 2.0

    for s in scalars:
        if s <= mid_value:
            t = (s - min_value) / (mid_value - min_value)
            r, g, b = (1 - t) * color_low + t * color_mid
        else:
            t = (s - mid_value) / (max_value - mid_value)
            r, g, b = (1 - t) * color_mid + t * color_high

        rgb_points.extend([float(s), float(r), float(g), float(b)])

    return rgb_points

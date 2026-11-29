"""OpenCV intensity-based Hole-to-Wave minimum clearance.

Created by Codex from this request: use the marked Hole and Wave as search
hints; detect actual image boundaries from grayscale contrast, then measure
their minimum Euclidean separation. Marks are never used as final contours.

Boundary convention for this first implementation:
  Hole: Otsu threshold boundary of the dark interior, within the marked ROI.
  Wave: strongest grayscale transition in a band around the marked polyline.
Different physical interfaces may require a different boundary convention.

Usage: python measure_hole_wave.py --image image.png --request request.json --out result_dir
Dependencies: numpy, opencv-python-headless.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import cv2
import numpy as np


class DetectionError(ValueError):
    pass


def read_image(path):
    image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise DetectionError('Image could not be decoded.')
    if image.dtype != np.uint8:
        raise DetectionError('This version accepts 8-bit images only.')
    return image


def write_image(path, image):
    ok, encoded = cv2.imencode(Path(path).suffix, image)
    if not ok:
        raise DetectionError('Image could not be encoded.')
    encoded.tofile(str(path))


def shape_mask(shape, size):
    mask = np.zeros(size, np.uint8)
    if shape['type'] == 'ellipse':
        cv2.ellipse(mask, (round(shape['cx']), round(shape['cy'])),
                    (max(1, round(shape['rx'])), max(1, round(shape['ry']))),
                    0, 0, 360, 255, -1)
    elif shape['type'] == 'polygon':
        cv2.fillPoly(mask, [np.rint(shape['points']).astype(np.int32)], 255)
    else:
        raise DetectionError('Hole hint must be an ellipse or polygon.')
    if cv2.countNonZero(mask) < 20:
        raise DetectionError('Hole search region is too small.')
    return mask


def detect_hole(gray, hint, margin=24, sigma=1.2):
    mask = shape_mask(hint, gray.shape)
    ys, xs = np.nonzero(mask)
    x0, x1 = max(0, xs.min()-margin), min(gray.shape[1], xs.max()+margin+1)
    y0, y1 = max(0, ys.min()-margin), min(gray.shape[0], ys.max()+margin+1)
    region = gray[y0:y1, x0:x1]
    smoothed = cv2.GaussianBlur(region, (0, 0), sigma)
    if float(np.std(smoothed)) < 3.0:
        raise DetectionError('Insufficient grayscale contrast in Hole region.')
    threshold, dark = cv2.threshold(smoothed, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    local_hint = mask[y0:y1, x0:x1]
    search = cv2.dilate(local_hint, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (margin*2+1, margin*2+1)))
    dark = cv2.bitwise_and(dark, search)
    dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    candidates = []
    for label in range(1, n):
        area = int(stats[label, cv2.CC_STAT_AREA])
        component = labels == label
        overlap = int(np.count_nonzero(component & (local_hint > 0)))
        if area >= 20 and overlap >= 10:
            candidates.append((overlap, label))
    if not candidates:
        raise DetectionError('No dark Hole component overlaps the marked region.')
    _, label = max(candidates)
    component = np.uint8(labels == label) * 255
    if np.any(component[0]) or np.any(component[-1]) or np.any(component[:, 0]) or np.any(component[:, -1]):
        raise DetectionError('Detected Hole touches the search boundary; enlarge or correct the hint.')
    boundary_of_search = search - cv2.erode(search, np.ones((3, 3), np.uint8))
    if np.any((component > 0) & (boundary_of_search > 0)):
        raise DetectionError('Detected Hole reaches the allowed search mask.')
    contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contour = max(contours, key=cv2.contourArea)
    # Keep image-derived contour geometry, while bounding runtime/memory.
    contour = cv2.approxPolyDP(contour, .25, True).reshape(-1, 2).astype(float)
    contour += [x0, y0]
    if len(contour) < 3:
        raise DetectionError('Hole contour is degenerate.')
    exterior = cv2.dilate(component, np.ones((7, 7), np.uint8)) - component
    inside = float(np.mean(smoothed[component > 0]))
    outside = float(np.mean(smoothed[exterior > 0])) if np.any(exterior) else inside
    if outside - inside < 5:
        raise DetectionError('Hole interior is not sufficiently darker than its boundary surroundings.')
    return contour, {'otsu_threshold_8bit': float(threshold),
                     'inside_mean': inside, 'outside_mean': outside,
                     'contrast_difference': outside-inside, 'contour_vertices': len(contour),
                     'boundary_definition': 'dark-interior Otsu threshold contour'}


def resample_polyline(points, spacing=2):
    points = np.asarray(points, np.float32)
    keep = np.r_[True, np.linalg.norm(np.diff(points, axis=0), axis=1) > .001]
    points = points[keep]
    if len(points) < 2:
        raise DetectionError('Wave hint requires at least two distinct points.')
    lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    targets = np.linspace(0, lengths[-1], min(2048, max(2, int(lengths[-1]/spacing)+1)))
    return np.column_stack([np.interp(targets, lengths, points[:, i]) for i in (0, 1)]).astype(np.float32)


def detect_wave(gray, hint, radius=32, sigma=1.2, min_gradient=2.0):
    center = resample_polyline(hint['points'])
    tangent = np.gradient(center, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-6)
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]])
    offsets = np.arange(-radius, radius+1, dtype=np.float32)
    sample = center[:, None, :] + normal[:, None, :]*offsets[None, :, None]
    mx, my = sample[:, :, 0].astype(np.float32), sample[:, :, 1].astype(np.float32)
    valid = (mx >= 2) & (mx <= gray.shape[1]-3) & (my >= 2) & (my <= gray.shape[0]-3)
    smooth = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), sigma)
    gx = cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3, scale=1/8)
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3, scale=1/8)
    x_response = cv2.remap(gx, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    y_response = cv2.remap(gy, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    strength = np.abs(x_response*normal[:, 0, None] + y_response*normal[:, 1, None])
    strength[~valid] = 0
    if float(np.percentile(np.max(strength, axis=1), 25)) < min_gradient:
        raise DetectionError('Insufficient Wave-edge contrast along the marked path.')
    # Continuity-regularized edge path: favor grayscale gradient peaks while
    # penalizing large offset jumps. This follows the image, not the drawn line.
    normalization = max(1.0, float(np.percentile(strength, 98)))
    unary = -strength/normalization + .0004*offsets[None, :]**2
    unary[~valid] = 1e6
    transitions = .045*(offsets[:, None]-offsets[None, :])**2
    transitions[np.abs(offsets[:, None]-offsets[None, :]) > 6] = 1e6
    cost = unary[0].copy()
    previous = np.zeros(strength.shape, np.int16)
    for row in range(1, len(center)):
        candidates = cost[:, None]+transitions
        previous[row] = np.argmin(candidates, axis=0)
        cost = unary[row]+np.min(candidates, axis=0)
    chosen = np.zeros(len(center), np.int32)
    chosen[-1] = np.argmin(cost)
    for row in range(len(center)-1, 0, -1):
        chosen[row-1] = previous[row, chosen[row]]
    peaks = strength[np.arange(len(center)), chosen]
    low_fraction = float(np.mean(peaks < min_gradient))
    limit_fraction = float(np.mean((chosen <= 1) | (chosen >= len(offsets)-2)))
    if low_fraction > .2:
        raise DetectionError('Too much of the detected Wave has weak contrast.')
    if limit_fraction > .2:
        raise DetectionError('Wave is at the edge of the search band; correct the hint or increase its width.')
    refined = offsets[chosen].copy()
    for row, col in enumerate(chosen):
        if 0 < col < len(offsets)-1:
            a, b, c = strength[row, col-1:col+2]
            curvature = float(a-2*b+c)
            if curvature < -1e-6 and b >= a and b >= c:
                refined[row] += np.clip(.5*float(a-c)/curvature, -.5, .5)
    detected = center+normal*refined[:, None]
    return detected.astype(float), {'median_gradient_8bit_per_px': float(np.median(peaks)),
                                    'weak_edge_fraction': low_fraction,
                                    'search_limit_fraction': limit_fraction,
                                    'median_hint_offset_px': float(np.median(np.abs(refined))),
                                    'sample_count': len(detected),
                                    'boundary_definition': 'strongest continuity-regularized grayscale transition'}


def minimum_distance(hole, wave):
    """Exact distance between the extracted piecewise-linear contours."""
    hole = np.vstack([hole, hole[0]])
    best = (float('inf'), None, None)
    for left, right, reverse in [(hole, wave, False), (wave, hole, True)]:
        a, b = right[:-1], right[1:]
        direction = b-a
        denom = np.maximum(np.sum(direction*direction, axis=1), 1e-18)
        for start in range(0, len(left), 128):
            p = left[start:start+128]
            t = np.clip(np.sum((p[:, None, :]-a)*direction, axis=2)/denom, 0, 1)
            q = a + t[:, :, None]*direction
            d2 = np.sum((p[:, None, :]-q)**2, axis=2)
            i, j = np.unravel_index(np.argmin(d2), d2.shape)
            d = math.sqrt(float(d2[i, j]))
            if d < best[0]:
                best = (d, q[i, j] if reverse else p[i], p[i] if reverse else q[i, j])
    a, r = hole[:-1], np.diff(hole, axis=0)
    c, s = wave[:-1], np.diff(wave, axis=0)
    cross = lambda x, y: x[..., 0]*y[..., 1]-x[..., 1]*y[..., 0]
    for start in range(0, len(a), 128):
        aa, rr = a[start:start+128, None, :], r[start:start+128, None, :]
        denominator = cross(rr, s)
        safe = np.where(np.abs(denominator) > 1e-12, denominator, np.nan)
        t, u = cross(c-aa, s)/safe, cross(c-aa, rr)/safe
        hits = (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
        if np.any(hits):
            i, j = np.argwhere(hits)[0]
            p = aa[i, 0]+t[i, j]*rr[i, 0]
            return 0.0, p, p.copy()
    return best


def measure(image, request, output_dir):
    gray = read_image(image)
    if request['image']['width'] != gray.shape[1] or request['image']['height'] != gray.shape[0]:
        raise DetectionError('Request coordinates do not match the original image dimensions.')
    shapes = {shape['id']: shape for shape in request['annotations']}
    source, target = request['measurement']['source_id'], request['measurement']['target_id']
    if source not in shapes or target not in shapes:
        raise DetectionError('Select a Hole and a Wave in the request.')
    if shapes[source].get('kind') != 'hole' or shapes[target].get('kind') != 'wave':
        raise DetectionError('Source must be a Hole and target must be a Wave.')
    hole, hole_quality = detect_hole(gray, shapes[source])
    wave, wave_quality = detect_wave(gray, shapes[target])
    px, p, q = minimum_distance(hole, wave)
    scale = request.get('calibration', {}).get('nm_per_pixel')
    if scale is not None and (not isinstance(scale, (float, int)) or not math.isfinite(scale) or scale <= 0):
        raise DetectionError('nm_per_pixel must be positive and finite.')
    result = {'status': 'succeeded', 'engine': 'OpenCV', 'producer': 'Codex',
              'measurement': 'minimum_distance_between_image_detected_boundaries',
              'distance_px': px, 'distance_nm': px*scale if scale is not None else None,
              'source_id': source, 'target_id': target,
              'source_point_xy': p.tolist(), 'target_point_xy': q.tolist(),
              'detected': {'hole_boundary_xy': hole.tolist(), 'wave_boundary_xy': wave.tolist()},
              'quality': {'hole': hole_quality, 'wave': wave_quality},
              'warnings': ['Synthetic example; validate the physical boundary convention on real TEM images.'] if request['image'].get('synthetic') else [],
              'algorithm': ['Gaussian blur', 'ROI-constrained dark-component Otsu segmentation',
                            'Sobel directional gradient with continuous Wave-edge tracking',
                            'Closest separation between extracted contours'],
              'boundary_convention': {'hole': hole_quality['boundary_definition'], 'wave': wave_quality['boundary_definition']}}
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    overlay = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    cv2.polylines(overlay, [np.rint(hole).astype(np.int32)], True, (187, 217, 57), 2, cv2.LINE_AA)
    cv2.polylines(overlay, [np.rint(wave).astype(np.int32)], False, (111, 182, 255), 2, cv2.LINE_AA)
    a, b = tuple(np.rint(p).astype(int)), tuple(np.rint(q).astype(int))
    cv2.line(overlay, a, b, (255, 164, 181), 2, cv2.LINE_AA)
    for point in (a, b):
        cv2.circle(overlay, point, 4, (255, 240, 240), -1, cv2.LINE_AA)
    cv2.rectangle(overlay, (0, gray.shape[0]-40), (gray.shape[1], gray.shape[0]), (25, 25, 35), -1)
    label = f"OpenCV intensity edges | {px:.3f} px" + (f" | {px*scale:.3f} nm" if scale is not None else '')
    cv2.putText(overlay, label, (15, gray.shape[0]-14), cv2.FONT_HERSHEY_SIMPLEX, .55, (245, 245, 250), 1, cv2.LINE_AA)
    write_image(output/'overlay.png', overlay)
    (output/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--request', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    try:
        result = measure(args.image, json.loads(Path(args.request).read_text(encoding='utf-8')), args.out)
        print(json.dumps({k: result[k] for k in ['status', 'distance_px', 'distance_nm', 'quality']}, ensure_ascii=False))
    except (DetectionError, KeyError, ValueError) as error:
        Path(args.out).mkdir(parents=True, exist_ok=True)
        (Path(args.out)/'result.json').write_text(json.dumps({'status': 'failed', 'error': str(error)}, ensure_ascii=False), encoding='utf-8')
        raise SystemExit(str(error))

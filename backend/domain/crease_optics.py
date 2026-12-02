import math

from sklearn.cluster import OPTICS


def clusters(rows):
    features = [[r["along_mm"]/10, r["offset_mm"]/2, r["stretch_pct"]/2] for r in rows]
    model = OPTICS(min_samples=3, max_eps=1.1, cluster_method="dbscan", eps=.58).fit(features)
    groups, noise = {}, []
    for point, label, distance in zip(rows,model.labels_,model.reachability_,strict=True):
        if label == -1:
            noise.append(point["id"])
        else:
            groups.setdefault(int(label),[]).append((point, float(distance) if math.isfinite(distance) else None))
    return groups, noise

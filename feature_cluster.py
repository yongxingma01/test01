import numpy as np
from collections import deque, defaultdict
import math
import pandas as pd
from sklearn.preprocessing import StandardScaler
import random


# ==========================================
# 1. 核心算法：ISODATA 及其辅助函数 (必须保留在顶部)
# ==========================================

def kmeans_pp_init(X: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    n, d = X.shape
    centers = np.empty((k, d), dtype=float)
    idx0 = rng.integers(n)
    centers[0] = X[idx0]
    closest_dist_sq = np.sum((X - centers[0]) ** 2, axis=1)
    for i in range(1, k):
        sum_dist = np.sum(closest_dist_sq)
        probs = closest_dist_sq / sum_dist if sum_dist > 1e-9 else None
        next_idx = rng.choice(n, p=probs)
        centers[i] = X[next_idx]
        new_dist_sq = np.sum((X - centers[i]) ** 2, axis=1)
        closest_dist_sq = np.minimum(closest_dist_sq, new_dist_sq)
    return centers


def assign_labels(X: np.ndarray, centers: np.ndarray) -> np.ndarray:
    dists = np.sum((X[:, None, :] - centers[None, :, :]) ** 2, axis=2)
    return np.argmin(dists, axis=1)


def recompute_centers(X: np.ndarray, labels: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    d = X.shape[1]
    centers = np.zeros((k, d), dtype=float)
    sizes = np.zeros(k, dtype=int)
    for j in range(k):
        mask = labels == j
        sizes[j] = int(np.sum(mask))
        if sizes[j] > 0:
            centers[j] = X[mask].mean(axis=0)
    return centers, sizes


def isodata_algo(X, init_k=4, min_k=1, max_k=4, max_iters=20, min_cluster_size=50,
                 std_split_threshold=0.9, split_alpha=0.5, merge_distance_threshold=0.6):
    rng = np.random.default_rng(42)
    k = min(max(init_k, min_k), max_k)
    if len(X) < k: return None, np.zeros((1, X.shape[1])), np.zeros(1)
    centers = kmeans_pp_init(X, k, rng)
    for _ in range(max_iters):
        labels = assign_labels(X, centers)
        centers, sizes = recompute_centers(X, labels, k)
        valid = sizes >= min_cluster_size
        if np.sum(valid) < min_k: valid = np.argsort(sizes)[-min_k:]
        centers = centers[valid]
        k = centers.shape[0]
        labels = assign_labels(X, centers)
        centers, sizes = recompute_centers(X, labels, k)
        if k < max_k:
            new_centers = []
            for j in range(k):
                mask = (labels == j)
                Xj = X[mask]
                if len(Xj) < 2 * min_cluster_size:
                    new_centers.append(centers[j]);
                    continue
                stds = Xj.std(axis=0);
                dim = np.argmax(stds)
                if stds[dim] > std_split_threshold:
                    safe_delta = max(split_alpha * stds[dim], (merge_distance_threshold / 2.0) + 0.05)
                    delta = np.zeros_like(centers[j]);
                    delta[dim] = safe_delta
                    new_centers.extend([centers[j] - delta, centers[j] + delta])
                else:
                    new_centers.append(centers[j])
            centers = np.array(new_centers);
            k = len(centers)
            labels = assign_labels(X, centers);
            centers, sizes = recompute_centers(X, labels, k)
        if k > min_k:
            dmat = np.linalg.norm(centers[:, None, :] - centers[None, :, :], axis=2)
            dmat[np.triu_indices(k, 0)] = np.inf
            while k > min_k:
                a, b = np.unravel_index(np.argmin(dmat), dmat.shape)
                if dmat[a, b] < merge_distance_threshold:
                    new_c = (sizes[a] * centers[a] + sizes[b] * centers[b]) / (sizes[a] + sizes[b])
                    centers[a] = new_c;
                    centers = np.delete(centers, b, axis=0);
                    sizes = np.delete(sizes, b, axis=0)
                    dmat = np.linalg.norm(centers[:, None, :] - centers[None, :, :], axis=2)
                    dmat[np.triu_indices(len(centers), 0)] = np.inf;
                    k = len(centers)
                else:
                    break
    return labels, centers, sizes


# ==========================================
# 2. 特征工程类
# ==========================================

class FeatureClusterer:
    def __init__(self):
        self.scaler = StandardScaler()
        self.centers = None
        self.scaler_params = {}

    def run_isodata_from_stats(self, obj_stats: dict):
        if not obj_stats: return None, None
        data = []
        for oid, s in obj_stats.items():
            freq = s['cnt']
            avg_irr = (s['irr_sum'] / s['irr_cnt']) if s['irr_cnt'] > 0 else 0
            if freq > 1 and avg_irr > 0:
                data.append([np.log1p(float(freq)), np.log1p(float(avg_irr))])
        if len(data) < 50: return None, None
        X = np.array(data)
        X_scaled = self.scaler.fit_transform(X)
        self.scaler_params = {'mean': self.scaler.mean_, 'scale': self.scaler.scale_}

        # 这里的调用现在安全了
        _, centers, _ = isodata_algo(X_scaled, std_split_threshold=0.9, merge_distance_threshold=0.6)
        self.centers = centers
        return centers, self.scaler_params
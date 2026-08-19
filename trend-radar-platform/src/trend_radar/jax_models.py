from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jax
import jax.numpy as jnp
import numpy as np

EPS = 1e-8


@dataclass(frozen=True)
class ClusterParams:
    semantic_weight: float = 1.6
    geographic_weight: float = 0.7
    temporal_weight: float = 0.5
    ontology_weight: float = 1.0
    reliability_weight: float = 0.8
    geo_sigma_km: float = 35.0
    time_sigma_days: float = 120.0
    neighbours: int = 16
    temperature: float = 0.35
    bootstrap_samples: int = 12
    perturbation_scale: float = 0.035


def _normalize(x: jnp.ndarray) -> jnp.ndarray:
    return x / jnp.maximum(jnp.linalg.norm(x, axis=1, keepdims=True), EPS)


def _haversine_km(coords: jnp.ndarray) -> jnp.ndarray:
    lat, lon = jnp.deg2rad(coords[:, 0]), jnp.deg2rad(coords[:, 1])
    dlat = lat[:, None] - lat[None, :]
    dlon = lon[:, None] - lon[None, :]
    a = (
        jnp.sin(dlat / 2) ** 2
        + jnp.cos(lat[:, None]) * jnp.cos(lat[None, :]) * jnp.sin(dlon / 2) ** 2
    )
    return 6371.0088 * 2 * jnp.arcsin(jnp.minimum(1.0, jnp.sqrt(jnp.maximum(a, 0.0))))


def _jaccard(binary: jnp.ndarray) -> jnp.ndarray:
    intersection = binary @ binary.T
    counts = binary.sum(axis=1)
    union = counts[:, None] + counts[None, :] - intersection
    return jnp.where(union > 0, intersection / union, 0.0)


def multilayer_affinity(
    embeddings: jnp.ndarray,
    coordinates: jnp.ndarray,
    times_days: jnp.ndarray,
    ontology: jnp.ndarray,
    reliability: jnp.ndarray,
    params: ClusterParams,
    lens: str = "combined",
) -> tuple[jnp.ndarray, dict[str, jnp.ndarray]]:
    """Construct a multi-layer graph from semantic, local, temporal and evidence features."""
    semantic = jnp.clip(_normalize(embeddings) @ _normalize(embeddings).T, -1.0, 1.0)
    valid_geo = jnp.isfinite(coordinates).all(axis=1)
    safe_coords = jnp.nan_to_num(coordinates)
    distance = _haversine_km(safe_coords)
    geographic = jnp.exp(-0.5 * (distance / params.geo_sigma_km) ** 2)
    geographic = jnp.where(valid_geo[:, None] & valid_geo[None, :], geographic, 1.0)
    delta_t = jnp.abs(times_days[:, None] - times_days[None, :])
    temporal = jnp.exp(-delta_t / params.time_sigma_days)
    ontology_sim = _jaccard(ontology)
    reliability_pair = jnp.sqrt(
        jnp.clip(reliability[:, None] * reliability[None, :], 0.0, 1.0)
    )
    components = {
        "semantic": semantic,
        "geographic": geographic,
        "temporal": temporal,
        "ontology": ontology_sim,
        "reliability": reliability_pair,
    }
    if lens in components:
        score = jnp.maximum(components[lens], 0.0)
    else:
        log_score = (
            params.semantic_weight * semantic
            + params.geographic_weight * jnp.log(geographic + EPS)
            + params.temporal_weight * jnp.log(temporal + EPS)
            + params.ontology_weight * ontology_sim
            + params.reliability_weight * jnp.log(reliability_pair + EPS)
        )
        score = jnp.exp(log_score - jnp.max(log_score, axis=1, keepdims=True))
    n = score.shape[0]
    score = score.at[jnp.diag_indices(n)].set(0.0)
    k_nn = int(min(max(2, params.neighbours), max(2, n - 1)))
    indices = jnp.argsort(score, axis=1)[:, -k_nn:]
    mask = jnp.zeros_like(score).at[jnp.arange(n)[:, None], indices].set(1.0)
    weights = score * mask
    weights = jnp.maximum(weights, weights.T)
    weights = weights.at[jnp.diag_indices(n)].set(0.0)
    return weights, components


def spectral_embedding(weights: jnp.ndarray, dimensions: int) -> tuple[jnp.ndarray, jnp.ndarray]:
    degree = jnp.maximum(weights.sum(axis=1), EPS)
    inv_sqrt = 1.0 / jnp.sqrt(degree)
    laplacian = jnp.eye(weights.shape[0]) - inv_sqrt[:, None] * weights * inv_sqrt[None, :]
    eigenvalues, eigenvectors = jnp.linalg.eigh(laplacian)
    dims = min(dimensions, max(1, weights.shape[0] - 1))
    return eigenvectors[:, 1 : dims + 1], eigenvalues


def _kmeans(
    x: jnp.ndarray,
    k: int,
    key: jax.Array,
    iterations: int = 40,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    n = x.shape[0]
    init_idx = jax.random.choice(key, n, shape=(k,), replace=False)
    centroids = x[init_idx]
    for _ in range(iterations):
        distances = jnp.sum((x[:, None, :] - centroids[None, :, :]) ** 2, axis=-1)
        labels = jnp.argmin(distances, axis=1)
        one_hot = jax.nn.one_hot(labels, k)
        counts = one_hot.sum(axis=0)[:, None]
        safe_counts = jnp.maximum(counts, 1.0)
        new_centroids = (one_hot.T @ x) / safe_counts
        centroids = jnp.where(counts > 0, new_centroids, centroids)
    distances = jnp.sum((x[:, None, :] - centroids[None, :, :]) ** 2, axis=-1)
    return jnp.argmin(distances, axis=1), centroids


def local_spectral_clusters(
    embeddings: np.ndarray,
    coordinates: np.ndarray,
    times_days: np.ndarray,
    ontology: np.ndarray,
    reliability: np.ndarray,
    k: int,
    lens: str = "combined",
    params: ClusterParams | None = None,
    seed: int = 7,
) -> dict[str, Any]:
    params = params or ClusterParams()
    n = len(embeddings)
    if n < 2:
        raise ValueError("At least two nodes are required")
    k = max(2, min(int(k), n))
    e = jnp.asarray(embeddings, dtype=jnp.float32)
    c = jnp.asarray(coordinates, dtype=jnp.float32)
    t = jnp.asarray(times_days, dtype=jnp.float32)
    o = jnp.asarray(ontology, dtype=jnp.float32)
    r = jnp.asarray(reliability, dtype=jnp.float32)
    weights, components = multilayer_affinity(e, c, t, o, r, params, lens)
    spectral, eigenvalues = spectral_embedding(weights, max(k, 2))
    labels, centroids = _kmeans(spectral[:, :k], k, jax.random.PRNGKey(seed))
    distances = jnp.sum((spectral[:, None, :k] - centroids[None, :, :]) ** 2, axis=-1)
    membership = jax.nn.softmax(-distances / max(params.temperature**2, EPS), axis=1)
    entropy = -jnp.sum(membership * jnp.log(membership + EPS), axis=1) / jnp.log(float(k))

    layout = spectral[:, :2]
    if layout.shape[1] == 1:
        layout = jnp.column_stack((layout[:, 0], jnp.zeros(n)))
    layout = (layout - layout.mean(axis=0)) / jnp.maximum(layout.std(axis=0), EPS)

    base_labels = np.asarray(labels)
    coassign = np.zeros((n, n), dtype=np.float32)
    key = jax.random.PRNGKey(seed + 101)
    for sample in range(params.bootstrap_samples):
        key, sub = jax.random.split(key)
        noise = jax.random.normal(sub, e.shape) * params.perturbation_scale
        perturbed_weights, _ = multilayer_affinity(e + noise, c, t, o, r, params, lens)
        perturbed_spectral, _ = spectral_embedding(perturbed_weights, max(k, 2))
        perturbed_labels, _ = _kmeans(
            perturbed_spectral[:, :k], k, jax.random.fold_in(sub, sample)
        )
        labels_np = np.asarray(perturbed_labels)
        coassign += (labels_np[:, None] == labels_np[None, :]).astype(np.float32)
    coassign /= max(params.bootstrap_samples, 1)
    stability = np.zeros(n, dtype=np.float32)
    for index in range(n):
        peers = np.where(base_labels == base_labels[index])[0]
        stability[index] = float(coassign[index, peers].mean()) if len(peers) else 0.0

    eig_np = np.asarray(eigenvalues)
    eigengap = float(eig_np[k] - eig_np[k - 1]) if len(eig_np) > k else 0.0
    return {
        "labels": base_labels.tolist(),
        "layout": np.asarray(layout).tolist(),
        "membership": np.asarray(membership).tolist(),
        "entropy": np.asarray(entropy).tolist(),
        "stability": stability.tolist(),
        "weights": np.asarray(weights).tolist(),
        "diagnostics": {
            "eigengap": eigengap,
            "mean_stability": float(stability.mean()),
            "mean_entropy": float(np.asarray(entropy).mean()),
            "lens": lens,
            "neighbours": min(params.neighbours, n - 1),
            "bootstrap_samples": params.bootstrap_samples,
        },
        "components": {name: np.asarray(value).tolist() for name, value in components.items()},
    }


def stable_branching_matrix(raw: jnp.ndarray, target_radius: float = 0.92) -> jnp.ndarray:
    positive = jax.nn.softplus(raw)
    radius = jnp.max(jnp.abs(jnp.linalg.eigvals(positive)))
    return positive * jnp.minimum(1.0, target_radius / jnp.maximum(radius, EPS))


def hawkes_log_likelihood(
    event_times: jnp.ndarray,
    event_types: jnp.ndarray,
    marks: jnp.ndarray,
    baseline: jnp.ndarray,
    raw_branching: jnp.ndarray,
    beta: jnp.ndarray,
    horizon: float,
) -> jnp.ndarray:
    """Multivariate marked exponential Hawkes log likelihood with analytic compensator."""
    branching = stable_branching_matrix(raw_branching)
    delta = event_times[:, None] - event_times[None, :]
    past = delta > 0
    decay = (
        jnp.exp(-beta[event_types[:, None], event_types[None, :]] * jnp.maximum(delta, 0.0))
        * past
    )
    excitation = (
        branching[event_types[:, None], event_types[None, :]] * marks[None, :] * decay
    )
    intensity = baseline[event_types] + excitation.sum(axis=1)
    log_term = jnp.log(jnp.maximum(intensity, EPS)).sum()
    remaining = jnp.maximum(horizon - event_times, 0.0)
    integral_excitation = (
        branching[:, event_types]
        * marks[None, :]
        * (1.0 - jnp.exp(-beta[:, event_types] * remaining[None, :]))
        / jnp.maximum(beta[:, event_types], EPS)
    ).sum()
    compensator = baseline.sum() * horizon + integral_excitation
    return log_term - compensator

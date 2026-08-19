import numpy as np

from trend_radar.jax_models import ClusterParams, local_spectral_clusters, stable_branching_matrix


def test_cluster_shapes_and_uncertainty():
    rng = np.random.default_rng(4)
    embeddings = np.r_[rng.normal(-1, 0.1, (8, 12)), rng.normal(1, 0.1, (8, 12))].astype("float32")
    coordinates = np.r_[
        rng.normal([50.5, 8.5], 0.03, (8, 2)),
        rng.normal([50.8, 9.0], 0.03, (8, 2)),
    ].astype("float32")
    times = np.arange(16, dtype="float32")
    ontology = np.zeros((16, 2), dtype="float32")
    ontology[:8, 0] = 1
    ontology[8:, 1] = 1
    output = local_spectral_clusters(
        embeddings,
        coordinates,
        times,
        ontology,
        np.ones(16, dtype="float32"),
        k=2,
        params=ClusterParams(bootstrap_samples=3),
    )
    assert len(output["labels"]) == 16
    assert np.asarray(output["layout"]).shape == (16, 2)
    assert 0 <= output["diagnostics"]["mean_stability"] <= 1


def test_branching_matrix_is_subcritical():
    import jax.numpy as jnp

    matrix = np.asarray(stable_branching_matrix(jnp.ones((3, 3))))
    radius = max(abs(np.linalg.eigvals(matrix)))
    assert radius < 0.921

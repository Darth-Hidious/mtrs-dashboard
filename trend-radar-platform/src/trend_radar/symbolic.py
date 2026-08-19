from __future__ import annotations

import sympy as sp


def symbolic_model() -> dict[str, str]:
    beta_s, beta_g, beta_t, beta_o, beta_r = sp.symbols(
        "beta_s beta_g beta_t beta_o beta_r", positive=True
    )
    semantic, distance, delta_t, ontology, reliability = sp.symbols(
        "c_ij d_ij Delta_t J_ij r_ij", positive=True
    )
    sigma_g, sigma_t = sp.symbols("sigma_g sigma_t", positive=True)
    affinity = sp.exp(
        beta_s * semantic
        - beta_g * distance**2 / (2 * sigma_g**2)
        - beta_t * delta_t / sigma_t
        + beta_o * ontology
        + beta_r * sp.log(sp.sqrt(reliability))
    )
    degree_i, degree_j, weight_ij = sp.symbols("D_i D_j W_ij", positive=True)
    normalized_laplacian = sp.KroneckerDelta(sp.Symbol("i"), sp.Symbol("j")) - weight_ij / sp.sqrt(
        degree_i * degree_j
    )
    alpha, mark, decay, horizon, tau = sp.symbols("alpha m omega T tau", positive=True)
    kernel = alpha * mark * decay * sp.exp(-decay * tau)
    compensator = sp.integrate(kernel, (tau, 0, horizon))
    return {
        "affinity_latex": sp.latex(affinity),
        "normalized_laplacian_latex": sp.latex(normalized_laplacian),
        "hawkes_kernel_latex": sp.latex(kernel),
        "hawkes_compensator_latex": sp.latex(sp.simplify(compensator)),
        "affinity": str(affinity),
        "normalized_laplacian": str(normalized_laplacian),
        "hawkes_compensator": str(sp.simplify(compensator)),
    }

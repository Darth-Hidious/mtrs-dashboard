from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from .jax_models import ClusterParams, local_spectral_clusters
from .models import ClusterNode, ClusterResult, SignalRecord
from .provenance import ProvLedger


@dataclass
class NodeFeature:
    node_id: str
    label: str
    node_type: Literal["organisation", "signal"]
    signal_ids: list[str]
    signal_uris: list[str]
    text: str
    latitude: float
    longitude: float
    time_days: float
    reliability: float
    locality: float
    tags: list[str]


class ClusterService:
    def __init__(self, ledger: ProvLedger):
        self.ledger = ledger
        self.vectorizer = HashingVectorizer(
            n_features=256,
            alternate_sign=False,
            norm="l2",
            ngram_range=(1, 2),
        )

    def _features(
        self,
        signals: list[SignalRecord],
        mode: Literal["organisations", "signals"],
    ) -> list[NodeFeature]:
        if mode == "signals":
            result = []
            for signal in signals:
                dt = signal.occurred_at or signal.created_at
                result.append(
                    NodeFeature(
                        node_id=signal.id,
                        label=signal.title,
                        node_type="signal",
                        signal_ids=[signal.id],
                        signal_uris=[signal.prov_uri],
                        text=" ".join(
                            [
                                signal.title,
                                signal.summary,
                                signal.event_type,
                                signal.mega_trend,
                                signal.macro_trend,
                                signal.micro_trend,
                                signal.local_trend,
                                *signal.organisations,
                                *signal.sectors,
                                *signal.tags,
                            ]
                        ),
                        latitude=signal.latitude if signal.latitude is not None else np.nan,
                        longitude=signal.longitude if signal.longitude is not None else np.nan,
                        time_days=dt.timestamp() / 86400.0,
                        reliability=max(0.05, signal.confidence),
                        locality=signal.locality,
                        tags=list(dict.fromkeys([signal.event_type, *signal.sectors, *signal.tags])),
                    )
                )
            return result

        grouped: dict[str, list[SignalRecord]] = {}
        for signal in signals:
            for organisation in signal.organisations:
                clean = organisation.strip()
                if clean:
                    grouped.setdefault(clean, []).append(signal)
        if len(grouped) < 2:
            return self._features(signals, "signals")
        nodes: list[NodeFeature] = []
        for organisation, members in sorted(grouped.items()):
            latitudes = [m.latitude for m in members if m.latitude is not None]
            longitudes = [m.longitude for m in members if m.longitude is not None]
            times = [(m.occurred_at or m.created_at).timestamp() / 86400.0 for m in members]
            tags = list(
                dict.fromkeys(
                    value
                    for member in members
                    for value in [member.event_type, *member.sectors, *member.tags]
                    if value
                )
            )
            text = " ".join(
                value
                for member in members
                for value in [
                    member.title,
                    member.summary,
                    member.mega_trend,
                    member.macro_trend,
                    member.micro_trend,
                    member.local_trend,
                    *member.sectors,
                    *member.tags,
                ]
                if value
            )
            nodes.append(
                NodeFeature(
                    node_id=f"org:{hashlib.sha256(organisation.casefold().encode()).hexdigest()[:20]}",
                    label=organisation,
                    node_type="organisation",
                    signal_ids=[m.id for m in members],
                    signal_uris=[m.prov_uri for m in members],
                    text=text,
                    latitude=float(np.mean(latitudes)) if latitudes else np.nan,
                    longitude=float(np.mean(longitudes)) if longitudes else np.nan,
                    time_days=float(np.mean(times)),
                    reliability=float(np.mean([m.confidence for m in members])),
                    locality=float(np.mean([m.locality for m in members])),
                    tags=tags,
                )
            )
        return nodes

    def run(
        self,
        signals: list[SignalRecord],
        k: int = 5,
        lens: str = "combined",
        mode: Literal["organisations", "signals"] = "organisations",
    ) -> ClusterResult:
        features = self._features(signals, mode)
        effective_mode: Literal["organisations", "signals"] = (
            "signals" if features and features[0].node_type == "signal" else "organisations"
        )
        if len(features) < 2:
            raise ValueError("At least two organisation or signal nodes are required")
        embeddings = self.vectorizer.transform([node.text for node in features]).toarray().astype(np.float32)
        coordinates = np.array([[node.latitude, node.longitude] for node in features], dtype=np.float32)
        times = np.array([node.time_days for node in features], dtype=np.float32)
        vocabulary = sorted({tag.casefold() for node in features for tag in node.tags if tag})
        tag_index = {tag: index for index, tag in enumerate(vocabulary)}
        ontology = np.zeros((len(features), max(len(vocabulary), 1)), dtype=np.float32)
        for row, node in enumerate(features):
            for tag in node.tags:
                index = tag_index.get(tag.casefold())
                if index is not None:
                    ontology[row, index] = 1.0
        reliability = np.array(
            [max(0.05, node.reliability * (0.5 + 0.5 * node.locality)) for node in features],
            dtype=np.float32,
        )
        output = local_spectral_clusters(
            embeddings,
            coordinates,
            times,
            ontology,
            reliability,
            k=k,
            lens=lens,
            params=ClusterParams(),
        )
        nodes: list[ClusterNode] = []
        for index, feature in enumerate(features):
            provenance_entity = self.ledger.entity(
                "GraphNode",
                {
                    "nodeId": feature.node_id,
                    "signals": feature.signal_ids,
                    "mode": effective_mode,
                },
                {
                    "nodeId": feature.node_id,
                    "label": feature.label,
                    "nodeType": feature.node_type,
                    "signalIds": feature.signal_ids,
                },
            )
            for uri in feature.signal_uris:
                if uri:
                    source = self.ledger.entity("TrendSignalReference", uri, uri=uri)
                    self.ledger.derived(provenance_entity, source)
            nodes.append(
                ClusterNode(
                    node_id=feature.node_id,
                    label=feature.label,
                    node_type=feature.node_type,
                    signal_ids=feature.signal_ids,
                    cluster=int(output["labels"][index]),
                    x=float(output["layout"][index][0]),
                    y=float(output["layout"][index][1]),
                    membership=[float(value) for value in output["membership"][index]],
                    entropy=float(output["entropy"][index]),
                    stability=float(output["stability"][index]),
                    confidence=feature.reliability,
                    locality=feature.locality,
                    tags=feature.tags,
                    prov_uri=str(provenance_entity),
                )
            )

        labels: dict[int, str] = {}
        for cluster_id in sorted(set(output["labels"])):
            counts: dict[str, int] = {}
            for index, label in enumerate(output["labels"]):
                if label != cluster_id:
                    continue
                for tag in features[index].tags:
                    counts[tag] = counts.get(tag, 0) + 1
            labels[int(cluster_id)] = max(counts, key=counts.get) if counts else f"Cluster {cluster_id + 1}"

        result = ClusterResult(
            k=max(2, min(k, len(features))),
            lens=lens,
            mode=effective_mode,
            nodes=nodes,
            cluster_labels=labels,
            diagnostics={**output["diagnostics"], "requested_mode": mode, "effective_mode": effective_mode},
        )
        activity = self.ledger.activity(
            "JaxLocalClustering",
            {
                "algorithm": "multi-layer-normalized-spectral-clustering",
                "lens": lens,
                "k": result.k,
                "mode": effective_mode,
                "jax": True,
                "diagnostics": result.diagnostics,
                "inputSetSha256": hashlib.sha256(
                    "|".join(sorted(signal.id for signal in signals)).encode()
                ).hexdigest(),
            },
        )
        for node in nodes:
            entity = self.ledger.entity("GraphNodeReference", node.prov_uri, uri=node.prov_uri)
            self.ledger.used(activity, entity)
        cluster_entity = self.ledger.entity(
            "ClusterAssignment",
            result.model_dump(mode="json"),
            {"clusterRunId": result.id, "k": result.k, "lens": lens, "mode": effective_mode},
        )
        self.ledger.generated(cluster_entity, activity)
        for node in nodes:
            self.ledger.derived(
                cluster_entity,
                self.ledger.entity("GraphNodeReference", node.prov_uri, uri=node.prov_uri),
            )
        result.prov_uri = str(cluster_entity)
        self.ledger.save()
        return result

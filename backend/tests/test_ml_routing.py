
import json

import numpy as np
import pytest

from app.services import ml_routing_service as ml


@pytest.fixture
def model_artifact(tmp_path, monkeypatch):

    artifact = {
        "version": 1,
        "embedding_model": ml.MODEL_NAME,
        "embedding_dimension": 384,
        "normalized_embeddings": True,
        "domains": ["hr", "finance", "it", "sap"],
        "threshold": 0.55,
        "max_selected_agents": 2,
        "classifiers": {
            domain: {
                "weights": [0.0] * 384,
                "bias": -2.0,
            }
            for domain in ml.EXPECTED_DOMAINS
        },
    }

    path = tmp_path / "routing_model.json"

    def save():
        path.write_text(
            json.dumps(artifact),
            encoding="utf-8",
        )
        ml.load_routing_model.cache_clear()

    monkeypatch.setattr(ml, "MODEL_PATH", path)

    monkeypatch.setattr(
        ml,
        "embed_text",
        lambda text: [0.0] * 384,
    )

    save()

    yield artifact, save

    ml.load_routing_model.cache_clear()


def test_valid_model_loading(model_artifact):

    model = ml.load_routing_model()

    assert model["weights"].shape == (4, 384)
    assert model["biases"].shape == (4,)
    assert model["threshold"] == 0.55


def test_model_cache(model_artifact):

    first = ml.load_routing_model()
    second = ml.load_routing_model()

    assert first is second


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", 99),
        ("embedding_model", "invalid-model"),
        ("embedding_dimension", 128),
        ("normalized_embeddings", False),
        ("threshold", 1.5),
        ("max_selected_agents", 4),
    ],
)
def test_invalid_model_metadata(
    model_artifact, field, value
):

    artifact, save = model_artifact

    artifact[field] = value
    save()

    with pytest.raises(ValueError):
        ml.load_routing_model()


def test_invalid_weights(model_artifact):

    artifact, save = model_artifact

    artifact["classifiers"]["hr"]["weights"] = [1.0]
    save()

    with pytest.raises(ValueError):
        ml.load_routing_model()


def test_missing_model(model_artifact, monkeypatch, tmp_path):

    monkeypatch.setattr(
        ml,
        "MODEL_PATH",
        tmp_path / "missing.json",
    )

    with pytest.raises(FileNotFoundError):
        ml.load_routing_model()


def test_single_domain_prediction(model_artifact):

    artifact, save = model_artifact

    artifact["classifiers"]["hr"]["bias"] = 2.0
    save()

    result = ml.predict_domains("Test query")

    assert result.agent_ids == ("hr",)
    assert result.probabilities["hr"] > 0.55


def test_multiple_domain_prediction(model_artifact):

    artifact, save = model_artifact

    artifact["classifiers"]["hr"]["bias"] = 2.0
    artifact["classifiers"]["finance"]["bias"] = 2.0
    save()

    result = ml.predict_domains("Test query")

    assert set(result.agent_ids) == {"hr", "finance"}


def test_general_prediction(model_artifact):

    result = ml.predict_domains("Test query")

    assert result.agent_ids == ("general",)


def test_excessive_domains(model_artifact):

    artifact, save = model_artifact

    for domain in ("hr", "finance", "it"):
        artifact["classifiers"][domain]["bias"] = 2.0

    save()

    result = ml.predict_domains("Test query")

    assert result.agent_ids == ("general",)


def test_probability_calculation(model_artifact):

    artifact, save = model_artifact

    artifact["classifiers"]["hr"]["bias"] = 0.0
    save()

    result = ml.predict_domains("Test query")

    assert result.probabilities["hr"] == pytest.approx(0.5)


def test_empty_query():

    with pytest.raises(ValueError):
        ml.predict_domains("   ")


def test_invalid_embedding(model_artifact, monkeypatch):

    monkeypatch.setattr(
        ml,
        "embed_text",
        lambda text: [0.0] * 128,
    )

    with pytest.raises(ValueError):
        ml.predict_domains("Test query")


def test_non_finite_embedding(
    model_artifact, monkeypatch
):

    monkeypatch.setattr(
        ml,
        "embed_text",
        lambda text: [np.nan] * 384,
    )

    with pytest.raises(ValueError):
        ml.predict_domains("Test query")

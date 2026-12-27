from types import SimpleNamespace
import json
from training.parking_spaces.reporting import evaluate_model


def test_classifier_report_from_predictions(tmp_path):
    data = tmp_path / "data"
    for label in ("available", "occupied"):
        folder = data / "classification" / "test" / label
        folder.mkdir(parents=True)
        (folder / "sample.jpg").write_bytes(b"mock image")
    class Model:
        def val(self, **kwargs):
            assert kwargs["split"] == "test"
            return SimpleNamespace(results_dict={"accuracy": .5})
        def predict(self, paths, **kwargs):
            return [SimpleNamespace(probs=SimpleNamespace(top1=0),
                                    names={0: "available", 1: "occupied"}) for _ in paths]
    out = tmp_path / "report"
    args = SimpleNamespace(data=data, report_dir=out, split="test", task="classify", weights="mock.pt",
                           device="cpu", examples=0)
    result = evaluate_model(Model(), args)
    assert result["classification"]["confusion_matrix_rows_true_columns_predicted"] == [[1, 0], [1, 0]]
    assert json.loads((out / "metrics.json").read_text())["classification"]["accuracy"] == .5
    assert (out / "confusion_matrix.csv").is_file()

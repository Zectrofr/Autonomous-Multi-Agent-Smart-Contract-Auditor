"""Optional CPU comparison backends. Imports occur only after the input gate.

Inputs are reviewed pre-execution numeric features and typed program slices;
neither this module nor the runner extracts labels or creates family splits.
"""
import importlib.metadata

VERSION = "comparison-models-v1"
CONFIG = {"xgboost": {"n_estimators": 100, "max_depth": 3, "learning_rate": 0.05},
          "program-slice-gnn": {"hidden": 32, "steps": 2, "epochs": 50, "learning_rate": 0.001}}


def fit_scores(rows, train_ids, predict_ids, truth, seed, output):
    """Fit fixed configurations on training labels only; persist both models."""
    import numpy as np
    import torch
    from xgboost import XGBClassifier

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(seed)
    model = XGBClassifier(**CONFIG["xgboost"], random_state=seed, n_jobs=1,
                          objective="binary:logistic", eval_metric="logloss")
    model.fit(np.array([rows[i]["features"] for i in train_ids]), [truth[i] for i in train_ids])
    xgb = dict(zip(predict_ids, map(float, model.predict_proba(
        np.array([rows[i]["features"] for i in predict_ids]))[:, 1])))
    model.save_model(str(output / "xgboost.json"))
    graphs = [i for i in train_ids if rows[i]["graph"] is not None]
    if {truth[i] for i in graphs} != {0, 1}:
        raise ValueError("GNN training requires reviewed examples of both classes with slices")
    width = len(rows[graphs[0]]["graph"]["nodes"][0])

    class SliceNet(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.encode = torch.nn.Linear(width, 32)
            self.edges = torch.nn.ModuleList(torch.nn.Linear(32, 32, bias=False) for _ in range(3))
            self.update = torch.nn.Linear(32, 32)
            self.head = torch.nn.Linear(32, 1)

        def forward(self, graph):
            h = torch.relu(self.encode(torch.tensor(graph["nodes"], dtype=torch.float32)))
            for _ in range(2):
                messages = torch.zeros_like(h)
                for source, target, kind in graph["edges"]:
                    messages[target] = messages[target] + self.edges[kind](h[source])
                h = torch.relu(self.update(h) + messages)
            return self.head(h.mean(dim=0)).squeeze()

    net = SliceNet()
    optimizer = torch.optim.Adam(net.parameters(), lr=0.001)
    for _ in range(50):
        optimizer.zero_grad()
        loss = torch.stack([torch.nn.functional.binary_cross_entropy_with_logits(
            net(rows[i]["graph"]), torch.tensor(float(truth[i]))) for i in graphs]).mean()
        loss.backward()
        optimizer.step()
    torch.save(net.state_dict(), output / "slice-gnn.pt")
    net.eval()
    with torch.no_grad():
        gnn = {i: float(torch.sigmoid(net(rows[i]["graph"]))) if rows[i]["graph"] is not None
               else xgb[i] for i in predict_ids}
    return {"xgboost": xgb, "program-slice-gnn": gnn}, {
        "versions": {p: importlib.metadata.version(p) for p in ("numpy", "torch", "xgboost")},
        "graph_training_count": len(graphs), "metadata_fallback_count": sum(rows[i]["graph"] is None for i in predict_ids)}

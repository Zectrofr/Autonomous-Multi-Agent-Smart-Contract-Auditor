"""Small typed-edge GNN over finding-centred slices (C2).

Two relational graph convolutions (one weight per edge type), mean + max pooling, then
concatenated with the graph flags and the standardised metadata features. A finding whose
slice could not be extracted gets a single empty node and extraction_failed=1, so its score
comes from the metadata branch: that is the documented metadata fallback. No pretrained
code model, no severity head. Output is an uncalibrated ranking score.
"""

from __future__ import annotations

import math
from typing import List

import torch
from torch import nn
from torch_geometric.data import Data
from torch_geometric.nn import RGCNConv, global_max_pool, global_mean_pool

from triage.gnn.slice_graph import EDGE_TYPES, GRAPH_FLAGS, NODE_FLAGS, NODE_TYPES, OPS

NODE_DIM = len(NODE_TYPES) + len(OPS) + len(NODE_FLAGS)


def node_vector(node: dict) -> List[float]:
    vec = [1.0 if node["type"] == t else 0.0 for t in NODE_TYPES]
    vec += [math.log1p(node["ops"].get(op, 0)) for op in OPS]
    vec += [1.0 if node["flags"].get(f) else 0.0 for f in NODE_FLAGS]
    return vec


def graph_to_data(graph: dict, meta: List[float], label=None) -> Data:
    nodes = graph.get("nodes") or []
    if nodes:
        x = torch.tensor([node_vector(n) for n in nodes], dtype=torch.float)
    else:
        x = torch.zeros((1, NODE_DIM), dtype=torch.float)
    edges = graph.get("edges") or []
    if edges:
        edge_index = torch.tensor([[e[0] for e in edges], [e[1] for e in edges]], dtype=torch.long)
        edge_type = torch.tensor([EDGE_TYPES.index(e[2]) for e in edges], dtype=torch.long)
    else:
        edge_index = torch.zeros((2, 0), dtype=torch.long)
        edge_type = torch.zeros((0,), dtype=torch.long)
    flags = graph.get("flags", {})
    gflags = torch.tensor([[1.0 if flags.get(f) else 0.0 for f in GRAPH_FLAGS]], dtype=torch.float)
    data = Data(x=x, edge_index=edge_index, edge_type=edge_type, gflags=gflags,
                meta=torch.tensor([meta], dtype=torch.float))
    if label is not None:
        data.y = torch.tensor([float(label)])
    return data


class SliceGNN(nn.Module):
    def __init__(self, meta_dim: int, hidden: int = 32, layers: int = 2, dropout: float = 0.1):
        super().__init__()
        dims = [NODE_DIM] + [hidden] * layers
        self.convs = nn.ModuleList(RGCNConv(dims[i], dims[i + 1], num_relations=len(EDGE_TYPES))
                                   for i in range(layers))
        self.dropout = dropout
        self.head = nn.Sequential(nn.Linear(2 * hidden + len(GRAPH_FLAGS) + meta_dim, hidden), nn.ReLU(),
                                  nn.Linear(hidden, 1))

    def forward(self, data) -> torch.Tensor:
        x = data.x
        for conv in self.convs:
            x = torch.relu(conv(x, data.edge_index, data.edge_type))
            x = nn.functional.dropout(x, self.dropout, self.training)
        pooled = torch.cat([global_mean_pool(x, data.batch), global_max_pool(x, data.batch)], dim=1)
        return self.head(torch.cat([pooled, data.gflags, data.meta], dim=1)).squeeze(-1)

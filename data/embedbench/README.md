# EmbedBench (pinned copy)

`EmbedBench.json` is the upstream dataset from
[xhwl/EmbedBench](https://huggingface.co/datasets/xhwl/EmbedBench) at revision
`05b6a6bc7b2982f9b00ec05621c5bafdfb13511b` (SHA-256
`5d49f503db84f1a42630c5ae0baa84ff1af74d35ab226ed31315b185bde60d41`),
labelled Apache-2.0 on its dataset card. It is the dataset of Xu et al.,
"EmbedAgent: Benchmarking Large Language Models in Embedded System
Development", ICSE 2026, https://doi.org/10.1145/3744916.3787788.

The fixed development/test split is in `../splits/embedbench-v1.json`.
Executable test scenarios reconstructed for this repository are in
`src/simloop/embedbench/scenarios.py`; see the README for how they were
validated against the base paper's released Wokwi verdicts.

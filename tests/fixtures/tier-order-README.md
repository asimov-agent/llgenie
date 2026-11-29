# Fixture README for tier-local ordering tests (issue #3275)

This document is deliberately stable: the weekly registry sync replaces
`data/trending-README.md` with upstream's current text, whose tier tables may be
empty. Tests that assert tier-local ordering read this file through the
`readme_text` seam instead, so their premise cannot drift with a sync.

The 16 GB tier and the global "Most loved" table order the same models
DIFFERENTLY on purpose: an oracle that cannot tell them apart is not an oracle.

## 🔥 Trending for your card

### Up to 16 GB

| Model | Evidence |
| --- | --- |
| [**Qwen3.8-27B**](https://huggingface.co/Qwen/Qwen3.8-27B-GGUF) | tier first |
| [**Bonsai 2 2B**](https://huggingface.co/) | tier second |
| [**Qwen3 8B**](https://huggingface.co/Qwen/Qwen3-8B-GGUF) | tier third |

### Up to 48 GB

| Model | Evidence |
| --- | --- |
| [**Qwen3 8B**](https://huggingface.co/Qwen/Qwen3-8B-GGUF) | big-card table |

---

## ❤️ Most loved open-weight models on X (ranked by trend: 7-day buzz + speed)

| Model | Evidence |
| --- | --- |
| [**Bonsai 2 2B**](https://huggingface.co/) | global first |
| [**Qwen3.8-27B**](https://huggingface.co/Qwen/Qwen3.8-27B-GGUF) | global second |
| [**Qwen3 8B**](https://huggingface.co/Qwen/Qwen3-8B-GGUF) | global third |

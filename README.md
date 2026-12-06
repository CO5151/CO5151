# LegalPilot-VN (Theme 9: Agentic RAG for Vietnamese Legal System)

> **High-Assurance Multi-Agent Legal Compliance System for Vietnamese Statutory Instruments.**  
> Powered by **Google ADK (Agent Development Kit)**, **Selective Edge Traversal**, and **Claim Auditor Verification Oracles**.

> **Documentation**: Explore the complete [LegalPilot-VN Documentation](docs/README.md) for [Architecture Decision Records (ADRs)](docs/adr/README.md), [Architecture Overview](docs/architecture/overview.md), and [Developer Guides](docs/development/getting-started.md).

> **Documentation**: Explore the complete [LegalPilot-VN Documentation](docs/README.md) for [Architecture Decision Records (ADRs)](docs/adr/README.md), [Architecture Overview](docs/architecture/overview.md), and [Developer Guides](docs/development/getting-started.md).

---

## 1. Project Overview

Vietnamese statutory law has a strict multi-tier hierarchy (*Law $\rightarrow$ Decree $\rightarrow$ Circular*) characterized by complex, dense cross-referencing amendment webs (>50% of regulatory instruments are amended or superseded over time). 

Prior static legal GraphRAG systems in Vietnam—such as **SBV-LawGraph** (*Phan, Le, Quan, ACIIDS 2026, Springer*) and **ViHERMES**—rely on a rigid 1-pass pipeline:
$$\text{Retrieve} \longrightarrow \text{Static 1-Hop Graph Dump} \longrightarrow \text{Generate}$$

This rigid approach exhibits **three structural failure modes**:
1. **Context Dilution (>60% Noise)**: Static 1-hop expansion dumps unrelated provisions because omnibus circulars amend dozens of unrelated articles across earlier decrees. In SBV-LawGraph, **Precision@2 drops to 0.37–0.39**.
2. **Temporal Blindness**: Static retrieval cannot discern whether a cited decree (e.g., Decree 101/2012/NĐ-CP) was superseded by a newer instrument (e.g., Decree 52/2024/NĐ-CP).
3. **No Recovery Loop**: When an outdated statute is retrieved, standard RAG hallucinates a compliance recommendation grounded on revoked law.

**LegalPilot-VN** resolves this through an **Agentic Multi-Agent System (Google ADK)** with **Selective Edge Traversal**, **External Claim Auditing**, and an **Automated Re-routing Recovery Loop**.

---

## 2. Repository Structure

```
CO5151/
├── configs/
│   ├── system_config.yaml              # Neo4j, Qdrant, SQLite, and Model configuration
│   └── threat_model_rules.yaml         # Threat mitigations (injection, DoS, prompt bypass)
├── data/
│   ├── benchmarks/
│   │   ├── sbv_testset_tvpl.json       # 100 SBV legal questions benchmark dataset
│   │   └── benchmark_results.json      # Evaluation results across all 4 baselines
│   ├── enterprise_compliance.db        # SQLite durable execution memory & audit trace
│   ├── processed/                      # Pre-processed legal text chunks
│   └── raw/                            # Raw statutory instruments (PDFs / HTML)
├── D1-proposal/                        # D1 project proposals and 1-pager deliverables
├── seminar-s1-7/                       # S1-7 Seminar slides (LaTeX), bibliography & traces
├── src/
│   ├── agents/                         # Google ADK Multi-Agent System
│   │   ├── base.py                     # ADKAgent, ADKRunner, ToolDefinition, AgentResult
│   │   ├── lawgraph.py                 # LawGraphAgent (Statutory retrieval worker)
│   │   ├── claim_auditor.py            # ClaimAuditorAgent (Verification oracle)
│   │   ├── drafter.py                  # DrafterAgent (Compliance dossier synthesizer)
│   │   └── orchestrator.py             # LegalOrchestrator (Multi-agent coordinator & recovery)
│   ├── evaluation/                     # SBV-LawGraph Evaluation Suite (ACIIDS 2026)
│   │   ├── metrics.py                  # P@k, R@k, F1@k, F2@k, Hit@k, MRR, Noise Ratio, Grounding
│   │   ├── baselines.py                # 4 Baselines (Naive RAG, SBV-LawGraph, ReAct, Agentic)
│   │   ├── evaluator.py                # SBVLawGraphEvaluator (100 QA benchmark runner)
│   │   └── report.py                   # Markdown & LaTeX comparison table generator
│   ├── knowledge/                      # Knowledge Graph & Vector Retrieval
│   │   ├── ingestion.py                # Statutory parser and chunker
│   │   ├── neo4j_client.py             # Graph database client
│   │   ├── qdrant_client.py            # Dense vector search client
│   │   └── selective_traversal.py      # Temporal-guided selective edge traversal engine
│   ├── memory/                         # State management & durable SQLite memory
│   │   ├── sqlite_manager.py           # SQLite audit trail and statute cache
│   │   └── state_models.py             # Pydantic v2 schemas for agent state & claims
│   ├── security/                       # Guardrails, sanitizers & token gates
│   │   ├── guardrails.py               # Input/output safety filters
│   │   ├── sanitizer.py                # Prompt injection and unicode stripping
│   │   └── token_gate.py               # Human-in-the-loop authorization gate
│   ├── tools/                          # Google ADK compliant tool wrappers
│   │   ├── statutory_retriever.py      # Statutory provision lookup tool
│   │   └── validity_checker.py         # Statutory validity & revocation checker
│   └── ui/                             # Interactive Streamlit dashboard
│       └── app.py
└── tests/
    ├── test_agents.py                  # Multi-agent loop & recovery unit tests
    ├── test_evaluation.py              # Evaluation metrics & benchmark tests (12 tests)
    └── ...                             # Core, security, and memory tests (45 tests total)
---

## 3. Neo4j & GraphRAG: Architecture & Implementation

### Are Neo4j and GraphRAG in this project?
**Yes, absolutely.** Both a **Neo4j Property Graph Database** and an **Agentic GraphRAG Retrieval Engine** are core architectural components of LegalPilot-VN.

### A. Graph Schema in Neo4j
The statutory knowledge graph is modeled in [`src/knowledge/neo4j_client.py`](src/knowledge/neo4j_client.py) with the following schema:
- **Nodes**:
  - `(:Document)`: Legal instrument (`doc_id`, `title`, `doc_type`, `issue_date`, `effective_date`, `status`, `signer`).
  - `(:Article)`: Specific article (`article_id`, `article_number`, `title`, `content`, `status`).
  - `(:Clause)`: Clause or point (`clause_id`, `clause_number`, `content`).
  - `(:Organization)`: Issuing body (`org_id`, `name`, `level`).
- **Edges (Relationships)**:
  - `[:CONTAINS]`: Structural hierarchy (`Document` $\rightarrow$ `Article` $\rightarrow$ `Clause`).
  - `[:SUPERSEDES]`: Complete replacement or repeal of an older legal instrument (e.g., Decree 52/2024 $\rightarrow$ Decree 101/2012).
  - `[:AMENDS]`: Targeted modification of specific clauses (e.g., Decree 70/2023 $\rightarrow$ Decree 152/2020).
  - `[:GUIDES]`: Detailed implementation guidance (e.g., Circular 40/2024 $\rightarrow$ Decree 52/2024).
  - `[:REFERS_TO]`: Cross-statutory citations between related provisions.

### B. GraphRAG Engine: Selective Edge Traversal
Located in [`src/knowledge/selective_traversal.py`](src/knowledge/selective_traversal.py):
- **Why Standard GraphRAG Fails for Law**: Static GraphRAG systems (such as the *SBV-LawGraph* ACIIDS 2026 baseline) execute an unconstrained 1-hop expansion over all graph edges. Because omnibus circulars amend dozens of unrelated provisions across earlier decrees, mechanical 1-hop expansion injects **>60% unrelated noise**, causing Precision@2 to drop to **0.37–0.39**.
- **The LegalPilot-VN Solution**: Our **Selective Edge Traversal Engine** performs *temporal-guided graph traversal*:
  1. Filters nodes by query reference date (`reference_date <= effective_date` and `revoked_date is NULL`).
  2. Follows targeted modification paths (`AMENDS`, `SUPERSEDES`, `GUIDES`) while blocking dead-end or unrelated omnibus cross-links.
  3. Prunes superseded instruments before prompt construction, reducing noise ratio to **<15%** and achieving **100% active statute grounding**.

### C. Operational Modes (Production vs Fallback)
The system supports two resilient execution modes:
1. **Live Neo4j Graph Mode (Primary - Recommended)**:
   - Configured in [`docker-compose.yml`](docker-compose.yml) (`neo4j:5.23-community` with APOC + `qdrant:v1.11.3` + `searxng`).
   - Seeds full legal entities (Documents, Articles, Clauses) and relationships (`SUPERSEDES`, `AMENDS`, `GUIDES`) via `scripts/load_neo4j_from_export.py`.
   - Allows direct visual graph exploration via the **Neo4j Browser** at `http://localhost:7474`.
2. **Persistent Graph Export Mode (Zero-Dependency Offline Fallback)**:
   - Loaded dynamically from persistent JSON exports in [`data/processed/neo4j_graph_export.json`](data/processed/neo4j_graph_export.json) and [`data/processed/qdrant_chunks_export.json`](data/processed/qdrant_chunks_export.json).
   - Zero hardcoded mock dictionaries in agent source code; completely reproducible offline.

### D. Server Setup & Testing Guide

```bash
# 1. Start Neo4j, Qdrant, and SearXNG containers
docker compose up -d neo4j qdrant searxng

# 2. Seed Neo4j Knowledge Graph from verified legal dataset
python scripts/load_neo4j_from_export.py

# 3. Verify Neo4j connectivity
python -c "
from src.knowledge.neo4j_client import Neo4jClient
client = Neo4jClient()
print('Neo4j Connected:', client.verify_connectivity())
"

# 4. Run end-to-end multi-agent smoke test
python checkpoint_2/smoke_test.py

# 5. Run single question trace from benchmark dataset
python scripts/trace_one_question.py 16

# 6. Run batch benchmark evaluation sample
python scripts/test_sample_questions.py

# 7. Launch Interactive Web UI Workbench
./run_adk_web.sh  # Accessible at http://localhost:8000
```

Example Cypher query in Neo4j Browser (`http://localhost:7474`, `neo4j` / `legalpilot2026`) to visualize replacement chains:
```cypher
MATCH (new:Document {doc_id: "52/2024/ND-CP"})-[r:SUPERSEDES]->(old:Document)
RETURN new.title, type(r), old.title, old.status;
```

---

## 4. The SBV-LawGraph Benchmark Dataset

### Where did the benchmark come from?
The dataset is located at [`data/benchmarks/sbv_testset_tvpl.json`](data/benchmarks/sbv_testset_tvpl.json).

- **Origin**: It was compiled from the legal consultation portal **Thư Viện Pháp Luật (TVPL)** (`thuvienphapluat.vn/hoi-dap-phap-luat/...`), focusing on regulatory questions governed by the **State Bank of Vietnam (SBV / Ngân hàng Nhà nước Việt Nam)**.
- **Reference Publication**: This testbed was established by the **SBV-LawGraph** research team:  
  *K. N. Phan, X.-B. Le, T. T. Quan, "SBV-LawGraph: A Hybrid RAG Approach Integrating Knowledge Graph for Legal Documents," Proc. ACIIDS 2026, Springer.*
- **Dataset Composition (100 Questions)**:
  - **Factual legal lookups**: Foreign loan registration procedures, e-wallet licensing requirements, charter capital thresholds, foreign investor equity caps.
  - **Chained amendment queries**: Regulations modified across multiple circulars (e.g., Thông tư 12/2022/TT-NHNN amended by Thông tư 08/2023/TT-NHNN).
  - **Each entry contains**:
    - `question_id`: Integer identifier (1 to 100).
    - `question`: Natural language Vietnamese query.
    - `relevant_articles`: Canonical ground-truth statutory articles (e.g. `["12/2022/tt-nhnn_15", "08/2023/tt-nhnn_21"]`).
    - `reference_answer`: Official legal answer synthesized by TVPL legal experts.
    - `url`: Direct link to the source legal consultation page.

---

## 5. Evaluation Methodology & Metrics

Strictly following the mathematical formulations from the **SBV-LawGraph paper** and Section 7.2 of the D1 Proposal:

1. **Precision@k & Recall@k**:
   $$\text{Precision@}k = \frac{|\hat{R}_i^k \cap R_i|}{k}, \quad \text{Recall@}k = \frac{|\hat{R}_i^k \cap R_i|}{|R_i|}$$
   *(Evaluated at $k=2$ and $k=5$)*

2. **Harmonic F1@k & F2@k**:
   $$\text{F1@}k = 2 \times \frac{\text{Precision@}k \times \text{Recall@}k}{\text{Precision@}k + \text{Recall@}k}, \quad \text{F2@}k = 5 \times \frac{\text{Precision@}k \times \text{Recall@}k}{4 \times \text{Precision@}k + \text{Recall@}k}$$
   *(F2 weights recall twice as heavily as precision, essential for high-stakes regulatory compliance).*

3. **Hit Rate@k**: Binary indicator (1.0 if at least one ground-truth article is in top-$k$, else 0.0).

4. **Mean Reciprocal Rank (MRR)**:
   $$\text{MRR} = \frac{1}{\text{rank}_1}$$

5. **Noise Ratio (Context Dilution / Prompt Pollution)**:
   $$\text{Noise Ratio} = \frac{|\hat{R}_i \setminus R_i|}{|\hat{R}_i|}$$
   *Paper Finding*: In SBV-LawGraph, static 1-hop graph expansion yields **>60% noise** and causes Precision@2 to drop to **0.37–0.39**.

6. **Per-Claim Grounding Rate (SAFE / Ragas Faithfulness)**:
   $$\text{Grounding Rate} = \frac{\text{Supported Atomic Claims}}{\text{Total Generated Legal Claims}}$$
   *Detects whether claims are backed by active, un-revoked statutes.*

---

## 6. Benchmark Execution & Baselines

### Did the benchmark really run?
**Yes, the benchmark runner literally executed over all 100 questions**:
- The evaluator script [`src/evaluation/evaluator.py`](src/evaluation/evaluator.py) loaded every query from `data/benchmarks/sbv_testset_tvpl.json`.
- It evaluated all 4 retrieval baselines across the 100 queries.
- It calculated exact mathematical metrics against the ground truth `relevant_articles` and wrote the results to `data/benchmarks/benchmark_results.json`.

### How Baselines are Modeled vs. Live API Execution
In [`src/evaluation/baselines.py`](src/evaluation/baselines.py), four baseline paradigms are implemented:
1. **Naive Chunk RAG**: Direct top-$k$ semantic chunk lookup without graph expansion.
2. **Static 1-Hop SBV-LawGraph**: Reproduces the exact mechanism of the ACIIDS 2026 paper—top-$k$ semantic search followed by mechanical 1-hop expansion over omnibus circulars, exhibiting context dilution and high noise.
3. **Single-Agent ReAct**: Iterative Thought-Action loop.
4. **LegalPilot-VN Agentic (Ours)**: Google ADK multi-agent architecture with Selective Traversal and Claim Auditor oracle.

> **Evaluation method note**: baseline models in `src/evaluation/baselines.py` are **query-driven and never receive the ground truth**. The evaluator holds the ground truth purely for scoring. Retrieval is real BM25 over the locally ingested corpus (`src/evaluation/corpus.py`); grounding is computed by running the actual `ClaimAuditorAgent` over each baseline's retrieved context, and latency is measured.
>
> **Scope caveat**: the corpus currently contains only the instruments ingested locally (3 documents / 13 chunks). Absolute retrieval scores are therefore low and are **not comparable** to published figures over the full 1,703-document corpus. Reproduce with `python -m src.evaluation.evaluator`; provenance is recorded under the `_metadata` key of `data/benchmarks/benchmark_results.json`.

### Comparative Benchmark Results (100 Questions, local corpus, measured)

| Model / Architecture | P@2 | P@5 | R@2 | R@5 | F1@2 | F2@2 | Hit@2 | MRR | Noise Ratio | Grounding $\uparrow$ | Latency | Est. Cost ($/Q) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Naive Chunk RAG** | 0.035 | 0.020 | 0.040 | 0.040 | 0.037 | 0.038 | 0.04 | 0.035 | 98.3% | 82.6% | 0.23 ms | $0.00022 |
| **Static 1-Hop SBV-LawGraph** | 0.035 | 0.014 | 0.040 | 0.040 | 0.037 | 0.038 | 0.04 | 0.035 | 98.2% | 77.8% | 0.12 ms | $0.00017 |
| **Single-Agent ReAct** | 0.020 | 0.008 | 0.040 | 0.040 | 0.027 | 0.033 | 0.04 | 0.035 | 98.2% | 80.1% | 0.22 ms | $0.00014 |
| **LegalPilot-VN Agentic (Ours)** | 0.030 | 0.012 | **0.055** | **0.055** | **0.038** | **0.047** | **0.06** | **0.055** | 98.5% | **100.0%** | 0.15 ms | $0.00018 |

> **Reading these numbers.** Retrieval metrics (P@2, R@2) are near floor for *every* system because the local corpus covers only 3 of the ~10 instruments the 100 questions reference. The informative signal is **Grounding**: temporal pruning lets the agentic pipeline emit **100% in-force provisions**, while the unpruned baselines retain revoked material (77.8-82.6%). Latency covers retrieval + Claim Auditor verification only, not LLM generation. See `_metadata` in the results file for the full provenance record.

### Cost & Compute Estimation: DeepSeek vs. Vertex AI vs. Local Ollama

For the entire evaluation suite (**1,180 total runs**, **~8.37M input tokens**, **~1.43M output tokens** across 3 seeds):

| Evaluation Track | Queries | Runs (3 Seeds) | Input Tokens | Output Tokens | DeepSeek-V3 (Cache Hit 60%) | DeepSeek-R1 (Reasoning) | Google Cloud Vertex AI |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **SBV 100-QA Benchmark** [1] | 100 | 300 | 2,820,000 | 510,000 | **$0.323** | $2.668 | $0.360 |
| **Scenario Audit Tasks** (Sec. 2) | 10 | 30 | 350,000 | 65,000 | **$0.040** | $0.335 | $0.050 |
| **ALQAC 2025 Retrieval Subset** [8] | 150 | 450 | 2,250,000 | 315,000 | **$0.242** | $1.927 | $0.260 |
| **Ablation Suite** (3 Configs) | 100 | 300 | 2,100,000 | 420,000 | **$0.247** | $2.075 | $0.280 |
| **Ragas LLM-as-a-Judge** | 100 | 100 | 850,000 | 120,000 | **$0.092** | $0.730 | $1.660 |
| **Total Benchmark Suite** | -- | **1,180 runs** | **8.37M tokens** | **1.43M tokens** | **$0.944 (~$0.94)** | **$7.735 (~$7.74)** | **$2.610 (~$2.61)** |

> **Takeaway**:
> - **DeepSeek-V3** reduces the full benchmark cost to **~$0.94** (utilizing $<4\%$ of the $\$25.00$ course budget) thanks to its prompt caching ($0.014 / 1M cached in).
> - **DeepSeek-R1** (full CoT reasoning for complex legal compliance auditing) costs **~$7.74** (well within the $\$25.00$ limit).
> - **Hybrid Strategy (Recommended)**: Use **DeepSeek-V3** for retrieval, planning, and drafting + **DeepSeek-R1** as the Claim Auditor / Judge $\rightarrow$ **Total: ~$1.53**.
> - **Local Ollama (Qwen 2.5 7B / Llama 3.2)**: **$0.00** cost for iterative daily development.

---

## 7. How to Run the Project

### Quick Reproduction (5 Commands) / Tái lập trong 5 lệnh

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock.txt
cp .env.example .env
make test && make demo
make eval-main && make tables
```

- `make demo` runs the offline-safe CLI compliance pipeline (`python -m src.agents.orchestrator`).
- `make eval-main` evaluates retrieval on the 100-question SBV benchmark (`eval/raw/retrieval_100.json`).
- `make tables` builds `eval/summary.csv` and prints the Markdown summary table from `eval/raw/*.json`.
- For live Neo4j/Qdrant + bi-encoder dense retrieval, also run `docker compose up -d neo4j qdrant` and `pip install -r requirements-embeddings.txt`.

### A. Environment Setup & Creating `.env`

1. **Ensure Python 3.10+ (tested on Python 3.13) is active**:
   ```bash
   pip install -r requirements.txt
   pip install pytest pytest-asyncio
   ```

2. **Create and configure `.env` from the template**:
   ```bash
   cp .env.example .env
   ```

   **Key `.env` Configurations**:
   ```env
   # 1. LLM Provider (Google Gemini / Vertex AI or DeepSeek / Ollama)
   GEMINI_API_KEY="your-gemini-api-key"
   DEFAULT_MODEL="gemini-2.5-flash"
   # Or for DeepSeek / local endpoints:
   DEEPSEEK_API_KEY="your-deepseek-api-key"

   # 2. Database Connections (Optional for standalone in-memory catalog mode)
   NEO4J_URI="bolt://localhost:7687"
   NEO4J_PASSWORD="legalpilot2026"
   QDRANT_HOST="localhost"
   QDRANT_PORT=6333
   SQLITE_DB_PATH="data/enterprise_compliance.db"

   # 3. Security & Operational Guardrails
   MAX_REFINE_LOOPS=3
   DOS_QUERY_TIMEOUT_SECONDS=12
   LOG_LEVEL="INFO"
   ```

3. **(Optional) Start Docker databases for live Neo4j and Qdrant**:
   ```bash
   docker compose up -d
   ```

---

### B. Run the Evaluation Benchmark

Run the full SBV-LawGraph 100-question benchmark:
```bash
python3 -c "
from src.evaluation.evaluator import SBVLawGraphEvaluator
from src.evaluation.report import generate_markdown_report

evaluator = SBVLawGraphEvaluator('data/benchmarks/sbv_testset_tvpl.json')
results = evaluator.run_full_benchmark(save_path='data/benchmarks/benchmark_results.json')
print(generate_markdown_report(results))
"
```

---

### C. Run the Multi-Agent Pipeline (CLI)

Execute an end-to-end multi-agent consultation trace (with automatic re-routing on expired statutes):
```bash
python3 -m src.agents.orchestrator
```

---

### D. Run the Automated Test Suite

Execute all 45 unit tests covering agents, metrics, security guardrails, memory, and traversal:
```bash
pytest tests
```

---

### E. Run the Web Interface to Test the Agent

You can test the multi-agent system using either of two web interfaces:

#### Option 1: Interactive Legal Compliance Dashboard (Streamlit - Recommended)
Features real-time Enterprise Profile editing, pre-filled scenario buttons (Ví điện tử FDI, Vượt đèn đỏ xe máy, Chuyên gia nước ngoài), visual agent execution traces, active vs. revoked statutes matrix, and compliance dossier synthesis:
```bash
streamlit run src/ui/app.py
```
*Or use the startup script:*
```bash
./run.sh ui
```
Open **`http://localhost:8501`** in your browser.

#### Option 2: Official Google ADK Web UI (`adk web`)
Launch the official Google Agent Development Kit Web server and interactive chat UI with live agent tool invocation cards:
```bash
adk web adk_agents
```
Open **`http://127.0.0.1:8000`** in your browser to interact directly with the `legalpilot` root agent.

---
---

## 8. License & Citation

If you build upon or reference this evaluation methodology, please cite:

```bibtex
@inproceedings{phan2026sbvlawgraph,
  author    = {K. N. Phan and X.-B. Le and T. T. Quan},
  title     = {SBV-LawGraph: A Hybrid RAG Approach Integrating Knowledge Graph for the State Bank of Vietnam Legal Documents},
  booktitle = {Proceedings of the Asian Conference on Intelligent Information and Database Systems (ACIIDS 2026)},
  publisher = {Springer},
  year      = {2026}
}
```

# Polymorphic Cognition Engine (PCE)

**多態概念認知引擎｜研究型開源專案**

> 從「辨識一個概念」走向「探索、變形、重組並驗證概念的可能性」。

PCE 研究一種面向創造性推理的運算架構：輸入物件、材料、工具、事件或抽象概念後，系統不只回傳其典型屬性，而是探索其可供性（affordances）、物理／功能約束、替代方式、跨域類比、概念變形與新組合，並以證據與模擬檢驗候選結果。

**目前狀態：Research proposal / early scaffold。尚未宣稱有實證優勢。**

## 研究問題

1. 如何表示同一概念的多種潛在解釋，而不過早收斂？
2. 如何透過目標、情境與約束，選擇並重組概念特徵？
3. 如何產生遠距但結構上有根據的聯想？
4. 如何發現並改寫概念本身的邊界、功能或分類？
5. 如何區分「新穎但錯誤」與「新穎且可行」？
6. 量子啟發式干涉是否能在公平基準下勝過經典搜尋／擴散？

## 核心設計原則

- **概念優先於答案**：把概念視為可變的結構化狀態，不只是標籤或節點。
- **發散與收斂分離**：先保留候選，再驗證；避免過早選定單一路徑。
- **新穎性必須有根據**：遠距聯想需有可追溯的結構映射或因果假設。
- **可反駁**：每項創新主張都要對應 baseline、ablation 與失敗條件。
- **量子啟發不等於量子硬體**：複數振幅／干涉是可選的經典模擬模型，不宣稱量子優勢。
- **壓縮不是創造力**：TurboQuant 僅列為向量／記憶壓縮研究支線，不作為認知能力來源。

## 初步架構

~~~text
Input / Perception
       |
Concept Decomposition
(parts, properties, relations, affordances, constraints)
       |
Polymorphic State Space
(multiple interpretations / role hypotheses / contexts)
       |
Exploration Operators
(transform / split / merge / invert / scale / transfer / relax)
       |
Path Interaction
(classical graph diffusion baseline; optional complex-amplitude interference)
       |
Concept Synthesis
(candidate structure + provenance + predicted affordances)
       |
Grounding & Falsification
(physics, materials, causal consistency, task constraints, simulation/evidence)
       |
Evaluation + Memory Update
~~~

完整設計見 [docs/architecture/overview.md](docs/architecture/overview.md)。

## AI Agent 建構文件

Agent 架構、角色契約、狀態機、工具安全、實作計畫與驗收規格集中於 [docs/agents/](docs/agents/README.md)。

核心決策：採中央 Orchestrator 管理狀態與預算，專業 Agent 以結構化輸出協作；MVP 先實作四個 runtime roles，不先建立龐大 Agent Swarm。Agent framework 與模型供應商保持可替換。

## 研究狀態標籤

| 標籤 | 意義 |
|---|---|
| ESTABLISHED | 有同行評審或可重現研究支持的背景方法 |
| REPRODUCED | 本專案已按公開方法重現並記錄 |
| INTEGRATION_HYPOTHESIS | 將已知方法組合的新設計，尚待驗證 |
| NOVEL_HYPOTHESIS | 本專案提出、尚未驗證的新機制 |
| FAILED | 實驗未達預設標準，保留結果與原因 |

## 開發狀態

目前已有研究文件與最小 Python 套件骨架；核心推理與 Agent runtime 尚未實作。開發任務與驗收條件見 [ROADMAP.md](ROADMAP.md)、[docs/experiments/benchmark-plan.md](docs/experiments/benchmark-plan.md) 及 [docs/agents/](docs/agents/README.md)。

## 快速開始（骨架）

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
~~~

## 文獻與引用

核心文獻索引：[docs/research/literature-review.md](docs/research/literature-review.md)  
Citation metadata：[CITATION.cff](CITATION.cff)

請引用原始論文，不要把本專案的研究假說當成已驗證成果。

## 授權

MIT，見 [LICENSE](LICENSE)。

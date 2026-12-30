# Athar (أثر): Change Request Impact Analyst
Capstone project
- Advanced Agentic AI Systems Engineering Program.
- Prepared By: Eng. Hanin Alhoti
- Dec 2026

## Project Overview
**Problem.** Tracing what a change request affects is slow when done by hand, and indirect effects are easy to miss.

**Users.** Business Analysts and Project Managers.

**Why agents.** The work splits into planning, searching, estimating and checking. A separate reviewer can challenge the first answer.

**All names, data and examples in this project are fictional and only demonstrate the idea.**

The sample project is an online store with 39 requirements in 11 modules. Athar reports which existing requirements must change or be retested because of a change request.

Every agent reasons with a language model. Code retrieves the facts and checks the replies.

## Project Structure
| File | What is inside |
|---|---|
| `workflow.py` | The LangGraph workflow: state, nodes, routers, graph. Read this first |
| `agents.py` | The four LLM agents |
| `llm.py` | Connection to the language model |
| `view.py` | Look of the interface |
| `tools.py` | RAG retrieval, module links, past changes |
| `guardrails.py` | Safety checks |
| `data.json` | Sample requirements, module links, past changes |
| `app.py` | Web page |
| `test_athar.py` | Tests |
| `evaluate.py`, `cases.json` | Evaluation |

## Architecture And Workflow Diagram
![Workflow](docs/ArchitectureAndWorkflow.png)


The workflow is a LangGraph `StateGraph` with five nodes (guardrails and the four agents). Conditional edges stop unsafe or unclear requests and send the analysis back to the Impact Analyst once if the Reviewer finds a problem. Human approval happens after the graph ends.

## Interface
Sample
![Interface](docs/ui.png)

## Agents and Their Roles
| Agent | Role | Context it receives |
|---|---|---|
| Coordinator | Understands the request, asks if unclear, plans search queries | Module names |
| Impact Analyst | RAG analysis of what is affected, with requirement IDs | Retrieved requirements and module links |
| Reviewer | Critiques the analysis and sends it back once if needed | Analysis and module links |
| Estimator | Effort and risk with reasons | Similar past changes |

**Reasoning pattern:** Reflection. **RAG:** keyword retrieval over the requirements, placed in the Impact Analyst's prompt. Replies naming unknown modules or requirement IDs are discarded.

## Guardrails
Input validation, two layers of prompt injection detection (patterns and the Coordinator), hiding personal data before any model call, checking model replies, roles, human approval.

## Monitoring
Each agent's time is shown in the trace. Runs, durations and errors are written to `logs/run_log.jsonl`.

## Technologies & AI Tools Used
Python, LangGraph (orchestration), Flask, requests, pytest, Google Gemini or OpenRouter (language model).

## Installation and Setup
Python 3.10 or newer.

    python -m venv .venv
    .venv\Scripts\Activate.ps1        # Windows PowerShell
    source .venv/bin/activate         # Mac or Linux
    pip install -r requirements.txt

Set a free key in the same terminal (never save it in the code). One is enough; with both, Gemini is used first and OpenRouter is the backup.

    $env:GEMINI_API_KEY="your-key"         # Windows PowerShell, key from aistudio.google.com
    export GEMINI_API_KEY="your-key"       # Mac or Linux

For OpenRouter use `OPENROUTER_API_KEY` in the same way. Default models: `gemini-3.5-flash-lite` (change with `GEMINI_MODEL`) and `google/gemma-4-31b-it:free` (change with `ATHAR_MODEL`).

## How to Run the Project
    python workflow.py          # demo in the terminal
    python app.py               # web page at http://127.0.0.1:5000
    python -m pytest -q         # tests
    python evaluate.py          # evaluation


## Evaluation
`python evaluate.py 5` compares the Analyst's first answer with the reviewed answer on labelled fictional requests. Results depend on the model, so run it and record them here. Automated tests use a fake model and check the workflow and safety, not model quality.

## Limitations
- Free models have daily request limits, and one analysis uses 4 or 5 requests, more if a call must be retried.
- Repeating the same request in one session reuses the saved answers and is marked "saved answer".
- The role choice demonstrates access control and is not a login.

## Future Improvements
Embedding-based retrieval, a login, and connection to Jira or Azure DevOps.

## SDAIA Academy GitHub Repository Link
https://github.com/SDAIAAcademy

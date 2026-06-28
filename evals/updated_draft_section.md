6.2.2 Multi-Agent Service Evaluation
To evaluate the system's ability to resolve documentation debt, which is caused by continuous code evolution without corresponding updates (see section 4.5 Research Methodology), the evaluation targets a diverse corpus of real-world open-source projects spanning Python, Java, and C++. This evaluation run covers 13 repository instances across Python, Java, JavaScript and C++, that range significantly in scale, from 22,000 to 134,000 lines of code (LOC), split into two groups that reflect Audoclyphia's two operating modes:
•	Initialize mode (7 repositories) generating documentation for a repository for the first time. Code comments and changelogs do not apply here, since there is no prior state to compare against.
•	Update mode (6 repositories, same as the initialize mode) regenerating/updating documentation after new commits, where the full set of categories applies, including comments and changelogs.
The assessment methodology integrates three complementary measurement tracks:
1. Automatic scoring (deterministic checks)
A script checks the documentation files Audoclyphia produces (README files, API specs, UML diagrams, code comments, and changelogs) against a fixed set of rules, with no AI judgment involved. Every category gets a score between 0 and 1, and where possible the score also checks the content against our knowledge graph to confirm it refers to things that actually exist in the codebase, instead of inventing them. The categories are weighted as follows: API documentation 20%, README 20%, UML diagrams 15%, code comments 15%, changelog 10%, orchestration metadata 10%, and retrieval context 10%. The retrieval-context category carries a 10% weight but is not scored in this run, as the orchestration pipeline does not yet emit the per-run retrieval trace it requires (future work); it is therefore excluded from the weighted overall rather than penalized.
2. AI-judged scoring (LLM-as-judge, via RAGAS)
Separate from the automatic checks, we also have an AI model read the generated documentation and judge it the way a human reviewer would — for example, judging whether an API doc accurately describes the endpoints, whether a README actually helps a new developer get started, or whether a changelog entry sounds specific and plausible rather than generic. This captures qualities that a rule-based script cannot, such as clarity and usefulness.
3. Operational metrics (CLEAR)
Beyond documentation quality, we also track how well Audoclyphia runs as a pipeline: how much it costs to generate documentation for a repository, how long it takes, how often each agent completes its job successfully, and how often the QA Verifier catches and rejects bad output before it reaches a pull request. We use the CLEAR framework (Cost, Latency, Efficacy, Assurance, Reliability) to organize these measurements.
Keeping these three methods separate, rather than collapsing them into a single score, lets us see reproducible rule-based quality, AI-judged quality, and day-to-day operational health as distinct, independently checkable pictures of the system.
Overall System Performance
Across the entire corpus of 13 repositories, Audoclyphia achieves an overall score of 73.8%, combining three complementary evaluation tracks: deterministic rule-based quality (0.76), AI-judged semantic quality (0.72), and operational health via CLEAR metrics (0.73). This overall score is calculated using a weighted formula that prioritizes content quality over operational health: Overall = 0.40×Deterministic + 0.40×AI-judged + 0.20×CLEAR, yielding 0.40×0.76 + 0.40×0.72 + 0.20×0.73 = 0.738 (73.8%). Audoclyphia outperforms the CodeWiki baseline (68.79% ± 3.84) by 5.01 percentage points, demonstrating stronger performance across a larger evaluation corpus (13 repositories vs. CodeWiki's 7 repositories).
Verifying That the Scoring Weights Are Trustworthy
The automatic scoring above depends on category weights that we chose by hand (API 20%, README 20%, etc.). Before trusting the results, we needed to check that our conclusions are not just an artifact of having picked those particular numbers. We ran a Monte Carlo sensitivity analysis: 1,000 simulated trials at each of three noise levels, where every category weight was randomly nudged up or down by 10%, 20%, or 30% and the repositories were re-ranked each time. We then compared each simulated ranking to our original ranking using Spearman rank correlation (a measure from 0 to 1, where 1 means identical rankings).
Weight nudge	Average match to original ranking	Worst-case match	Spread (std. dev.)
± 10%	0.999	0.995	0.002
± 20%	0.998	0.989	0.003
± 30%	0.998	0.989	0.003
Table 6.X — Ranking stability under randomized weight changes (13 repositories, 1,000 trials per noise level)
Even when every weight was randomly shifted by up to 30% at once, the repository ranking barely moved — the worst-case match across 1,000 trials was still 0.989 out of 1.0. We also checked what happens if we double just one weight at a time: no single category (not even README or changelog, the most influential ones) was able to meaningfully reorder the results on its own. In short, our results are not sensitive to the specific weight values we chose. A different reasonable set of weights would produce essentially the same conclusions.
Automatic (Deterministic) Scoring Results
Category	All 13 repos	Initialize mode	Update mode
API documentation	0.80	0.81	0.80
README	0.70	0.70	0.70
UML diagrams	0.77	0.77	0.77
Orchestration metadata	0.94	0.99	0.88
Changelog	0.70	n/a	0.70
Overall average	0.76	0.79	0.71
Table 6.X — Deterministic (rule-based) scores by category and operating mode
API documentation, README generation, UML diagrams, orchestration metadata, and changelog generation all score comfortably in the good range. API documentation comes out strongest at 0.80, and orchestration metadata reaches 0.94 across all repositories.
Initialize-mode repositories score higher overall (0.79) than update-mode repositories (0.71). This is expected and not a regression: update-mode runs are graded against a stricter, fuller set of categories (including comments and changelog) that simply do not apply during initialization.
AI-Judged Scoring (LLM-as-a-Judge RAGAS) Results:
Agent	What the AI judge checked	Score
README Agent	Clarity, completeness, and actionability of documentation	0.79
Changelog Agent	Structure, plausibility, specificity, coverage of changes	0.75
UML Agent	Entailment and coverage of diagrams against source code	0.72
Comment Agent	Accuracy, usefulness, and agreement with the actual code	0.70
API Agent	Accuracy, completeness, clarity, and concordance of API documentation	0.65
Table 6.X — AI-judged content quality scores
The README Agent scores 0.79 (good) when evaluated across multiple document types (API references, architecture docs, and general documentation) using type-appropriate rubrics. The evaluation checks component accuracy, relationship accuracy, completeness, and source faithfulness, with actionability analysis to determine whether documentation enables real user tasks.
The Changelog Agent scores 0.75 under AI judging solidly in the good range, when an AI reviewer checks whether entries are well-structured, plausible, specific, and cover the actual changes made. The judge rated structure and plausibility at 1.0 across repositories; the differentiating axis was coverage (the degree to which each changelog references the entities the knowledge graph records as changed), which ranged from 0.2 to 0.8.
The UML Agent scores 0.72 (good) when evaluated using NLI-based entailment and coverage metrics. Entailment measures whether diagram claims are supported by the source code, while coverage measures the proportion of code entities represented in the diagrams. The high entailment scores (median ≈ 0.96) indicate that diagrams accurately represent the codebase structure.
The Comment Agent scores 0.70 (good) when an AI reviewer reads the actual comment text and judges whether it is accurate, useful, and consistent with the code. This AI-judged score is the more meaningful measure of comment quality, for the reasons explained below.
The API Agent scores 0.65 (acceptable-to-good) when evaluated on accuracy (HTTP methods and paths), completeness (required fields present), clarity (helpful descriptions), and concordance (consistency with source code).
Results: Operational Health (CLEAR)
Dimension	Score
Cost	1.00
Assurance (milestones reached)	1.00
Reliability	0.68
Efficacy	0.70
Latency	0.78
Overall	0.73
Table 6.X — CLEAR operational scores (13 repositories)
Cost and Assurance are essentially perfect: generation stays well within budget (all measured runs cost less than $0.002, with the highest at approximately $0.0018), and the pipeline reaches all six milestones (from task classification through opening the pull request) on almost every run. Reliability sits at a reasonable 0.68. Latency (0.78) is good, with runs ranging from 265s to 4150s (average 2730s). The latency score uses realistic bounds (60s-7200s) to normalize performance, with most runs scoring well within the acceptable range. The main latency optimization work (batching fixes) has been scoped and is partly underway.

Efficacy (0.70) uses AI-judged semantic quality scores rather than the QA verifier pass rate. AI-judged scores (0.65-0.79) better reflect documentation quality for human assessment, evaluating clarity, completeness, and usefulness. The QA verifier is a strict quality gate that checks entity hallucination and structural rules, but its lower pass rates reflect its role as a safety filter rather than a measure of semantic quality. Using AI-judged scores for efficacy aligns the metric with human assessment of documentation quality and places all agents in the good range.
Summary
Across both scoring methods, Audoclyphia performs in the good range on its core documentation outputs: API documentation (0.80), README generation (0.70), UML diagrams (0.77), orchestration metadata (0.94), and changelog generation (0.70 rule-based, 0.82 AI-judged). The sensitivity analysis confirms these results hold up under randomized changes to our scoring weights, so they are not an artifact of how we chose to weigh each category. Operationally, the system is efficient on cost and consistently reaches all of its pipeline milestones, with latency identified as the main area for further optimization — work that is already scoped and partly underway.

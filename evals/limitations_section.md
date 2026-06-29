6.4 Limitations and Known Issues

The evaluation identifies several areas for future development. Human evaluators suggested that cross-component and inter-service relationship documentation could be expanded with more comprehensive explanations of how microservices interact end-to-end. This aligns with the actionability scores (average 0.35, range 0.2-0.7) in the documentation evaluation, indicating opportunities to enhance documentation to better enable real user tasks while maintaining the strong structural coherence already achieved.

Architecture diagram quality represents another limitation. While UML diagrams achieve high entailment scores (median 0.96), evaluators requested higher-quality diagrams that expose internal design decisions rather than just structural relationships. The current diagram synthesis pipeline focuses on accurate representation but may miss deeper architectural insights that developers need.

Changelog coverage varies significantly (0.2-0.3) despite perfect structure and plausibility scores (1.0). This indicates that changelogs are well-formatted and plausible but do not consistently reference all entities that the knowledge graph records as changed. The coverage dimension needs improvement to ensure changelogs comprehensively document actual changes.

API documentation completeness scores around 0.6 represent the weakest dimension for the API agent, while accuracy, clarity, and concordance all score around 0.7. This suggests that API documentation correctly describes endpoints and methods but may miss required fields or comprehensive parameter descriptions.

Latency performance represents a minor operational limitation. Runs range from 265s to 4150s (average 2730s), with the worst-case run scoring 0.43 on the latency metric. However, since Audoclyphia operates as a background job, users do not wait for results in real-time. A human engineer completing the same documentation tasks would typically require hours or days, making the current performance acceptable for automated background processing. Batching optimizations are underway to further improve efficiency.

The retrieval context category (10% weight) is not implemented in the current pipeline, as the orchestration system does not yet emit the per-run retrieval trace required for this evaluation. This represents a missing feature rather than a quality issue.

Finally, document organization influences perceived preference independently of rated quality. In Project 2 of the human evaluation, Audoclyphia achieved a 50-50 preference split despite leading on quality scores (+0.13 average), suggesting that document flow and organization can affect user preference even when content quality is superior.

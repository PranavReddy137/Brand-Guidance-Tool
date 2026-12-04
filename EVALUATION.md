# Evaluation

The frozen Cedar Tool Library benchmark used 100 pre-annotated synthetic requests: 40 expected pass, 55 expected fail and 5 ambiguous. Annotations were authored before inference by one rater; no population generalization or external fact verification is implied. Five ambiguous examples were excluded from binary scoring. Positive means noncompliant.

| Actual / predicted | Flagged | Passed |
|---|---:|---:|
| Noncompliant | 52 | 3 |
| Compliant | 16 | 24 |

Accuracy 80%; recall 94.55%; precision 76.47%; F1 84.55%; specificity 60%; false-positive rate 40%. Category-level results on 95 definitive cases:

| Check | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rule | 23 | 0 | 0 | 72 | 100% | 100% | 100% |
| Tone | 14 | 5 | 8 | 68 | 73.68% | 63.64% | 68.29% |
| Context | 20 | 39 | 1 | 35 | 33.90% | 95.24% | 50% |

The paired conditional and always-call arms used the same 102 eligible sentences and configuration, seeded order, warm models and sequential local execution. Conditional used 180 actual adapter calls versus 213, a 15.49% reduction; 28/100 requests bypassed generation. On detector-passing requests median audit wall time was 0.125 versus 1.386 seconds, approximately 91% lower. Timings include checks and generation, exclude warm-up, and are specific to this hardware and workload. Of 72 originally flagged sentences only 11 had corrections passing configured checks; 27 exhausted retries and 13 required review. Passing checks does not establish semantic or factual accuracy. C04 and C06 were context false positives and T03 and T05 were tone false negatives. One qualitatively reviewed accepted rewrite dropped urgency.

The 20 [machine-readable traces](evaluation/cedar-traces.json) are selected executions from the frozen Cedar benchmark. A later demo produced the literal string `null` during correction and returned no suggestion. Separately, the original project report records 67 correct results across 80 cases from a different dataset.

Model revisions and setup are in [deployment](DEPLOYMENT.md). New hardware, changed upstream assets and nondeterminism can change results. The selected traces support inspection of individual results. Reproducing the aggregate measurements requires the complete benchmark dataset and execution records.

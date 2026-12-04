"""Unplugged-NLP source package.

The pipeline is a cascading-filter architecture: a draft is segmented into
sentences (ingestion), each sentence is scored by independent filters, the
results are combined by the aggregation gate, and only flagged sentences are
escalated to the final LLM stage. See ``MVP/README.md`` for the full design.
"""

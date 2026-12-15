from __future__ import annotations

import json

from langchain_core.tools import tool

from app.rag.knowledge_base import POLICY_CHUNKS, get_policy_retriever


@tool
def search_store_policies(query: str, category: str = "all") -> str:
    """Search official store policies using RAG retrieval. Optional category filter: 'all', 'returns', 'shipping', 'warranty', 'loyalty', or 'operations'."""
    retriever = get_policy_retriever()
    results = retriever.search(query=query, category=category, top_k=3)
    if not results:
        return json.dumps({"matches": [], "message": "No matching policy documents found."})

    payload = [
        {
            "doc_id": chunk.doc_id,
            "title": chunk.title,
            "category": chunk.category,
            "section": chunk.section,
            "relevance_score": score,
            "content": chunk.content,
        }
        for chunk, score in results
    ]
    return json.dumps({"query": query, "category": category, "matches": payload}, indent=2)


@tool
def list_policy_topics() -> str:
    """List all indexed store policy documents and categories available in the knowledge base."""
    topics = [
        {
            "doc_id": c.doc_id,
            "title": c.title,
            "category": c.category,
            "section": c.section,
        }
        for c in POLICY_CHUNKS
    ]
    return json.dumps({"policy_documents": topics}, indent=2)

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class PolicyChunk:
    doc_id: str
    title: str
    category: str
    section: str
    content: str


POLICY_CHUNKS: List[PolicyChunk] = [
    PolicyChunk(
        doc_id="POL-RETURNS-01",
        title="Standard Return & Refund Policy",
        category="returns",
        section="30-Day Eligibility Window",
        content=(
            "Standard customers may return eligible items within 30 calendar days of the delivery date "
            "for a full refund to the original payment method. Items must be in like-new condition with "
            "original accessories. VIP tier customers receive an extended 45-day return window with free "
            "return shipping and instant refund approval upon carrier scan."
        ),
    ),
    PolicyChunk(
        doc_id="POL-RETURNS-02",
        title="Final Sale & Non-Returnable Exceptions",
        category="returns",
        section="Clearance and Final Sale Items",
        content=(
            "Items marked as Clearance or Final Sale (is_final_sale = true, such as clearance sleeves "
            "and promotional bundles) are NOT eligible for standard remorse refunds or exchanges. "
            "Exceptions are granted ONLY if the item arrived physically damaged in transit or dead-on-arrival, "
            "provided the claim is filed within 7 days of delivery with photo verification."
        ),
    ),
    PolicyChunk(
        doc_id="POL-RETURNS-03",
        title="Refund Processing Timelines",
        category="returns",
        section="Payout & Restocking Rules",
        content=(
            "Approved refunds are credited back to the original payment method within 3 to 5 business days "
            "for credit/debit cards and within 24 hours for store credit. Orders past the 30-day window "
            "(or 45-day window for VIP members) cannot be automatically refunded unless covered by an active "
            "manufacturer warranty defect claim."
        ),
    ),
    PolicyChunk(
        doc_id="POL-SHIPPING-01",
        title="Shipping SLAs & Address Modifications",
        category="shipping",
        section="Pre-Shipment Address Changes",
        content=(
            "Shipping addresses can ONLY be modified while an order is in 'processing' status before a "
            "tracking label is generated. Once an order transitions to 'shipped' or 'delivered', the "
            "shipping address is locked and cannot be changed in our system; the customer must contact the "
            "carrier directly for package intercept or delivery hold."
        ),
    ),
    PolicyChunk(
        doc_id="POL-SHIPPING-02",
        title="Delivery Tiers & Delays",
        category="shipping",
        section="Transit Windows and Compensation",
        content=(
            "Standard Ground shipping takes 3 to 5 business days. Express Two-Day shipping is complimentary "
            "for Plus and VIP tier members on orders over $100. If a shipment is delayed more than 48 hours "
            "past its guaranteed SLA, support may issue a 10% courtesy credit."
        ),
    ),
    PolicyChunk(
        doc_id="POL-WARRANTY-01",
        title="Hardware Warranty & Damaged-in-Transit Policy",
        category="warranty",
        section="Manufacturer Coverage",
        content=(
            "Audio and Peripherals include a 1-year (365-day) limited hardware warranty; Monitors and "
            "Mechanical Keyboards carry a 2-year (730-day) warranty; ErgoLift Chairs include a 3-year "
            "(1095-day) structural warranty. Warranty covers manufacturing defects and hardware failure "
            "under normal use, even after the 30-day return window expires."
        ),
    ),
    PolicyChunk(
        doc_id="POL-LOYALTY-01",
        title="Customer Tier Benefits (Standard, Plus, VIP)",
        category="loyalty",
        section="Tier Perks & Escalation Rules",
        content=(
            "Standard members receive a 30-day return window and standard support. Plus members receive "
            "free express shipping over $100 and priority queue routing. VIP members receive a 45-day "
            "return window, free return pickup, instant refund release, and dedicated human escalation for "
            "orders above $400."
        ),
    ),
    PolicyChunk(
        doc_id="POL-OPS-01",
        title="Inventory & Low-Stock Restock Guidelines",
        category="operations",
        section="Reorder Thresholds",
        content=(
            "Operations monitors SKU stock continuously. Any SKU with 5 or fewer units remaining is flagged "
            "as LOW STOCK and requires an immediate supplier purchase order. SKUs with 2 or fewer units "
            "are marked CRITICAL STOCK and must be prioritized in the daily fulfillment briefing."
        ),
    ),
]


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class PolicyRetriever:
    """Lightweight local TF-IDF retriever over store policy chunks."""

    def __init__(self, chunks: List[PolicyChunk] | None = None) -> None:
        self.chunks = chunks or POLICY_CHUNKS
        self._doc_tokens = [
            _tokenize(f"{c.title} {c.category} {c.section} {c.content}") for c in self.chunks
        ]
        self._idf = self._compute_idf()

    def _compute_idf(self) -> dict[str, float]:
        n_docs = len(self._doc_tokens)
        df: dict[str, int] = {}
        for tokens in self._doc_tokens:
            for tok in set(tokens):
                df[tok] = df.get(tok, 0) + 1
        return {
            tok: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for tok, freq in df.items()
        }

    def _tfidf_vec(self, tokens: List[str]) -> dict[str, float]:
        if not tokens:
            return {}
        tf: dict[str, int] = {}
        for tok in tokens:
            tf[tok] = tf.get(tok, 0) + 1
        length = len(tokens)
        return {tok: (count / length) * self._idf.get(tok, 1.0) for tok, count in tf.items()}

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(val * b.get(tok, 0.0) for tok, val in a.items())
        norm_a = math.sqrt(sum(v * v for v in a.values()))
        norm_b = math.sqrt(sum(v * v for v in b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def search(
        self,
        query: str,
        category: str | None = None,
        top_k: int = 3,
    ) -> List[tuple[PolicyChunk, float]]:
        q_vec = self._tfidf_vec(_tokenize(query))
        scored: List[tuple[PolicyChunk, float]] = []
        for chunk, doc_tokens in zip(self.chunks, self._doc_tokens):
            if category and category.lower() != "all" and chunk.category.lower() != category.lower():
                continue
            d_vec = self._tfidf_vec(doc_tokens)
            score = self._cosine(q_vec, d_vec)
            # Slight boost when category or title words match directly
            if category and chunk.category.lower() == category.lower():
                score += 0.05
            scored.append((chunk, round(score, 4)))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]


_retriever = PolicyRetriever()


def get_policy_retriever() -> PolicyRetriever:
    return _retriever

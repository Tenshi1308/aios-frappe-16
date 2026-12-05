"""Official ERPNext catalog lookup, deterministic product resolver, and safe catalog formatter."""

from __future__ import annotations

import re

import frappe

from aios_v1.lib.draft_manager import (
    STANDARD_SELLING_PRICE_LIST,
    _format_currency_amount,
    _site_company,
)

_NON_ALNUM_SPACE_RE = re.compile(r"[^a-z0-9\s-]+")
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


def _normalize_text(text: str) -> str:
    cleaned = _NON_ALNUM_SPACE_RE.sub(" ", str(text or "").strip().lower())
    return " ".join(cleaned.split())


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_SPLIT_RE.split(str(text or "").strip().lower()) if tok}


def list_guest_catalog_items(company: str | None = None) -> list[dict]:
    """Return active public sales items with official Standard Selling prices (> 0)."""
    eff_company = str(company or _site_company() or "").strip()
    currency = (
        str(
            (frappe.get_cached_value("Company", eff_company, "default_currency") if eff_company else "")
            or "IDR"
        ).strip()
        or "IDR"
    )

    items = frappe.get_all(
        "Item",
        filters={"disabled": 0, "is_sales_item": 1},
        fields=["item_code", "item_name", "stock_uom"],
        order_by="item_name asc",
        limit_page_length=200,
    )
    if not items:
        return []

    item_codes = [str(row.get("item_code") or "").strip() for row in items if row.get("item_code")]
    if not item_codes:
        return []

    price_rows = frappe.get_all(
        "Item Price",
        filters={
            "item_code": ["in", item_codes],
            "price_list": STANDARD_SELLING_PRICE_LIST,
            "selling": 1,
        },
        fields=["item_code", "price_list_rate", "uom", "currency"],
        order_by="modified desc",
        limit_page_length=500,
    )
    price_by_code: dict[str, dict] = {}
    for prow in price_rows or []:
        code = str(prow.get("item_code") or "").strip()
        if not code or code in price_by_code:
            continue
        rate_val = float(prow.get("price_list_rate") or 0)
        if rate_val <= 0:
            continue
        price_by_code[code] = {
            "rate": rate_val,
            "uom": str(prow.get("uom") or "").strip(),
            "currency": str(prow.get("currency") or "").strip() or currency,
        }

    catalog: list[dict] = []
    for row in items:
        code = str(row.get("item_code") or "").strip()
        price_info = price_by_code.get(code)
        if not code or not price_info:
            continue
        item_name = str(row.get("item_name") or code).strip()
        uom = price_info["uom"] or str(row.get("stock_uom") or "").strip() or "Unit"
        item_currency = price_info["currency"] or currency
        catalog.append(
            {
                "item_code": code,
                "item_name": item_name,
                "rate": float(price_info["rate"]),
                "uom": uom,
                "currency": item_currency,
            }
        )
    return catalog


def resolve_guest_product_query(query: str, catalog: list[dict] | None = None) -> dict:
    """Match a customer product query/code strictly against official catalog items without guessing."""
    raw_query = str(query or "").strip()
    if not raw_query:
        return {"status": "not_found", "item": None, "candidates": []}

    items = catalog if catalog is not None else list_guest_catalog_items()
    if not items:
        return {"status": "not_found", "item": None, "candidates": []}

    norm_query = _normalize_text(raw_query)
    if not norm_query:
        return {"status": "not_found", "item": None, "candidates": []}

    # 1. Exact item_code match (case-insensitive, supports service codes like SRV-TRN-USR).
    for entry in items:
        if str(entry.get("item_code") or "").strip().lower() == raw_query.lower():
            return {"status": "matched", "item": entry, "candidates": []}

    # 2. Exact normalized item_name match.
    exact_name_matches = [
        entry for entry in items if _normalize_text(entry.get("item_name") or "") == norm_query
    ]
    if len(exact_name_matches) == 1:
        return {"status": "matched", "item": exact_name_matches[0], "candidates": []}
    if len(exact_name_matches) > 1:
        return {"status": "ambiguous", "item": None, "candidates": exact_name_matches}

    # 3. Substring match on normalized name or code.
    substring_matches = [
        entry
        for entry in items
        if norm_query in _normalize_text(entry.get("item_name") or "")
        or norm_query in str(entry.get("item_code") or "").strip().lower()
    ]
    if len(substring_matches) == 1:
        return {"status": "matched", "item": substring_matches[0], "candidates": []}
    if len(substring_matches) > 1:
        return {"status": "ambiguous", "item": None, "candidates": substring_matches}

    # 4. Token overlap match (all query tokens contained, or highest partial token overlap).
    query_tokens = _tokenize(raw_query)
    if not query_tokens:
        return {"status": "not_found", "item": None, "candidates": []}

    all_tokens_matches = [
        entry for entry in items if query_tokens <= _tokenize(entry.get("item_name") or "")
    ]
    if len(all_tokens_matches) == 1:
        return {"status": "matched", "item": all_tokens_matches[0], "candidates": []}
    if len(all_tokens_matches) > 1:
        return {"status": "ambiguous", "item": None, "candidates": all_tokens_matches}

    scored: list[tuple[int, dict]] = []
    for entry in items:
        name_tokens = _tokenize(entry.get("item_name") or "")
        overlap = len(query_tokens & name_tokens)
        if overlap > 0:
            scored.append((overlap, entry))
    if not scored:
        return {"status": "not_found", "item": None, "candidates": []}

    best_score = max(score for score, _ in scored)
    # Require meaningful overlap for multi-word queries (>=2 or full query).
    if len(query_tokens) > 1 and best_score < 2:
        return {"status": "not_found", "item": None, "candidates": []}
    top_candidates = [entry for score, entry in scored if score == best_score]
    if len(top_candidates) == 1:
        return {"status": "matched", "item": top_candidates[0], "candidates": []}
    return {"status": "ambiguous", "item": None, "candidates": top_candidates}


def format_guest_catalog_block(catalog: list[dict]) -> str:
    """Format official catalog items for customer display without leaking internal item_code."""
    if not catalog:
        return "Saat ini belum ada produk yang tersedia di katalog publik."
    lines = ["Daftar Produk Resmi (harga sebelum PPN 11%):"]
    for entry in catalog:
        name = str(entry.get("item_name") or "").strip()
        if not name:
            continue
        currency = str(entry.get("currency") or "IDR").strip() or "IDR"
        rate_str = _format_currency_amount(float(entry.get("rate") or 0), currency)
        uom = str(entry.get("uom") or "").strip()
        suffix = f" / {uom}" if uom else ""
        lines.append(f"- {name} — {rate_str}{suffix}")
    return "\n".join(lines)

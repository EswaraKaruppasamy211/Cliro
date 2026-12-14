from __future__ import annotations

import re


_TEMPORAL_TERMS = re.compile(
    r"\b(?:current(?:ly)?|latest|newest|today|tonight|now|right now|recent(?:ly)?|this week|this month|this year|as of|up[- ]to[- ]date)\b",
    re.IGNORECASE,
)
_OFFICE_HOLDER_ROLES = re.compile(
    r"\b(?:chief minister|cm|prime minister|president|governor|mayor|minister|chancellor|head of state|ceo|chief executive officer|chairman|chairperson|leader|executive|company leadership|speaker|attorney general|secretary of state|chief justice|cabinet member|senator|representative|member of parliament|mp|mla|government official)\b",
    re.IGNORECASE,
)
_OFFICE_HOLDER_QUESTION = re.compile(r"\bwho\s+(?:is|are|'s)\b", re.IGNORECASE)
_TAMIL_NADU_CM_QUERY = re.compile(
    r"\b(?:tamil\s*nadu|tn)\b.{0,60}\b(?:chief minister|cm)\b|"
    r"\b(?:chief minister|cm)\b.{0,60}\b(?:tamil\s*nadu|tn)\b",
    re.IGNORECASE,
)
_HISTORICAL_OFFICE_QUESTION = re.compile(
    r"\b(?:who\s+was|former|first|last|previous|historical|in\s+(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_CURRENT_FACT_TOPIC = re.compile(
    r"\b(?:weather|forecast|exchange rate|currency rate|stock price|share price|market price|price|sports? score|live score|standings?|rankings?|score|news|population|law|laws|regulation|regulations|rule|rules|version|release|specifications?|product specs?|election results?|office holder|officeholders?|capital|status|event|events)\b",
    re.IGNORECASE,
)
_PROJECT_OR_ACTION = re.compile(
    r"\b(?:project|open|launch|start|close|exit|focus|switch to|"
    r"press|click|scroll|analy[sz]e\s+(?:this|my|the)?\s*(?:project|file|code)|"
    r"screenshot|vscode|visual studio code)\b|"
    r"\b(?:run|build|test|install)\s+(?:this|my|the)\s+project\b|"
    r"(?:ப்ராஜெக்ட்|உருவாக்கு|திற|சேர்|நிறுத்து)",
    re.IGNORECASE,
)
_SYSTEM_QUERY = re.compile(
    r"\b(?:system status|system information|system info)\b|"
    r"\b(?:what|show|check|give|get|display|how much)\b.{0,40}\b"
    r"(?:my\s+)?(?:cpu|processor|ram|memory|battery|storage|disk space|drive space)"
    r"(?:\s+(?:usage|status|space|level|percentage))?\b|"
    r"\b(?:cpu|processor|ram|memory|battery|storage|disk|drive)\s+"
    r"(?:usage|status|space|level|percentage)\b",
    re.IGNORECASE,
)
_FULL_SYSTEM_INFO_QUERY = re.compile(
    r"\b(?:"
    r"(?:tell|show|give|list|display|get)\s+(?:me\s+)?(?:all\s+)?(?:the\s+)?"
    r"(?:details|information|specifications|specs)\s+(?:about|of|for)\s+"
    r"(?:(?:my|our|this|the)\s+)?(?:laptop|computer|pc|device|system)|"
    r"(?:laptop|computer|pc|device|system)\s+(?:details|information|specifications|specs)|"
    r"what\s+are\s+my\s+(?:laptop|computer|pc|device|system)\s+specifications"
    r")\b",
    re.IGNORECASE,
)


def is_openai_founder_query(query: str) -> bool:
    return bool(
        re.search(r"\b(?:founder|founders|founded)\b", query, re.IGNORECASE)
        and re.search(r"\bopen\s*ai\b", query, re.IGNORECASE)
    )


def is_tamil_nadu_cm_query(query: str) -> bool:
    return bool(_TAMIL_NADU_CM_QUERY.search(query))


def is_current_fact_query(query: str) -> bool:
    normalized = query.strip()
    if not normalized or (
        _HISTORICAL_OFFICE_QUESTION.search(normalized)
        and _OFFICE_HOLDER_ROLES.search(normalized)
    ):
        return False
    if is_openai_founder_query(normalized):
        return False
    if is_tamil_nadu_cm_query(normalized):
        return True
    time_sensitive = bool(_TEMPORAL_TERMS.search(normalized))
    return (
        time_sensitive
        and bool(_OFFICE_HOLDER_ROLES.search(normalized) or _CURRENT_FACT_TOPIC.search(normalized))
    ) or bool(_OFFICE_HOLDER_QUESTION.search(normalized) and _OFFICE_HOLDER_ROLES.search(normalized))


def should_use_legacy_route(query: str) -> bool:
    return (
        is_current_fact_query(query)
        or is_openai_founder_query(query)
        or bool(_PROJECT_OR_ACTION.search(query))
        or bool(_SYSTEM_QUERY.search(query))
    )


def is_system_info_query(query: str) -> bool:
    return bool(_SYSTEM_QUERY.search(query) or _FULL_SYSTEM_INFO_QUERY.search(query))


def is_process_query(query: str) -> bool:
    return bool(re.search(
        r"\b(?:running\s+processes|top\s+processes|active\s+processes|running\s+apps|running\s+applications|system\s+uptime|pc\s+uptime)\b",
        query,
        re.IGNORECASE,
    ))


def is_network_query(query: str) -> bool:
    return bool(re.search(
        r"\b(?:network\s+(?:status|info|interfaces|details)|my\s+ip(?:\s+address)?|local\s+ip|wifi\s+status|wi-?fi\s+details)\b",
        query,
        re.IGNORECASE,
    ))

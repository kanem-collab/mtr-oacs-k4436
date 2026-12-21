"""The event list: filters, sort and pages (GET /events), as the Node server worked them out.

Query values are a string, a list of strings (a repeated parameter), or ``UNDEFINED`` (absent),
the three shapes Express's query parser gives.
"""

from collections.abc import Mapping
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import UNDEFINED, get, truthy
from oacs.services.demo.v8sort import js_sort

Query = Mapping[str, Any]


def _split_csv(value: Any) -> list[str]:
    if not isinstance(value, str) or not value:
        return []
    return [s for s in (js.trim(part) for part in value.split(",")) if s]


def _as_string(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def spark_filter_bucket(view: Mapping[str, Any]) -> Any:
    s = get(view, "spark_detection")
    status = get(s, "status")
    if status == "not_analyzed":
        return "Not analyzed"
    if status == "error":
        return "Error"
    summary = get(s, "summary")
    if not truthy(get(summary, "detected")):
        return "No spark"
    return js.coalesce(get(summary, "peak_tier"), "Spark")


def _detected(result: Any) -> bool:
    return truthy(get(get(result, "summary"), "detected"))


def _ai_filter(result: Any, wanted: str | None) -> bool:
    """The ohl= and spark= filters: not_analyzed, error, detected or none."""
    status: object = get(result, "status")
    if wanted == "not_analyzed":
        return status == "not_analyzed"
    if wanted == "error":
        return status == "error"
    if wanted == "detected":
        return status == "analyzed" and _detected(result)
    if wanted == "none":
        return status == "analyzed" and not _detected(result)
    return True


def apply_filters(views: list[dict[str, Any]], q: Query) -> list[dict[str, Any]]:
    catalog_mode = q.get("catalog", UNDEFINED)
    search_raw = q.get("search", UNDEFINED)
    search = js.trim(search_raw.lower()) if isinstance(search_raw, str) else None
    contexts = _split_csv(q.get("context"))
    status = q.get("status")
    completeness = q.get("completeness")
    ohl = _as_string(q.get("ohl"))
    spark = _as_string(q.get("spark"))
    predictions = _split_csv(q.get("prediction"))
    human_labels = _split_csv(q.get("human_label"))
    has_arc = q.get("hasArc") == "true"
    date_from = q.get("dateFrom", UNDEFINED)
    date_to = q.get("dateTo", UNDEFINED)

    def keep(v: dict[str, Any]) -> bool:
        # The alarm queue is opt-in: only rows flagged in_alarm_queue, unless catalog=all.
        if catalog_mode != "all" and get(get(v, "metadata"), "in_alarm_queue") is not True:
            return False
        if search and search not in str(get(v, "event_id")).lower():
            return False
        if contexts and get(v, "context_label") not in contexts:
            return False
        verification = get(v, "verification_status")
        if status == "verified" and verification != "verified":
            return False
        if status == "unverified" and verification != "unverified":
            return False
        complete = truthy(get(v, "media_complete"))
        if completeness == "complete" and not complete:
            return False
        if completeness == "incomplete" and complete:
            return False
        if not _ai_filter(get(v, "equipment_detection"), ohl):
            return False
        if not _ai_filter(get(v, "spark_detection"), spark):
            return False
        if predictions and spark_filter_bucket(v) not in predictions:
            return False
        human_label = get(v, "human_label")
        if human_labels and (not truthy(human_label) or human_label not in human_labels):
            return False
        segments = get(v, "arc_segments")
        if has_arc and isinstance(segments, list) and len(segments) == 0:
            return False
        event_date = get(v, "event_date")
        if truthy(date_from) and (not truthy(event_date) or js.less_than(event_date, date_from)):
            return False
        return not (
            truthy(date_to) and (not truthy(event_date) or js.less_than(date_to, event_date))
        )

    return [v for v in views if keep(v)]


def _sort_value(view: dict[str, Any], field: str) -> Any:
    if field == "spark_peak_conf":
        return get(get(get(view, "spark_detection"), "summary"), "max_spark_conf")
    if field == "spark_tier":
        return js.coalesce(get(get(get(view, "spark_detection"), "summary"), "peak_tier"), "")
    if field in ("event_date", "sort_key"):
        upload_rank = "1" if get(view, "source_group") == "demo_upload" else "0"
        return f"{upload_rank}_{js.to_string(js.coalesce(get(view, field), ''))}"
    return get(view, field)


def sort_views(views: list[dict[str, Any]], q: Query) -> list[dict[str, Any]]:
    raw_field = js.or_(q.get("sortField", UNDEFINED), "sort_key")
    field = raw_field if isinstance(raw_field, str) else js.property_key(raw_field)
    order = 1 if q.get("sortOrder") == "ascend" else -1

    def compare(a: dict[str, Any], b: dict[str, Any]) -> int:
        av, bv = _sort_value(a, field), _sort_value(b, field)
        if js.strict_equals(av, bv):
            return 0
        if js.nullish(av):
            return 1
        if js.nullish(bv):
            return -1
        return -order if js.less_than(av, bv) else order

    return js_sort(views, compare)


def page_of(views: list[dict[str, Any]], q: Query) -> dict[str, Any]:
    page = js.js_max(1, js.to_number(js.coalesce(q.get("page", UNDEFINED), "1")))
    page_size = js.js_min(
        200, js.js_max(1, js.to_number(js.coalesce(q.get("pageSize", UNDEFINED), "20")))
    )
    start = (page - 1) * page_size
    items = js.slice_list(views, start, start + page_size)
    return {"total": len(views), "page": page, "pageSize": page_size, "items": items}


def list_events(views: list[dict[str, Any]], q: Query) -> dict[str, Any]:
    return page_of(sort_views(apply_filters(views, q), q), q)

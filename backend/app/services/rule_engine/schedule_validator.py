"""Deterministic multi-station parallel cooking scheduler and conflict validator."""

from __future__ import annotations

from app.models.knowledge import Recipe

STATION_LABELS: dict[str, str] = {
    "rice_cooker": "电饭煲",
    "prep": "备菜台",
    "stove_1": "灶具1",
    "stove_2": "灶具2",
    "steamer": "蒸锅",
}

EXCLUSIVE_STATIONS = {"prep", "stove_1", "stove_2", "steamer", "rice_cooker"}


def _map_station(resource_type: str, stove_free: dict[str, int], stove_count: int) -> str:
    if resource_type == "prep":
        return "prep"
    if resource_type == "rice_cooker":
        return "rice_cooker"
    if resource_type == "steamer":
        return "steamer"
    # resource_type == "stove"
    if stove_count >= 2:
        return "stove_1" if stove_free["stove_1"] <= stove_free["stove_2"] else "stove_2"
    return "stove_1"


def build_parallel_schedule(
    recipes: list[Recipe],
    *,
    stove_count: int = 2,
    has_rice_cooker: bool = True,
    cook_rice: bool = False,
) -> dict:
    """Build a physically conflict-free parallel cooking schedule for 1-4 recipes."""
    station_free: dict[str, int] = {
        "prep": 0,
        "stove_1": 0,
        "stove_2": 0,
        "steamer": 0,
        "rice_cooker": 0,
    }
    raw_steps: list[dict] = []
    serial_total = 0

    if cook_rice and has_rice_cooker:
        raw_steps.append(
            {
                "start_min": 0,
                "end_min": 4,
                "station": "rice_cooker",
                "station_label": STATION_LABELS["rice_cooker"],
                "recipe_id": 0,
                "recipe_title": "米饭",
                "instruction": "淘米加水入电饭煲，选择标准煮饭模式（约25分钟自动焖熟）",
                "duration_sec": 0,
                "need_timer": False,
            }
        )
        station_free["rice_cooker"] = 4

    # Schedule longer recipes first so simmer/soup tasks occupy stove_1 while quick stir-fries use stove_2
    ordered_recipes = sorted(
        recipes,
        key=lambda r: int(r.total_time_min or (r.prep_time_min + r.cook_time_min)),
        reverse=True,
    )

    for recipe in ordered_recipes:
        recipe_last_end = 0
        steps = sorted(recipe.steps_json or [], key=lambda s: int(s.get("step_no", 0)))
        for st in steps:
            dur = max(1, int(st.get("duration_min", 1)))
            serial_total += dur
            res_type = str(st.get("resource_type", "stove"))

            if res_type == "stove" and stove_count == 0:
                res_type = "rice_cooker" if has_rice_cooker else "steamer"

            station = _map_station(res_type, station_free, stove_count)
            start_min = max(recipe_last_end, station_free.get(station, 0))
            end_min = start_min + dur

            station_free[station] = end_min
            recipe_last_end = end_min

            need_timer = res_type in {"steamer", "rice_cooker"} or dur >= 5
            raw_steps.append(
                {
                    "start_min": start_min,
                    "end_min": end_min,
                    "station": station,
                    "station_label": STATION_LABELS.get(station, station),
                    "recipe_id": recipe.id,
                    "recipe_title": recipe.title,
                    "instruction": str(st.get("action", "")),
                    "duration_sec": dur * 60 if need_timer else 0,
                    "need_timer": need_timer,
                }
            )

    return validate_and_repair_timeline(raw_steps, stove_count=stove_count, serial_total_override=serial_total)


def validate_and_repair_timeline(
    timeline_steps: list[dict],
    *,
    stove_count: int = 2,
    serial_total_override: int | None = None,
) -> dict:
    """Guarantee station-exclusivity, stove_count cap, and intra-recipe monotonic ordering."""
    if not timeline_steps:
        return {
            "serial_total_minutes": 0,
            "parallel_total_minutes": 0,
            "saved_minutes": 0,
            "stations_used": [],
            "timeline_steps": [],
        }

    # Normalize & enforce stove_count constraint before sorting
    normalized: list[dict] = []
    computed_serial = 0
    for idx, step in enumerate(timeline_steps, start=1):
        start_min = max(0, int(step.get("start_min", 0)))
        end_min = max(start_min + 1, int(step.get("end_min", start_min + 1)))
        dur = end_min - start_min
        computed_serial += dur

        station = str(step.get("station", "stove_1"))
        if stove_count < 2 and station == "stove_2":
            station = "stove_1"
        if stove_count == 0 and station in {"stove_1", "stove_2"}:
            station = "rice_cooker"

        normalized.append(
            {
                "orig_idx": idx,
                "start_min": start_min,
                "duration": dur,
                "station": station,
                "recipe_id": int(step.get("recipe_id", 0)),
                "recipe_title": str(step.get("recipe_title", "")),
                "instruction": str(step.get("instruction", "")),
                "duration_sec": int(step.get("duration_sec", dur * 60 if step.get("need_timer") else 0)),
                "need_timer": bool(step.get("need_timer", False)),
            }
        )

    normalized.sort(key=lambda s: (s["start_min"], s["orig_idx"]))

    station_free: dict[str, int] = {}
    recipe_last_end: dict[int, int] = {}
    repaired_steps: list[dict] = []

    for step in normalized:
        station = step["station"]
        rid = step["recipe_id"]

        earliest = step["start_min"]
        if station in EXCLUSIVE_STATIONS:
            earliest = max(earliest, station_free.get(station, 0))
        if rid > 0:
            earliest = max(earliest, recipe_last_end.get(rid, 0))

        end_min = earliest + step["duration"]
        if station in EXCLUSIVE_STATIONS:
            station_free[station] = end_min
        if rid > 0:
            recipe_last_end[rid] = end_min

        repaired_steps.append(
            {
                "step_id": len(repaired_steps) + 1,
                "start_min": earliest,
                "end_min": end_min,
                "station": station,
                "station_label": STATION_LABELS.get(station, station),
                "recipe_id": rid,
                "recipe_title": step["recipe_title"],
                "instruction": step["instruction"],
                "duration_sec": step["duration_sec"],
                "need_timer": step["need_timer"],
            }
        )

    parallel_total = max(s["end_min"] for s in repaired_steps)
    serial_total = serial_total_override if serial_total_override is not None else computed_serial
    saved_minutes = max(0, serial_total - parallel_total)

    station_order = ["rice_cooker", "prep", "stove_1", "stove_2", "steamer"]
    present_stations = {s["station"] for s in repaired_steps}
    stations_used = [st for st in station_order if st in present_stations]
    for st in sorted(present_stations):
        if st not in stations_used:
            stations_used.append(st)

    return {
        "serial_total_minutes": serial_total,
        "parallel_total_minutes": parallel_total,
        "saved_minutes": saved_minutes,
        "stations_used": stations_used,
        "timeline_steps": repaired_steps,
    }

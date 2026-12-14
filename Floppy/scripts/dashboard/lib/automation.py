"""Pure helpers for constructing safe ONECTA weekly schedules."""
from __future__ import annotations

from copy import deepcopy
from datetime import time
from typing import Any

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ALLOWED_MODES = {"auto", "heating", "cooling", "dry", "fanOnly"}


def build_actions(days: list[str], start: str, stop: str, mode: str, temperature: float) -> dict[str, dict[str, dict[str, Any]]]:
    """Build the selected days' start and off events; reject ambiguous ranges."""
    if not days or any(day not in WEEKDAYS for day in days):
        raise ValueError("Sélectionne au moins un jour valide.")
    if mode not in ALLOWED_MODES:
        raise ValueError("Mode Daikin non pris en charge.")
    start_time, stop_time = time.fromisoformat(start), time.fromisoformat(stop)
    if start_time == stop_time:
        raise ValueError("Les heures de démarrage et d'arrêt doivent être différentes.")
    if not 10 <= float(temperature) <= 32:
        raise ValueError("La température doit être comprise entre 10 et 32 °C.")
    on_key = start_time.strftime("%H:%M:%S")
    off_key = stop_time.strftime("%H:%M:%S")
    actions: dict[str, dict[str, dict[str, Any]]] = {day: {} for day in WEEKDAYS}
    day_index = {day: index for index, day in enumerate(WEEKDAYS)}
    next_day_offset = 1 if stop_time < start_time else 0
    for day in days:
        actions[day][on_key] = {"operationMode": mode, "roomTemperature": float(temperature)}
        off_day = WEEKDAYS[(day_index[day] + next_day_offset) % len(WEEKDAYS)]
        actions[off_day][off_key] = {"operationMode": "off"}
    return actions


def extract_schedule_state(device: dict[str, Any], point_id: str = "climateControl") -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the climate point and its schedule value from a gateway payload."""
    points = device.get("managementPoints", [])
    if isinstance(points, dict):
        points = list(points.values())
    point = next((p for p in points if isinstance(p, dict) and p.get("embeddedId") == point_id), None)
    if point is None:
        raise ValueError("L'appareil ne publie pas de point climateControl.")
    schedule = point.get("schedule")
    schedule_value = schedule.get("value") if isinstance(schedule, dict) else None
    if not isinstance(schedule_value, dict):
        raise ValueError("Les programmes cloud ne sont pas exposés pour cet appareil.")
    return point, schedule_value


def prepare_schedule_replacement(
    schedule_value: dict[str, Any], slot_id: str, actions: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Return the complete cloud schedule map, preserving every other slot.

    ONECTA replaces all schedules of the selected schedule mode in one request.
    Read-only or unknown slots are rejected rather than silently discarded.
    """
    modes = schedule_value.get("modes", {})
    mode_name = schedule_value.get("currentMode", {}).get("value", "any")
    mode_data = modes.get(mode_name, {})
    schedules = mode_data.get("schedules")
    if not isinstance(schedules, dict) or slot_id not in schedules:
        raise ValueError("Ce créneau n'existe pas dans le planning cloud de l'appareil.")
    chosen = schedules[slot_id]
    if chosen.get("settable") is False or chosen.get("meta", {}).get("isReadOnly") is True:
        raise ValueError("Daikin marque ce créneau comme non modifiable.")
    max_actions = mode_data.get("meta", {}).get("maxActionsPerActionPeriod")
    if max_actions is not None and any(len(day_actions) > int(max_actions) for day_actions in actions.values()):
        raise ValueError(f"Ce planning dépasse la limite Daikin de {max_actions} actions par jour.")
    action_types = mode_data.get("meta", {}).get("actionTypes", {})
    allowed_modes = action_types.get("operationMode", {}).get("values")
    room_temperature = action_types.get("roomTemperature", {})
    for day_actions in actions.values():
        for action in day_actions.values():
            operation = action.get("operationMode")
            if allowed_modes and operation not in allowed_modes:
                raise ValueError(f"Le mode {operation} n'est pas proposé par ce split pour ses programmes.")
            if "roomTemperature" in action:
                bounds = room_temperature.get(operation, {}) if isinstance(room_temperature, dict) else {}
                target = float(action["roomTemperature"])
                minimum, maximum = bounds.get("minValue"), bounds.get("maxValue")
                if minimum is not None and target < float(minimum) or maximum is not None and target > float(maximum):
                    raise ValueError(f"La consigne {target:g} °C est hors plage pour le mode {operation} ({minimum}–{maximum} °C).")
                step = bounds.get("stepValue")
                if step and minimum is not None:
                    increments = (target - float(minimum)) / float(step)
                    if abs(increments - round(increments)) > 1e-6:
                        raise ValueError(f"La consigne doit respecter le pas de {step} °C annoncé par le split.")

    # API PUT expects the full set of IDs and action maps; metadata is server-owned.
    result: dict[str, dict[str, Any]] = {}
    for existing_id, entry in schedules.items():
        if not isinstance(entry, dict):
            raise ValueError("Format de planning Daikin inattendu; aucun changement envoyé.")
        if entry.get("settable") is False or entry.get("meta", {}).get("isReadOnly") is True:
            if existing_id == slot_id:
                raise ValueError("Le créneau sélectionné est en lecture seule.")
            # Daikin requires read-only schedules to be passed through untouched.
            result[str(existing_id)] = deepcopy(entry)
            continue
        old_actions = entry.get("actions", {})
        result[str(existing_id)] = {"actions": deepcopy(old_actions) if isinstance(old_actions, dict) else {}}
    result[str(slot_id)] = {"actions": deepcopy(actions)}
    return result


def current_schedule_mode(schedule_value: dict[str, Any]) -> str:
    current = schedule_value.get("currentMode", {})
    mode = current.get("value", "any") if isinstance(current, dict) else "any"
    if mode not in schedule_value.get("modes", {}):
        raise ValueError("Mode de planning absent dans la réponse Daikin.")
    return str(mode)


def schedule_slots(schedule_value: dict[str, Any]) -> dict[str, dict[str, Any]]:
    mode_name = current_schedule_mode(schedule_value)
    slots = schedule_value["modes"][mode_name].get("schedules", {})
    return slots if isinstance(slots, dict) else {}

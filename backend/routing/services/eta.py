"""Truck ETAs along a route.

The routing API gives car-style travel times. Two adjustments make them truck
times, and both change *when* the truck reaches each checkpoint, which is what
decides which forecast hour applies there:

1. A speed factor (trucks are slower than the car profile).
2. Hours-of-service breaks for a property-carrying driver: a 30 min break
   after 8 h of driving, and a 10 h off-duty reset after 11 h of driving.
"""
from __future__ import annotations

from dataclasses import dataclass

TRUCK_TIME_FACTOR = 1.10
BREAK_AFTER_DRIVING_S = 8 * 3600
BREAK_S = 30 * 60
RESET_AFTER_DRIVING_S = 11 * 3600
RESET_S = 10 * 3600


@dataclass
class Stop:
    kind: str  # "break" or "rest"
    at_elapsed_s: float  # elapsed time since departure when the stop starts
    duration_s: float
    at_mile: float


class HosClock:
    """Turns cumulative driving seconds into elapsed seconds, inserting stops."""

    def __init__(self, hos: bool = True):
        self.hos = hos
        self.elapsed = 0.0
        self.since_break = 0.0
        self.since_reset = 0.0
        self.stops: list[Stop] = []

    def drive(self, seconds: float, mile_at_end: float, miles: float) -> None:
        """Drive for `seconds` covering `miles`, ending at `mile_at_end`."""
        remaining = seconds
        start_mile = mile_at_end - miles
        while remaining > 1e-9:
            if not self.hos:
                self.elapsed += remaining
                return
            until_break = BREAK_AFTER_DRIVING_S - self.since_break
            until_reset = RESET_AFTER_DRIVING_S - self.since_reset
            step = min(remaining, until_break, until_reset)
            self.elapsed += step
            self.since_break += step
            self.since_reset += step
            remaining -= step
            if remaining <= 1e-9:
                break
            done_frac = 1 - remaining / seconds
            here = start_mile + miles * done_frac
            if self.since_reset >= RESET_AFTER_DRIVING_S - 1e-9:
                self.stops.append(Stop("rest", self.elapsed, RESET_S, here))
                self.elapsed += RESET_S
                self.since_break = 0.0
                self.since_reset = 0.0
            elif self.since_break >= BREAK_AFTER_DRIVING_S - 1e-9:
                self.stops.append(Stop("break", self.elapsed, BREAK_S, here))
                self.elapsed += BREAK_S
                self.since_break = 0.0


def timeline(
    seg_miles: list[float], seg_seconds: list[float], hos: bool = True
) -> tuple[list[float], list[float], list[Stop]]:
    """Cumulative miles and elapsed seconds at every vertex of the route.

    seg_miles / seg_seconds describe the legs between consecutive vertices
    (len = vertices - 1). Returns (miles, elapsed, stops), each list with one
    entry per vertex.
    """
    clock = HosClock(hos)
    miles = [0.0]
    elapsed = [0.0]
    for m, s in zip(seg_miles, seg_seconds):
        mile_end = miles[-1] + m
        clock.drive(s * TRUCK_TIME_FACTOR, mile_end, m)
        miles.append(mile_end)
        elapsed.append(clock.elapsed)
    return miles, elapsed, clock.stops

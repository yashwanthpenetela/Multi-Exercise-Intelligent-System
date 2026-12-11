"""Repetition counting using exercise-specific angle thresholds (Table 4.3).

R_e(t) = R_e(t−1) + 1 when a valid movement cycle completes, else unchanged.

It also detects partial repetitions: the movement passed the "partial" threshold
but returned to the start position without reaching the full threshold.
"""
import config

REP, PARTIAL = "rep", "partial"


class RepetitionCounter:
    def __init__(self, thresholds=None):
        self.thresholds = thresholds or config.REP_THRESHOLDS
        self.counts = {name: 0 for name in self.thresholds}
        self.partials = {name: 0 for name in self.thresholds}
        self._in_phase = {name: False for name in self.thresholds}
        self._attempt = {name: False for name in self.thresholds}
        self._last_side = {}
        self._near = {}

    def update(self, exercise, features):
        """Feed one frame (features or body metrics). Returns "rep", "partial" or None."""
        rule = self.thresholds.get(exercise)
        if rule is None:
            return None
        if "alternate" in rule:
            return self._update_alternate(exercise, rule, features.get(rule["metric"]))
        if "arms" in rule:  # biceps curls: each arm has its own cycle, either one counts
            event = None
            for arm in rule["arms"]:
                if features.get(arm) is None:
                    continue
                e = self._step(f"{exercise}:{arm}", rule, features[arm])
                if e == REP:
                    self.counts[exercise] += 1
                    event = REP
                elif e == PARTIAL and event is None:
                    self.partials[exercise] += 1
                    event = PARTIAL
            arms = [f"{exercise}:{a}" for a in rule["arms"]]
            self._in_phase[exercise] = any(self._in_phase.get(k, False) for k in arms)
            self._attempt[exercise] = any(self._attempt.get(k, False) for k in arms)
            return event
        event = self._step(exercise, rule, features[rule["angle"]])
        if event == REP:
            self.counts[exercise] += 1
        elif event == PARTIAL:
            self.partials[exercise] += 1
        return event

    def _step(self, key, rule, angle):
        """One threshold state machine (key = exercise, or exercise:arm)."""
        if "start_below" in rule:  # squats / push-ups: go down, then come back up
            started = angle < rule["start_below"]
            attempting = angle < rule.get("partial_below", rule["start_below"])
            finished = angle > rule["end_above"]
        else:  # jumping jacks: arms up, then back down
            started = angle > rule["start_above"]
            attempting = angle > rule.get("partial_above", rule["start_above"])
            finished = angle < rule["end_below"]

        if started:
            self._in_phase[key] = True
            self._attempt[key] = True
        elif attempting:
            self._attempt[key] = True
        elif finished:
            if self._in_phase.get(key):
                self._in_phase[key] = self._attempt[key] = False
                return REP
            if self._attempt.get(key):
                self._attempt[key] = False
                return PARTIAL
        return None

    def _update_alternate(self, exercise, rule, value):
        """Side-to-side movement (Russian twists): every touch on a new side is one rep."""
        if value is None:
            return None
        side = 1 if value > 0 else -1
        last = self._last_side.get(exercise)
        if abs(value) >= rule["alternate"]:
            self._near[exercise] = None
            if side != last:
                self._last_side[exercise] = side
                self._attempt[exercise] = True
                self.counts[exercise] += 1
                return REP
        elif abs(value) >= rule["partial_alternate"] and last is not None:
            if side != last:
                self._near[exercise] = side            # heading to the other side…
            elif self._near.get(exercise) == -last:    # …but came back without reaching it
                self._near[exercise] = None
                self.partials[exercise] += 1
                return PARTIAL
        return None

    def in_phase(self, exercise):
        return self._in_phase.get(exercise, False)

    def attempting(self, exercise):
        return self._attempt.get(exercise, False)

    def total(self):
        return sum(self.counts.values())

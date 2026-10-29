"""Rubric tracker: remembers which slots the candidate has covered for one question.

A new tracker is created for each question. Probe answers add to what earlier
answers already covered, so a slot never gets worse within a question.
"""
RANK = {"missing": 0, "partial": 1, "present": 2}


class RubricTracker:
    def __init__(self, rubric: dict):
        self.slot_names = [s["name"] for s in rubric["slots"]]
        self.descriptions = {s["name"]: s["description"] for s in rubric["slots"]}
        self.status = {n: "missing" for n in self.slot_names}
        self.evidence = {n: "" for n in self.slot_names}

    def to_dict(self) -> dict:
        """JSON-serializable snapshot, stored inside the interview state."""
        return {"status": dict(self.status), "evidence": dict(self.evidence)}

    @classmethod
    def from_dict(cls, rubric: dict, data: dict) -> "RubricTracker":
        t = cls(rubric)
        t.status.update(data["status"])
        t.evidence.update(data["evidence"])
        return t

    def update(self, slots: dict) -> None:
        """Merge a rubric-check result ({slot: {status, evidence}}). Keeps the best status seen."""
        for name in self.slot_names:
            new = slots.get(name)
            if new and RANK[new["status"]] > RANK[self.status[name]]:
                self.status[name] = new["status"]
                self.evidence[name] = new["evidence"]

    def statuses(self) -> dict:
        return dict(self.status)

    def gaps(self) -> list:
        """Slots still not fully covered, with missing before partial, rubric order within each."""
        missing = [n for n in self.slot_names if self.status[n] == "missing"]
        partial = [n for n in self.slot_names if self.status[n] == "partial"]
        return missing + partial

    def next_probe_slot(self):
        """The slot to probe next, or None if everything is present."""
        gaps = self.gaps()
        return gaps[0] if gaps else None

    def all_present(self) -> bool:
        return all(s == "present" for s in self.status.values())
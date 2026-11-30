"""One open position. Band touches do not close it and do not add to it.

An opposite-band touch is ignored. A repeat touch of the same band is ignored.
The position ends only when a stop or profit-target exit is supplied. Those
exits are explicit events; a band touch is never rewritten into one.
"""

from __future__ import annotations

from dataclasses import dataclass

from ashtar_bot.touch import Touch


@dataclass(frozen=True)
class PolicyStep:
    index: int
    kind: str
    disposition: str
    side: str | None
    order: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "bar_index": self.index,
            "kind": self.kind,
            "disposition": self.disposition,
            "side": self.side,
            "order": self.order,
        }


def apply_position_policy(
    touches: list[Touch],
    agrees: dict[int, str],
    exits: list[tuple[int, str]] | None = None,
) -> list[PolicyStep]:
    """Walk touches in order. `agrees[index]` is `agree` or a block reason.

    `exits` are `(bar_index, "stop" | "target")`. They close the open position
    and are applied before touches on the same bar only when the exit was
    already armed. A touch on that bar still cannot be the exit.
    """

    exit_at: dict[int, str] = {}
    for index, reason in exits or []:
        if reason not in {"stop", "target"}:
            raise ValueError("exit must be stop or target")
        exit_at[index] = reason
    position: str | None = None
    steps: list[PolicyStep] = []
    indexes = sorted(set(exit_at) | {touch.index for touch in touches})
    grouped: dict[int, list[Touch]] = {}
    for touch in touches:
        grouped.setdefault(touch.index, []).append(touch)
    for index in indexes:
        if position is not None and index in exit_at:
            steps.append(PolicyStep(index, exit_at[index], "exit", position, False))
            position = None
        for touch in grouped.get(index, []):
            if touch.kind == "ambiguous":
                steps.append(PolicyStep(index, "ambiguous", "ignored_ambiguous", None, False))
                continue
            if touch.kind not in {"buy", "sell"}:
                continue
            if position is not None:
                disposition = "ignored_repeat" if touch.kind == position else "ignored_opposite"
                steps.append(PolicyStep(index, touch.kind, disposition, position, False))
                continue
            verdict = agrees.get(index, "missing_htf")
            if verdict != "agree":
                steps.append(PolicyStep(index, touch.kind, verdict, None, False))
                continue
            position = touch.kind
            steps.append(PolicyStep(index, touch.kind, "provisional_entry", position, False))
    return steps

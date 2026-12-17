#!/usr/bin/env python3
"""Bounded abstract SPSC explorer with delayed remote-index observations.

This checks the queue/index algorithm, not the C/C++ memory model or machine code.
Remote acquire loads may observe any monotone counter value from the thread's
cached observation through the currently published counter. Capacity <= half
the reduced counter range makes unsigned modular distance unambiguous.
"""

from collections import deque
import argparse


def explore(capacity, modulus, max_items):
    # State: producer sequence, consumer sequence, cached tail, cached head, slots.
    initial = (0, 0, 0, 0, (None,) * capacity)
    work = deque([initial])
    seen = {initial}
    transitions = 0
    while work:
        p, c, cached_tail, cached_head, slots = work.popleft()
        if p - c > capacity or p < c:
            raise AssertionError(("occupancy", capacity, p, c))
        # Producer may refresh only when its cached view says full. Each
        # candidate is a legal stale-or-current monotone acquired observation.
        available = capacity - ((p % modulus - cached_tail % modulus) % modulus)
        tail_observations = range(cached_tail, c + 1)
        tail_options = [cached_tail]
        if available == 0:
            tail_options = list(tail_observations)
        for observed_tail in set(tail_options):
            avail = capacity - ((p % modulus - observed_tail % modulus) % modulus)
            for requested in (1, 2, 4):
                n = min(requested, max(0, avail), max_items - p)
                if n <= 0:
                    continue
                next_slots = list(slots)
                ok = True
                for i in range(n):
                    position = (p + i) % capacity
                    if next_slots[position] is not None:
                        ok = False
                        break
                    next_slots[position] = p + i
                if not ok:
                    raise AssertionError(("overwrite unread", capacity, p, c, slots))
                state = (p + n, c, observed_tail, cached_head, tuple(next_slots))
                transitions += 1
                if state not in seen:
                    seen.add(state)
                    work.append(state)

        # Consumer may refresh only when its cached view says empty.
        available = (cached_head % modulus - c % modulus) % modulus
        head_options = [cached_head]
        if available == 0:
            head_options = list(range(cached_head, p + 1))
        for observed_head in set(head_options):
            avail = (observed_head % modulus - c % modulus) % modulus
            for requested in (1, 2, 4):
                n = min(requested, max(0, avail), p - c)
                if n <= 0:
                    continue
                next_slots = list(slots)
                for i in range(n):
                    position = (c + i) % capacity
                    if next_slots[position] != c + i:
                        raise AssertionError(("consume unpublished or reordered", capacity,
                                              p, c, observed_head, slots, i))
                    next_slots[position] = None
                state = (p, c + n, cached_tail, observed_head, tuple(next_slots))
                transitions += 1
                if state not in seen:
                    seen.add(state)
                    work.append(state)
    return len(seen), transitions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-items", type=int, default=12)
    args = parser.parse_args()
    modulus = 8
    for capacity in (1, 2, 4):
        states, transitions = explore(capacity, modulus, args.max_items)
        print(f"capacity={capacity} modulus={modulus} max_items={args.max_items} "
              f"states={states} transitions={transitions} result=PASS")


if __name__ == "__main__":
    main()

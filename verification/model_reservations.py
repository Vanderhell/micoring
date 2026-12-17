#!/usr/bin/env python3
"""Bounded reservation ownership model; not a model of production C or weak memory."""

from collections import deque
import argparse


def explore(capacity, modulus, max_items, negative_control=None):
    # State: absolute head/tail, storage, next producer/consumer sequence,
    # next unique lease generation, write lease (token,start,span,filled), read lease.
    initial = (0, 0, (-1,) * capacity, 0, 0, 0, None, None)
    queue = deque([initial])
    seen = {initial}
    edges = 0
    stale_checks = 0
    max_generations = max_items + 2

    def checked(s):
        nonlocal stale_checks
        h, t, slots, produced, consumed, generation, wlease, rlease = s
        occupancy = h - t
        assert 0 <= occupancy <= capacity
        assert produced == h and consumed == t
        assert ((h % modulus) - (t % modulus)) % modulus == occupancy
        if wlease is not None:
            token, start, span, filled = wlease
            assert start == h and 0 < span <= capacity - occupancy and 0 <= filled <= span
            assert 0 < token <= generation
        if rlease is not None:
            token, start, span = rlease
            assert start == t and 0 < span <= occupancy and 0 < token <= generation
        # A stale or duplicate handle is rejected with a state-preserving result.
        stale = generation if generation else 1
        if wlease is not None and stale == wlease[0]:
            stale = max(0, stale - 1)
        assert invalid_write_completion(s, stale) == s
        stale_read = generation if generation else 1
        if rlease is not None and stale_read == rlease[0]:
            stale_read = max(0, stale_read - 1)
        assert invalid_read_completion(s, stale_read) == s
        stale_checks += 1
        return s

    while queue:
        state = checked(queue.popleft())
        h, t, slots, produced, consumed, generation, wlease, rlease = state
        occupancy = h - t
        nxt = []

        # Begin a maximum currently available reservation. The consumer may
        # advance tail while this lease is outstanding; that only adds free space.
        if (wlease is None and occupancy < capacity and produced < max_items
                and generation < max_generations):
            token = generation + 1
            nxt.append((h, t, slots, produced, consumed, token,
                        (token, h, capacity - occupancy, 0), rlease))

        # Write bytes directly into reserved physical storage before publication.
        if wlease is not None:
            token, start, span, filled = wlease
            for new_filled in range(filled + 1, span + 1):
                if produced + new_filled > max_items:
                    continue
                new_slots = list(slots)
                for i in range(filled, new_filled):
                    new_slots[(start + i) % capacity] = produced + i
                nxt.append((h, t, tuple(new_slots), produced, consumed, generation,
                            (token, start, span, new_filled), rlease))

            # Commit any nonempty prefix; the suffix remains unpublished/free.
            for count in range(1, filled + 1):
                committed_head = filled if negative_control == "partial-overpublish" else count
                assert committed_head == count, "commit published beyond completed prefix"
                nxt.append((h + committed_head, t, slots, produced + count, consumed, generation,
                            None, rlease))
            # Cancel leaves head and next producer sequence unchanged. Dirty
            # reserved slots are still outside the logical published interval.
            cancel_head = 1 if negative_control == "cancel-publishes" else 0
            assert cancel_head == 0, "cancellation published reserved storage"
            nxt.append((h + cancel_head, t, slots, produced, consumed, generation, None, rlease))

        if rlease is None and occupancy > 0 and generation < max_generations:
            token = generation + 1
            nxt.append((h, t, slots, produced, consumed, token, wlease,
                        (token, t, occupancy)))
        if rlease is not None:
            token, start, span = rlease
            for count in range(1, span + 1):
                values = [slots[(start + i) % capacity] for i in range(count)]
                assert values == list(range(consumed, consumed + count)), (
                    "unpublished/corrupt/out-of-order read", capacity, state, values)
                nxt.append((h, t + count, slots, produced, consumed + count, generation,
                            wlease, None))
            # Cancel does not advance tail; producer cannot reuse this range.
            nxt.append((h, t, slots, produced, consumed, generation, wlease, None))

        for successor in nxt:
            checked(successor)
            edges += 1
            if successor not in seen:
                seen.add(successor)
                queue.append(successor)

    return len(seen), edges, stale_checks


def invalid_write_completion(state, token):
    active = state[6]
    return state if active is None or token != active[0] else None


def invalid_read_completion(state, token):
    active = state[7]
    return state if active is None or token != active[0] else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-items", type=int, default=8)
    parser.add_argument("--negative-control", choices=("cancel-publishes", "partial-overpublish"))
    args = parser.parse_args()
    capacities = (2, 4) if args.negative_control == "partial-overpublish" else (1, 2, 4)
    for capacity in capacities:
        try:
            states, transitions, stale = explore(capacity, 8, args.max_items, args.negative_control)
        except AssertionError as error:
            if args.negative_control:
                print(f"capacity={capacity} negative_control={args.negative_control} "
                      f"counterexample_detected={error or 'ownership invariant'} result=EXPECTED_FAIL")
                return 0
            raise
        if args.negative_control:
            raise SystemExit(f"negative control was not detected: {args.negative_control}")
        print(f"capacity={capacity} modulus=8 max_items={args.max_items} "
              f"states={states} transitions={transitions} stale_checks={stale} result=PASS")


if __name__ == "__main__":
    main()

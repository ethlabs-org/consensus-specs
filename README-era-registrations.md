# Era registrations, full, with #6025

Branch `pq-orbit-era-registrations-full-6025`: `pq-orbit-era-registrations-full` (`f9bc9b6d2`)
plus exactly #6025 at `b7b46c28b` (spec and tests; not merged), for consumers whose baseline is
upstream `pq-orbit` plus #6025. Built on `pq-orbit-era-registrations-minimal`,
on upstream `pq-orbit` `9954c20cef5b2e7978788f819f6b6e1db1d53a33`.

**Depends on #6037.** The base applies ethereum/consensus-specs#6037 at its head
`b3ba0609ed19a99915c25940f875a3a4fc98396e` (not merged): registrations are kept through exits
and consolidation requests in Heze, and a consolidation into an exiting target is refused.
The last commit adds #6025; the earlier ones show only registration consistency.

## Commits

1. **#6037** (`d5b891144`).
2. **Era store and cutoff** (minimal branch): Heze keeps up to two registrations per validator,
   one per `PQ_REGISTRATION_ERA_EPOCHS` era (256 on mainnet, 4 on minimal); Izar reads each
   validator's latest record before the start of the era containing the last Heze epoch,
   counted only if finalized. No `BeaconState` field or container changes.
3. **Keys regardless of exit** (this branch), which completes the pubkey/index invariant:
   - #6037's `remove_exited_pq_registrations` keeps only its builder half; validator
     registrations survive exits, slashings and consolidation requests.
   - A validator with a counted self-registration gets its key and keeps its exit and
     withdrawable epochs, so one exiting after the fork keeps its duties until then. An
     exiting target receives no consolidation at the upgrade, and a slashed source moves no
     balance.
   - A BLS-named deposit pending at the upgrade is handled as Heze handles it: its key is
     derived from the BLS key alone and it creates a validator only with a valid proof of
     possession (checked with Heze's signing root). Otherwise later indices can shift between
     branches.
   - Izar's derived-key filter is dropped: it reads the validators of the upgrade state, so it
     differs between branches. Unique keys rest on the registration contract's proof of
     possession.

**Same-slot rule:** not needed with eras. Two writes in one slot are in one era, so the second
replaces the first; a validator's two records are always from different eras, so "latest by
slot" is unambiguous. (The append-only variant needed a last-appended rule; with eras, list
order is not write order, since a third era replaces the older record in place.)

**What this gives:** on two branches that both finalized the start of the fork's era, every
shared index has the same key, whatever was written, exited or slashed after it.

**Tests:** upstream's Heze and PQ suites pass on minimal (381 passed, 40 skipped, with #6025). On top of the
minimal branch's tests: the BLS-named pending-deposit tests now expect the key derived from the
BLS key alone and a valid proof of possession; the two derived-key tests state the assumption
that the contract's proof of possession keeps derived keys out and build a state that violates
it; the fork-test oracle models the era cutoff, no derived-key filter, and an initial core of
validators with no exit scheduled; and a new fork test checks that a registered validator
exiting after the fork keeps its key, duties and withdrawable epoch.

**Open, not in this branch:** the orbit feature's initial core still excludes validators with an
exit scheduled; #6039; a contract-side test that derived keys can't be registered.

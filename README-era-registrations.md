# Era registrations, minimal

Branch `pq-orbit-era-registrations-minimal` on upstream `pq-orbit` `9954c20cef5b2e7978788f819f6b6e1db1d53a33`.

**Depends on #6037.** The first commit applies ethereum/consensus-specs#6037 at its head
`b3ba0609ed19a99915c25940f875a3a4fc98396e` (not merged; registrations kept through exits in
Heze). The second commit is the era design alone, so its diff shows only eras.

- **Heze:** each validator keeps up to two registrations, one per era of
  `PQ_REGISTRATION_ERA_EPOCHS` (256 on mainnet, 4 on minimal). A request replaces the
  validator's record of the current era, else is appended, else replaces the older of two.
  New helper `compute_pq_registration_era`. No `BeaconState` field or container changes:
  the era comes from each record's existing `slot`.
- **Izar:** `compute_pq_registration_cutoff_slot` (start of the era containing the last Heze
  epoch) and `select_pq_registrations` (each validator's latest record before the cutoff,
  counted only if finalized, no fallback) replace `remove_unfinalized_pq_registrations`.

**What this preserves:** a write after the cutoff on one branch no longer changes the key
Izar reads, so the pubkey/index invariant holds on branches that both finalized the cutoff,
**except for exits**: #6037's `remove_exited_pq_registrations` still drops an exiting
validator's registration at Izar by each branch's own exit status, so a late exit, slashing
or consolidation request on one branch still gives that validator its key on the other
branch only. The full branch, `pq-orbit-era-registrations-full`, removes that.

The era values are config entries here so tests can vary them; they can be presets.

**Tests:** upstream's Heze and PQ suites pass on minimal (377 passed, 40 skipped). New Heze tests cover the era store (new era adds a record, same era replaces, third era replaces the oldest and frees its key, a key in an older record stays reserved, a target whose latest record is a consolidation is refused, an exit keeps both records). A real-chain test checks that a correction and a threshold change after the cutoff on one branch leave both branches with the pre-cutoff key and threshold. Four finality-filter tests that register inside the fork's era run with one-epoch eras, as tests of the degraded case.

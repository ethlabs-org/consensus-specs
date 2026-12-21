# Era registrations on Izar with EIP-8558 (#6044)

Branch `pq-orbit-izar-era-registrations` on ethlabs-org/consensus-specs.

**Base:** ethereum/consensus-specs#6044 ("Add EIP-8558 to Izar", not merged) at its head
`448a5e305fd8b8df956d26bdd0bb91effc1536ea`, which is `master` at `113f295a1` plus the
pq-orbit core and orbit moved into Izar. There is no separate PQ fork here.

**Depends on #6037** (not merged), applied at its head `b3ba0609ed19a99915c25940f875a3a4fc98396e`.

## Commits

1. **#6037**: registrations kept through exits and consolidation requests in Heze; a
   consolidation into an exiting target is refused. Test conflicts with tests that `master`
   gained after #6037's base were resolved function by function.
2. **Adapt master's newer Heze tests to #6037**: five tests from #6032 to #6035 assert that exits,
   slashings, ejections and builder exits remove registrations.
3. **Era store and cutoff**: Heze keeps up to two registrations per validator, one per
   `PQ_REGISTRATION_ERA_EPOCHS` era (256 on mainnet, 4 on minimal). Izar reads each validator's
   latest record before the start of the era containing the last Heze epoch, if finalized.
   No `BeaconState` field or container change. Alone, this preserves the pubkey/index
   invariant except for exits.
4. **Keys regardless of exit**: validator registrations are kept at Izar whatever the exit
   status, and registered validators keep their exit and withdrawable epochs. A BLS-named
   deposit pending at the upgrade is handled as Heze handles it. Izar's derived-key filter is
   dropped. This completes the invariant.

Not included: #6025, and builder registrations by era.

## Tests

Izar has no test runner on `master` or #6044, so the pq-orbit fork and chain tests have no
place here. `heze/unittests/test_izar_registration_eras.py` builds Heze states with the
minimal Heze spec and upgrades them with the minimal Izar spec. It covers: a write after
the cutoff on one branch, a correction in an earlier era, an unfinalized record before the
cutoff, a late exit on one branch, an unfiltered derived key (stating the assumption it
relies on), and a pending BLS-named deposit with and without a proof of possession. These
tests generate no reference vectors. Heze, EIP-7805 and EIP-8205 suites pass on minimal.

> Phase 0 archive. See the Phase 1 [verification report](../docs/COMPATIBILITY.md) for updated findings.

# ADR 001 · Choose an external launcher

**Decision for Phase 1** — A. Own the user interface, validation, profiles, test records and startup. Invoke the user's installed emulator as a separate process. Keep a versioned backend adapter between the interface and DuckStation's CLI/INI. Never package emulator internals, game data or firmware. Revisit when a specific approved feature cannot be achieved through documented settings.

| Criterion | A · External launcher | B · Extended runtime | C · Static recompilation |
|---|---|---|---|
| Complexity and effort | Low for one revision. Weeks for a tested interface and release process. | High. Months to integrate, trace and maintain a fork. | Very high. Open-ended per-title research and runtime engineering. |
| Rendering | Existing scale, filtering and PGXP. Limited camera and UI control. | Can instrument GPU commands, timing and overlays. Game intent still ambiguous. | Potential custom renderer after recovering semantics. CPU translation alone leaves PS1 graphics. |
| Compatibility | Local intro and demo verified. Inherits upstream regressions. | Must establish new parity baseline including movies, cards and sound. | No local parity evidence. Dynamic code, interrupts and disc timing are gates. |
| Maintenance | Small adapter, pin tested versions and fail closed on unknown behavior. | Track upstream core, graphics and platform changes. | Maintain compiler, runtime, title-specific maps and regression suite. |
| Windows | Working Python prototype. | Candidate PCSX-Redux requires independent tests. | Host tooling exists. Game execution unknown. |
| Linux | DuckStation available. Replace Windows discovery and lock, test AppImage paths. | Validate build, drivers and debugger. | Validate compiler, audio and graphics backends. |
| Steam Deck | Linux candidate. Test Gaming Mode, sandbox paths, Steam Input and suspend. | Additional packaging and controller work. | Unproven runtime and power budget. |
| Future work | Presets, remapping, diagnostics, opt-in revision-specific changes after review. | Deeper instrumentation and rendering changes where justified. | Broadest potential for game logic and interface changes, highest uncertainty. |
| Licensing | Independent source, external dependency. Select project license before publication. | DuckStation distribution restrictions rule out a bundled fork under current terms. Evaluate GPL-covered Redux separately. | GPL, noncommercial and MIT options differ. Generated game code remains a separate rights question. |

Effort ranges are planning estimates for one developer. [Research and license evidence](TECHNICAL_RESEARCH.md) and [local tests](COMPATIBILITY.md) support this choice. Dusklight informs the first-run experience only. A packaged launcher can hide setup complexity while still requiring separate user-supplied prerequisites.

**Escalation criteria** — Consider B after demonstrating a reproducible limitation in A, confirming comparable compatibility and documenting redistribution rights. Advance C only after repeatable control-flow traces, a bounded comparison with an emulator and a distribution design excluding game-derived material. Neither gate is met.

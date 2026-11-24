# Read-only pre-V3 reproduction

scoped_targets_v3_snapshot.zip is git archive of 1fd811ea45d765c01c616f6deef71fc7e54031ec. It preserves old source, prompts, registries, configuration templates and all original tests. Private config.json, runtime cache and runs were never tracked and are not in this archive.

V3 does not load legacy Schema in-process. Extract the archive into a separate temporary directory and run its original entry points, or checkout that commit in an isolated worktree. Do not pass old manifests/caches to the V3 postprocessor. The current test suite runs just the original seed-42 golden action test there, not the full historical 97-test suite, to respect the requested offline-test limit.

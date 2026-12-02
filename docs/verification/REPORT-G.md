# Lane G | Adversarial review

Reviewed `3fe183d6` against `2780baef` on the disposable x86_64 VM. The diff touches 132 files (+42,586 / -143). The 17 findings comprise 4 high, 9 medium and 4 low. The only tracked change is `docs/verification/REPORT-G.md` on local branch `review/lane-g`. Line numbers below refer to the reviewed commit. The Rust diff introduces no `unsafe` blocks.

**39 of 41 Bazel test targets passed.** Both Zephyr firmware builds succeeded. The two failed targets and complete command output are recorded below.

## High severity

1. **Firmware can publish a repeat past the physical 10,000 µs limit.** `firmware/zephyr/controller.c:295`, `firmware/zephyr/controller.c:300`, `firmware/zephyr/main.c:119`, `firmware/zephyr/main.c:294`. The board timestamps GPIO callback entry and the D8 cut using floored 32,768 Hz uptime ticks. In a C harness linked to the production cache, an INT1 edge at 1,000,000 µs and D8 at 1,010,001 µs gave a measured age of 9,979 µs and `fresh=1 repeated=1`. The harness uses the built board's clock configuration and assumes zero interrupt latency. The native test at `firmware/zephyr/native-conformance.c:1395` injects an exact microsecond clock. Capture the edges with a hardware timer or account conservatively for tick and interrupt error. Test at multiple tick phases on both sides of the limit.

2. **Gate 0 passes aggregate timestamp continuity when the device clock freezes for a frame.** `src/gate0.rs:419`, `src/gate0.rs:657`, `src/session.rs:376`. Two distinct D8 cuts carried consecutive sequence numbers, identical device time and six correctly marked repeated conversions on the second frame. The production scorer returned `timestamp_continuity=Pass`, three valid frames and zero timestamp regressions on a three-frame waveform. The short fixture still fails duration. The production decoder rejects the same equality at `src/decoder.rs:77`. Require strictly advancing aggregate time in the scorer and session audit. Add the all-six-repeat case to the end-to-end gate test.

3. **A scored press label can change the threshold fitted to earlier data.** `training/session-data.py:84`, `training/session-data.py:137`, `training/session-data.py:141`, `training/session-data.py:154`. The quiet-row filter looks 250 ms in both directions across a 200 ms separation between threshold and scored blocks. Moving only a scored press from 5.200 s to 5.110 s in a 10 s fixture changed the fitted threshold from 5,050 to 50.5. Six of eight frozen validation recordings had a scored contact in reach, including three with an active threshold. None of the twelve test recordings did. The NPZs do not establish whether the published validation selection changed. Partition annotations before fitting, require the full exclusion window to be inside the allowed data, and test that changing held-out labels leaves the fit identical.

4. **Training admits corrupt records and windows the production fitter rejects.** `training/session-data.py:33`, `training/session-data.py:125`, `training/session-data.py:131`. Changing a record receipt from 1,000,000,000 to 1,000,000,064 ns without updating its record CRC passed extraction. Separately, swapping interior sequences 398 and 399 while preserving both CRCs and an endpoint difference of 15 gave `valid=True` for the F window at 2.000 s. The native fitter rejected that window with `SequenceDiscontinuity`. The custom reader also omits record-kind and controller/boot binding checks. Route capture admission through the production IKS3 reader and validate adjacent frames before building any training or scoring window.

## Medium severity

5. **A legal repeat can abort an entire axis commissioning run.** `src/axis-characterization.rs:319`, `src/axis-characterization.rs:370`, `docs/implementation/rev-a-assembly-baseline.md:552`. In the first 600 stationary right-hand frames at nominal 208 Hz, seed 42, ±100 µs dispatch jitter and one status retry, sequence 354 had one index repeat aged 6,328 µs. All 600 frames had six valid sensors, skew within 5 ms and zero acquisition faults. That frame aborts the index face under the fixed 600-frame contract. Preserve and validate the entire stream, extend the face until it has 600 distinct target conversions, and record block lengths for replay.

6. **The acting-finger answer changes held-out IMU bytes.** `twin/mocap/session.mjs:93`, `twin/mocap/session.mjs:101`, `twin/mocap/session.mjs:142`, `training/session-data.py:121`. With landmarks, seed, key and contact time held fixed, changing an index annotation to ring changed 27 of 128 left-hand firmware frames. A channel changed by 578 ADC counts at contact +10.008 ms, inside the +12 ms scored endpoint. The design discloses this modeled impact at `docs/implementation/adaptive-model-training.md:98`. The ownership score therefore includes information from the annotation being predicted. Generate a held-out replay from optical signals alone and report its score alongside the annotation-conditioned result.

7. **The benchmark credits contacts after the last usable frame.** `twin/study.rs:283`, `twin/study.rs:288`, `training/captures.py:95`. The diagnostic takes the last 16 earlier frames with no maximum endpoint age. With all subsequent left frames dropped, a contact at 0.400 s received acting-finger credit from a window ending at 0.295639 s. A separate post-EOF contact at 18.000 s was accepted from a capture ending at 9.995 s. Apply a receipt-age bound and count unavailable windows as abstentions in the original denominator.

8. **The historical training reader rejects legal repeat frames.** `training/captures.py:67`, `training/captures.py:71`. A current twin capture contained 460 packets with 33 legal repeats, maximum age 6,304 µs, and zero invalid slots or acquisition or transport faults. The reader stopped at `nonmonotone sensor timestamps`. Its clean-window check also treats every repeat flag as a fault. Retire this second admission implementation and use the same repeat-aware reader as the production path. Keep the archived experiment tied to its frozen revision.

9. **The WASM board reports a collision for an interrupt masked during D9.** `twin/firmware.c:138`, `twin/firmware.c:158`, `firmware/zephyr/main.c:268`. With four sensors firing at 81,000 µs and a 672.5 µs dispatch delay, a subsequent 208 Hz edge arrived at 85,807.692 µs during the D9 pulse from 85,806 to 85,808 µs. WASM ran admission immediately, counted a collision and dropped the conversion. The single-core Zephyr path holds spinlocks through D9 fall and publication of the ready state. Model the physical edge and deferred interrupt service separately, and retain the physical edge for analyzer checks.

10. **Independent simulator boots reuse the same wire identity.** `twin/acquisition.mjs:105`, `twin/bridge.rs:68`, `twin/cli.mjs:193`. Two simulations with the same subject/mount and seeds 42 and 43 both began at sequence 0 and device time 80,000 µs with boot ID `244f49e865fb5eb2409939fdd39eca4a`. Their first thumb X readings differed (219 and 244). The wire contract requires a unique ID per boot. Include a reproducible boot-instance identifier in both manifest and wire generation. For captures intended to share one boot, preserve sequence, device time and controller state across the boundary.

11. **Mandatory evidence fields changed under existing schema IDs.** `src/manifest.rs:458`, `src/validation.rs:189`. The v4 manifest now requires `repeat_age_limit_us` and the v2 validation report requires `repeats`. The built CLI rejected the repository's `pilot-cli-manifest-118062.json` with a missing-field error. Adding the field changes the manifest hash already bound into IKS3. Give the new contracts distinct schema versions and identify the archived verifier for immutable historical artifacts.

12. **The documented replay builder fails with current pandas.** `twin/mocap/build-sessions.py:28`. With pandas 3.1.2, the unpinned setup in `training/README.md:7` returns a read-only array for a float64 time column. Running `participant()` on a minimal TSV raised `ValueError: output array is read-only` at line 29, before writing the timeline. Request a writable copy or subtract the origin out of place and run a small builder fixture with the supported dependency versions.

13. **Gate 0 misattributes a lost host frame to six sensor-clock regressions.** `src/gate0.rs:433`, `src/gate0.rs:657`. Of four physical snapshots, the host retained sequences 0, 2 and 3. Sequence 2 correctly repeated all six conversions first selected in the missing sequence 1. The trace reducer identified one dropped snapshot and matched the repeated payloads. The software scorer compared sequence 2 to sequence 0, reported six nonincreasing sensor timestamps and counted only two of three received frames as valid. Check equality across adjacent selections. Use the analyzer to identify the origin across a gap and report the transport loss independently.

## Low severity

14. **Occlusion can crash the viewer or display a future frame.** `twin/viewer.mjs:378`, `twin/viewer.mjs:408`. In headless Chromium, a legal replay with zero left and 128 right frames threw while reading `mask` on first paint. With initial left-hand occlusion only, the viewer displayed sequence 21 at time zero even though its timestamp was about 105 ms. Return an explicit missing-frame result before the first receipt and render an empty trace.

15. **The viewer labels a healthy repeat as an acquisition overrun.** `twin/viewer.mjs:429`. Seed 42, right sequence 9, had mask 63, flags `0x2000` and a 6,286 µs dorsal repeat. The UI labels every nonzero flag as an overrun. Decode the overrun bit (`0x4`) and the selected sensor's repeat bit independently.

16. **Recorded replay displays the wrong participant.** `twin/worker.mjs:22`, `twin/viewer.mjs:89`. A saved replay with `motionSource.participant="000001"` displayed a different participant in Chromium. The displayed ID comes from the generated anatomy rig. Use the saved motion-source ID for recorded replay and label any anatomy donor separately.

17. **The live-runtime contract still says a permitted repeat revokes output.** `docs/implementation/reference-architecture.md:738` says that repeated raw sensor times revoke immediately. The wire contract at `docs/implementation/wire-protocol-v2.md:425` and the decoder at `src/decoder.rs:99` accept equal sensor time when the repeat bit, axes and age agree. Update the revocation paragraph to distinguish aggregate time, flagged sensor repeats and unflagged sensor stalls.

## Frozen evidence

Verified all 65 files against the private Modal volume manifest, including 60 replay NPZs, the encoder, and disjoint participant splits of 20 train, 4 validation and 6 test. Manifest SHA-256 `281071fcca5ffa0a77fe1a4fb299538b3b9e4729a5c75b4e264eb34219c8d091`. Encoder SHA-256 `ed818e11d097d2f4ccd32e9920869d66ae648e4faf0787e66ea019099f80ccdb`.

Local `training/session-score.py` reproduced every published result field except elapsed inference time. Validation selected the encoder. Packed parity covered 3,200 windows. The three-shot continuous test recovered 28 of 3,162 keys, with 421 extra emissions and 3,128 abstentions. The review launched zero Modal compute jobs.

## Bazel verification

`bazel test //...` with Bazel 9.2.0 on x86_64 Linux completed the build and exited 3 after 240.226 s. Of 41 test targets, 39 passed, including 37 cached from validation on this VM. The firmware genrule built ELF, HEX and UF2 for both XIAO nRF52840 Plus controllers. All six SHA-256 digests matched the generated provenance.

| Failed target | Result and evidence |
| --- | --- |
| `//:controller-source-contract-test` | 7 passed, 1 failed. The exclusive-controller test failed at `tests/controller-source-contract.rs:136`. A direct `TIOCEXCL` on a new PTY also returned `ENOTTY` under the VM's `4.19.0-gvisor` kernel. |
| `//:cli-contract-test` | 66 passed, 11 failed. Two commissioning cases and eight Gate 0 cases stopped during controller or PTY setup. The remaining failure was the sparse-file fixture at `tests/cli-contract.rs:6425`. In a separate 32 MiB truncate-only probe, `st_blocks * 512` equaled the full 32 MiB. |

The 16 twin contract cases passed with Node 22.15.1 and LLD 16.0.6. Debian's default LLD 14 rejected `--export-memory` at `twin/build-firmware.sh:14`. An earlier run during the cross-build timed out the Gate 0 trace target and received a partial HTTP status line in the calibration-app deadline test. Both targets passed on rerun at their default timeouts.

<details>
<summary>Complete output of the final bazel test //... invocation</summary>

```text
Computing main repo mapping:
Loading:
Loading: 0 packages loaded
Analyzing: 57 targets (0 packages loaded, 0 targets configured)
Analyzing: 57 targets (0 packages loaded, 0 targets configured)

INFO: Analyzed 57 targets (0 packages loaded, 0 targets configured).
FAIL: //:controller-source-contract-test (Exit 101) (see /root/.cache/bazel/_bazel_root/58d5379d3604c8deebc30f5efa6b2aff/execroot/_main/bazel-out/k8-fastbuild/testlogs/controller-source-contract-test/test.log)
INFO: From Testing //:controller-source-contract-test:
==================== Test output for //:controller-source-contract-test:

running 8 tests
test character_device_that_is_not_a_tty_fails_closed ... ok
test gate0_private_pipes_publish_once_and_preserve_stop_eof_as_a_separate_event ... ok
test gate0_controller_is_one_exclusive_duplex_raw_tty ... FAILED
test fifo_is_an_untouched_byte_stream ... ok
test gate0_controller_rejects_non_tty_sources ... ok
test regular_file_is_an_untouched_byte_stream ... ok
test gate0_private_pipes_reject_aliases_standard_fds_files_and_reversed_access ... ok
test real_pty_is_configured_and_read_back_as_byte_exact_raw_8n1 ... ok

failures:

---- gate0_controller_is_one_exclusive_duplex_raw_tty stdout ----

thread 'gate0_controller_is_one_exclusive_duplex_raw_tty' (18) panicked at tests/controller-source-contract.rs:136:48:
open exclusive Gate 0A controller: Io { path: "/dev/pts/41", operation: AcquireExclusiveAccess, source: Os { code: 25, kind: Uncategorized, message: "Inappropriate ioctl for device" } }
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace


failures:
    gate0_controller_is_one_exclusive_duplex_raw_tty

test result: FAILED. 7 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

================================================================================
[39 / 41] 38 / 41 tests, 1 failed; Testing //:twin-contract-test; 1s linux-sandbox ... (2 actions running)
[40 / 41] 39 / 41 tests, 1 failed; Testing //:calibration-app-contract-test; 2s linux-sandbox
[40 / 41] 39 / 41 tests, 1 failed; Testing //:calibration-app-contract-test; 5s linux-sandbox
[41 / 42] 40 / 41 tests, 1 failed; Testing //:cli-contract-test; 1s linux-sandbox
[41 / 42] 40 / 41 tests, 1 failed; Testing //:cli-contract-test; 234s linux-sandbox
FAIL: //:cli-contract-test (Exit 101) (see /root/.cache/bazel/_bazel_root/58d5379d3604c8deebc30f5efa6b2aff/execroot/_main/bazel-out/k8-fastbuild/testlogs/cli-contract-test/test.log)
INFO: From Testing //:cli-contract-test:
==================== Test output for //:cli-contract-test:

running 77 tests
test calibrated_live_ingress_fault_retains_the_whole_chunk_after_clock_warmup ... ok
test calibrated_live_run_locks_current_and_reset_boots_into_artifact_bound_outputs ... ok
test calibrated_live_run_rejects_reused_or_existing_outputs_before_device_open ... ok
test calibrated_live_run_rejects_swapped_and_wrong_controller_identity_without_outputs ... ok
test calibrated_live_run_requires_artifact_and_calibration_output_directory ... ok
test calibrated_live_run_requires_fresh_wear_confirmation_before_reading_inputs ... ok
test calibrated_live_run_retains_bootstrap_bytes_once_and_creates_nothing_before_lock ... ok
test calibrated_live_run_times_out_a_missing_identity_without_outputs ... ok
test calibrated_live_watchdog_revokes_during_continuous_empty_transport_traffic ... ok
test calibrated_replay_rejects_a_runtime_manifest_from_another_physical_rig ... ok
test calibrated_replay_requires_every_identity_sidecar ... ok
test calibrated_replay_runs_only_after_recomputing_the_canonical_heldout_bundle ... ok
test calibration_demo_rejects_invalid_ports_before_binding ... ok
test capture_commands_never_overwrite_an_existing_session ... ok
test capture_fails_before_creating_output_when_template_is_missing_or_invalid ... ok
test commissioning_cli_abort_paths_retain_partial_evidence_without_publishing_reports ... FAILED
test commissioning_cli_guides_all_right_hand_poses_and_replay_reproduces_the_report ... FAILED
test commissioning_cli_rejects_noninteractive_capture_before_outputs_or_devices ... ok
test commissioning_rig_hash_cli_uses_typed_canonical_bytes_not_input_formatting ... ok
test delimited_stdin_capture_preserves_valid_and_invalid_candidates ... ok
test evidence_bound_calibration_replay_requires_both_disjoint_bundles ... ok
test firmware_and_host_frame_fixtures_are_byte_identical ... ok
test gate0_quiesce_cli_contract::record_hand_abort_paths_never_write_a_footer ... FAILED
test gate0_quiesce_cli_contract::record_hand_bounds_a_stalled_request_write_and_drain ... FAILED
test gate0_quiesce_cli_contract::record_hand_completes_one_identity_bound_quiesce_transaction_over_real_kernel_io ... FAILED
test gate0_quiesce_cli_contract::record_hand_observes_control_faults_during_stalled_transmission ... FAILED
test gate0_quiesce_cli_contract::record_hand_receipt_deadline_applies_while_sensor_frames_keep_arriving ... FAILED
test gate0_quiesce_cli_contract::record_hand_signal_after_the_footer_commit_does_not_revoke_end3 ... FAILED
test gate0_quiesce_cli_contract::record_hand_signals_before_the_footer_commit_abort_without_a_footer ... FAILED
test gate0_quiesce_cli_contract::record_hand_waits_for_initial_usb_enumeration ... FAILED
test gate0_quiesce_cli_contract::record_stream_signal_finishes_a_fragmented_record_without_a_partial_tail ... ok
test generic_clock_fit_streams_a_healthy_session_beyond_the_setup_cap ... ok
test hardware_calibration_rejects_reused_device_paths_before_opening_them ... ok
test hardware_calibration_requires_two_controllers_keyboard_and_output_directory ... ok
test help_names_the_hardware_free_commands ... ok
test identity_bootstrap_rejects_a_boot_change_without_outputs ... ok
test identity_bootstrap_rejects_the_wrong_controller_without_outputs ... ok
test keyboard_discovery_is_a_runnable_bounded_diagnostic ... ok
test layout_prints_all_34_positions_and_core28_count ... ok
test live_transport_fault_remains_primary_when_secondary_finalization_fails ... ok
test missing_input_is_reported_as_file_io_not_output_failure ... ok
test operand_free_commands_reject_unexpected_arguments ... ok
test physical_study_commands_reject_wrong_arity ... ok
test physical_study_plan_failures_leave_no_partial_authoritative_pair ... ok
test physical_study_plan_writes_the_exact_canonical_manifest_and_plan ... ok
test physical_study_score_rejects_semantic_row_tamper_without_a_report ... ok
test physical_study_score_waits_for_a_writer_and_never_publishes_its_stale_bytes ... ok
test physical_study_score_writes_a_valid_bound_report_and_never_overwrites_it ... ok
test physical_study_seal_appends_exact_rows_and_preserves_failures ... ok
test physical_study_seal_serializes_concurrent_writers_at_the_total_byte_cap ... ok
test planned_signals_finalize_an_open_stream_capture ... ok
test planned_signals_finalize_calibrated_live_while_both_fifos_are_busy ... ok
test record_hand_rejects_fifo_fixtures_because_gate0_requires_a_real_duplex_tty ... ok
test record_hand_rejects_non_tty_character_device_before_identity_bootstrap ... ok
test record_hand_rejects_wrong_topology_before_opening_any_controller_or_pipe ... ok
test record_hand_requires_one_template_device_and_two_distinct_outputs ... ok
test record_stream_finalizes_each_declared_single_hand_with_observed_boot_binding ... ok
test record_stream_locks_wire_boots_into_the_manifest_before_recording ... ok
test record_stream_rejects_device_count_mismatch_and_duplicate_sources_without_outputs ... ok
test record_stream_requires_a_template_and_two_distinct_outputs ... ok
test runtime_ignores_missing_corrupt_and_replaced_diagnostic_evidence ... ok
test runtime_recomputes_and_rejects_a_real_failed_heldout_capture ... ok
test runtime_rejects_invalid_capture_and_surface_plan_before_device_open ... ok
test runtime_validation_rejects_forged_and_non_neutral_reports_in_live_and_replay ... ok
test score_gate0a_reduces_raw_samples_and_writes_a_bound_report ... ok
test score_gate0a_requires_native_capture_and_never_overwrites_a_report ... ok
test score_pilot_reduces_bound_raw_evidence_without_authorizing_output ... ok
test score_pilot_requires_the_complete_operand_layout ... ok
test session_fixture_round_trips_through_cli_file_io ... ok
test simulation_output_cannot_be_mistaken_for_physical_proof ... ok
test source_fault_remains_primary_when_sigint_arrives_after_the_session_footer ... ok
test sparse_oversized_json_and_gate0_session_fail_before_allocation ... FAILED
test stream_capture_persists_oversized_and_unterminated_provenance ... ok
test terminal_status_disconnect_cannot_erase_a_durable_live_bundle ... ok
test two_hand_session_fixture_rejects_a_one_hand_manifest_before_file_creation ... ok
test unknown_command_fails_with_a_direct_error ... ok
test verification_rejects_a_different_acquisition_manifest ... ok

failures:

---- commissioning_cli_abort_paths_retain_partial_evidence_without_publishing_reports stdout ----

thread 'commissioning_cli_abort_paths_retain_partial_evidence_without_publishing_reports' (99) panicked at tests/cli-contract.rs:5108:9:
capture writes its header
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace

---- commissioning_cli_guides_all_right_hand_poses_and_replay_reproduces_the_report stdout ----

thread 'commissioning_cli_guides_all_right_hand_poses_and_replay_reproduces_the_report' (103) panicked at tests/cli-contract.rs:5228:5:
error: file I/O failed: failed to acquire exclusive terminal access for controller source /dev/pts/45: Inappropriate ioctl for device (os error 25)

---- gate0_quiesce_cli_contract::record_hand_abort_paths_never_write_a_footer stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_abort_paths_never_write_a_footer' (121) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_bounds_a_stalled_request_write_and_drain stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_bounds_a_stalled_request_write_and_drain' (123) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_completes_one_identity_bound_quiesce_transaction_over_real_kernel_io stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_completes_one_identity_bound_quiesce_transaction_over_real_kernel_io' (125) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_observes_control_faults_during_stalled_transmission stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_observes_control_faults_during_stalled_transmission' (127) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_receipt_deadline_applies_while_sensor_frames_keep_arriving stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_receipt_deadline_applies_while_sensor_frames_keep_arriving' (129) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_signal_after_the_footer_commit_does_not_revoke_end3 stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_signal_after_the_footer_commit_does_not_revoke_end3' (131) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_signals_before_the_footer_commit_abort_without_a_footer stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_signals_before_the_footer_commit_abort_without_a_footer' (133) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- gate0_quiesce_cli_contract::record_hand_waits_for_initial_usb_enumeration stdout ----

thread 'gate0_quiesce_cli_contract::record_hand_waits_for_initial_usb_enumeration' (135) panicked at tests/cli-contract.rs:4776:13:
Gate 0A recorder exited exit status: 1 while waiting for raw 921600 8N1 PTY setup

---- sparse_oversized_json_and_gate0_session_fail_before_allocation stdout ----

thread 'sparse_oversized_json_and_gate0_session_fail_before_allocation' (354) panicked at tests/cli-contract.rs:6425:5:
the sparse fixture must not allocate its claimed terabyte


failures:
    commissioning_cli_abort_paths_retain_partial_evidence_without_publishing_reports
    commissioning_cli_guides_all_right_hand_poses_and_replay_reproduces_the_report
    gate0_quiesce_cli_contract::record_hand_abort_paths_never_write_a_footer
    gate0_quiesce_cli_contract::record_hand_bounds_a_stalled_request_write_and_drain
    gate0_quiesce_cli_contract::record_hand_completes_one_identity_bound_quiesce_transaction_over_real_kernel_io
    gate0_quiesce_cli_contract::record_hand_observes_control_faults_during_stalled_transmission
    gate0_quiesce_cli_contract::record_hand_receipt_deadline_applies_while_sensor_frames_keep_arriving
    gate0_quiesce_cli_contract::record_hand_signal_after_the_footer_commit_does_not_revoke_end3
    gate0_quiesce_cli_contract::record_hand_signals_before_the_footer_commit_abort_without_a_footer
    gate0_quiesce_cli_contract::record_hand_waits_for_initial_usb_enumeration
    sparse_oversized_json_and_gate0_session_fail_before_allocation

test result: FAILED. 66 passed; 11 failed; 0 ignored; 0 measured; 0 filtered out; finished in 234.34s

================================================================================
INFO: Found 16 targets and 41 test targets...
INFO: Elapsed time: 240.226s, Critical Path: 234.47s
INFO: 5 processes: 37 action cache hit, 1 internal, 8 linux-sandbox.
INFO: Build completed, 2 tests FAILED, 5 total actions
//:artifact-contract-test                                       (cached) PASSED in 2.4s
//:calibration-capture-contract-test                            (cached) PASSED in 5.7s
//:calibration-contract-test                                    (cached) PASSED in 1.4s
//:calibration-engine-contract-test                             (cached) PASSED in 384.7s
//:calibration-worker-contract-test                             (cached) PASSED in 40.5s
//:cli-unit-tests                                               (cached) PASSED in 2.6s
//:clippy-test                                                  (cached) PASSED in 2.4s
//:clock-contract-test                                          (cached) PASSED in 1.2s
//:clock-epoch-contract-test                                    (cached) PASSED in 10.9s
//:decoder-simulation-contract-test                             (cached) PASSED in 1.7s
//:device-transport-contract-test                               (cached) PASSED in 3.3s
//:evaluation-contract-test                                     (cached) PASSED in 13.7s
//:firmware-acquisition-conformance-test                        (cached) PASSED in 0.2s
//:firmware-frame-conformance-test                              (cached) PASSED in 0.2s
//:gate0-contract-test                                          (cached) PASSED in 0.2s
//:gate0-trace-contract-test                                    (cached) PASSED in 8.5s
//:hardware-calibration-contract-test                           (cached) PASSED in 11.5s
//:label-contract-test                                          (cached) PASSED in 1.3s
//:layout-contract-test                                         (cached) PASSED in 3.0s
//:manifest-contract-test                                       (cached) PASSED in 15.5s
//:neutral-contract-test                                        (cached) PASSED in 16.3s
//:output-contract-test                                         (cached) PASSED in 2.8s
//:output-system-contract-test                                  (cached) PASSED in 1.3s
//:physical-study-contract-test                                 (cached) PASSED in 63.0s
//:pilot-contract-test                                          (cached) PASSED in 122.1s
//:pipeline-contract-test                                       (cached) PASSED in 3.1s
//:prompt-contract-test                                         (cached) PASSED in 2.7s
//:protocol-contract-test                                       (cached) PASSED in 2.9s
//:replay-contract-test                                         (cached) PASSED in 45.1s
//:runtime-contract-test                                        (cached) PASSED in 3.0s
//:rustfmt-test                                                 (cached) PASSED in 0.1s
//:session-contract-test                                        (cached) PASSED in 3.0s
//:transport-contract-test                                      (cached) PASSED in 3.0s
//:unit-tests                                                   (cached) PASSED in 13.3s
//:validation-contract-test                                     (cached) PASSED in 2.5s
//firmware/zephyr:native-conformance-test                       (cached) PASSED in 0.1s
//firmware/zephyr:native-glue-conformance-test                  (cached) PASSED in 0.2s
//:calibration-app-contract-test                                         PASSED in 5.1s
//:twin-contract-test                                                    PASSED in 2.5s
//:cli-contract-test                                                     FAILED in 234.4s
  /root/.cache/bazel/_bazel_root/58d5379d3604c8deebc30f5efa6b2aff/execroot/_main/bazel-out/k8-fastbuild/testlogs/cli-contract-test/test.log
//:controller-source-contract-test                                       FAILED in 0.1s
  /root/.cache/bazel/_bazel_root/58d5379d3604c8deebc30f5efa6b2aff/execroot/_main/bazel-out/k8-fastbuild/testlogs/controller-source-contract-test/test.log

Executed 4 out of 41 tests: 39 tests pass and 2 fail locally.
There were tests whose specified size is too big. Use the --test_verbose_timeout_warnings command line option to see which ones these are.
```

</details>

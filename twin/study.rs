//! Exercise the frozen calibration plan and its production evidence gates.
//! The separate diagnostic uses labelled contact windows to measure the model
//! even when capture qualification rejects the continuous synthetic session.
use super::Fallible;
use invisible_keyboard::{
    artifact::{CalibrationArtifact, KeyboardIdentity, KeyboardLayoutConfirmationReceipt},
    calibration_capture::{
        CalibrationCaptureInput, CalibrationCaptureJournal, CalibrationMatchingRule,
        CalibrationSurfacePlanBinding, CapturedCalibrationEvent, SurfacePresentationReceipt,
        derive_matching_rule,
    },
    calibration_engine::{
        CalibrationFitInput, EvidenceDomain, EvidencePurpose, EvidenceRole, fit_calibration,
        validate_calibration,
    },
    clock_epoch::ClockEpochSet,
    decoder::{CalibrationExample, DecisionKind, FingerOwnership, HandDecoder, TapWindow},
    labels::{LEFT_SHIFT_PHYSICAL_CODE, RawKeyState, RawKeyboardEvent},
    layout::{
        Hand, PhysicalPosition, all_slots, keyboard_warm_start_eligible, slot_for_label,
        slot_for_position,
    },
    manifest::AcquisitionManifest,
    neutral::{NeutralEvidenceReport, NeutralRecordWindow, NeutralWindowRole},
    pipeline::{CausalPipeline, WINDOW_FRAMES},
    prompts::{HeldOutSurfacePlan, SurfaceSegmentKind, SurfaceTrainingPlan},
    protocol::SensorFrame,
    session::FinalizedSession,
};
use serde_json::{Value, json};
use std::{fs, path::Path};

const SIDE: [Hand; 2] = [Hand::Left, Hand::Right];
const NS: u64 = 1_000_000_000;
struct Schedule {
    script: Vec<Value>,
    events: Vec<CapturedCalibrationEvent>,
    binding: CalibrationSurfacePlanBinding,
    duration: f64,
}

fn keyboard_pair(
    position: Option<PhysicalPosition>,
    time: u64,
    block: u32,
) -> Vec<CapturedCalibrationEvent> {
    let code = position
        .and_then(slot_for_position)
        .map_or(LEFT_SHIFT_PHYSICAL_CODE, |slot| {
            // Linux numbers the ten US keys on each letter row consecutively.
            [16, 30, 44][usize::from(slot.row)] + u16::from(slot.x_quarters / 4)
        });
    [RawKeyState::Down, RawKeyState::Up]
        .into_iter()
        .enumerate()
        .map(|(i, state)| {
            let event = RawKeyboardEvent {
                device_id: "twin-keyboard".into(),
                physical_code: code,
                position,
                modifier: position.is_none(),
                state,
                kernel_time_ns: None,
                host_time_ns: time + i as u64 * 35_000_000,
            };
            let role = EvidenceRole::Training;
            let domain = EvidenceDomain::Keyboard;
            if position.is_some() {
                CapturedCalibrationEvent::Keyboard {
                    role,
                    domain,
                    block_id: block,
                    event,
                }
            } else {
                CapturedCalibrationEvent::KeyboardStateOnly {
                    role,
                    domain,
                    block_id: block,
                    event,
                }
            }
        })
        .collect()
}

fn schedule(artifact: Option<&CalibrationArtifact>, seed: u64) -> Fallible<Schedule> {
    let mut script = Vec::new();
    let mut events = Vec::new();
    let mut start = 2 * NS;
    let fit_plan;
    let held_plan;
    let (segments, targets, binding) = if let Some(model) = artifact {
        held_plan = HeldOutSurfacePlan::v1(model.fingerprint()?, seed);
        (
            held_plan.segments(),
            held_plan.scoring_targets(),
            CalibrationSurfacePlanBinding::held_out(&held_plan, start)?,
        )
    } else {
        // The opening 400 ms belongs to passive neutral evidence. Perform the
        // keyboard state check after that hold and before the first key cue.
        events.extend(keyboard_pair(None, NS + 600_000_000, 0));
        for repetition in 0..8 {
            for slot in all_slots()
                .iter()
                .filter(|s| keyboard_warm_start_eligible(s.position))
            {
                start += 350_000_000;
                script.push(json!({"label":slot.label,"time":(start-NS) as f64/1e9}));
                events.extend(keyboard_pair(
                    Some(slot.position),
                    start,
                    10 + repetition / 4,
                ));
            }
        }
        start += 2 * NS;
        fit_plan = SurfaceTrainingPlan::v1();
        (
            fit_plan.segments(),
            fit_plan.scoring_targets(),
            CalibrationSurfacePlanBinding::fitting(start)?,
        )
    };
    let mut revision = 0;
    for segment in segments {
        for p in segment.scheduled_presentations() {
            revision += 1;
            let time = start + p.at_ns();
            events.push(CapturedCalibrationEvent::DisplayAcknowledged {
                prompt_id: segment.id().clone(),
                presentation: SurfacePresentationReceipt::new(time, time, time, revision)?,
            });
        }
        if let Some(target) = targets.iter().find(|t| t.prompt_id() == segment.id()) {
            let time = start + segment.cue_at_ns().ok_or("tap has no cue")? + 250_000_000;
            script.push(json!({"label":slot_for_position(target.position()).ok_or("unknown position")?.label,"time":(time-NS) as f64/1e9}));
        } else {
            let moving = segment.kind() == SurfaceSegmentKind::OrdinaryMotion;
            // Sixteen frames occupy 80 ms. A 1 ms guard absorbs clock skew
            // and receipt jitter while retaining the plan's motion exposure.
            let spacing = if moving { 81_000_000 } else { 100_000_000 };
            let n = if moving {
                ((segment.duration_ns() - 100_000_000) / spacing) as u32
            } else if segment.kind() == SurfaceSegmentKind::QuietNull {
                2
            } else {
                1
            };
            for ordinal in 0..n {
                let time = start + segment.start_ns() + 100_000_000 + u64::from(ordinal) * spacing;
                events.push(CapturedCalibrationEvent::Idle {
                    prompt_id: segment.id().clone(),
                    sample_ordinal: ordinal,
                    trigger_host_time_ns: time,
                });
            }
            if moving {
                let mut t = segment.start_ns();
                while t + 500_000_000 <= segment.end_ns() {
                    script.push(json!({"label":"~","hand":segment.motion_hand(),"time":(start+t-NS) as f64/1e9,"duration":0.5}));
                    t += 500_000_000;
                }
            }
        }
    }
    let duration = (start + segments.last().ok_or("empty plan")?.end_ns() - NS) as f64 / 1e9 + 0.3;
    Ok(Schedule {
        script,
        events,
        binding,
        duration,
    })
}

fn read_session(dir: &Path) -> Fallible<FinalizedSession> {
    Ok(FinalizedSession::audit(fs::read(dir.join("capture.iks"))?)?)
}

fn score(dir: &Path, training: Option<&Path>, seed: u64) -> Fallible<Value> {
    let artifact = load_model(training)?;
    let plan = schedule(artifact.as_ref(), seed)?;
    let manifest: AcquisitionManifest =
        serde_json::from_slice(&fs::read(dir.join("manifest.json"))?)?;
    let capture = read_session(dir)?;
    let clocks = ClockEpochSet::fit_session(&manifest, &capture)?;
    let windows = if training.is_none() {
        vec![NeutralRecordWindow {
            block_id: "twin-neutral".into(),
            window_id: "opening-hold".into(),
            role: NeutralWindowRole::Neutral,
            start_record: 4,
            end_record_exclusive: 164,
        }]
    } else {
        vec![]
    };
    let rule = match training {
        Some(path) => {
            CalibrationMatchingRule::from_json(&fs::read(path.join("matching-rule.json"))?)?
        }
        None => derive_matching_rule(&manifest, &capture, &windows)?,
    };
    let purpose = if training.is_some() {
        EvidencePurpose::HeldOutValidation
    } else {
        EvidencePurpose::Fitting
    };
    let journal = CalibrationCaptureJournal::new(CalibrationCaptureInput {
        purpose,
        acquisition_manifest_sha256: manifest.sha256()?,
        clock_epochs_sha256: clocks.fingerprint()?,
        session_sha256: capture.sha256(),
        session_id: capture.header().session_id,
        keyboard_device_id: "twin-keyboard".into(),
        keyboard: KeyboardIdentity {
            name: "Synthetic keyboard".into(),
            physical_path: "synthetic/keyboard".into(),
            vendor_id: 0x1234,
            product_id: 0x5678,
            logical_layout: "us-qwerty-v1".into(),
            layout_confirmation: KeyboardLayoutConfirmationReceipt::us_qwerty(1, 1),
        },
        setup_seconds: plan.duration.ceil() as u32,
        created_unix_ns: NS,
        pre_rejected_examples: 0,
        neutral_windows: windows.clone(),
        matching_rule: Some(rule.clone()),
        surface_plan: Some(plan.binding),
        events: plan.events,
    })?;
    fs::write(dir.join("journal.json"), journal.canonical_json()?)?;
    if let Some(model) = artifact {
        let held = validate_calibration(&manifest, &clocks, &model, &journal, &capture)?;
        Ok(
            json!({"passed":held.heldout_validation_passed(),"windows":held.evaluated_windows,"report":held.report}),
        )
    } else {
        let neutral = NeutralEvidenceReport::derive(&manifest, &clocks, &capture, &windows)?;
        let fitted = fit_calibration(CalibrationFitInput {
            manifest: &manifest,
            clocks: &clocks,
            journal: &journal,
            session: &capture,
            neutral_report: &neutral,
        })?;
        fs::write(dir.join("model.json"), fitted.artifact.canonical_json()?)?;
        fs::write(dir.join("matching-rule.json"), rule.canonical_json()?)?;
        Ok(json!({"accepted_windows":fitted.accepted_windows}))
    }
}

fn load_model(dir: Option<&Path>) -> Fallible<Option<CalibrationArtifact>> {
    dir.map(|d| {
        Ok(CalibrationArtifact::from_json(&fs::read(
            d.join("model.json"),
        )?)?)
    })
    .transpose()
}

struct Block {
    frames: [Vec<(f64, SensorFrame)>; 2],
    examples: [Vec<CalibrationExample>; 2],
    missing_labels: [usize; 2],
    missing_positions: [usize; 2],
    missing_keys: [usize; 2],
}
fn block(dir: &Path) -> Fallible<Block> {
    let capture = read_session(dir)?;
    let mut frames: [Vec<(f64, SensorFrame)>; 2] = Default::default();
    let mut reader = capture.reader();
    while let Some(r) = reader.next_record()? {
        let frame = r.decode()?;
        frames[frame.hand as usize].push((r.host_time_ns as f64 / 1e9 - 1., frame));
    }
    let mut examples: [Vec<CalibrationExample>; 2] = Default::default();
    let mut missing_labels = [0; 2];
    let mut missing_positions = [0; 2];
    let mut missing_keys = [0; 2];
    for line in fs::read_to_string(dir.join("events.ndjson"))?.lines() {
        let e: Value = serde_json::from_str(line)?;
        let hand: Hand = serde_json::from_value(e["hand"].clone())?;
        let position = e["label"]
            .as_str()
            .and_then(slot_for_label)
            .map(|s| s.position);
        let time = e["contact"]
            .as_f64()
            .map(|x| x + 0.012)
            .unwrap_or(e["end"].as_f64().ok_or("missing end")? - 0.01);
        let rows = &frames[hand as usize];
        let end = rows.partition_point(|(t, _)| *t <= time);
        let window = end
            .checked_sub(WINDOW_FRAMES)
            .map(|start| &rows[start..end])
            .filter(|window| time - window[WINDOW_FRAMES - 1].0 < 0.006);
        if let Some(window) = window {
            let mut integrity = invisible_keyboard::decoder::FrameIntegrity::default();
            if window
                .iter()
                .all(|(_, frame)| integrity.observe(frame).is_ok())
            {
                examples[hand as usize].push(CalibrationExample {
                    position,
                    window: TapWindow::new(window.iter().map(|r| r.1).collect())?,
                });
                continue;
            }
        }
        let h = hand as usize;
        missing_labels[h] += 1;
        missing_positions[h] += usize::from(position.is_some());
        missing_keys[h] += usize::from(
            position
                .and_then(slot_for_position)
                .and_then(|s| s.usage)
                .is_some(),
        );
    }
    Ok(Block {
        frames,
        examples,
        missing_labels,
        missing_positions,
        missing_keys,
    })
}
fn diagnose(dirs: &[String]) -> Fallible<Value> {
    let [fit, threshold, held] = [
        block(Path::new(&dirs[0]))?,
        block(Path::new(&dirs[1]))?,
        block(Path::new(&dirs[2]))?,
    ];
    let mut reports = Vec::new();
    let mut output = Vec::new();
    for hand in SIDE {
        let h = hand as usize;
        let examples = &held.examples[h];
        let taps: Vec<_> = examples.iter().filter(|e| e.position.is_some()).collect();
        let contacts = taps.len() + held.missing_positions[h];
        let labelled = examples.len() + held.missing_labels[h];
        let ownership = match FingerOwnership::fit(hand, &fit.examples[h]) {
            Ok(owner) => json!({"contacts": contacts, "accepted": taps.iter().filter(|e|
                owner.classify(&e.window).ok() == e.position.map(|p| p.finger)).count()}),
            Err(error) => json!({"contacts": contacts, "fit_error":error.to_string()}),
        };
        match HandDecoder::calibrate_split(hand,&fit.examples[h],&threshold.examples[h]){
            Ok(model)=>{
                let mut correct=0;
                let mut keys=held.missing_keys[h];
                let mut correct_keys=0;
                let mut false_keys=0;
                for e in examples {
                    let decision=model.decode(&e.window);
                    let truth=e.position.and_then(slot_for_position).and_then(|s|s.usage);
                    let predicted=match decision.kind{DecisionKind::Key(k)=>Some(k),_=>None};
                    correct+=usize::from(truth==predicted);
                    keys+=usize::from(truth.is_some());
                    correct_keys+=usize::from(truth.is_some() && truth==predicted);
                    false_keys+=usize::from(truth.is_none() && predicted.is_some());
                }
                let mut pipeline=CausalPipeline::new(model);
                for (t,frame) in &held.frames[h]{
                    if let Some(d)=pipeline.push(*frame)?{
                        let key=match d.kind{DecisionKind::Key(k)=>Some(k),_=>None};
                        output.push(json!({"time":t,"hand":hand,"key":key,"decision":format!("{:?}",d.kind)}));
                    }
                }
                reports.push(json!({"hand":hand,"labelled":labelled,"unavailable":held.missing_labels[h],"correct":correct,"keys":keys,"correct_keys":correct_keys,"false_keys_on_null":false_keys,"acting_finger":ownership}));
            }
            Err(e)=>reports.push(json!({"hand":hand,"fit_error":e.to_string(),"held_out_labels":labelled,"unavailable":held.missing_labels[h],"acting_finger":ownership})),
        }
    }
    output.sort_by(|a, b| a["time"].as_f64().partial_cmp(&b["time"].as_f64()).unwrap());
    Ok(json!({"label_aligned":reports,"continuous_decisions":output}))
}
pub(super) fn run(args: &[String]) -> Fallible<()> {
    let value = match args[0].as_str() {
        "diagnose" if args.len() == 4 => diagnose(&args[1..])?,
        "plan" if (2..=3).contains(&args.len()) => {
            let model = load_model(args.get(2).map(Path::new))?;
            let plan = schedule(model.as_ref(), args[1].parse()?)?;
            json!({"script": plan.script, "duration": plan.duration})
        }
        "score" if (3..=4).contains(&args.len()) => {
            let dir = Path::new(&args[1]);
            match score(dir, args.get(3).map(Path::new), args[2].parse()?) {
                Ok(report) => report,
                Err(error) => {
                    // A rejected capture is a study result. I/O and tool
                    // failures remain command failures.
                    use invisible_keyboard::{calibration_capture::CalibrationCaptureError,
                        calibration_engine::CalibrationEngineError, neutral::NeutralEvidenceError,
                        clock_epoch::ClockEpochFitError};
                    let gate = if error.is::<NeutralEvidenceError>() { "neutral evidence" }
                        else if error.is::<CalibrationCaptureError>() { "capture qualification" }
                        else if error.is::<CalibrationEngineError>() { "calibration engine" }
                        else if error.is::<ClockEpochFitError>() { "clock fit" }
                        else { return Err(error); };
                    json!({"passed": false, "gate": gate, "error": error.to_string()})
                }
            }
        }
        _ => return Err("expected plan SEED [FIT_DIR], score DIR SEED [FIT_DIR], or diagnose FIT THRESHOLD HELD".into()),
    };
    println!("{}", serde_json::to_string(&value)?);
    Ok(())
}

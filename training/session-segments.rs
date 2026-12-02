//! Replay a recorded hand through the fitted decoder, or probe segmentation alone.
use invisible_keyboard::{
    decoder::{CalibrationExample, DecisionKind, FrameIntegrity, HandDecoder, TapWindow},
    layout::{Hand, all_slots, position_index},
    manifest::{CANONICAL_ACQUISITION_PROFILE, HandManifest, ManifestHand, sha256},
    pipeline::{
        CONTACT_SIMILARITY, CausalPipeline, DECISION_DELAY_FRAMES, REFRACTORY_FRAMES, WINDOW_FRAMES,
    },
    protocol::{FRAME_LEN, decode_frame},
    session::FinalizedSession,
};
use std::{
    error::Error,
    fs,
    io::{self, BufWriter, Read, Write},
};

fn example(slot: u8, wire: &[u8]) -> Result<CalibrationExample, Box<dyn Error>> {
    let frames = wire
        .chunks_exact(FRAME_LEN)
        .map(decode_frame)
        .collect::<Result<_, _>>()?;
    let position = match slot {
        255 => None,
        i => Some(
            all_slots()
                .get(usize::from(i))
                .ok_or("unknown slot")?
                .position,
        ),
    };
    Ok(CalibrationExample {
        window: TapWindow::new(frames)?,
        position,
    })
}

// A u32 byte length separates calibration from the unlabeled query stream.
// Each record prefixes 16 wire frames with its block and position (255 = quiet).
fn fit(hand: Hand, bytes: &[u8]) -> Result<(), Box<dyn Error>> {
    let (length, data) = bytes.split_first_chunk::<4>().ok_or("missing fit length")?;
    let size = 2 + WINDOW_FRAMES * FRAME_LEN;
    let (support, stream) = data
        .split_at_checked(u32::from_le_bytes(*length) as usize)
        .ok_or("partial calibration window")?;
    if !support.len().is_multiple_of(size) {
        return Err("partial calibration window".into());
    }
    if !stream.len().is_multiple_of(FRAME_LEN) {
        return Err("partial query frame".into());
    }
    let mut blocks = [Vec::new(), Vec::new()];
    for row in support.chunks_exact(size) {
        blocks
            .get_mut(usize::from(row[0]))
            .ok_or("unknown calibration block")?
            .push(example(row[1], &row[2..])?);
    }
    let mut keys = Vec::new();
    let error = match HandDecoder::calibrate_split(hand, &blocks[0], &blocks[1]) {
        Ok(decoder) => {
            let mut pipeline = CausalPipeline::new(decoder);
            for (i, row) in stream.chunks_exact(FRAME_LEN).enumerate() {
                if let Some(decision) = pipeline.push(decode_frame(row)?)?
                    && let DecisionKind::Key(_) = decision.kind
                {
                    let slot = decision
                        .position
                        .and_then(position_index)
                        .ok_or("key without position")?;
                    keys.push((i, slot));
                }
            }
            None
        }
        Err(error) => Some(error.to_string()),
    };
    println!("{}", serde_json::json!({"error": error, "keys": keys}));
    Ok(())
}

// Alternate twin profiles share the manifest's hand bindings but have their
// own acquisition schema. Hash the exact bytes that the recorder bound.
fn read_capture(manifest_path: &str) -> Result<(), Box<dyn Error>> {
    let manifest = fs::read(manifest_path)?;
    let value: serde_json::Value = serde_json::from_slice(&manifest)?;
    let hands: [HandManifest; 2] = serde_json::from_value(value["hands"].clone())?;
    for (hand, expected) in hands.iter().zip([ManifestHand::Left, ManifestHand::Right]) {
        if hand.hand != expected
            || hand.sensors.iter().enumerate().any(|(i, sensor)| {
                sensor.sensor_index as usize != i
                    || sensor.role != CANONICAL_ACQUISITION_PROFILE.sensor_order[i]
            })
        {
            return Err("unexpected training hand or sensor order".into());
        }
    }
    let identities = hands.map(|hand| hand.frame_identity());
    let mut bytes = Vec::new();
    io::stdin().lock().read_to_end(&mut bytes)?;
    let session = FinalizedSession::audit(bytes)?;
    if session.header().manifest_sha256 != sha256(&manifest) {
        return Err("capture manifest hash mismatch".into());
    }
    let mut state = [FrameIntegrity::default(), FrameIntegrity::default()];
    let mut run = [0_usize; 2];
    let mut receipts = [None; 2];
    let mut reader = session.reader();
    let mut out = BufWriter::new(io::stdout().lock());
    while let Some(record) = reader.next_record()? {
        let frame = record.decode()?;
        let h = frame.hand as usize;
        if identities[h] != Some(frame.identity()) {
            return Err("capture controller or boot identity mismatch".into());
        }
        if receipts[h].is_some_and(|last| record.host_time_ns < last) {
            return Err("capture receipt time regression".into());
        }
        receipts[h] = Some(record.host_time_ns);
        // Missing optical poses can split a recording. The first frame
        // after a gap starts a new run, even across a wrapping sequence.
        if state[h]
            .expected_sequence()
            .is_some_and(|next| frame.sequence != next)
        {
            state[h] = FrameIntegrity::default();
            run[h] = 0;
        }
        if state[h].observe(&frame).is_ok() {
            run[h] += 1;
        } else {
            state[h] = FrameIntegrity::default();
            run[h] = 0;
        }
        out.write_all(&[frame.hand as u8, u8::from(run[h] >= WINDOW_FRAMES)])?;
        out.write_all(&record.host_time_ns.to_le_bytes())?;
        out.write_all(&record.payload)?;
    }
    out.flush()?;
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.iter().map(String::as_str).eq(["contract"]) {
        println!(
            "{}",
            serde_json::json!([
                CONTACT_SIMILARITY,
                DECISION_DELAY_FRAMES - 1,
                REFRACTORY_FRAMES
            ])
        );
        return Ok(());
    }
    let [side, threshold] = args.as_slice() else {
        return Err("expected HAND fit, HAND THRESHOLD or contract".into());
    };
    if side == "read-capture" {
        return read_capture(threshold);
    }
    let hand = match side.as_str() {
        "left" => Hand::Left,
        "right" => Hand::Right,
        _ => return Err("expected left or right".into()),
    };
    let mut bytes = Vec::new();
    io::stdin().lock().read_to_end(&mut bytes)?;
    if threshold == "fit" {
        return fit(hand, &bytes);
    }
    // A u16 count prefixes the labelled support windows, followed by stream frames.
    let (count, data) = bytes
        .split_first_chunk::<2>()
        .ok_or("missing support count")?;
    let size = 1 + WINDOW_FRAMES * FRAME_LEN;
    let (support, stream) = data
        .split_at_checked(usize::from(u16::from_le_bytes(*count)) * size)
        .ok_or("partial support block")?;
    let examples = support
        .chunks_exact(size)
        .map(|row| example(row[0], &row[1..]))
        .collect::<Result<Vec<_>, _>>()?;
    let decoder = HandDecoder::segmentation_probe(hand, threshold.parse()?, &examples)?;
    let mut pipeline = CausalPipeline::new(decoder);
    if !stream.len().is_multiple_of(FRAME_LEN) {
        return Err("partial frame".into());
    }
    for (index, raw) in stream.chunks_exact(FRAME_LEN).enumerate() {
        if let Some(decision) = pipeline.push(decode_frame(raw)?)? {
            if !matches!(decision.kind, DecisionKind::Abstain(r) if r.invalidates_live_output()) {
                println!("{index}");
            }
        }
    }
    Ok(())
}

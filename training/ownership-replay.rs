//! Score the signed IMU counts retained in valid recorded-session NPZ windows.
//! Each record is one layout index (255 = query) and 16 × 6 × 6 little-endian i16s.

use invisible_keyboard::{
    decoder::{AbstainReason, CalibrationExample, FingerOwnership, TapWindow},
    layout::{Finger, Hand, all_slots},
    protocol::{ALL_SENSORS_VALID, SensorFrame, SensorReading},
};
use std::io::{self, Read, Write};

const FRAME_BYTES: usize = 6 * 6 * 2;
const RECORD_BYTES: usize = 1 + 16 * FRAME_BYTES;
const QUERY: u8 = 255;
const DIGITS: [Finger; 5] = [
    Finger::Thumb,
    Finger::Index,
    Finger::Middle,
    Finger::Ring,
    Finger::Pinky,
];

fn window(hand: Hand, counts: &[u8]) -> Result<TapWindow, Box<dyn std::error::Error>> {
    let mut frames = Vec::with_capacity(16);
    // The extractor already checked the source wire, times and validity. NPZ
    // retains only signed counts, so supply a regular clock to this parity test.
    for (index, row) in counts.chunks_exact(FRAME_BYTES).enumerate() {
        let mut sensors = [SensorReading::default(); 6];
        for (sensor, bytes) in sensors.iter_mut().zip(row.chunks_exact(12)) {
            for (axis, pair) in sensor
                .acceleration
                .iter_mut()
                .chain(&mut sensor.angular_velocity)
                .zip(bytes.chunks_exact(2))
            {
                *axis = i16::from_le_bytes([pair[0], pair[1]]);
            }
        }
        frames.push(SensorFrame {
            hand,
            controller_id_sha256: [0; 32],
            boot_id: [0; 16],
            flags: 0,
            valid_sensor_mask: ALL_SENSORS_VALID,
            sequence: index as u32,
            device_time_us: index as u64 * 5_000,
            sensors,
        });
    }
    Ok(TapWindow::new(frames)?)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let hand = match std::env::args().nth(1).as_deref() {
        Some("left") => Hand::Left,
        Some("right") => Hand::Right,
        _ => return Err("expected left or right".into()),
    };
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input)?;
    let rows = input.chunks_exact(RECORD_BYTES);
    if !rows.remainder().is_empty() {
        return Err("incomplete ownership record".into());
    }
    let mut rows = rows.peekable();
    let mut support = Vec::new();
    while let Some(row) = rows.next_if(|row| row[0] != QUERY) {
        let position = all_slots()
            .get(usize::from(row[0]))
            .ok_or("invalid support slot")?
            .position;
        support.push(CalibrationExample {
            position: Some(position),
            window: window(hand, &row[1..])?,
        });
    }
    let owner = FingerOwnership::fit(hand, &support)?;
    let mut decisions = Vec::with_capacity(rows.len());
    for row in rows {
        if row[0] != QUERY {
            return Err("support after query".into());
        }
        let decision = match owner.classify(&window(hand, &row[1..])?) {
            Ok(d) => DIGITS.iter().position(|&digit| digit == d).unwrap() as u8,
            Err(AbstainReason::AmbiguousFinger) => QUERY,
            Err(_) => return Err("invalid reconstructed window".into()),
        };
        decisions.push(decision);
    }
    io::stdout().write_all(&decisions)?;
    Ok(())
}

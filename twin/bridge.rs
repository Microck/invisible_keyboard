//! Adapter to production layout, transport and replay. No hand physics lives here.
mod study;
use invisible_keyboard::{
    layout::{Hand, all_slots},
    manifest::{ACQUISITION_MANIFEST_SCHEMA, AcquisitionManifest, format_sha256, sha256},
    protocol::{SensorFrame, SensorReading, decode_frame},
    session::{ControllerStream, SessionHeader, SessionWriter},
    transport::{TransportCandidate, TransportDecoder, encode_transport_record},
};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    error::Error,
    fs::{self, File},
    io::{self, BufRead, BufWriter, Write},
    path::Path,
};

type Fallible<T> = Result<T, Box<dyn Error>>;

#[derive(Clone, Copy, PartialEq, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Delivery {
    Ok,
    Drop,
    Corrupt,
}

#[derive(Deserialize)]
struct Aggregate {
    hand: Hand,
    sequence: u32,
    device_us: u64,
    receipt_ns: u64,
    mask: u8,
    flags: u32,
    transport: Delivery,
    sensors: [[i16; 7]; 6],
    wire: String,
}

fn save_session(dir: &Path) -> Fallible<()> {
    let metadata = fs::read(dir.join("session.json"))?;
    let meta: Value = serde_json::from_slice(&metadata)?;
    let mut manifest: AcquisitionManifest =
        serde_json::from_str(include_str!("../configs/acquisition-template.example.json"))?;
    manifest.schema = ACQUISITION_MANIFEST_SCHEMA.into();
    let options = &meta["options"];
    let profile = &meta["profile"];
    manifest.sensor_model = profile["name"].as_str().ok_or("missing IMU name")?.into();
    manifest.participant_alias = format!("twin-subject-{}", options["subject"]);
    manifest.firmware_build = "rev-a-firmware-in-loop-v1".into();
    manifest.host_build = "digital-twin-v1".into();
    manifest.study_id = "synthetic-kinematics-v1".into();
    manifest.consent_record = "generated-synthetic-data".into();
    manifest.filter_profile = if manifest.sensor_model == "LSM6DS3TR-C" {
        "rev-a-register-selected"
    } else {
        "twin-alternate-profile"
    }
    .into();
    manifest.rig_evidence_sha256 = format_sha256(&sha256(b"synthetic rig; no physical evidence"));
    manifest.axis_characterization_sha256 =
        format_sha256(&sha256(b"synthetic sensor axes; no physical commissioning"));
    for hand in &mut manifest.hands {
        let side = Hand::from(hand.hand);
        hand.controller_id = format!("twin-{side:?}");
        let boot = sha256(
            format!(
                "{}:{}:{}:{}:{}",
                hand.controller_id,
                options["subject"],
                options["mount"],
                options["seed"],
                options["bootInstance"]
                    .as_str()
                    .ok_or("missing simulated boot instance")?
            )
            .as_bytes(),
        );
        hand.boot_id = format_sha256(&boot)[..32].to_owned();
        for sensor in &mut hand.sensors {
            sensor.mount_id = format!(
                "twin-{}-{}-{}",
                options["mount"], hand.controller_id, sensor.sensor_index
            );
        }
    }
    let identities = [
        manifest.hands[0]
            .frame_identity()
            .ok_or("invalid simulated identity")?,
        manifest.hands[1]
            .frame_identity()
            .ok_or("invalid simulated identity")?,
    ];
    // Alternative profiles can produce wire records even when Rev-A admission
    // rejects their settings. Bind those recordings to their simulator metadata.
    let rev_a = profile["name"] == "LSM6DS3TR-C"
        && profile["odrHz"].as_f64() == Some(f64::from(manifest.sensor_odr_hz))
        && profile["accel"]["range"].as_f64() == Some(f64::from(manifest.accelerometer_range_g))
        && profile["gyro"]["range"].as_f64() == Some(f64::from(manifest.gyroscope_range_dps));
    let manifest_bytes = if rev_a {
        manifest.canonical_json()?
    } else {
        let mut alternate = serde_json::to_value(&manifest)?;
        alternate["schema"] = json!("invisible-keyboard-twin-acquisition-v1");
        alternate["sensor_odr_hz"] = profile["odrHz"].clone();
        alternate["accelerometer_range_g"] = profile["accel"]["range"].clone();
        alternate["gyroscope_range_dps"] = profile["gyro"]["range"].clone();
        serde_json::to_vec(&alternate)?
    };
    fs::write(dir.join("manifest.json"), &manifest_bytes)?;
    let id = sha256(&metadata)[..16].try_into()?;
    let mut session = SessionWriter::new(
        BufWriter::new(File::create(dir.join("capture.iks"))?),
        SessionHeader {
            nominal_period_us: manifest.nominal_period_us,
            manifest_sha256: sha256(&manifest_bytes),
            session_id: id,
        },
    )?;
    let mut wires = [
        BufWriter::new(File::create(dir.join("left.cobs"))?),
        BufWriter::new(File::create(dir.join("right.cobs"))?),
    ];
    let mut parsers = [TransportDecoder::new(), TransportDecoder::new()];
    let mut counts = [0_u64; 3];
    for line in io::stdin().lock().lines() {
        let row: Aggregate = serde_json::from_str(&line?)?;
        let h = row.hand as usize;
        if row.transport == Delivery::Drop {
            counts[1] += 1;
            continue;
        }
        let frame = SensorFrame {
            hand: row.hand,
            controller_id_sha256: identities[h].controller_id_sha256,
            boot_id: identities[h].boot_id,
            sequence: row.sequence,
            device_time_us: row.device_us,
            valid_sensor_mask: row.mask,
            flags: row.flags,
            sensors: row.sensors.map(|r| SensorReading {
                acceleration: [r[0], r[1], r[2]],
                angular_velocity: [r[3], r[4], r[5]],
                sample_time_offset_us: r[6],
            }),
        };
        let firmware_bytes: Vec<u8> = row
            .wire
            .as_bytes()
            .chunks_exact(2)
            .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).unwrap_or(""), 16))
            .collect::<Result<_, _>>()?;
        if row.wire.len() != 2 * invisible_keyboard::protocol::FRAME_LEN
            || decode_frame(&firmware_bytes)? != frame
        {
            return Err("firmware frame differs from dataset row".into());
        }
        let mut bytes = encode_transport_record(&firmware_bytes);
        if row.transport == Delivery::Corrupt {
            // Flip a bit in a nonzero encoded byte without removing the delimiter.
            bytes[1] ^= 1;
            counts[2] += 1;
        }
        wires[h].write_all(&bytes)?;
        let mut verified = false;
        for candidate in parsers[h].push(&bytes) {
            if let TransportCandidate::Decoded(raw) = &candidate {
                verified = decode_frame(raw).is_ok_and(|decoded| decoded == frame);
            }
            session.append_transport_candidate(
                ControllerStream::from(row.hand),
                &candidate,
                row.receipt_ns,
            )?;
        }
        if row.transport == Delivery::Ok && !verified {
            return Err("wire round-trip mismatch".into());
        }
        counts[0] += 1;
    }
    session.finish()?.0.flush()?;
    for w in &mut wires {
        w.flush()?;
    }
    println!(
        "{}",
        json!({"sent":counts[0],"dropped":counts[1],"corrupted":counts[2]})
    );
    Ok(())
}

fn main() -> Fallible<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str){
        Some("timing-contract")=>println!("{}",json!({
            "window_frames":invisible_keyboard::pipeline::WINDOW_FRAMES,
            "max_skew_us":invisible_keyboard::decoder::MAX_INTER_SENSOR_SKEW_US
        })),
        Some("layout")=>println!("{}",serde_json::to_string(&all_slots().iter().map(|s|
            json!({"hand":s.position.hand,"finger":s.position.finger,"slot":s.position.slot,"key":s.usage,
            "label":s.label,"centerMm":s.center_mm()})).collect::<Vec<_>>())?),
        Some("pack") if args.len()==2=>save_session(Path::new(&args[1]))?,
        Some("plan"|"score"|"diagnose")=>study::run(&args)?,
        _=>return Err("expected layout, pack DIR, plan, score or diagnose".into()),
    }
    Ok(())
}

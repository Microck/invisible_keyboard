//! Causal stream segmentation around the inspectable baseline decoder.

use std::{
    collections::{BTreeMap, VecDeque},
    error::Error,
    fmt,
};

use serde::{Deserialize, Serialize};

use crate::{
    decoder::{
        BorrowedTapWindow, CalibrationExample, Decision, HandDecoder, WindowError, relative_vector,
    },
    layout::{Hand, PhysicalPosition},
    protocol::{SENSOR_COUNT, SensorFrame},
};

/// Fixed causal context consumed by the baseline decoder at 200 Hz.
pub const WINDOW_FRAMES: usize = 16;

/// Frames from the local similarity maximum to the classification window.
pub const DECISION_DELAY_FRAMES: u8 = 1;
/// Minimum separation between commits on the same hand.
pub const REFRACTORY_FRAMES: u8 = 12;
/// Minimum normalized similarity of an accepted tap shape.
pub const CONTACT_SIMILARITY: f64 = 0.9;
/// Tap amplitude variation admitted before the template score is attenuated.
pub const CONTACT_GAIN_RANGE: f64 = 3.0;

type TapShape = [f64; 24];

/// Four quarter-window means of the finger-minus-dorsal axes. Subtracting
/// initial acceleration removes a fixed gravity offset. Angular rate already
/// has a meaningful zero during a pause.
fn tap_shape<'a>(len: usize, frame: impl Fn(usize) -> &'a SensorFrame, sensor: usize) -> TapShape {
    let mut shape = [0.0; 24];
    for bin in 0..4 {
        let start = bin * len / 4;
        let end = ((bin + 1) * len / 4).max(start + 1);
        let mean = &mut shape[6 * bin..6 * bin + 6];
        for i in start..end {
            for (sum, v) in mean.iter_mut().zip(relative_vector(frame(i), sensor)) {
                *sum += v;
            }
        }
        for sum in mean {
            *sum /= (end - start) as f64;
        }
    }
    let initial = [shape[0], shape[1], shape[2]];
    for bin in shape.chunks_exact_mut(6) {
        for (axis, offset) in bin[..3].iter_mut().zip(initial) {
            *axis -= offset;
        }
    }
    shape
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize)]
#[serde(try_from = "TapShape", into = "TapShape")]
/// The mean tap shape for one personally calibrated position.
pub struct TapTemplate {
    shape: TapShape,
    power: f64,
}

impl From<TapTemplate> for TapShape {
    fn from(template: TapTemplate) -> Self {
        template.shape
    }
}

impl TryFrom<TapShape> for TapTemplate {
    type Error = &'static str;

    fn try_from(shape: TapShape) -> Result<Self, Self::Error> {
        // A change in the difference of two i16 channels spans at most 131070 counts.
        if !shape.iter().all(|v| v.is_finite() && v.abs() <= 131_070.0) {
            return Err("contact template exceeds the sensor range");
        }
        Ok(Self::new(shape))
    }
}

impl TapTemplate {
    fn new(shape: TapShape) -> Self {
        Self {
            power: shape.iter().map(|x| x * x).sum(),
            shape,
        }
    }

    /// Average the admitted fitting windows for each prompted position.
    /// Quiet windows contribute no template.
    #[must_use]
    pub fn fit(examples: &[CalibrationExample]) -> BTreeMap<PhysicalPosition, Self> {
        let mut sums = BTreeMap::<PhysicalPosition, (TapShape, usize)>::new();
        for example in examples {
            if let Some(position) = example.position {
                let frames = example.window.frames();
                let shape = tap_shape(frames.len(), |i| &frames[i], position.finger.sensor_index());
                let (sum, count) = sums.entry(position).or_default();
                for (value, sample) in sum.iter_mut().zip(shape) {
                    *value += sample;
                }
                *count += 1;
            }
        }
        sums.into_iter()
            .map(|(position, (sum, count))| {
                (position, Self::new(sum.map(|value| value / count as f64)))
            })
            .collect()
    }

    fn similarity(&self, sample: &Self) -> f64 {
        let dot = self
            .shape
            .iter()
            .zip(sample.shape)
            .map(|(a, b)| a * b)
            .sum::<f64>();
        // Accept a threefold change in amplitude. Beyond that range, reduce the
        // cosine score so a small movement in the right direction stays quiet.
        let norm = (self.power * sample.power)
            .sqrt()
            .max(self.power / CONTACT_GAIN_RANGE)
            .max(sample.power / CONTACT_GAIN_RANGE)
            .max(1.0);
        dot / norm
    }
}

/// A stream violation that resets all segmentation state.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PipelineError {
    WrongHand { expected: Hand, actual: Hand },
    InvalidWindow(WindowError),
}

impl fmt::Display for PipelineError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::WrongHand { expected, actual } => {
                write!(
                    formatter,
                    "pipeline expected {expected:?} but received {actual:?}"
                )
            }
            Self::InvalidWindow(error) => write!(formatter, "pipeline stream is invalid: {error}"),
        }
    }
}

impl Error for PipelineError {}

/// One-hand rolling causal segmenter.
///
/// A hand's similarity is the best match to any of its prompted tap shapes.
/// Slot identity and finger ownership are decided independently at commit.
#[derive(Clone, Debug)]
pub struct CausalPipeline {
    decoder: HandDecoder,
    frames: VecDeque<SensorFrame>,
    scores: [f64; 2],
    cooldown: u8,
}

impl CausalPipeline {
    /// Construct an empty stream pipeline around one personal decoder.
    #[must_use]
    pub fn new(decoder: HandDecoder) -> Self {
        Self {
            decoder,
            frames: VecDeque::with_capacity(WINDOW_FRAMES),
            scores: [0.0; 2],
            cooldown: 0,
        }
    }

    /// Add one aggregate frame and optionally emit one debounced decision.
    ///
    /// # Errors
    ///
    /// A wrong-hand frame, device-time regression, or per-sensor sample-time
    /// regression clears the rolling state and returns [`PipelineError`].
    pub fn push(&mut self, frame: SensorFrame) -> Result<Option<Decision>, PipelineError> {
        if frame.hand != self.decoder.hand() {
            let error = PipelineError::WrongHand {
                expected: self.decoder.hand(),
                actual: frame.hand,
            };
            self.reset();
            return Err(error);
        }

        if self.frames.len() == WINDOW_FRAMES {
            self.frames.pop_front();
        }
        self.frames.push_back(frame);
        let (first, second) = self.frames.as_slices();
        let window = match BorrowedTapWindow::new(first, second) {
            Ok(window) => window,
            Err(error) => {
                self.reset();
                return Err(PipelineError::InvalidWindow(error));
            }
        };

        if self.frames.len() < WINDOW_FRAMES {
            return Ok(None);
        }

        if let Some(rejection) = self.decoder.reject_window(window) {
            self.scores.fill(0.0);
            self.cooldown = 0;
            return Ok(Some(rejection));
        }

        let shapes: [TapTemplate; SENSOR_COUNT - 1] = std::array::from_fn(|sensor| {
            TapTemplate::new(tap_shape(self.frames.len(), |i| &self.frames[i], sensor))
        });
        let score = self
            .decoder
            .contact_templates()
            .map(|(sensor, template)| template.similarity(&shapes[sensor]))
            .fold(0.0, f64::max);
        let [before, peak] = self.scores;
        self.scores = [peak, score];
        self.cooldown = self.cooldown.saturating_sub(1);
        if self.cooldown == 0 && peak >= CONTACT_SIMILARITY && peak > before && peak >= score {
            self.cooldown = REFRACTORY_FRAMES;
            return Ok(Some(self.decoder.classify_contact(window)));
        }
        Ok(None)
    }

    /// Return how many frames currently contribute to the rolling window.
    #[must_use]
    pub fn buffered_frames(&self) -> usize {
        self.frames.len()
    }

    /// Clear causal context and return to an empty ready state.
    pub fn reset(&mut self) {
        self.frames.clear();
        self.scores.fill(0.0);
        self.cooldown = 0;
    }
}

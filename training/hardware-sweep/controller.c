/* Label-free recorded motion input to the unmodified virtual board.
 * stdin: two 6-double profile rows, optical times, then f32[T,6,6] ideal signals.
 * stdout: the same receipt and complete firmware frame format as Lane I history.py.
 * Each invocation owns one hand and starts with cold controller globals. */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint8_t *identity_buffer(void);
void start(unsigned hand, double epoch, double rate, unsigned id_length, unsigned boot_length);
void sensor_clock(unsigned sensor, double first_edge, double period_us);
uint8_t *next_frame(void);

enum { BOARDS = 6, AXES = 6, SUBSTEPS = 4, FRAME_BYTES = 160 };
static const double PI = 3.14159265358979323846;
typedef struct { double range, lsb, density, offset, temp_bias, temp_gain; } Spec;
typedef struct {
  double bias, temp_bias, temp_gain, alpha1, alpha2, state1, state2;
} Axis;
typedef struct {
  uint32_t rng;
  double period, phase;
  size_t row;
  Axis axes[AXES];
} Sensor;
static Spec specs[2];
static Sensor sensors[BOARDS];
static size_t rows;
static double *times, epoch, controller_rate, unusable_until = 0.1, odr;
static float *signals;
static bool rev_a;
static uint32_t timing;

static void die(const char *msg) {
  fprintf(stderr, "renderer: %s\n", msg);
  exit(2);
}
/* Same integer generator, device variation, and Box-Muller draw as motion.mjs. */
static double uniform(uint32_t *state) {
  uint32_t a = (*state += 0x6d2b79f5u);
  uint32_t n = (a ^ (a >> 15)) * (1u | a);
  n ^= n + (n ^ (n >> 7)) * (61u | n);
  const uint32_t bits = (n ^ (n >> 14)) ^ 0x80000000u;
  return ((double)bits + 0.5) / 4294967296.0;
}
static double centered(uint32_t *state) { return 2.0 * uniform(state) - 1.0; }
static double normal(uint32_t *state) {
  double u = uniform(state);
  return sqrt(-2.0 * log(u)) * cos(2.0 * PI * uniform(state));
}
static double pole(double hz) {
  const double d = 1.0 - cos(2.0 * PI * hz / (odr * SUBSTEPS));
  return sqrt(d * d + 2.0 * d) - d;
}
static void make_sensor(Sensor *s, uint32_t *device, uint32_t seed, double bandwidth) {
  s->period = 1.0 / (odr * (1.0 + 180e-6 * centered(device)));
  s->phase = uniform(device);
  s->rng = seed;
  for (int i = 0; i < AXES; i++) {
    Axis *a = &s->axes[i];
    const Spec *p = &specs[i / 3];
    a->bias = p->offset * centered(device);
    a->temp_bias = p->temp_bias * centered(device);
    (void)centered(device);  /* Sensitivity tolerance defaults to zero. */
    a->temp_gain = p->temp_gain * centered(device);
    (void)centered(device);  /* Cross-axis and nonlinearity default to zero. */
    (void)centered(&s->rng);
    a->state1 = a->state2 = NAN;
    if (rev_a) {
      /* sensor.mjs, Rev-A 208 Hz register image (LPF2_XL_EN clear). */
      a->alpha1 = pole(i < 3 ? 400.0 : 67.0);
      a->alpha2 = i < 3 ? pole(odr / 2.0) : 0;
    } else {
      a->alpha1 = pole(bandwidth * 2.0 / PI);
      a->alpha2 = 0;
    }
  }
}
static double update(double value, double *state, double alpha) {
  *state = isnan(*state) ? value : *state + alpha * (value - *state);
  return *state;
}
void conversion(unsigned index, double edge_us, int16_t counts[AXES]) {
  Sensor *s = &sensors[index];
  const double time = (edge_us - epoch) / (controller_rate * 1e6);
  const double temp = 5.0 * (1.0 - exp(-fmax(time, 0.0) / 90.0));
  const double noise_gain = sqrt(odr * SUBSTEPS / 2.0);
  for (int phase = 1; phase <= SUBSTEPS; phase++) {
    const double at = time - (1.0 - (double)phase / SUBSTEPS) * s->period;
    while (s->row + 2 < rows && times[s->row + 1] <= at) s->row++;
    const size_t k = s->row;
    const float *lo = signals + (k * BOARDS + index) * AXES;
    const float *hi = lo + BOARDS * AXES;
    const double dt = times[k + 1] - times[k];
    /* Python marks every component NaN whenever any needed pose is absent. */
    const bool observed = at >= times[0] && at <= times[rows-1] && dt < 0.008 &&
                          isfinite(lo[0]) && isfinite(hi[0]);
    if (!observed) unusable_until = fmax(unusable_until, at + 0.1);
    const double frac = (at - times[k]) / dt;
    for (int i = 0; i < AXES; i++) {
      Axis *a = &s->axes[i];
      const Spec *p = &specs[i / 3];
      const double ideal = observed ? (double)lo[i] + frac * ((double)hi[i] - lo[i]) : (i == 2);
      double v = ideal * (1.0 + temp * a->temp_gain) + a->bias + temp * a->temp_bias
                 + normal(&s->rng) * p->density * noise_gain;
      v = update(v, &a->state1, a->alpha1);
      if (a->alpha2 != 0) v = update(v, &a->state2, a->alpha2);
      if (phase == SUBSTEPS) {
        v = floor(fmin(p->range, fmax(-p->range, v)) / p->lsb + 0.5);
        counts[i] = (int16_t)fmax(-32768.0, fmin(32767.0, v));
      }
    }
  }
}
double scheduling_delay(void) { return 25.0 + 25.0 * centered(&timing); }
int missed_polls(void) { return 0; }
int fail_transfer(void) { return 0; }

int main(int argc, char **argv) {
  if (argc != 10) die("expected rows seed participant mount hand odr bandwidth rev208 ideal");
  rows = strtoull(argv[1], NULL, 10);
  const uint32_t seed = (uint32_t)strtoul(argv[2], NULL, 10);
  const uint32_t person = (uint32_t)strtoul(argv[3], NULL, 10);
  const unsigned mount = (unsigned)strtoul(argv[4], NULL, 10);
  const unsigned hand = (unsigned)strtoul(argv[5], NULL, 10);
  odr = strtod(argv[6], NULL);
  const double bw = strtod(argv[7], NULL);
  rev_a = atoi(argv[8]) != 0;
  const bool ideal = atoi(argv[9]) != 0;
  if (rows < 3 || rows > 5000000 || hand > 1 || odr < 10 || odr > 4000 ||
      bw <= 0 || bw > odr / 2 || (rev_a && odr != 208)) die("invalid header");
  times = malloc(rows * sizeof(*times));
  signals = malloc(rows * BOARDS * AXES * sizeof(*signals));
  if (!times || !signals || fread(specs, sizeof(*specs), 2, stdin) != 2 ||
      fread(times, sizeof(*times), rows, stdin) != rows ||
      fread(signals, sizeof(*signals) * BOARDS * AXES, rows, stdin) != rows)
    die("truncated optical input");
  epoch = hand ? 137000.0 : 80000.0;
  controller_rate = hand ? 1.000032 : 0.999981;
  timing = seed ^ ((hand + 1u) * 0x1f123bb5u);
  uint32_t device = person ^ ((hand + 1u) * 0x662789u);
  char boot[96];
  const char *id = hand ? "twin-Right" : "twin-Left";
  int length = snprintf(boot, sizeof(boot), "%s:%u:%u:%u:hwt-v3-%06u-%u",
                        id, person, 2u * person + mount, seed, person, mount);
  memcpy(identity_buffer(), boot, (size_t)length);
  /* For over-budget clocks only, zero the duration of all virtual service
   * operations. Conversion clocks, 200 Hz aggregate grid, source timestamps,
   * freshness, skew tests and the actual firmware frame builder still run. */
  start(hand, epoch, ideal ? 0.0 : controller_rate, (unsigned)strlen(id), (unsigned)length);
  for (unsigned i = 0; i < BOARDS; i++) {
    Sensor *s = &sensors[i];
    make_sensor(s, &device, seed ^ ((i + 7u * hand + 1u) * 0x354833u), bw);
    sensor_clock(i, epoch + (-0.015 + s->period * s->phase) * 1e6 * controller_rate,
                 s->period * 1e6 * controller_rate);
  }
  for (;;) {
    const uint8_t *wire = next_frame();
    uint64_t device_us;
    memcpy(&device_us, wire + 16, sizeof(device_us));
    const double t = (device_us - epoch) / (1e6 * controller_rate);
    if (t > times[rows - 1]) break;
    const uint64_t receipt = (uint64_t)llround((1.0 + t + 0.0006 + 0.0001 * uniform(&timing)) * 1e9);
    if (t >= unusable_until &&
        (fwrite(&receipt, sizeof(receipt), 1, stdout) != 1 ||
         fwrite(wire, FRAME_BYTES, 1, stdout) != 1)) die("cannot write frame");
  }
  free(times);
  free(signals);
  return 0;
}

/* Virtual board adapter. Each wasm instance has one controller and one bus.
 * The shared firmware owns sensor admission, status polling, cache selection,
 * timer accounting, frame construction and serialization. */
#include "firmware/zephyr/glue-policy.h"
#include "firmware/zephyr/identity.h"
#include <string.h>

extern void conversion(unsigned sensor, double edge_us, int16_t axes[6]);
extern double scheduling_delay(void);
extern int missed_polls(void);
extern int fail_transfer(void);

void *memcpy(void *dst, const void *src, size_t n) {
  for (size_t i = 0; i < n; i++) ((uint8_t *)dst)[i] = ((const uint8_t *)src)[i];
  return dst;
}
void *memset(void *dst, int v, size_t n) {
  for (size_t i = 0; i < n; i++) ((uint8_t *)dst)[i] = (uint8_t)v;
  return dst;
}
int memcmp(const void *a, const void *b, size_t n) {
  for (size_t i = 0; i < n; i++) {
    int d = ((const uint8_t *)a)[i] - ((const uint8_t *)b)[i];
    if (d) return d;
  }
  return 0;
}

static ikb_sample_cache_t cache;
static ikb_hal_sample_t snapshot[IKB_SENSOR_COUNT];
static ikb_acquisition_state_t acquisition;
static ikb_glue_policy_t policy;
static ikb_glue_sensor_policy_t admission[IKB_SENSOR_COUNT];
static uint8_t registers[IKB_SENSOR_COUNT][128], identity_text[96];
static int16_t axes[IKB_SENSOR_COUNT][6];
static uint8_t mux_register, selected, fifo[IKB_SENSOR_COUNT], head, queued;
static double clock_us, clock_rate, next_edge[IKB_SENSOR_COUNT], period[IKB_SENSOR_COUNT];
static uint64_t first_target, next_target, target;
static uint8_t frame_bytes[IKB_FRAME_LEN];
static bool running, marker_high, timer_pending, frame_ready;
struct counters { unsigned conversions, collisions, decimated, polls; };
static struct counters observed, at_snapshot;
static unsigned polls_left;
/* Physical edges still update the IMU during a locked marker. The ISR
 * sees them after D9 has published READY, or after D8 releases the cache. */
static struct { uint8_t sensor; double edge; } masked[IKB_SENSOR_COUNT];
static unsigned masked_count;
static void dispatch_masked(void);

static void advance(double end);
static void delay_us(void *unused, uint32_t us) {
  (void)unused;
  if (running) advance(clock_us + us * clock_rate);
}
static void bus_clocks(unsigned clocks) {
  if (running) advance(clock_us + clocks * 2.5 * clock_rate);
}
static bool write_mux(void *unused, uint8_t mask) {
  (void)unused;
  bus_clocks(18); /* SLA+W, mask, including ACKs */
  mux_register = mask;
  selected = mask ? (uint8_t)__builtin_ctz((unsigned)mask) : IKB_SENSOR_COUNT;
  return true;
}
static bool read_mux(void *unused, uint8_t *mask) {
  (void)unused;
  bus_clocks(18); /* SLA+R, mask */
  *mask = mux_register;
  return true;
}
static bool write_reg(void *unused, uint8_t reg, uint8_t value) {
  (void)unused;
  bus_clocks(27);
  if (reg == 0x12 && value == 1) memset(registers[selected], 0, 128);
  else registers[selected][reg] = value;
  return true;
}
static bool read_reg(void *unused, uint8_t reg, uint8_t *value) {
  (void)unused;
  bus_clocks(36);
  if (reg == 0x1e) {
    ++observed.polls;
    *value = polls_left ? 1 : 3;
    if (polls_left) --polls_left;
  } else {
    *value = reg == 0x0f ? IKB_LSM6DS3TR_C_WHO_AM_I : registers[selected][reg];
  }
  return true;
}
static bool read_burst(void *unused, uint8_t reg, uint8_t *dst, size_t length) {
  (void)unused;
  if (reg != 0x22 || length != 12) return false;
  for (unsigned i = 0; i < 6; i++) {
    uint16_t v = (uint16_t)axes[selected][(i + 3) % 6];
    dst[i * 2] = (uint8_t)v;
    dst[i * 2 + 1] = (uint8_t)(v >> 8);
  }
  bus_clocks(27 + 9 * length);
  return !fail_transfer();
}
static const ikb_sensor_bus_t bus = {
  .write_mux = write_mux, .read_mux = read_mux, .read_register = read_reg,
  .write_register = write_reg, .read_registers = read_burst, .delay_us = delay_us,
};

static bool set_marker(void *unused, bool asserted) {
  (void)unused;
  marker_high = asserted;
  return true;
}
static const ikb_analyzer_marker_t marker = {.set = set_marker, .delay_us = delay_us};
static void publish(void *sensor) { ikb_glue_sensor_complete(sensor); }
static uint64_t board_time_us(void) { return (uint64_t)clock_us; }
static uint64_t now(void *unused) { (void)unused; return board_time_us(); }
static bool latest(void *unused, uint8_t index, ikb_hal_sample_t *out) {
  (void)unused;
  *out = snapshot[index];
  return true;
}
static const ikb_acquisition_hal_t hal = {.read_latest = latest, .now_us = now};

static void aggregate(void) {
  uint32_t elapsed;
  if (!ikb_glue_aggregate_begin(&policy, &elapsed)) __builtin_trap();
  at_snapshot = observed;
  timer_pending = false;
  target += (uint64_t)elapsed * IKB_AGGREGATE_PERIOD_US;
  ikb_sensor_frame_t frame;
  if (!ikb_sample_cache_snapshot(&cache, board_time_us, snapshot, &marker) ||
      !ikb_acquire_frame(&acquisition, &hal, target, target + IKB_AGGREGATE_PERIOD_US, &frame))
    __builtin_trap();
  ikb_glue_apply_overrun_flag(&policy, &frame.flags);
  if (frame_ready || !ikb_encode_frame(&frame, frame_bytes, sizeof(frame_bytes))) __builtin_trap();
  frame_ready = true;
  ikb_glue_aggregate_finish(&policy);
  dispatch_masked();
}

static void admit(uint8_t i, double edge) {
  if (!ikb_glue_sensor_admit(&admission[i], (uint64_t)edge)) {
    ikb_sample_cache_note_acquisition_fault(&cache, i);
    if (edge >= first_target) observed.collisions++;
    return;
  }
  fifo[(head + queued++) % IKB_SENSOR_COUNT] = i;
  ikb_glue_sensor_mark_submitted(&admission[i]);
}

static void dispatch_masked(void) {
  for (unsigned j = 0; j < masked_count; ++j) admit(masked[j].sensor, masked[j].edge);
  masked_count = 0;
}

static void pulse(uint8_t i) {
  const double edge = next_edge[i];
  next_edge[i] += period[i];
  conversion(i, edge, axes[i]);
  if (edge >= first_target) observed.conversions++;
  if (marker_high) {
    if (masked_count == IKB_SENSOR_COUNT) __builtin_trap();
    masked[masked_count].sensor = i;
    masked[masked_count++].edge = edge;
  } else admit(i, edge);
}

/* Bus transfers yield to GPIO and the aggregate timer. A timer firing inside
 * the two-microsecond cache marker takes its snapshot after the lock opens. */
static void advance(double end) {
  for (;;) {
    double event = (double)next_target;
    uint8_t i = IKB_SENSOR_COUNT;
    for (uint8_t j = 0; j < IKB_SENSOR_COUNT; ++j) {
      if (next_edge[j] < event) { event = next_edge[j]; i = j; }
    }
    if (event > end) break;
    clock_us = event;
    if (i < IKB_SENSOR_COUNT) pulse(i);
    else {
      ikb_glue_next_aggregate_tick(&next_target, 1000000);
      timer_pending = ikb_glue_timer_elapsed(&policy);
      if (timer_pending && !marker_high) aggregate();
    }
  }
  if (end > clock_us) clock_us = end;
}
static void run_work(void) {
  const uint8_t i = fifo[head];
  head = (head + 1) % IKB_SENSOR_COUNT;
  --queued;
  uint64_t edge;
  if (!ikb_glue_sensor_begin(&admission[i], &edge)) __builtin_trap();
  advance(clock_us + scheduling_delay() * clock_rate);
  polls_left = (unsigned)missed_polls();
  ikb_hal_sample_t sample;
  if (!ikb_sensor_bank_read(&bus, i, edge, &sample)) {
    sample = (ikb_hal_sample_t){.sample_time_us = edge, .acquisition_overrun = true};
  }
  if (clock_us >= first_target && cache.pending[i] && cache.latest[i].fresh && sample.fresh)
    observed.decimated++;
  ikb_sample_cache_commit(&cache, i, &sample, &marker, publish, &admission[i]);
  dispatch_masked();
  if (timer_pending) aggregate();
}

uint8_t *boot_registers(void) {
  if (!ikb_sensor_bank_initialize(&bus) || !ikb_sensor_bank_arm(&bus)) __builtin_trap();
  return registers[0];
}
uint8_t *identity_buffer(void) { return identity_text; }
unsigned aggregate_period_us(void) { return IKB_AGGREGATE_PERIOD_US; }
void start(unsigned hand, double epoch_us, double rate, unsigned id_length, unsigned boot_length) {
  boot_registers();
  clock_rate = rate;
  next_target = first_target = (uint64_t)epoch_us;
  target = first_target - IKB_AGGREGATE_PERIOD_US;
  ikb_sample_cache_initialize(&cache);
  ikb_glue_policy_initialize(&policy);
  uint8_t controller_id[32], boot_digest[32];
  if (boot_length > sizeof(identity_text) || id_length >= boot_length ||
      !ikb_derive_controller_id(identity_text, id_length, controller_id) ||
      !ikb_derive_controller_id(identity_text, boot_length, boot_digest) ||
      !ikb_acquisition_init(&acquisition, (ikb_hand_t)hand, controller_id, boot_digest))
    __builtin_trap();
  running = true;
}
void sensor_clock(unsigned i, double first_edge, double period_us) {
  next_edge[i] = first_edge;
  period[i] = period_us;
}
uint8_t *next_frame(void) {
  frame_ready = false;
  while (!frame_ready) {
    if (queued) run_work();
    else {
      double event = (double)next_target;
      for (unsigned j = 0; j < IKB_SENSOR_COUNT; j++) {
        if (next_edge[j] < event) event = next_edge[j];
      }
      advance(event);
    }
  }
  return frame_bytes;
}
unsigned conversion_count(void) { return at_snapshot.conversions; }
unsigned collision_count(void) { return at_snapshot.collisions; }
unsigned decimation_count(void) { return at_snapshot.decimated; }
unsigned status_poll_count(void) { return at_snapshot.polls; }
